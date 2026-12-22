"""GCP Service Health Monitor specialist LlmAgent."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from agent.callbacks.guardrails import (
    after_model_guardrail,
    after_tool_guardrail,
    before_model_guardrail,
    before_tool_guardrail,
)
from agent.prompts import HEALTH_MONITOR_PROMPT
from agent.routing import select_model
from agent.tools.health_tools import check_gcp_service_health

health_monitor_agent = LlmAgent(
    name="health_monitor_agent",
    model=select_model("triage"),
    description=(
        "Monitors Google Cloud Personalized Service Health incidents, regional "
        "degradations, and project impact across the GCP organization."
    ),
    instruction=HEALTH_MONITOR_PROMPT,
    tools=[check_gcp_service_health],
    output_key="daily_health_summary",
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=after_tool_guardrail,
)
