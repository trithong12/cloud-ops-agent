"""Configuration, Secret Manager integration, and read-only IAM catalog.

All sensitive credentials are resolved from environment variables or Google Cloud
Secret Manager at runtime. Never hardcode API keys, tokens, or local paths.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Public Gemini 4 Model Constants (Tiered Routing)
# ---------------------------------------------------------------------------
FAST_MODEL: str = os.environ.get("FAST_MODEL", "gemini-4-hydrogen")
PRO_MODEL: str = os.environ.get("PRO_MODEL", "gemini-4-neon")

SupportedMode = Literal["mock", "live"]
SupportedLanguage = Literal["en", "zh-TW", "zh-CN"]
SUPPORTED_LANGUAGES: tuple[SupportedLanguage, ...] = ("en", "zh-TW", "zh-CN")

# ---------------------------------------------------------------------------
# Recommended Least-Privilege Read-Only GCP IAM Role Catalog
# ---------------------------------------------------------------------------
RECOMMENDED_READONLY_IAM_ROLES: list[dict[str, str]] = [
    {
        "role": "roles/cloudasset.viewer",
        "scope": "organization",
        "purpose": "Enumerate GCP projects, Compute, GKE, Cloud SQL, BigQuery, GCS, and VPC assets via Cloud Asset Inventory.",
        "readonly_guarantee": "Grants only *.get and *.list asset metadata permissions; cannot create, modify, or delete resources or read object payloads.",
    },
    {
        "role": "roles/browser",
        "scope": "organization",
        "purpose": "Browse organization, folder, and project hierarchy to discover active projects across the GCP organization.",
        "readonly_guarantee": "Metadata-only hierarchy discovery (resourcemanager.organizations/folders/projects.get/list); zero data or config write access.",
    },
    {
        "role": "roles/recommender.viewer",
        "scope": "organization",
        "purpose": "Read Active Assist cost, rightsizing, idle resource, and IAM hygiene recommendations.",
        "readonly_guarantee": "Read-only access to Recommender insights and recommendations; cannot apply recommendations or mutate target resources.",
    },
    {
        "role": "roles/servicehealth.viewer",
        "scope": "organization",
        "purpose": "Inspect Personalized Service Health incidents and maintenance events affecting the organization's projects and regions.",
        "readonly_guarantee": "Strictly read-only access to service health event feeds; zero control-plane modification capability.",
    },
    {
        "role": "roles/monitoring.viewer",
        "scope": "organization",
        "purpose": "Query Cloud Monitoring utilization metrics, uptime checks, and alert policy states for capacity and SLA reporting.",
        "readonly_guarantee": "Read-only time-series and alert inspection; cannot alter alerting policies, silence alerts, or modify workloads.",
    },
    {
        "role": "roles/billing.viewer",
        "scope": "billing_account",
        "purpose": "View cost trends, SKU breakdowns, and monthly spend summaries for FinOps optimization and executive reporting.",
        "readonly_guarantee": "Read-only billing visibility; cannot change payment methods, link/unlink projects, or modify budgets.",
    },
    {
        "role": "roles/support.techSupportViewer",
        "scope": "organization",
        "purpose": "Read Cloud Customer Care technical support cases and status updates for monthly operations summaries.",
        "readonly_guarantee": "Read-only support case viewing; cannot open, escalate, comment on, or close support cases.",
    },
    {
        "role": "roles/securitycenter.findingsViewer",
        "scope": "organization",
        "purpose": "Inspect Security Command Center posture findings and deprecated/vulnerable asset advisories.",
        "readonly_guarantee": "Read-only findings visibility; cannot mute findings, change security policies, or modify IAM bindings.",
    },
]


def load_secret_with_fallback(
    env_var: str,
    secret_name: str | None = None,
    project_id: str | None = None,
    default: str | None = None,
) -> str | None:
    """Resolve a secret from environment variables first, then Secret Manager.

    Args:
        env_var: Primary environment variable name (e.g., ``GOOGLE_API_KEY``).
        secret_name: Optional Google Cloud Secret Manager secret ID.
        project_id: GCP project hosting Secret Manager. Falls back to
            ``SECRET_MANAGER_PROJECT_ID`` environment variable.
        default: Fallback value if neither env var nor Secret Manager returns a value.

    Returns:
        The resolved secret string, or ``default`` when unavailable.
    """
    env_value = os.environ.get(env_var)
    if env_value:
        return env_value

    resolved_project = project_id or os.environ.get("SECRET_MANAGER_PROJECT_ID")
    if not secret_name or not resolved_project:
        return default

    try:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        resource_name = (
            f"projects/{resolved_project}/secrets/{secret_name}/versions/latest"
        )
        response = client.access_secret_version(request={"name": resource_name})
        payload = response.payload.data.decode("utf-8").strip()
        if payload:
            return payload
    except Exception as exc:  # pragma: no cover - depends on live GCP credentials
        logger.debug(
            "Secret Manager lookup skipped/failed for %s in project %s: %s",
            secret_name,
            resolved_project,
            exc,
        )

    return default


@dataclass(frozen=True)
class AppSettings:
    """Runtime configuration for the Cloud Ops Multi-Agent."""

    app_name: str = "cloud_ops_agent"
    mode: SupportedMode = "mock"
    gcp_org_id: str = "123456789012"
    org_display_name: str = "Acme Cloud Corp"
    fast_model: str = FAST_MODEL
    pro_model: str = PRO_MODEL
    default_language: SupportedLanguage = "en"
    secret_manager_project_id: str | None = None
    otel_exporter_otlp_endpoint: str | None = None
    db_url: str = "sqlite+aiosqlite:///./.tmp/cloud_ops_sessions.db"
    compaction_interval: int = 6
    compaction_overlap_size: int = 2
    output_dir: Path = field(default_factory=lambda: Path("output"))
    tmp_dir: Path = field(default_factory=lambda: Path(".tmp"))

    def get_google_api_key(self) -> str | None:
        """Retrieve Gemini API key dynamically without storing it on the config object."""
        return load_secret_with_fallback(
            env_var="GOOGLE_API_KEY",
            secret_name="cloud-ops-gemini-api-key",
            project_id=self.secret_manager_project_id,
        )

    def to_safe_dict(self) -> dict[str, Any]:
        """Return a redacted summary suitable for diagnostics and logs."""
        return {
            "app_name": self.app_name,
            "mode": self.mode,
            "gcp_org_id": self.gcp_org_id,
            "org_display_name": self.org_display_name,
            "fast_model": self.fast_model,
            "pro_model": self.pro_model,
            "default_language": self.default_language,
            "secret_manager_configured": bool(self.secret_manager_project_id),
            "otel_otlp_configured": bool(self.otel_exporter_otlp_endpoint),
            "db_url": self.db_url,
            "compaction_interval": self.compaction_interval,
            "compaction_overlap_size": self.compaction_overlap_size,
            "output_dir": str(self.output_dir),
            "tmp_dir": str(self.tmp_dir),
            "google_api_key_present": bool(os.environ.get("GOOGLE_API_KEY")),
        }


def load_settings() -> AppSettings:
    """Load ``AppSettings`` from environment variables with safe defaults."""
    raw_mode = os.environ.get("CLOUD_OPS_MODE", "mock").strip().lower()
    mode: SupportedMode = "live" if raw_mode == "live" else "mock"

    raw_lang = os.environ.get("DEFAULT_LANGUAGE", "en").strip()
    language: SupportedLanguage = (
        raw_lang if raw_lang in SUPPORTED_LANGUAGES else "en"  # type: ignore[assignment]
    )

    compaction_interval = int(os.environ.get("COMPACTION_INTERVAL", "6"))
    compaction_overlap = int(os.environ.get("COMPACTION_OVERLAP_SIZE", "2"))

    return AppSettings(
        mode=mode,
        gcp_org_id=os.environ.get("GCP_ORG_ID", "123456789012").strip(),
        org_display_name=os.environ.get("GCP_ORG_NAME", "Acme Cloud Corp").strip(),
        fast_model=os.environ.get("FAST_MODEL", "gemini-4-hydrogen").strip(),
        pro_model=os.environ.get("PRO_MODEL", "gemini-4-neon").strip(),
        default_language=language,
        secret_manager_project_id=os.environ.get("SECRET_MANAGER_PROJECT_ID") or None,
        otel_exporter_otlp_endpoint=os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") or None,
        db_url=os.environ.get(
            "DB_URL", "sqlite+aiosqlite:///./.tmp/cloud_ops_sessions.db"
        ).strip(),
        compaction_interval=compaction_interval,
        compaction_overlap_size=compaction_overlap,
        output_dir=Path(os.environ.get("CLOUD_OPS_OUTPUT_DIR", "output")),
        tmp_dir=Path(os.environ.get("CLOUD_OPS_TMP_DIR", ".tmp")),
    )


settings: AppSettings = load_settings()
