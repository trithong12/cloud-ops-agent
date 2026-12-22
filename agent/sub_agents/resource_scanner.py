"""GCP Organization Resource Scanner & Read-Only IAM Advisory specialist LlmAgent."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from agent.callbacks.guardrails import (
    after_model_guardrail,
    after_tool_guardrail,
    before_model_guardrail,
    before_tool_guardrail,
)
from agent.prompts import RESOURCE_SCANNER_PROMPT
from agent.routing import select_model
from agent.tools.scanner_tools import (
    recommend_readonly_iam_roles,
    scan_gcp_org_resources,
)

resource_scanner_agent = LlmAgent(
    name="resource_scanner_agent",
    model=select_model("scanning"),
    description=(
        "Scans multi-project GCP Organization resources in read-only mode (with HITL "
        "approval for deep scans) and recommends least-privilege read-only IAM setups."
    ),
    instruction=RESOURCE_SCANNER_PROMPT,
    tools=[scan_gcp_org_resources, recommend_readonly_iam_roles],
    output_key="org_scan_summary",
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=after_tool_guardrail,
)
