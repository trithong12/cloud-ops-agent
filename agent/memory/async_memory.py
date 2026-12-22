"""Persistent async SQLite-backed ADK Memory Service with automatic PII scrubbing."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import aiosqlite
from google.adk.memory import BaseMemoryService
from google.adk.memory.base_memory_service import SearchMemoryResponse
from google.adk.memory.memory_entry import MemoryEntry
from google.genai import types
from typing_extensions import override

from agent.observability.pii_scrubber import scrub_dict, scrub_pii

if TYPE_CHECKING:
    from google.adk.events.event import Event
    from google.adk.sessions.session import Session

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ops_memories (
    memory_id TEXT PRIMARY KEY,
    app_name TEXT NOT NULL,
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    author TEXT NOT NULL,
    role TEXT NOT NULL,
    content_text TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ops_memories_scope
    ON ops_memories (app_name, user_id, timestamp DESC);
"""

_FTS_SCHEMA_SQL = """
CREATE VIRTUAL TABLE IF NOT EXISTS ops_memories_fts USING fts5(
    memory_id UNINDEXED,
    app_name UNINDEXED,
    user_id UNINDEXED,
    content_text,
    tags
);
"""


def _format_event_timestamp(raw_ts: float | str | None) -> str:
    if isinstance(raw_ts, str) and raw_ts:
        return raw_ts
    if isinstance(raw_ts, (int, float)):
        return datetime.fromtimestamp(raw_ts, tz=UTC).isoformat()
    return datetime.now(UTC).isoformat()


def _extract_content_text(content: types.Content | None) -> str:
    if not content or not content.parts:
        return ""
    chunks: list[str] = []
    for part in content.parts:
        text = getattr(part, "text", None)
        if text:
            chunks.append(text.strip())
    return "\n".join(c for c in chunks if c)


def _extract_query_terms(query: str) -> list[str]:
    """Extract ASCII words and CJK tokens for cross-lingual memory retrieval."""
    if not query:
        return []
    tokens = re.findall(r"[A-Za-z0-9_\-]+|[\u4e00-\u9fff]+", query.lower())
    seen: list[str] = []
    for tok in tokens:
        if len(tok) >= 2 and tok not in seen:
            seen.append(tok)
    if not seen and query.strip():
        seen.append(query.strip().lower())
    return seen


