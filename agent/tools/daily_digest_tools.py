"""Daily Cloud Ops Digest tools: GCP new features, FinOps optimizations, and maintenance."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from google.adk.tools import ToolContext

from agent.config import SUPPORTED_LANGUAGES, load_settings
from agent.data.synthetic_org import (
    DAILY_MAINTENANCE_NOTICES,
    DAILY_NEW_FEATURES,
    DAILY_OPTIMIZATIONS,
    ORG_METADATA,
    PROJECT_CATALOG,
)
from agent.observability.tracing import traced_operation
from agent.schemas import (
    DailyDigestReport,
    GuidedErrorResponse,
    MaintenanceNotice,
    NewFeatureItem,
    OptimizationRecommendation,
)

_PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_KNOWN_PROJECTS: tuple[str, ...] = tuple(p["project_id"] for p in PROJECT_CATALOG)
_VALID_OPT_CATEGORIES: frozenset[str] = frozenset(
    {"ALL", "COST", "PERFORMANCE", "SECURITY", "RELIABILITY"}
)


def _error_response(
    *,
    error_code: str,
    message: str,
    recovery_hint: str,
    required_iam_roles: list[str] | None = None,
    docs_reference: str = "https://cloud.google.com/recommender/docs/overview",
) -> dict[str, Any]:
    return GuidedErrorResponse(
        error_code=error_code,
        message=message,
        recovery_hint=recovery_hint,
        required_iam_roles=required_iam_roles or [],
        docs_reference=docs_reference,
    ).model_dump()


def _validate_optional_project_id(
    project_id: str | None, *, check_mock_catalog: bool
) -> tuple[str | None, dict[str, Any] | None]:
    if project_id is None:
        return None, None
    clean = project_id.strip()
    if not _PROJECT_ID_RE.match(clean):
        return None, _error_response(
            error_code="INVALID_PROJECT_ID",
            message=f"Invalid GCP project_id format: '{project_id}'.",
            recovery_hint=(
                "Use a valid 6-30 character lowercase GCP project ID "
                f"(known mock projects: {', '.join(_KNOWN_PROJECTS)})."
            ),
        )
    if check_mock_catalog and clean not in _KNOWN_PROJECTS:
        return None, _error_response(
            error_code="PROJECT_NOT_FOUND",
            message=f"Project '{clean}' is not in the Acme Cloud Corp catalog.",
            recovery_hint=f"Valid mock projects: {', '.join(_KNOWN_PROJECTS)}.",
        )
    return clean, None


def get_gcp_new_features(
    category: str = "ALL",
    days_back: int = 7,
    language: str = "en",
) -> dict[str, Any]:
    """Retrieve newly released GCP products and features relevant to organization workloads.

    Args:
        category: Optional GCP service/category filter (e.g., ``"ALL"``, ``"GKE"``,
            ``"Cloud SQL"``, ``"BigQuery"``, ``"Cloud Storage"``).
        days_back: Lookback window in days (1–90, default 7).
        language: Target language code (``"en"``, ``"zh-TW"``, or ``"zh-CN"``).

    Returns:
        Dictionary containing validated :class:`NewFeatureItem` entries and metadata,
        or a :class:`GuidedErrorResponse` on invalid arguments.

    Raises:
        Does not raise on validation errors; returns ``GuidedErrorResponse``.
    """
    with traced_operation(
        "tool.get_gcp_new_features",
        attributes={
            "cloud_ops.category": category,
            "cloud_ops.days_back": days_back,
            "cloud_ops.language": language,
        },
    ):
        if language not in SUPPORTED_LANGUAGES:
            return _error_response(
                error_code="UNSUPPORTED_LANGUAGE",
                message=f"Unsupported language '{language}'.",
                recovery_hint=f"Choose one of: {', '.join(SUPPORTED_LANGUAGES)}.",
            )
        if not isinstance(days_back, int) or days_back < 1 or days_back > 90:
            return _error_response(
                error_code="INVALID_DAYS_BACK",
                message=f"Invalid days_back value '{days_back}'.",
                recovery_hint="Provide an integer between 1 and 90 days.",
            )

        ref_date = datetime.strptime(ORG_METADATA["reference_date"], "%Y-%m-%d").date()
        cutoff = ref_date - timedelta(days=days_back)
        cat_clean = (category or "ALL").strip().lower()

        matched: list[dict[str, Any]] = []
        for raw in DAILY_NEW_FEATURES:
            rel_date = datetime.strptime(raw["release_date"], "%Y-%m-%d").date()
            if rel_date < cutoff:
                continue
            if cat_clean != "all":
                haystack = f"{raw['service']} {raw['title']}".lower()
                if cat_clean not in haystack:
                    continue
            matched.append(NewFeatureItem(**raw).model_dump())

        return {
            "status": "ok",
            "org_id": load_settings().gcp_org_id,
            "language": language,
            "days_back": days_back,
            "feature_count": len(matched),
            "new_features": matched,
        }


def get_resource_optimizations(
    project_id: str | None = None,
    category: str = "ALL",
    min_monthly_savings_usd: float = 0.0,
) -> dict[str, Any]:
    """Retrieve GCP Active Assist / Recommender cost and reliability optimization items.

    Supports ``mock`` mode (synthetic Acme Cloud Corp recommendations) and ``live``
    mode via ``google.cloud.recommender_v1``.

    Args:
        project_id: Optional GCP project ID filter.
        category: Optimization pillar filter: ``"ALL"``, ``"cost"``, ``"performance"``,
            ``"security"``, or ``"reliability"``.
        min_monthly_savings_usd: Minimum projected monthly USD savings threshold (>= 0.0).

    Returns:
        Dictionary with ranked :class:`OptimizationRecommendation` items and total
        monthly/annualized USD savings, or a :class:`GuidedErrorResponse` on error.

    Raises:
        Does not raise on validation or live API failures; returns ``GuidedErrorResponse``.
    """
    runtime_settings = load_settings()
    with traced_operation(
        "tool.get_resource_optimizations",
        attributes={
            "gcp.project_id": project_id or "all",
            "cloud_ops.category": category,
            "cloud_ops.min_savings_usd": min_monthly_savings_usd,
        },
    ):
        clean_cat = (category or "ALL").strip().upper()
        if clean_cat not in _VALID_OPT_CATEGORIES:
            return _error_response(
                error_code="INVALID_OPTIMIZATION_CATEGORY",
                message=f"Unsupported optimization category '{category}'.",
                recovery_hint="Use one of: ALL, cost, performance, security, reliability.",
            )
        if min_monthly_savings_usd < 0:
            return _error_response(
                error_code="INVALID_SAVINGS_THRESHOLD",
                message=f"min_monthly_savings_usd cannot be negative ({min_monthly_savings_usd}).",
                recovery_hint="Provide a non-negative number (e.g., 0.0 or 250.0).",
            )

        clean_project, err = _validate_optional_project_id(
            project_id, check_mock_catalog=(runtime_settings.mode == "mock")
        )
        if err is not None:
            return err

        if runtime_settings.mode == "live":
            return _query_live_recommender(
                project_id=clean_project,
                category=clean_cat,
                min_monthly_savings_usd=min_monthly_savings_usd,
            )

        items: list[OptimizationRecommendation] = []
        for raw in DAILY_OPTIMIZATIONS:
            if clean_project and raw["project_id"] != clean_project:
                continue
            if clean_cat != "ALL" and raw["category"].upper() != clean_cat:
                continue
            if raw["estimated_monthly_savings_usd"] < min_monthly_savings_usd:
                continue
            items.append(OptimizationRecommendation(**raw))

        items.sort(key=lambda r: r.estimated_monthly_savings_usd, reverse=True)
        total_monthly = round(sum(r.estimated_monthly_savings_usd for r in items), 2)
        return {
            "status": "ok",
            "org_id": runtime_settings.gcp_org_id,
            "data_source": "mock",
            "recommendation_count": len(items),
            "total_potential_monthly_savings_usd": total_monthly,
            "total_potential_annual_savings_usd": round(total_monthly * 12, 2),
            "optimizations": [r.model_dump() for r in items],
        }


def _query_live_recommender(
    *,
    project_id: str | None,
    category: str,
    min_monthly_savings_usd: float,
) -> dict[str, Any]:
    """Query Google Cloud Recommender API in live mode."""
    if not project_id:
        return _error_response(
            error_code="MISSING_PROJECT_ID_FOR_LIVE_RECOMMENDER",
            message="Live Recommender API queries require a specific GCP project_id.",
            recovery_hint=(
                "Provide project_id='<your-gcp-project-id>' or set CLOUD_OPS_MODE=mock."
            ),
            required_iam_roles=["roles/recommender.viewer"],
        )

    try:
        from google.cloud import recommender_v1

        client = recommender_v1.RecommenderClient()
        parent = (
            f"projects/{project_id}/locations/us-central1/"
            "recommenders/google.compute.instance.MachineTypeRecommender"
        )
        recs: list[OptimizationRecommendation] = []
        for idx, rec in enumerate(client.list_recommendations(request={"parent": parent}), start=1):
            impact = getattr(rec, "primary_impact", None)
            cost_proj = getattr(impact, "cost_projection", None)
            cost = getattr(cost_proj, "cost", None)
            units = abs(float(getattr(cost, "units", 0.0) or 0.0))
            if units < min_monthly_savings_usd:
                continue
            item = OptimizationRecommendation(
                recommendation_id=getattr(rec, "name", f"LIVE-OPT-{idx}").split("/")[-1],
                project_id=project_id,
                resource_name=getattr(rec, "recommender_subtype", "compute-instance"),
                service="GCE",
                category="cost",
                priority="P2",
                estimated_monthly_savings_usd=round(units, 2),
                summary=getattr(rec, "description", "Active Assist rightsizing recommendation."),
                recommended_action="Review and apply rightsizing change via Terraform.",
            )
            if category == "ALL" or item.category.upper() == category:
                recs.append(item)

        total_monthly = round(sum(r.estimated_monthly_savings_usd for r in recs), 2)
        return {
            "status": "ok",
            "org_id": load_settings().gcp_org_id,
            "data_source": "live",
            "recommendation_count": len(recs),
            "total_potential_monthly_savings_usd": total_monthly,
            "total_potential_annual_savings_usd": round(total_monthly * 12, 2),
            "optimizations": [r.model_dump() for r in recs],
        }
    except Exception as exc:
        return _error_response(
            error_code="GCP_RECOMMENDER_API_ERROR",
            message=f"Unable to query live GCP Recommender API: {type(exc).__name__}.",
            recovery_hint=(
                "Enable `recommender.googleapis.com`, authenticate via Workload Identity "
                "or ADC, and grant `roles/recommender.viewer` to the read-only service account. "
                "Or set CLOUD_OPS_MODE=mock to use synthetic data."
            ),
            required_iam_roles=["roles/recommender.viewer"],
        )


def get_maintenance_notices(
    project_id: str | None = None,
    days_ahead: int = 30,
) -> dict[str, Any]:
    """Retrieve upcoming GCP planned maintenance windows affecting organization workloads.

    Args:
        project_id: Optional GCP project ID filter.
        days_ahead: Lookahead window in days (1–180, default 30).

    Returns:
        Dictionary containing validated :class:`MaintenanceNotice` entries, or a
        :class:`GuidedErrorResponse` on invalid parameters.

    Raises:
        Does not raise on validation errors; returns ``GuidedErrorResponse``.
    """
    runtime_settings = load_settings()
    with traced_operation(
        "tool.get_maintenance_notices",
        attributes={
            "gcp.project_id": project_id or "all",
            "cloud_ops.days_ahead": days_ahead,
        },
    ):
        if not isinstance(days_ahead, int) or days_ahead < 1 or days_ahead > 180:
            return _error_response(
                error_code="INVALID_DAYS_AHEAD",
                message=f"Invalid days_ahead value '{days_ahead}'.",
                recovery_hint="Provide an integer between 1 and 180 days.",
            )

        clean_project, err = _validate_optional_project_id(
            project_id, check_mock_catalog=(runtime_settings.mode == "mock")
        )
        if err is not None:
            return err

        ref_dt = datetime.strptime(ORG_METADATA["reference_date"], "%Y-%m-%d").replace(
            tzinfo=UTC
        )
        horizon = ref_dt + timedelta(days=days_ahead)

        notices: list[dict[str, Any]] = []
        for raw in DAILY_MAINTENANCE_NOTICES:
            if clean_project and raw["project_id"] != clean_project:
                continue
            win_start = datetime.fromisoformat(raw["window_start"].replace("Z", "+00:00"))
            if win_start <= horizon:
                notices.append(MaintenanceNotice(**raw).model_dump())

        return {
            "status": "ok",
            "org_id": runtime_settings.gcp_org_id,
            "days_ahead": days_ahead,
            "notice_count": len(notices),
            "maintenance_notices": notices,
        }


def compile_daily_ops_digest(
    language: str = "en",
    project_id: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Compile a unified Daily GCP Cloud Ops Digest across features, FinOps, and maintenance.

    Args:
        language: Target language for the executive briefing (``"en"``, ``"zh-TW"``,
            or ``"zh-CN"``).
        project_id: Optional GCP project ID to scope the digest.
        tool_context: Optional Google ADK :class:`ToolContext` used to cache the
            compiled digest in session state (``daily_digest_cache``).

    Returns:
        A dictionary conforming to :class:`DailyDigestReport`, or a
        :class:`GuidedErrorResponse` if validation fails.

    Raises:
        Does not raise on validation errors; returns ``GuidedErrorResponse``.
    """
    runtime_settings = load_settings()
    with traced_operation(
        "tool.compile_daily_ops_digest",
        attributes={
            "cloud_ops.language": language,
            "gcp.project_id": project_id or "all",
        },
    ):
        if language not in SUPPORTED_LANGUAGES:
            return _error_response(
                error_code="UNSUPPORTED_LANGUAGE",
                message=f"Unsupported language '{language}'.",
                recovery_hint=f"Supported languages: {', '.join(SUPPORTED_LANGUAGES)}.",
            )

        clean_project, err = _validate_optional_project_id(
            project_id, check_mock_catalog=(runtime_settings.mode == "mock")
        )
        if err is not None:
            return err

        feat_res = get_gcp_new_features(category="ALL", days_back=14, language=language)
        opt_res = get_resource_optimizations(project_id=clean_project, category="ALL")
        mnt_res = get_maintenance_notices(project_id=clean_project, days_ahead=30)

        for sub in (feat_res, opt_res, mnt_res):
            if sub.get("status") == "error":
                return sub

        features = [
            NewFeatureItem(**f)
            for f in feat_res["new_features"]
            if not clean_project or clean_project in f.get("applicable_projects", [])
        ]
        optimizations = [OptimizationRecommendation(**o) for o in opt_res["optimizations"]]
        notices = [MaintenanceNotice(**m) for m in mnt_res["maintenance_notices"]]
        total_savings = round(
            sum(o.estimated_monthly_savings_usd for o in optimizations), 2
        )

        scope_label = clean_project or runtime_settings.org_display_name
        if language == "zh-TW":
            summary = (
                f"{scope_label} 每日 GCP 維運摘要：發現 {len(features)} 項相關新功能、"
                f"{len(optimizations)} 項資源優化建議（預估每月節省 ${total_savings:,.2f} USD），"
                f"以及 {len(notices)} 則即將到來的維護通知。"
            )
        elif language == "zh-CN":
            summary = (
                f"{scope_label} 每日 GCP 运维摘要：发现 {len(features)} 项相关新功能、"
                f"{len(optimizations)} 项资源优化建议（预计每月节省 ${total_savings:,.2f} USD），"
                f"以及 {len(notices)} 条即将到来的维护通知。"
            )
        else:
            summary = (
                f"Daily GCP Ops Briefing for {scope_label}: {len(features)} relevant new GCP "
                f"features, {len(optimizations)} optimization opportunities totaling "
                f"${total_savings:,.2f}/month (${total_savings * 12:,.2f}/year), and "
                f"{len(notices)} upcoming planned maintenance windows."
            )

        report = DailyDigestReport(
            org_id=runtime_settings.gcp_org_id,
            digest_date=ORG_METADATA["reference_date"],
            new_features=features,
            optimizations=optimizations,
            total_potential_monthly_savings_usd=total_savings,
            maintenance_notices=notices,
            executive_summary=summary,
        )
        payload = report.model_dump()
        if tool_context is not None:
            tool_context.state["daily_digest_cache"] = {
                "digest_date": report.digest_date,
                "project_id": clean_project or "ALL",
                "total_potential_monthly_savings_usd": total_savings,
                "feature_count": len(features),
                "maintenance_count": len(notices),
            }
            tool_context.state["user:language"] = language
        return payload
