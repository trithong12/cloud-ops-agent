"""Sequential Monthly Executive Report & PPTX Pipeline (Collect -> Synthesize -> Export)."""

from __future__ import annotations

from google.adk.agents import LlmAgent, SequentialAgent

from agent.callbacks.guardrails import (
    after_model_guardrail,
    after_tool_guardrail,
    before_model_guardrail,
    before_tool_guardrail,
)
from agent.prompts import (
    EXECUTIVE_STRATEGIST_PROMPT,
    MONTHLY_DATA_AGGREGATOR_PROMPT,
    PPT_BUILDER_PROMPT,
)
from agent.reporting.tool import generate_monthly_executive_pptx
from agent.routing import select_model
from agent.tools.daily_digest_tools import get_resource_optimizations
from agent.tools.health_tools import check_gcp_service_health
from agent.tools.monthly_ops_tools import (
    get_eos_resources_report,
    get_gcp_support_cases,
    get_internal_provisioning_tickets,
)

monthly_data_aggregator_agent = LlmAgent(
    name="monthly_data_aggregator_agent",
    model=select_model("collection"),
    description=(
        "Stage 1: Collects internal provisioning tickets, GCP Customer Care support cases, "
        "EOS audit items, FinOps savings, and service health summaries."
    ),
    instruction=MONTHLY_DATA_AGGREGATOR_PROMPT,
    tools=[
        get_internal_provisioning_tickets,
        get_gcp_support_cases,
        get_eos_resources_report,
        get_resource_optimizations,
        check_gcp_service_health,
    ],
    output_key="monthly_raw_data",
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=after_tool_guardrail,
)

executive_strategist_agent = LlmAgent(
    name="executive_strategist_agent",
    model=select_model("monthly_synthesis"),
    description=(
        "Stage 2: Synthesizes executive KPI narrative, EOS remediation roadmap, and "
        "FinOps ROI priorities using the Pro reasoning tier."
    ),
    instruction=EXECUTIVE_STRATEGIST_PROMPT,
    output_key="monthly_executive_summary",
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
)

ppt_builder_agent = LlmAgent(
    name="ppt_builder_agent",
    model=select_model("fast"),
    description=(
        "Stage 3: Generates the 7-slide Monthly GCP Executive PowerPoint (.pptx) deck "
        "with embedded high-DPI Matplotlib charts behind a Human-in-the-Loop approval gate."
    ),
    instruction=PPT_BUILDER_PROMPT,
    tools=[generate_monthly_executive_pptx],
    output_key="monthly_pptx_result",
    before_model_callback=before_model_guardrail,
    after_model_callback=after_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=after_tool_guardrail,
)

monthly_report_pipeline = SequentialAgent(
    name="monthly_report_pipeline",
    description=(
        "3-stage SequentialAgent pipeline compiling monthly GCP operations data, "
        "synthesizing an executive FinOps/EOS narrative, and exporting an HITL-gated PPTX deck."
    ),
    sub_agents=[
        monthly_data_aggregator_agent,
        executive_strategist_agent,
        ppt_builder_agent,
    ],
)
