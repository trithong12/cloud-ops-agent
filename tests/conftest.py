"""Shared pytest configuration keeping all temporary test artifacts inside workspace .tmp/."""

from __future__ import annotations

import os
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from google.adk.tools.tool_confirmation import ToolConfirmation

REPO_ROOT = Path(__file__).resolve().parent.parent
TEST_ARTIFACTS_ROOT = REPO_ROOT / ".tmp" / "test_artifacts"

# Keep Matplotlib cache inside workspace .tmp/ and run headless.
_MPL_CACHE = REPO_ROOT / ".tmp" / "matplotlib"
_MPL_CACHE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_MPL_CACHE.resolve()))
os.environ.setdefault("MPLBACKEND", "Agg")


class StubToolContext:
    """Minimal HITL-compatible ADK ToolContext test double."""

    def __init__(
        self,
        confirmation: ToolConfirmation | None = None,
        *,
        session_id: str = "test-session",
        agent_name: str = "cloud_ops_coordinator",
        memory_service: Any = None,
    ) -> None:
        self.tool_confirmation = confirmation
        self.state: dict[str, Any] = {}
        self.session_id = session_id
        self.agent_name = agent_name
        self.requested_hint: str | None = None
        self.requested_payload: Any = None
        self._invocation_context: Any = (
            type(
                "_Inv",
                (),
                {
                    "app_name": "cloud_ops_agent",
                    "user_id": "test-ops-user",
                    "session": type("_Sess", (), {"id": session_id})(),
                    "memory_service": memory_service,
                },
            )()
            if memory_service is not None
            else None
        )

    def request_confirmation(
        self, *, hint: str | None = None, payload: Any | None = None
    ) -> None:
        self.requested_hint = hint
        self.requested_payload = payload


@pytest.fixture
def workspace_tmp_dir() -> Iterator[Path]:
    """Provide an isolated temporary directory strictly inside workspace `.tmp/test_artifacts/`."""
    path = TEST_ARTIFACTS_ROOT / f"run_{uuid.uuid4().hex[:10]}"
    path.mkdir(parents=True, exist_ok=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


@pytest.fixture(autouse=True)
def _force_mock_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default every test to deterministic mock mode unless explicitly overridden."""
    monkeypatch.setenv("CLOUD_OPS_MODE", "mock")
    monkeypatch.setenv("GCP_ORG_ID", "123456789012")
