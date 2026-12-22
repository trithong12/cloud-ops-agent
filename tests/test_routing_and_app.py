"""Unit tests for tiered model routing, ADK agent hierarchy, App config, and Runner factory."""

from __future__ import annotations

from pathlib import Path

import pytest
from google.adk.agents import ParallelAgent, SequentialAgent

from agent import app, create_runner, get_initial_session_state, root_agent
from agent.config import AppSettings, load_secret_with_fallback
from agent.routing import ModelRouter, select_model
from agent.sub_agents.daily_digest import daily_ops_workflow
from agent.sub_agents.monthly_report import monthly_report_pipeline
from agent.sub_agents.resource_scanner import resource_scanner_agent


def test_tiered_model_router_public_ga_models_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    router = ModelRouter()
    for fast_tier in ("fast", "standard", "scanning", "collection", "triage"):
        assert router.select_model(fast_tier) == "gemini-4-hydrogen"
    for pro_tier in (
        "complex",
        "executive",
        "orchestration",
        "finops_strategy",
        "monthly_synthesis",
    ):
        assert router.select_model(pro_tier) == "gemini-4-neon"

    assert select_model("orchestration") == "gemini-4-neon"
    assert select_model("scanning") == "gemini-4-hydrogen"

    # Verify environment overrides for other supported official Gemini models
    monkeypatch.setenv("FAST_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv("PRO_MODEL", "gemini-4-carbon")
    env_router = ModelRouter()
    assert env_router.select_model("scanning") == "gemini-3.8-flash"
    assert env_router.select_model("executive") == "gemini-4-carbon"

    # Verify deprecated, legacy, and non-GA preview model identifiers are rejected
    for deprecated_or_invalid in (
        "non-ga-model-preview",
        "gemini-1.5-pro",
        "gemini-2.0-flash-exp",
        "gemini-4-argon",
    ):
        with pytest.raises(ValueError, match="Unsupported fast_model"):
            ModelRouter(fast_model=deprecated_or_invalid)
        with pytest.raises(ValueError, match="Unsupported pro_model"):
            ModelRouter(pro_model=deprecated_or_invalid)


def test_multi_agent_hierarchy_and_callbacks() -> None:
    assert root_agent.name == "cloud_ops_coordinator"
    assert root_agent.model == "gemini-4-neon"
    assert root_agent.before_model_callback is not None
    assert root_agent.after_model_callback is not None
    assert root_agent.before_tool_callback is not None
    assert root_agent.after_tool_callback is not None
    assert root_agent.after_agent_callback is not None

    sub_names = [sa.name for sa in root_agent.sub_agents]
    assert sub_names == [
        "resource_scanner_agent",
        "daily_ops_workflow",
        "monthly_report_pipeline",
    ]

    assert resource_scanner_agent.model == "gemini-4-hydrogen"

    assert isinstance(daily_ops_workflow, ParallelAgent)
    assert len(daily_ops_workflow.sub_agents) == 4
    daily_keys = {sa.output_key for sa in daily_ops_workflow.sub_agents}
    assert len(daily_keys) == 4
    assert all(sa.model == "gemini-4-hydrogen" for sa in daily_ops_workflow.sub_agents)

    assert isinstance(monthly_report_pipeline, SequentialAgent)
    assert len(monthly_report_pipeline.sub_agents) == 3
    stage_models = [sa.model for sa in monthly_report_pipeline.sub_agents]
    assert stage_models == ["gemini-4-hydrogen", "gemini-4-neon", "gemini-4-hydrogen"]


def test_adk_app_compaction_resumability_and_runner(workspace_tmp_dir: Path) -> None:
    assert app.name == "cloud_ops_agent"
    assert app.root_agent is root_agent
    assert app.events_compaction_config is not None
    assert app.events_compaction_config.compaction_interval == 6
    assert app.events_compaction_config.overlap_size == 2
    assert app.resumability_config is not None
    assert app.resumability_config.is_resumable is True

    state = get_initial_session_state(language="zh-TW", org_id="123456789012")
    assert state["user:language"] == "zh-TW"
    assert state["app:org_id"] == "123456789012"
    assert state["temp:turn_intent"] == "general_ops"
    assert "daily_digest_cache" in state
    assert "last_monthly_report_path" in state

    runner = create_runner(
        session_db_path=workspace_tmp_dir / "sessions.db",
        memory_db_path=workspace_tmp_dir / "memory.db",
    )
    assert runner.app is app
    assert runner.session_service is not None
    assert runner.memory_service is not None


def test_config_secret_loader_and_safe_dict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_SECRET_ENV_VAR", "synthetic-token-123")
    assert load_secret_with_fallback("TEST_SECRET_ENV_VAR", default="none") == "synthetic-token-123"
    assert load_secret_with_fallback("UNSET_ENV_VAR_XYZ", default="fallback") == "fallback"

    monkeypatch.setenv("GOOGLE_API_KEY", "synthetic-dummy-value-do-not-leak")
    safe = AppSettings().to_safe_dict()
    assert safe["google_api_key_present"] is True
    assert "synthetic-dummy-value-do-not-leak" not in str(safe)
