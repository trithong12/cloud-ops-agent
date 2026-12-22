"""Synthetic enterprise GCP organization dataset for offline/mock testing and demos."""

from agent.data.synthetic_org import (
    DAILY_MAINTENANCE_NOTICES,
    DAILY_NEW_FEATURES,
    DAILY_OPTIMIZATIONS,
    EOS_RESOURCES,
    GCP_SUPPORT_TICKETS,
    INTERNAL_TICKETS,
    ORG_METADATA,
    PROJECT_CATALOG,
    RESOURCE_INVENTORY,
    SERVICE_HEALTH_INCIDENTS,
    get_daily_digest_data,
    get_eos_resources,
    get_gcp_support_tickets,
    get_internal_tickets,
    get_org_resources,
    get_service_health_incidents,
)

__all__ = [
    "ORG_METADATA",
    "PROJECT_CATALOG",
    "SERVICE_HEALTH_INCIDENTS",
    "RESOURCE_INVENTORY",
    "DAILY_NEW_FEATURES",
    "DAILY_OPTIMIZATIONS",
    "DAILY_MAINTENANCE_NOTICES",
    "INTERNAL_TICKETS",
    "GCP_SUPPORT_TICKETS",
    "EOS_RESOURCES",
    "get_service_health_incidents",
    "get_org_resources",
    "get_daily_digest_data",
    "get_internal_tickets",
    "get_gcp_support_tickets",
    "get_eos_resources",
]