class AsyncSqliteMemoryService(BaseMemoryService):
    """Persistent async SQLite implementation of Google ADK's ``BaseMemoryService``.

    Every ingested session event and explicit operational memory note is scrubbed
    for PII and credentials before persistence to ``.tmp/cloud_ops_memory.db``.
    Supports SQLite FTS5 search with an automatic token-matching fallback for
    multilingual (English, ``zh-TW``, ``zh-CN``) queries.
    """

    def __init__(self, db_path: str | Path = Path(".tmp/cloud_ops_memory.db")) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._fts_enabled: bool | None = None

    async def _ensure_schema(self, db: aiosqlite.Connection) -> bool:
        await db.executescript(_SCHEMA_SQL)
        if self._fts_enabled is None:
            try:
                await db.executescript(_FTS_SCHEMA_SQL)
                self._fts_enabled = True
            except aiosqlite.Error:
                self._fts_enabled = False
        return bool(self._fts_enabled)

    async def _upsert_row(
        self,
        db: aiosqlite.Connection,
        *,
        memory_id: str,
        app_name: str,
        user_id: str,
        session_id: str,
        author: str,
        role: str,
        raw_text: str,
        tags: str = "",
        metadata: Mapping[str, Any] | None = None,
        timestamp: str | None = None,
        use_fts: bool = False,
    ) -> None:
        scrubbed_text = scrub_pii(raw_text).strip()
        if not scrubbed_text:
            return
        scrubbed_tags = scrub_pii(tags).strip()
        scrubbed_meta = scrub_dict(dict(metadata or {}))
        ts = timestamp or datetime.now(UTC).isoformat()

        await db.execute(
            """
            INSERT OR REPLACE INTO ops_memories (
                memory_id, app_name, user_id, session_id, author, role,
                content_text, tags, metadata_json, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                memory_id,
                app_name,
                user_id,
                session_id,
                author,
                role,
                scrubbed_text,
                scrubbed_tags,
                json.dumps(scrubbed_meta, ensure_ascii=False),
                ts,
            ),
        )
        if use_fts:
            await db.execute(
                "DELETE FROM ops_memories_fts WHERE memory_id = ?",
                (memory_id,),
            )
            await db.execute(
                """
                INSERT INTO ops_memories_fts (memory_id, app_name, user_id, content_text, tags)
                VALUES (?, ?, ?, ?, ?)
                """,
                (memory_id, app_name, user_id, scrubbed_text, scrubbed_tags),
            )

    @override
    async def add_session_to_memory(self, session: Session) -> None:
        """Ingest all text-bearing events from a session into persistent SQLite memory."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(str(self.db_path)) as db:
            use_fts = await self._ensure_schema(db)
            for idx, event in enumerate(session.events):
                text = _extract_content_text(event.content)
                if not text:
                    continue
                event_id = getattr(event, "id", None) or f"{session.id}:{idx}"
                role = (
                    getattr(event.content, "role", None)
                    or ("user" if event.author == "user" else "model")
                )
                await self._upsert_row(
                    db,
                    memory_id=f"{session.app_name}:{session.user_id}:{session.id}:{event_id}",
                    app_name=session.app_name,
                    user_id=session.user_id,
                    session_id=session.id,
                    author=event.author or "cloud_ops_coordinator",
                    role=role,
                    raw_text=text,
                    metadata={"source": "session_event", "event_id": str(event_id)},
                    timestamp=_format_event_timestamp(getattr(event, "timestamp", None)),
                    use_fts=use_fts,
                )
            await db.commit()

    @override
    async def add_events_to_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        events: Sequence[Event],
        session_id: str | None = None,
        custom_metadata: Mapping[str, object] | None = None,
    ) -> None:
        """Incrementally ingest a sequence of events into persistent SQLite memory."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        scoped_session = session_id or "incremental"
        async with aiosqlite.connect(str(self.db_path)) as db:
            use_fts = await self._ensure_schema(db)
            for idx, event in enumerate(events):
                text = _extract_content_text(event.content)
                if not text:
                    continue
                event_id = getattr(event, "id", None) or f"{scoped_session}:{idx}"
                role = (
                    getattr(event.content, "role", None)
                    or ("user" if event.author == "user" else "model")
                )
                meta = {"source": "event_delta", "event_id": str(event_id)}
                if custom_metadata:
                    meta.update(dict(custom_metadata))
                await self._upsert_row(
                    db,
                    memory_id=f"{app_name}:{user_id}:{scoped_session}:{event_id}",
                    app_name=app_name,
                    user_id=user_id,
                    session_id=scoped_session,
                    author=event.author or "cloud_ops_coordinator",
                    role=role,
                    raw_text=text,
                    metadata=meta,
                    timestamp=_format_event_timestamp(getattr(event, "timestamp", None)),
                    use_fts=use_fts,
                )
            await db.commit()

    @override
    async def add_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        memories: Sequence[MemoryEntry],
        custom_metadata: Mapping[str, object] | None = None,
    ) -> None:
        """Persist explicit :class:`MemoryEntry` records after PII scrubbing."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(str(self.db_path)) as db:
            use_fts = await self._ensure_schema(db)
            for entry in memories:
                text = _extract_content_text(entry.content)
                if not text:
                    continue
                mem_id = entry.id or f"mem-{uuid.uuid4().hex[:12]}"
                meta = dict(entry.custom_metadata or {})
                if custom_metadata:
                    meta.update(dict(custom_metadata))
                tags = str(meta.get("tags", ""))
                role = getattr(entry.content, "role", None) or "model"
                await self._upsert_row(
                    db,
                    memory_id=mem_id,
                    app_name=app_name,
                    user_id=user_id,
                    session_id=str(meta.get("session_id", "explicit")),
                    author=entry.author or "cloud_ops_coordinator",
                    role=role,
                    raw_text=text,
                    tags=tags,
                    metadata=meta,
                    timestamp=entry.timestamp,
                    use_fts=use_fts,
                )
            await db.commit()

    async def add_note(
        self,
        *,
        app_name: str,
        user_id: str,
        topic: str,
        summary: str,
        tags: str = "",
        author: str = "cloud_ops_coordinator",
        session_id: str = "ops_decisions",
    ) -> str:
        """Persist an operational decision note with automatic PII scrubbing.

        Returns:
            The generated ``memory_id`` of the stored note.
        """
        memory_id = f"note-{uuid.uuid4().hex[:12]}"
        clean_topic = scrub_pii(topic)
        clean_summary = scrub_pii(summary)
        entry = MemoryEntry(
            id=memory_id,
            author=author,
            timestamp=datetime.now(UTC).isoformat(),
            content=types.Content(
                role="model",
                parts=[types.Part(text=f"[{clean_topic}] {clean_summary}")],
            ),
            custom_metadata={
                "topic": clean_topic,
                "tags": scrub_pii(tags),
                "session_id": session_id,
                "source": "ops_decision",
            },
        )
        await self.add_memory(app_name=app_name, user_id=user_id, memories=[entry])
        return memory_id

    @override
    async def search_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        query: str,
        limit: int = 10,
    ) -> SearchMemoryResponse:
        """Search persistent memories for ``(app_name, user_id)`` matching ``query``."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        terms = _extract_query_terms(scrub_pii(query))

        async with aiosqlite.connect(str(self.db_path)) as db:
            db.row_factory = aiosqlite.Row
            use_fts = await self._ensure_schema(db)
            rows: list[Any] = []

            if use_fts and terms:
                fts_tokens = [
                    f'"{t}"' for t in terms if re.fullmatch(r"[a-z0-9_\-]+", t)
                ]
                if fts_tokens:
                    fts_expr = " OR ".join(fts_tokens)
                    try:
                        cursor = await db.execute(
                            """
                            SELECT m.memory_id, m.author, m.role, m.content_text,
                                   m.metadata_json, m.timestamp
                            FROM ops_memories_fts f
                            JOIN ops_memories m ON m.memory_id = f.memory_id
                            WHERE f.app_name = ? AND f.user_id = ?
                              AND ops_memories_fts MATCH ?
                            ORDER BY bm25(ops_memories_fts), m.timestamp DESC
                            LIMIT ?
                            """,
                            (app_name, user_id, fts_expr, limit),
                        )
                        rows = list(await cursor.fetchall())
                    except aiosqlite.Error:
                        rows = []

            if not rows:
                if terms:
                    like_clauses = " OR ".join(
                        "(LOWER(content_text) LIKE ? OR LOWER(tags) LIKE ?)"
                        for _ in terms
                    )
                    params: list[Any] = [app_name, user_id]
                    for term in terms:
                        pattern = f"%{term}%"
                        params.extend([pattern, pattern])
                    params.append(limit)
                    cursor = await db.execute(
                        f"""
                        SELECT memory_id, author, role, content_text,
                               metadata_json, timestamp
                        FROM ops_memories
                        WHERE app_name = ? AND user_id = ? AND ({like_clauses})
                        ORDER BY timestamp DESC
                        LIMIT ?
                        """,
                        params,
                    )
                    rows = list(await cursor.fetchall())
                else:
                    cursor = await db.execute(
                        """
                        SELECT memory_id, author, role, content_text,
                               metadata_json, timestamp
                        FROM ops_memories
                        WHERE app_name = ? AND user_id = ?
                        ORDER BY timestamp DESC
                        LIMIT ?
                        """,
                        (app_name, user_id, limit),
                    )
                    rows = list(await cursor.fetchall())

        memories: list[MemoryEntry] = []
        for row in rows:
            try:
                metadata = json.loads(row["metadata_json"] or "{}")
            except json.JSONDecodeError:
                metadata = {}
            memories.append(
                MemoryEntry(
                    id=row["memory_id"],
                    author=row["author"],
                    timestamp=row["timestamp"],
                    content=types.Content(
                        role=row["role"] or "model",
                        parts=[types.Part(text=row["content_text"])],
                    ),
                    custom_metadata=metadata,
                )
            )
        return SearchMemoryResponse(memories=memories)
