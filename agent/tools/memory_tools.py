"""Operational memory tool for PII-scrubbed long-term decision persistence."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.adk.tools import ToolContext

from agent.config import load_settings
from agent.observability.pii_scrubber import scrub_pii
from agent.observability.tracing import traced_operation
from agent.schemas import GuidedErrorResponse

_MEMORY_TABLE_SQL = """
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

_MEMORY_FTS_SQL = """
CREATE VIRTUAL TABLE IF NOT EXISTS ops_memories_fts USING fts5(
    memory_id UNINDEXED,
    app_name UNINDEXED,
    user_id UNINDEXED,
    content_text,
    tags
);
"""


def _persist_note_sqlite(
    *,
    db_path: Path,
    memory_id: str,
    app_name: str,
    user_id: str,
    session_id: str,
    topic: str,
    summary: str,
    tags: str,
    timestamp: str,
) -> None:
    """Persist a PII-scrubbed note directly to the shared SQLite memory database."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    content_text = f"[{topic}] {summary}"
    metadata = json.dumps(
        {
            "topic": topic,
            "tags": tags,
            "session_id": session_id,
            "source": "ops_decision",
        },
        ensure_ascii=False,
    )
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(_MEMORY_TABLE_SQL)
        fts_ok = False
        try:
            conn.executescript(_MEMORY_FTS_SQL)
            fts_ok = True
        except sqlite3.Error:
            fts_ok = False

        conn.execute(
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
                "cloud_ops_coordinator",
                "model",
                content_text,
                tags,
                metadata,
                timestamp,
            ),
        )
        if fts_ok:
            conn.execute(
                "DELETE FROM ops_memories_fts WHERE memory_id = ?",
                (memory_id,),
            )
            conn.execute(
                """
                INSERT INTO ops_memories_fts (memory_id, app_name, user_id, content_text, tags)
                VALUES (?, ?, ?, ?, ?)
                """,
                (memory_id, app_name, user_id, content_text, tags),
            )
        conn.commit()


def save_ops_decision_to_memory(
    topic: str,
    summary: str,
    tags: str = "",
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Scrub PII and persist an operational decision or cloud insight into long-term memory.

    Writes the sanitized decision both to ADK session state (when ``tool_context``
    is supplied) and to the persistent SQLite memory database (``.tmp/cloud_ops_memory.db``)
    so it can be recalled in future sessions via ``load_memory`` / ``AsyncSqliteMemoryService``.

    Args:
        topic: Concise title of the operational decision (e.g., ``"MySQL 5.7 EOS Upgrade"``).
        summary: Actionable summary of the decision, owner, or target milestone.
        tags: Optional comma-separated tags (e.g., ``"eos,finops,acme-prod-payments"``).
        tool_context: Optional Google ADK :class:`ToolContext` injected at runtime.

    Returns:
        Dictionary confirming storage with ``memory_id`` and scrubbed content, or a
        :class:`GuidedErrorResponse` if ``topic`` or ``summary`` is empty.

    Raises:
        Does not raise on validation errors; returns ``GuidedErrorResponse``.
    """
    with traced_operation(
        "tool.save_ops_decision_to_memory",
        attributes={"cloud_ops.topic": topic, "cloud_ops.tags": tags},
    ):
        clean_topic = scrub_pii((topic or "").strip())
        clean_summary = scrub_pii((summary or "").strip())
        clean_tags = scrub_pii((tags or "").strip())

        if not clean_topic or not clean_summary:
            return GuidedErrorResponse(
                error_code="INVALID_MEMORY_ENTRY",
                message="Both 'topic' and 'summary' must be non-empty strings.",
                recovery_hint=(
                    "Provide a short topic (e.g., 'FinOps Spot VM Policy') and a non-empty summary."
                ),
            ).model_dump()

        runtime_settings = load_settings()
        memory_id = f"note-{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now(UTC).isoformat()

        app_name = runtime_settings.app_name
        user_id = "default_ops_user"
        session_id = "ops_decisions"
        db_path = runtime_settings.tmp_dir / "cloud_ops_memory.db"

        if tool_context is not None:
            inv = getattr(tool_context, "_invocation_context", None)
            if inv is not None:
                app_name = getattr(inv, "app_name", app_name) or app_name
                user_id = getattr(inv, "user_id", user_id) or user_id
                sess = getattr(inv, "session", None)
                if sess is not None:
                    session_id = getattr(sess, "id", session_id) or session_id
                mem_svc = getattr(inv, "memory_service", None)
                if mem_svc is not None and hasattr(mem_svc, "db_path"):
                    db_path = Path(mem_svc.db_path)

            existing = list(tool_context.state.get("ops_decisions", []))
            existing.append(
                {
                    "memory_id": memory_id,
                    "topic": clean_topic,
                    "summary": clean_summary,
                    "tags": clean_tags,
                    "timestamp": timestamp,
                }
            )
            tool_context.state["ops_decisions"] = existing

        _persist_note_sqlite(
            db_path=db_path,
            memory_id=memory_id,
            app_name=app_name,
            user_id=user_id,
            session_id=session_id,
            topic=clean_topic,
            summary=clean_summary,
            tags=clean_tags,
            timestamp=timestamp,
        )

        return {
            "status": "ok",
            "memory_id": memory_id,
            "app_name": app_name,
            "user_id": user_id,
            "topic": clean_topic,
            "summary": clean_summary,
            "tags": clean_tags,
            "timestamp": timestamp,
            "pii_scrubbed": True,
        }
