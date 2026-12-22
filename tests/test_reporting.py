"""Unit tests for Matplotlib executive charts and python-pptx Monthly Report generation."""

from __future__ import annotations

from pathlib import Path

import pytest
from pptx import Presentation

from agent.reporting.charts import generate_all_charts
from agent.reporting.ppt_generator import build_monthly_report_pptx
from agent.reporting.tool import (
    compile_monthly_report_payload,
    generate_monthly_executive_pptx,
)
from agent.schemas import GuidedErrorResponse
from tests.conftest import REPO_ROOT


def test_compile_monthly_report_payload_kpis() -> None:
    payload = compile_monthly_report_payload(month="2026-12", language="en")
    assert payload.org_id == "123456789012"
    assert payload.report_month == "2026-12"
    assert payload.kpi_summary["projects_count"] == 5
    assert payload.kpi_summary["total_resources"] >= 20
    assert payload.kpi_summary["projected_monthly_savings_usd"] > 0
    assert payload.kpi_summary["past_eos_count"] >= 1


def test_generate_all_charts_creates_four_pngs(workspace_tmp_dir: Path) -> None:
    payload = compile_monthly_report_payload(month="2026-12", language="en")
    charts_dir = workspace_tmp_dir / "charts"
    charts = generate_all_charts(payload=payload, charts_dir=charts_dir, language="en")

    expected_files = {
        "chart_internal_tickets.png",
        "chart_gcp_support_cases.png",
        "chart_eos_risk.png",
        "chart_optimization_savings.png",
    }
    created_names = {p.name for p in charts.values()}
    assert expected_files.issubset(created_names)
    for chart_path in charts.values():
        assert chart_path.is_file()
        assert chart_path.stat().st_size > 5_000


@pytest.mark.parametrize("language", ["en", "zh-TW"])
def test_build_monthly_report_pptx_seven_slides(
    workspace_tmp_dir: Path, language: str
) -> None:
    payload = compile_monthly_report_payload(month="2026-12", language=language)  # type: ignore[arg-type]
    output_path = workspace_tmp_dir / f"report_{language}.pptx"
    charts_dir = workspace_tmp_dir / f"charts_{language}"

    artifact = build_monthly_report_pptx(
        payload=payload,
        output_path=output_path,
        charts_dir=charts_dir,
        language=language,
    )
    assert artifact.status == "success"
    assert artifact.slide_count == 7
    assert len(artifact.chart_paths) == 4
    assert output_path.is_file()

    prs = Presentation(str(output_path))
    assert len(prs.slides) == 7
    # Slides 3-6 embed the 4 generated executive charts as Picture shapes.
    picture_slides = sum(
        1
        for slide in prs.slides
        if any(shape.shape_type == 13 for shape in slide.shapes)  # MSO_SHAPE_TYPE.PICTURE == 13
    )
    assert picture_slides >= 4


@pytest.mark.parametrize(
    ("kwargs", "expected_code"),
    [
        ({"month": "12-2026"}, "INVALID_MONTH_FORMAT"),
        ({"month": "2026-00"}, "INVALID_MONTH_FORMAT"),
        ({"language": "de-DE"}, "UNSUPPORTED_LANGUAGE"),
        ({"output_dir": "../escape"}, "INVALID_OUTPUT_DIR"),
        ({"output_dir": "   "}, "INVALID_OUTPUT_DIR"),
    ],
)
def test_generate_monthly_executive_pptx_guided_errors(
    kwargs: dict[str, str], expected_code: str
) -> None:
    err = GuidedErrorResponse(**generate_monthly_executive_pptx(**kwargs))
    assert err.status == "error"
    assert err.error_code == expected_code
    assert err.recovery_hint


def test_generate_monthly_executive_pptx_direct_mode(workspace_tmp_dir: Path) -> None:
    out_dir = str(workspace_tmp_dir / "pptx_out")
    res = generate_monthly_executive_pptx(
        month="2026-12",
        language="en",
        output_dir=out_dir,
        tool_context=None,
    )
    assert res["status"] == "ok"
    assert res["slide_count"] == 7
    pptx_file = Path(res["pptx_path"])
    if not pptx_file.is_absolute():
        pptx_file = REPO_ROOT / pptx_file
    assert pptx_file.is_file()
