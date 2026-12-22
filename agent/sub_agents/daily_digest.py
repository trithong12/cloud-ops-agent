"""Parallel Daily Cloud Ops Workflow combining 4 specialist LlmAgents."""

from __future__ import annotations

from google.adk.agents import LlmAgent, ParallelAgent

from agent.callbacks.guardrails import (
    after_model_guardrail,
    after_tool_guardrail,
    before_model_guardrail,
    before_tool_guardrail,
)
from agent.prompts import (
    FINOPS_OPTIMIZER_PROMPT,
    MAINTENANCE_TRACKER_PROMPT,
    RELEASE_DIGEST_PROMPT,
)
from agent.routing import select_model
from agent.sub_agents.health_monitor import health_monitor_agent
from agent.tools.daily_digest_tools import (
    get_gcp_new_features,
    get_maintenance_notices,
    get_resource_optimizations,
)

release_digest_agent = LlmAgent(
    name="release_digest_agent",
    model=select_model("collection"),
    description="Tracks newly released GCP GA and Preview features applicable to org workloads.",
    instruction=RELEASE_DIGEST_PROMPT,
    tools=[get_gcp_new_features],
    output_key="daily_features_summary",
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=after_tool_guardrail,
)

finops_optimizer_agent = LlmAgent(
    name="finops_optimizer_agent",
    model=select_model("collection"),
    description="Identifies Active Assist cost, rightsizing, idle VM, and storage savings.",
    instruction=FINOPS_OPTIMIZER_PROMPT,
    tools=[get_resource_optimizations],
    output_key="daily_optimizations_summary",
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=after_tool_guardrail,
)

maintenance_tracker_agent = LlmAgent(
    name="maintenance_tracker_agent",
    model=select_model("collection"),
    description="Monitors upcoming GCP planned maintenance windows and failover checklists.",
    instruction=MAINTENANCE_TRACKER_PROMPT,
    tools=[get_maintenance_notices],
    output_key="daily_maintenance_summary",
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=after_tool_guardrail,
)

daily_ops_workflow = ParallelAgent(
    name="daily_ops_workflow",
    description=(
        "Runs 4 Cloud Ops specialists concurrently (Service Health, New GCP Features, "
        "FinOps Optimizations, Planned Maintenance) and stores each briefing in session state."
    ),
    sub_agents=[
        health_monitor_agent,
        release_digest_agent,
        finops_optimizer_agent,
        maintenance_tracker_agent,
    ],
)
