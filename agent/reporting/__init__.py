"""Executive reporting package: high-DPI charts, 7-slide PPTX generator, and ADK tool."""

from __future__ import annotations

from agent.reporting.charts import (
    generate_all_charts,
    generate_eos_risk_chart,
    generate_gcp_support_cases_chart,
    generate_internal_tickets_chart,
    generate_optimization_savings_chart,
)
from agent.reporting.ppt_generator import build_monthly_report_pptx
from agent.reporting.tool import (
    compile_monthly_report_payload,
    generate_monthly_executive_pptx,
)

__all__ = [
    "build_monthly_report_pptx",
    "compile_monthly_report_payload",
    "generate_all_charts",
    "generate_eos_risk_chart",
    "generate_gcp_support_cases_chart",
    "generate_internal_tickets_chart",
    "generate_monthly_executive_pptx",
    "generate_optimization_savings_chart",
]
