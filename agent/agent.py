"""Root ADK multi-agent orchestration, App configuration, and persistent Runner factory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.apps.app import App, ResumabilityConfig
from google.adk.runners import Runner
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.adk.tools import load_memory, preload_memory

from agent.callbacks.guardrails import (
    after_agent_memory_callback,
    after_model_guardrail,
    after_tool_guardrail,
    before_model_guardrail,
    before_tool_guardrail,
)
from agent.config import load_settings, settings
from agent.memory.async_memory import AsyncSqliteMemoryService
from agent.memory.compaction import build_compaction_config
from agent.observability.logging_setup import configure_logging
from agent.observability.tracing import init_tracing
from agent.prompts import ROOT_COORDINATOR_PROMPT
from agent.routing import select_model
from agent.sub_agents.daily_digest import daily_ops_workflow
from agent.sub_agents.monthly_report import monthly_report_pipeline
from agent.sub_agents.resource_scanner import resource_scanner_agent
from agent.tools.daily_digest_tools import compile_daily_ops_digest
from agent.tools.health_tools import check_gcp_service_health
from agent.tools.memory_tools import save_ops_decision_to_memory
from agent.tools.monthly_ops_tools import get_eos_resources_report
from agent.tools.scanner_tools import recommend_readonly_iam_roles

# Initialize OpenTelemetry tracing and PII-scrubbed JSON logging once on import.
init_tracing(
    service_name=settings.app_name,
    otlp_endpoint=settings.otel_exporter_otlp_endpoint,
)
configure_logging(log_file=settings.tmp_dir / "cloud_ops_agent.jsonl")

root_agent = LlmAgent(
    name="cloud_ops_coordinator",
    model=select_model("orchestration"),
    description=(
        "Enterprise GCP Cloud Operations Coordinator managing read-only multi-project "
        "asset discovery, Service Health monitoring, parallel Daily Cloud Ops digests, "
        "FinOps & EOS audits, and HITL-gated Monthly Executive PPTX generation."
    ),
    instruction=ROOT_COORDINATOR_PROMPT,
    tools=[
        check_gcp_service_health,
        get_eos_resources_report,
        recommend_readonly_iam_roles,
        compile_daily_ops_digest,
        save_ops_decision_to_memory,
        preload_memory,
        load_memory,
    ],
    sub_agents=[
        resource_scanner_agent,
        daily_ops_workflow,
        monthly_report_pipeline,
    ],
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=after_tool_guardrail,
    after_agent_callback=after_agent_memory_callback,
)

app = App(
    name=settings.app_name,
    root_agent=root_agent,
    events_compaction_config=build_compaction_config(
        compaction_interval=settings.compaction_interval,
        overlap_size=settings.compaction_overlap_size,
    ),
    resumability_config=ResumabilityConfig(is_resumable=True),
)


def get_initial_session_state(
    language: str | None = None,
    org_id: str | None = None,
) -> dict[str, Any]:
    """Build initial ADK scoped session state keys (user:, app:, session, temp:).

    Args:
        language: Optional preferred user language (``en``, ``zh-TW``, ``zh-CN``).
        org_id: Optional GCP organization ID override.

    Returns:
        Dictionary of scoped initial session state entries.
    """
    runtime_settings = load_settings()
    return {
        "user:language": language or runtime_settings.default_language,
        "app:org_id": org_id or runtime_settings.gcp_org_id,
        "temp:turn_intent": "general_ops",
        "daily_digest_cache": {},
        "last_monthly_report_path": "",
    }


def create_runner(
    *,
    session_db_path: str | Path | None = None,
    memory_db_path: str | Path | None = None,
    auto_create_session: bool = True,
) -> Runner:
    """Create a production-wired ADK ``Runner`` with persistent SQLite sessions and memory.

    Args:
        session_db_path: Optional SQLite path or URL for ``SqliteSessionService``.
            Defaults to ``settings.db_url`` (``.tmp/cloud_ops_sessions.db``).
        memory_db_path: Optional SQLite path for ``AsyncSqliteMemoryService``.
            Defaults to ``.tmp/cloud_ops_memory.db``.
        auto_create_session: Whether the runner auto-creates missing sessions.

    Returns:
        Configured :class:`Runner` bound to ``app``.
    """
    runtime_settings = load_settings()
    runtime_settings.tmp_dir.mkdir(parents=True, exist_ok=True)

    resolved_session_db = str(session_db_path) if session_db_path else runtime_settings.db_url
    if not resolved_session_db.startswith(("sqlite:", "sqlite+aiosqlite:")):
        Path(resolved_session_db).parent.mkdir(parents=True, exist_ok=True)

    resolved_memory_db = (
        Path(memory_db_path)
        if memory_db_path is not None
        else runtime_settings.tmp_dir / "cloud_ops_memory.db"
    )
    resolved_memory_db.parent.mkdir(parents=True, exist_ok=True)

    session_service = SqliteSessionService(db_path=resolved_session_db)
    memory_service = AsyncSqliteMemoryService(db_path=resolved_memory_db)

    return Runner(
        app=app,
        session_service=session_service,
        memory_service=memory_service,
        auto_create_session=auto_create_session,
    )
