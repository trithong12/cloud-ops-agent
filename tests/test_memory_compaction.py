"""Unit tests for AsyncSqliteMemoryService and ADK context compaction."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import types

from agent.memory.async_memory import AsyncSqliteMemoryService
from agent.memory.compaction import (
    build_compaction_config,
    compact_conversation_events,
)


@pytest.mark.asyncio
async def test_async_sqlite_memory_note_and_fts_search(workspace_tmp_dir: Path) -> None:
    db_path = workspace_tmp_dir / "mem_test.db"
    svc = AsyncSqliteMemoryService(db_path=db_path)

    mem_id = await svc.add_note(
        app_name="cloud_ops_agent",
        user_id="ops-lead",
        topic="Cloud SQL MySQL 5.7 EOS Upgrade",
        summary="Approved upgrade window with sarah.chen@acme-cloud.example for acme-prod-payments.",
        tags="eos,cloud-sql,mysql",
    )
    assert mem_id.startswith("note-")

    res = await svc.search_memory(
        app_name="cloud_ops_agent",
        user_id="ops-lead",
        query="MySQL EOS upgrade",
    )
    assert len(res.memories) == 1
    stored = res.memories[0].content.parts[0].text or ""
    assert "acme-prod-payments" in stored
    assert "sarah.chen@acme-cloud.example" not in stored
    assert "[REDACTED_EMAIL]" in stored

    # User isolation: another user must not see ops-lead's memory.
    other = await svc.search_memory(
        app_name="cloud_ops_agent",
        user_id="other-user",
        query="MySQL EOS upgrade",
    )
    assert len(other.memories) == 0


@pytest.mark.asyncio
async def test_async_sqlite_memory_multilingual_and_session_ingest(
    workspace_tmp_dir: Path,
) -> None:
    db_path = workspace_tmp_dir / "mem_cjk.db"
    svc = AsyncSqliteMemoryService(db_path=db_path)

    fake_session = SimpleNamespace(
        id="sess-tw-01",
        app_name="cloud_ops_agent",
        user_id="sre-tw",
        events=[
            SimpleNamespace(
                id="ev-1",
                author="user",
                timestamp=1766300000.0,
                content=types.Content(
                    role="user",
                    parts=[types.Part(text="決定在 acme-prod-core 執行 GKE 叢集版本升級計畫")],
                ),
            ),
            SimpleNamespace(
                id="ev-2",
                author="cloud_ops_coordinator",
                timestamp=1766300010.0,
                content=types.Content(
                    role="model",
                    parts=[types.Part(text="已記錄 GKE 升級計畫與唯讀盤點結果。")],
                ),
            ),
        ],
    )
    await svc.add_session_to_memory(fake_session)  # type: ignore[arg-type]

    res_cjk = await svc.search_memory(
        app_name="cloud_ops_agent",
        user_id="sre-tw",
        query="升級計畫",
    )
    assert len(res_cjk.memories) >= 1

    # Incremental event ingestion
    delta_events = [
        SimpleNamespace(
            id="ev-3",
            author="cloud_ops_coordinator",
            timestamp=1766300050.0,
            content=types.Content(
                role="model",
                parts=[types.Part(text="Spot VM rightsizing saves $1,420/month in acme-staging-data.")],
            ),
        )
    ]
    await svc.add_events_to_memory(
        app_name="cloud_ops_agent",
        user_id="sre-tw",
        events=delta_events,  # type: ignore[arg-type]
        session_id="sess-tw-01",
    )
    res_finops = await svc.search_memory(
        app_name="cloud_ops_agent",
        user_id="sre-tw",
        query="Spot rightsizing",
    )
    assert len(res_finops.memories) >= 1


def test_build_compaction_config_validation() -> None:
    cfg = build_compaction_config(compaction_interval=6, overlap_size=2)
    assert cfg.compaction_interval == 6
    assert cfg.overlap_size == 2

    with pytest.raises(ValueError, match="compaction_interval"):
        build_compaction_config(compaction_interval=0, overlap_size=0)

    with pytest.raises(ValueError, match="overlap_size"):
        build_compaction_config(compaction_interval=4, overlap_size=4)


def test_compact_conversation_events_preserves_entities_and_scrubs_pii() -> None:
    short = [
        {"author": "user", "text": "Hello from alice@acme-cloud.example"},
        {"author": "model", "text": "Hi! Ready to inspect acme-prod-core."},
    ]
    uncompacted = compact_conversation_events(short, max_events=6, overlap=2)
    assert len(uncompacted) == 2
    assert "[REDACTED_EMAIL]" in uncompacted[0]["text"]

    long_events = [
        {
            "author": "user" if i % 2 == 0 else "cloud_ops_coordinator",
            "text": (
                f"Turn {i}: tracking SH-2026-1219-01 on acme-prod-payments "
                f"with OPS-2401 and roles/cloudasset.viewer (owner@acme-cloud.example)"
            ),
            "tools": ["check_gcp_service_health"] if i == 1 else [],
        }
        for i in range(15)
    ]
    compacted = compact_conversation_events(long_events, max_events=6, overlap=2)
    assert len(compacted) == 6
    summary = compacted[0]
    assert summary["compacted"] is True
    assert summary["compacted_event_count"] == 10
    assert "acme-prod-payments" in summary["preserved_entities"]
    assert "SH-2026-1219-01" in summary["preserved_entities"]
    assert "OPS-2401" in summary["preserved_entities"]
    assert "roles/cloudasset.viewer" in summary["preserved_entities"]
    assert "check_gcp_service_health" in summary["tools"]
    assert "owner@acme-cloud.example" not in summary["text"]

    with pytest.raises(ValueError, match="max_events"):
        compact_conversation_events(long_events, max_events=2)
