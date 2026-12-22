"""100% synthetic GCP organization dataset for Acme Cloud Corp.

All organization IDs, project IDs, resources, people, teams, support cases,
incidents, and tickets in this module are completely fictional and safe for
public open-source distribution.
"""

from __future__ import annotations

from typing import Any

ORG_METADATA: dict[str, Any] = {
    "org_id": "123456789012",
    "org_name": "Acme Cloud Corp",
    "primary_domain": "acme-cloud.example.com",
    "billing_account_id": "01A2B3-C4D5E6-F7G8H9",
    "default_report_month": "2026-11",
    "reference_date": "2026-12-01",
    "primary_regions": ["us-central1", "us-east1", "asia-east1", "europe-west1"],
}

PROJECT_CATALOG: list[dict[str, str]] = [
    {
        "project_id": "acme-prod-core",
        "environment": "production",
        "owner_team": "Core Platform SRE",
        "cost_center": "CC-1001",
        "description": "Core customer-facing APIs, identity gateway, and shared VPC host project.",
    },
    {
        "project_id": "acme-prod-payments",
        "environment": "production",
        "owner_team": "Payments Engineering",
        "cost_center": "CC-1002",
        "description": "PCI-scoped payment settlement microservices and ledger databases.",
    },
    {
        "project_id": "acme-staging-data",
        "environment": "staging",
        "owner_team": "Data Platform Team",
        "cost_center": "CC-2001",
        "description": "Pre-production ETL pipelines, staging lakehouse, and QA validation clusters.",
    },
    {
        "project_id": "acme-analytics-bi",
        "environment": "analytics",
        "owner_team": "Business Intelligence",
        "cost_center": "CC-3001",
        "description": "Enterprise BigQuery warehouse, executive dashboards, and scheduled ML scoring.",
    },
    {
        "project_id": "acme-dev-sandbox",
        "environment": "development",
        "owner_team": "Developer Experience",
        "cost_center": "CC-4001",
        "description": "Non-production developer sandbox for prototyping and CI integration testing.",
    },
]

# ---------------------------------------------------------------------------
# 1. Active & Recent GCP Service Health Incidents
# ---------------------------------------------------------------------------
SERVICE_HEALTH_INCIDENTS: list[dict[str, Any]] = [
    {
        "incident_id": "SH-2026-1201-01",
        "service": "Cloud SQL",
        "severity": "high",
        "status": "active",
        "affected_regions": ["us-central1"],
        "impacted_projects": ["acme-prod-payments", "acme-staging-data"],
        "started_at": "2026-12-01T06:15:00Z",
        "updated_at": "2026-12-01T08:40:00Z",
        "summary": "Elevated read-replica replication lag (12-25s) on PostgreSQL instances in us-central1-a due to storage subsystem congestion.",
        "recommended_action": "Route latency-sensitive read queries in acme-prod-payments to primary instance or us-east1 failover replica until mitigation completes.",
    },
    {
        "incident_id": "SH-2026-1201-02",
        "service": "Google Kubernetes Engine",
        "severity": "medium",
        "status": "investigating",
        "affected_regions": ["asia-east1"],
        "impacted_projects": ["acme-prod-core"],
        "started_at": "2026-12-01T07:30:00Z",
        "updated_at": "2026-12-01T08:45:00Z",
        "summary": "Intermittent control-plane API latency spikes (>4s) for zonal clusters in asia-east1-b; running pods and ingress traffic remain unaffected.",
        "recommended_action": "Defer non-urgent helm deployments and HPA policy edits in asia-east1-b; monitor cluster autoscaler events.",
    },
    {
        "incident_id": "SH-2026-1129-03",
        "service": "Cloud Run",
        "severity": "low",
        "status": "mitigated",
        "affected_regions": ["europe-west1"],
        "impacted_projects": ["acme-prod-core"],
        "started_at": "2026-11-29T14:10:00Z",
        "updated_at": "2026-11-29T16:05:00Z",
        "summary": "Cold-start latency elevated by ~900ms for newly deployed container revisions in europe-west1.",
        "recommended_action": "Keep min-instances >= 2 for customer-facing Cloud Run services; no further intervention needed.",
    },
    {
        "incident_id": "SH-2026-1124-04",
        "service": "BigQuery",
        "severity": "medium",
        "status": "resolved",
        "affected_regions": ["us-central1", "us-east1"],
        "impacted_projects": ["acme-analytics-bi"],
        "started_at": "2026-11-24T09:00:00Z",
        "updated_at": "2026-11-24T11:30:00Z",
        "summary": "Transient slot queuing delays on on-demand interactive queries in US multi-region.",
        "recommended_action": "Resolved. Consider migrating recurring BI queries to Autoscaling Reservations for predictable SLAs.",
    },
    {
        "incident_id": "SH-2026-1118-05",
        "service": "Cloud Storage",
        "severity": "informational",
        "status": "resolved",
        "affected_regions": ["global"],
        "impacted_projects": ["acme-staging-data", "acme-analytics-bi"],
        "started_at": "2026-11-18T18:20:00Z",
        "updated_at": "2026-11-18T19:15:00Z",
        "summary": "Brief 0.3% HTTP 503 error rate on XML API multipart uploads; automatic client retries succeeded.",
        "recommended_action": "Resolved. Verify exponential backoff retry settings in ETL batch uploaders.",
    },
]

# ---------------------------------------------------------------------------
# 2. Multi-Project GCP Resource Inventory
#    Covers GCE, GKE, Cloud SQL, BigQuery, Cloud Run, GCS, Cloud Functions, VPC
# ---------------------------------------------------------------------------
RESOURCE_INVENTORY: list[dict[str, Any]] = [
    # --- acme-prod-core ---
    {
        "resource_id": "gke-prod-core-primary",
        "name": "gke-prod-core-us-central1",
        "project_id": "acme-prod-core",
        "service": "GKE",
        "resource_type": "container.googleapis.com/Cluster",
        "location": "us-central1",
        "environment": "production",
        "status": "RUNNING",
        "version": "1.30.5-gke.1040",
        "monthly_cost_usd": 4850.0,
        "owner_team": "Core Platform SRE",
        "labels": {"env": "prod", "tier": "critical", "cost-center": "cc-1001"},
    },
    {
        "resource_id": "gke-prod-apac-edge",
        "name": "gke-prod-apac-edge",
        "project_id": "acme-prod-core",
        "service": "GKE",
        "resource_type": "container.googleapis.com/Cluster",
        "location": "asia-east1-b",
        "environment": "production",
        "status": "RUNNING",
        "version": "1.28.11-gke.1012",
        "monthly_cost_usd": 2420.0,
        "owner_team": "Core Platform SRE",
        "labels": {"env": "prod", "region-tier": "apac", "cost-center": "cc-1001"},
    },
    {
        "resource_id": "gce-prod-bastion-01",
        "name": "gce-prod-bastion-01",
        "project_id": "acme-prod-core",
        "service": "GCE",
        "resource_type": "compute.googleapis.com/Instance",
        "location": "us-central1-a",
        "environment": "production",
        "status": "RUNNING",
        "version": "Debian 11 (bullseye)",
        "monthly_cost_usd": 145.0,
        "owner_team": "Core Platform SRE",
        "labels": {"env": "prod", "role": "bastion"},
    },
    {
        "resource_id": "gce-prod-legacy-proxy",
        "name": "gce-prod-legacy-proxy-02",
        "project_id": "acme-prod-core",
        "service": "GCE",
        "resource_type": "compute.googleapis.com/Instance",
        "location": "us-central1-b",
        "environment": "production",
        "status": "RUNNING",
        "version": "Ubuntu 20.04 LTS",
        "monthly_cost_usd": 620.0,
        "owner_team": "Edge Networking",
        "labels": {"env": "prod", "role": "reverse-proxy"},
    },
    {
        "resource_id": "run-prod-auth-gateway",
        "name": "svc-auth-gateway",
        "project_id": "acme-prod-core",
        "service": "Cloud Run",
        "resource_type": "run.googleapis.com/Service",
        "location": "europe-west1",
        "environment": "production",
        "status": "READY",
        "version": "gen2-container",
        "monthly_cost_usd": 510.0,
        "owner_team": "Identity Engineering",
        "labels": {"env": "prod", "tier": "critical"},
    },
    {
        "resource_id": "vpc-prod-shared-host",
        "name": "vpc-acme-shared-prod",
        "project_id": "acme-prod-core",
        "service": "VPC",
        "resource_type": "compute.googleapis.com/Network",
        "location": "global",
        "environment": "production",
        "status": "ACTIVE",
        "version": "Shared-VPC-v2",
        "monthly_cost_usd": 380.0,
        "owner_team": "Edge Networking",
        "labels": {"env": "prod", "shared-vpc": "host"},
    },
    {
        "resource_id": "gcs-prod-audit-archive",
        "name": "acme-prod-audit-logs-archive",
        "project_id": "acme-prod-core",
        "service": "GCS",
        "resource_type": "storage.googleapis.com/Bucket",
        "location": "US",
        "environment": "production",
        "status": "ACTIVE",
        "version": "Standard/Autoclass-Off",
        "monthly_cost_usd": 940.0,
        "owner_team": "Security Operations",
        "labels": {"env": "prod", "compliance": "soc2"},
    },
    # --- acme-prod-payments ---
    {
        "resource_id": "sql-prod-ledger-pg",
        "name": "sql-payments-ledger-pg",
        "project_id": "acme-prod-payments",
        "service": "Cloud SQL",
        "resource_type": "sqladmin.googleapis.com/Instance",
        "location": "us-central1",
        "environment": "production",
        "status": "RUNNABLE",
        "version": "POSTGRES_14",
        "monthly_cost_usd": 3680.0,
        "owner_team": "Payments Engineering",
        "labels": {"env": "prod", "pci": "true", "ha": "regional"},
    },
    {
        "resource_id": "sql-prod-settlement-mysql",
        "name": "sql-payments-settlement-legacy",
        "project_id": "acme-prod-payments",
        "service": "Cloud SQL",
        "resource_type": "sqladmin.googleapis.com/Instance",
        "location": "us-east1",
        "environment": "production",
        "status": "RUNNABLE",
        "version": "MYSQL_5_7",
        "monthly_cost_usd": 1890.0,
        "owner_team": "Payments Engineering",
        "labels": {"env": "prod", "pci": "true", "legacy": "true"},
    },
    {
        "resource_id": "gke-prod-payments",
        "name": "gke-payments-pci-us-central1",
        "project_id": "acme-prod-payments",
        "service": "GKE",
        "resource_type": "container.googleapis.com/Cluster",
        "location": "us-central1",
        "environment": "production",
        "status": "RUNNING",
        "version": "1.30.5-gke.1040",
        "monthly_cost_usd": 3950.0,
        "owner_team": "Payments Engineering",
        "labels": {"env": "prod", "pci": "true"},
    },
    {
        "resource_id": "run-prod-webhook-router",
        "name": "svc-payment-webhook-router",
        "project_id": "acme-prod-payments",
        "service": "Cloud Run",
        "resource_type": "run.googleapis.com/Service",
        "location": "us-central1",
        "environment": "production",
        "status": "READY",
        "version": "gen2-container",
        "monthly_cost_usd": 420.0,
        "owner_team": "Payments Engineering",
        "labels": {"env": "prod", "pci": "true"},
    },
    {
        "resource_id": "cf-prod-fraud-notifier",
        "name": "fn-fraud-alert-dispatcher",
        "project_id": "acme-prod-payments",
        "service": "Cloud Functions",
        "resource_type": "cloudfunctions.googleapis.com/CloudFunction",
        "location": "us-central1",
        "environment": "production",
        "status": "ACTIVE",
        "version": "nodejs18 (Gen1)",
        "monthly_cost_usd": 95.0,
        "owner_team": "Risk & Fraud Engineering",
        "labels": {"env": "prod", "runtime-tier": "legacy-gen1"},
    },
    # --- acme-staging-data ---
    {
        "resource_id": "gce-stg-etl-worker-01",
        "name": "gce-staging-etl-worker-01",
        "project_id": "acme-staging-data",
        "service": "GCE",
        "resource_type": "compute.googleapis.com/Instance",
        "location": "us-central1-c",
        "environment": "staging",
        "status": "RUNNING",
        "version": "Debian 12 (bookworm)",
        "monthly_cost_usd": 1120.0,
        "owner_team": "Data Platform Team",
        "labels": {"env": "staging", "machine-family": "n2-standard-16"},
    },
    {
        "resource_id": "sql-stg-catalog-pg",
        "name": "sql-staging-metadata-pg",
        "project_id": "acme-staging-data",
        "service": "Cloud SQL",
        "resource_type": "sqladmin.googleapis.com/Instance",
        "location": "us-central1",
        "environment": "staging",
        "status": "RUNNABLE",
        "version": "POSTGRES_13",
        "monthly_cost_usd": 740.0,
        "owner_team": "Data Platform Team",
        "labels": {"env": "staging"},
    },
    {
        "resource_id": "gcs-stg-raw-landing",
        "name": "acme-staging-raw-landing-zone",
        "project_id": "acme-staging-data",
        "service": "GCS",
        "resource_type": "storage.googleapis.com/Bucket",
        "location": "us-central1",
        "environment": "staging",
        "status": "ACTIVE",
        "version": "Standard",
        "monthly_cost_usd": 1310.0,
        "owner_team": "Data Platform Team",
        "labels": {"env": "staging", "lifecycle": "missing"},
    },
    {
        "resource_id": "cf-stg-csv-ingestor",
        "name": "fn-staging-csv-ingestor",
        "project_id": "acme-staging-data",
        "service": "Cloud Functions",
        "resource_type": "cloudfunctions.googleapis.com/CloudFunction",
        "location": "us-central1",
        "environment": "staging",
        "status": "ACTIVE",
        "version": "python39 (Gen1)",
        "monthly_cost_usd": 65.0,
        "owner_team": "Data Platform Team",
        "labels": {"env": "staging"},
    },
    {
        "resource_id": "vpc-stg-data-net",
        "name": "vpc-acme-staging-data",
        "project_id": "acme-staging-data",
        "service": "VPC",
        "resource_type": "compute.googleapis.com/Network",
        "location": "global",
        "environment": "staging",
        "status": "ACTIVE",
        "version": "Custom-VPC",
        "monthly_cost_usd": 115.0,
        "owner_team": "Data Platform Team",
        "labels": {"env": "staging"},
    },
    # --- acme-analytics-bi ---
    {
        "resource_id": "bq-bi-enterprise-dw",
        "name": "bq_enterprise_warehouse",
        "project_id": "acme-analytics-bi",
        "service": "BigQuery",
        "resource_type": "bigquery.googleapis.com/Dataset",
        "location": "US",
        "environment": "analytics",
        "status": "ACTIVE",
        "version": "Enterprise-Edition",
        "monthly_cost_usd": 5240.0,
        "owner_team": "Business Intelligence",
        "labels": {"env": "analytics", "billing-model": "on-demand"},
    },
    {
        "resource_id": "bq-bi-clickstream",
        "name": "bq_clickstream_events",
        "project_id": "acme-analytics-bi",
        "service": "BigQuery",
        "resource_type": "bigquery.googleapis.com/Dataset",
        "location": "US",
        "environment": "analytics",
        "status": "ACTIVE",
        "version": "Standard-Storage",
        "monthly_cost_usd": 1860.0,
        "owner_team": "Product Analytics",
        "labels": {"env": "analytics", "partitioning": "partial"},
    },
    {
        "resource_id": "run-bi-report-exporter",
        "name": "svc-bi-scheduled-exporter",
        "project_id": "acme-analytics-bi",
        "service": "Cloud Run",
        "resource_type": "run.googleapis.com/Service",
        "location": "us-central1",
        "environment": "analytics",
        "status": "READY",
        "version": "gen2-container",
        "monthly_cost_usd": 185.0,
        "owner_team": "Business Intelligence",
        "labels": {"env": "analytics"},
    },
    # --- acme-dev-sandbox ---
    {
        "resource_id": "gke-dev-sandbox",
        "name": "gke-dev-sandbox-cluster",
        "project_id": "acme-dev-sandbox",
        "service": "GKE",
        "resource_type": "container.googleapis.com/Cluster",
        "location": "us-central1-a",
        "environment": "development",
        "status": "RUNNING",
        "version": "1.29.6-gke.1102",
        "monthly_cost_usd": 1640.0,
        "owner_team": "Developer Experience",
        "labels": {"env": "dev", "schedule": "always-on"},
    },
    {
        "resource_id": "gce-dev-gpu-bench",
        "name": "gce-dev-ml-benchmark-01",
        "project_id": "acme-dev-sandbox",
        "service": "GCE",
        "resource_type": "compute.googleapis.com/Instance",
        "location": "us-central1-a",
        "environment": "development",
        "status": "RUNNING",
        "version": "Ubuntu 22.04 LTS",
        "monthly_cost_usd": 1480.0,
        "owner_team": "Developer Experience",
        "labels": {"env": "dev", "idle-candidate": "true"},
    },
    {
        "resource_id": "gcs-dev-artifacts",
        "name": "acme-dev-ci-build-artifacts",
        "project_id": "acme-dev-sandbox",
        "service": "GCS",
        "resource_type": "storage.googleapis.com/Bucket",
        "location": "us-central1",
        "environment": "development",
        "status": "ACTIVE",
        "version": "Standard",
        "monthly_cost_usd": 290.0,
        "owner_team": "Developer Experience",
        "labels": {"env": "dev"},
    },
]

# ---------------------------------------------------------------------------
# 3. Daily Digest: New GCP Products/Features, Optimizations, Maintenance
# ---------------------------------------------------------------------------
DAILY_NEW_FEATURES: list[dict[str, Any]] = [
    {
        "feature_id": "FEAT-2026-1201",
        "release_date": "2026-11-30",
        "service": "Google Kubernetes Engine",
        "title": "GKE Autopilot & Standard Custom Compute Classes with Spot Fallback",
        "release_stage": "GA",
        "relevance_summary": "Allows Acme Cloud Corp to prioritize C3/N4 instances with automated Spot fallback for batch workloads in gke-prod-core-us-central1 and gke-dev-sandbox-cluster.",
        "applicable_projects": ["acme-prod-core", "acme-dev-sandbox"],
        "docs_url": "https://cloud.google.com/kubernetes-engine/docs/concepts/about-custom-compute-classes",
    },
    {
        "feature_id": "FEAT-2026-1128",
        "release_date": "2026-11-28",
        "service": "Cloud SQL",
        "title": "Cloud SQL Enterprise Plus Near-Zero Downtime Planned Maintenance",
        "release_stage": "GA",
        "relevance_summary": "Reduces PostgreSQL minor-version patching downtime to under 1 second, directly benefitting PCI payment ledger availability in acme-prod-payments.",
        "applicable_projects": ["acme-prod-payments"],
        "docs_url": "https://cloud.google.com/sql/docs/postgres/maintenance",
    },
    {
        "feature_id": "FEAT-2026-1126",
        "release_date": "2026-11-26",
        "service": "BigQuery",
        "title": "BigQuery Continuous Queries & Physical Storage Billing Advisor",
        "release_stage": "GA",
        "relevance_summary": "Identifies datasets where switching from logical to physical storage billing saves 30-55% on compressed analytics tables.",
        "applicable_projects": ["acme-analytics-bi"],
        "docs_url": "https://cloud.google.com/bigquery/docs/storage_overview",
    },
    {
        "feature_id": "FEAT-2026-1125",
        "release_date": "2026-11-25",
        "service": "Cloud Storage",
        "title": "GCS Autoclass Enhanced Archive Tier Transitions",
        "release_stage": "GA",
        "relevance_summary": "Automatically transitions infrequently accessed audit logs and staging objects to Nearline/Coldline/Archive without manual lifecycle rules.",
        "applicable_projects": ["acme-prod-core", "acme-staging-data"],
        "docs_url": "https://cloud.google.com/storage/docs/autoclass",
    },
]

DAILY_OPTIMIZATIONS: list[dict[str, Any]] = [
    {
        "recommendation_id": "OPT-001",
        "project_id": "acme-dev-sandbox",
        "resource_name": "gce-dev-ml-benchmark-01",
        "service": "GCE",
        "category": "cost",
        "priority": "P1",
        "estimated_monthly_savings_usd": 1240.0,
        "summary": "GPU benchmark VM averaged <4% CPU and 0% GPU utilization over the past 14 days while running 24/7.",
        "recommended_action": "Stop instance via Cloud Scheduler outside business hours or snapshot disk and decommission.",
    },
    {
        "recommendation_id": "OPT-002",
        "project_id": "acme-analytics-bi",
        "resource_name": "bq_enterprise_warehouse",
        "service": "BigQuery",
        "category": "cost",
        "priority": "P1",
        "estimated_monthly_savings_usd": 1150.0,
        "summary": "High-compression fact tables are billed under logical storage and queried via unpartitioned full scans.",
        "recommended_action": "Switch dataset storage billing model to physical bytes and enforce partition filters on top 5 BI dashboards.",
    },
    {
        "recommendation_id": "OPT-003",
        "project_id": "acme-dev-sandbox",
        "resource_name": "gke-dev-sandbox-cluster",
        "service": "GKE",
        "category": "cost",
        "priority": "P1",
        "estimated_monthly_savings_usd": 920.0,
        "summary": "Non-production GKE cluster runs 8 always-on e2-standard-8 nodes overnight and on weekends.",
        "recommended_action": "Enable Spot VMs for dev node pools and schedule scale-to-zero from 20:00 to 07:00 UTC.",
    },
    {
        "recommendation_id": "OPT-004",
        "project_id": "acme-staging-data",
        "resource_name": "acme-staging-raw-landing-zone",
        "service": "GCS",
        "category": "cost",
        "priority": "P2",
        "estimated_monthly_savings_usd": 680.0,
        "summary": "48 TB of staging landing files older than 30 days remain in Standard storage class with no retention policy.",
        "recommended_action": "Enable GCS Autoclass or add a 30-day lifecycle deletion rule for temporary staging ingestion objects.",
    },
    {
        "recommendation_id": "OPT-005",
        "project_id": "acme-staging-data",
        "resource_name": "gce-staging-etl-worker-01",
        "service": "GCE",
        "category": "cost",
        "priority": "P2",
        "estimated_monthly_savings_usd": 490.0,
        "summary": "n2-standard-16 VM peaks at 22% CPU and 28% RAM during nightly ETL runs.",
        "recommended_action": "Rightsize machine type from n2-standard-16 to n2-standard-8 or migrate batch job to Cloud Run Jobs.",
    },
    {
        "recommendation_id": "OPT-006",
        "project_id": "acme-prod-core",
        "resource_name": "acme-prod-audit-logs-archive",
        "service": "GCS",
        "category": "cost",
        "priority": "P3",
        "estimated_monthly_savings_usd": 410.0,
        "summary": "Compliance audit logs older than 90 days are stored in Standard class instead of Coldline/Archive.",
        "recommended_action": "Apply Object Lifecycle Management rule: transition to Coldline after 90 days and Archive after 365 days.",
    },
    {
        "recommendation_id": "OPT-007",
        "project_id": "acme-prod-payments",
        "resource_name": "sql-payments-ledger-pg",
        "service": "Cloud SQL",
        "category": "reliability",
        "priority": "P2",
        "estimated_monthly_savings_usd": 310.0,
        "summary": "3-year Committed Use Discount (CUD) coverage is only 45% for steady-state production Cloud SQL cores.",
        "recommended_action": "Purchase 1-year flexible Cloud SQL CUD covering baseline vCPU/RAM and enable Query Insights alerts.",
    },
]

DAILY_MAINTENANCE_NOTICES: list[dict[str, Any]] = [
    {
        "notice_id": "MNT-2026-1204",
        "service": "Cloud SQL",
        "project_id": "acme-prod-payments",
        "resource_name": "sql-payments-ledger-pg",
        "location": "us-central1",
        "window_start": "2026-12-06T03:00:00Z",
        "window_end": "2026-12-06T04:00:00Z",
        "expected_impact": "read_only_failover",
        "description": "Mandatory PostgreSQL 14 minor security patch and HA failover rehearsal.",
        "preparation_steps": "Verify application connection pool retry logic and confirm standby replica sync 1 hour before window.",
    },
    {
        "notice_id": "MNT-2026-1208",
        "service": "Google Kubernetes Engine",
        "project_id": "acme-prod-core",
        "resource_name": "gke-prod-core-us-central1",
        "location": "us-central1",
        "window_start": "2026-12-08T05:00:00Z",
        "window_end": "2026-12-08T07:00:00Z",
        "expected_impact": "none",
        "description": "Scheduled Regular channel control-plane upgrade to 1.30.6-gke.1120 with surge node pool rollout.",
        "preparation_steps": "Confirm PodDisruptionBudgets (PDBs) allow at least 1 voluntary disruption per deployment.",
    },
    {
        "notice_id": "MNT-2026-1212",
        "service": "VPC",
        "project_id": "acme-prod-core",
        "resource_name": "vpc-acme-shared-prod",
        "location": "us-east1",
        "window_start": "2026-12-12T02:00:00Z",
        "window_end": "2026-12-12T03:30:00Z",
        "expected_impact": "brief_restart",
        "description": "Partner Interconnect VLAN attachment maintenance on redundant circuit B (primary circuit A unaffected).",
        "preparation_steps": "Validate BGP ECMP route failover on circuit A before maintenance window begins.",
    },
]

# ---------------------------------------------------------------------------
# 4. Monthly Internal Provisioning & Operations Tickets (Fictional People/Teams)
# ---------------------------------------------------------------------------
INTERNAL_TICKETS: list[dict[str, Any]] = [
    {
        "ticket_id": "OPS-2401",
        "requester_name": "Elena Vance",
        "team": "Payments Engineering",
        "action_type": "provision",
        "resource_type": "Cloud Run Service",
        "project_id": "acme-prod-payments",
        "status": "completed",
        "requested_date": "2026-11-03",
        "summary": "Provisioned svc-payment-webhook-router with VPC Direct Egress and Secret Manager bindings.",
    },
    {
        "ticket_id": "OPS-2408",
        "requester_name": "Marcus Chen",
        "team": "Business Intelligence",
        "action_type": "quota",
        "resource_type": "BigQuery Slots",
        "project_id": "acme-analytics-bi",
        "status": "completed",
        "requested_date": "2026-11-06",
        "summary": "Increased BigQuery autoscaling reservation max slots from 400 to 800 for Black Friday reporting.",
    },
    {
        "ticket_id": "OPS-2415",
        "requester_name": "Priya Nair",
        "team": "Data Platform Team",
        "action_type": "modify",
        "resource_type": "GCS Bucket",
        "project_id": "acme-staging-data",
        "status": "completed",
        "requested_date": "2026-11-10",
        "summary": "Enabled Uniform Bucket-Level Access and CMEK encryption on staging ingestion bucket.",
    },
    {
        "ticket_id": "OPS-2422",
        "requester_name": "Liam O'Connor",
        "team": "Core Platform SRE",
        "action_type": "firewall",
        "resource_type": "VPC Firewall Policy",
        "project_id": "acme-prod-core",
        "status": "completed",
        "requested_date": "2026-11-14",
        "summary": "Restricted SSH ingress exclusively to IAP TCP forwarding range (35.235.240.0/20).",
    },
    {
        "ticket_id": "OPS-2429",
        "requester_name": "Sofia Morales",
        "team": "Developer Experience",
        "action_type": "provision",
        "resource_type": "GKE Node Pool",
        "project_id": "acme-dev-sandbox",
        "status": "completed",
        "requested_date": "2026-11-17",
        "summary": "Added Spot VM node pool (e2-standard-4) for ephemeral PR preview environments.",
    },
    {
        "ticket_id": "OPS-2434",
        "requester_name": "Kenji Takahashi",
        "team": "Risk & Fraud Engineering",
        "action_type": "access",
        "resource_type": "IAM Read-Only Role",
        "project_id": "acme-prod-payments",
        "status": "completed",
        "requested_date": "2026-11-20",
        "summary": "Granted temporary roles/monitoring.viewer via PAM JIT access for fraud latency investigation.",
    },
    {
        "ticket_id": "OPS-2441",
        "requester_name": "Hannah Lindqvist",
        "team": "Data Platform Team",
        "action_type": "decommission",
        "resource_type": "GCE Instance",
        "project_id": "acme-staging-data",
        "status": "in_progress",
        "requested_date": "2026-11-25",
        "summary": "Decommissioning legacy staging Airflow VM following migration to managed orchestration.",
    },
    {
        "ticket_id": "OPS-2447",
        "requester_name": "David Brooks",
        "team": "Payments Engineering",
        "action_type": "modify",
        "resource_type": "Cloud SQL Instance",
        "project_id": "acme-prod-payments",
        "status": "pending_approval",
        "requested_date": "2026-11-28",
        "summary": "Upgrade plan for sql-payments-settlement-legacy from MySQL 5.7 to MySQL 8.0 via DMS.",
    },
]

# ---------------------------------------------------------------------------
# 5. Monthly GCP Customer Care Support Cases (Synthetic)
# ---------------------------------------------------------------------------
GCP_SUPPORT_TICKETS: list[dict[str, Any]] = [
    {
        "case_id": "CASE-884120",
        "severity": "P1",
        "service": "Cloud SQL",
        "status": "in_progress",
        "project_id": "acme-prod-payments",
        "opened_date": "2026-12-01",
        "summary": "PostgreSQL read-replica replication lag exceeding 20s in us-central1-a during peak settlement traffic.",
        "resolution_note": "Linked to active regional storage congestion (SH-2026-1201-01); Google Cloud SRE engaged on live bridge.",
    },
    {
        "case_id": "CASE-883745",
        "severity": "P2",
        "service": "Google Kubernetes Engine",
        "status": "resolved",
        "project_id": "acme-prod-core",
        "opened_date": "2026-11-19",
        "summary": "Workload Identity Federation token exchange intermittent 500 errors on asia-east1-b node pool.",
        "resolution_note": "Root cause identified as stale gke-metadata-server daemonset after partial upgrade; recycled nodes and verified zero errors.",
    },
    {
        "case_id": "CASE-883219",
        "severity": "P3",
        "service": "BigQuery",
        "status": "resolved",
        "project_id": "acme-analytics-bi",
        "opened_date": "2026-11-12",
        "summary": "Request for quota increase on concurrent interactive queries and guidance on physical storage billing.",
        "resolution_note": "Quota approved (+50% concurrent slots) and BigQuery Billing Advisor report reviewed with BI team.",
    },
    {
        "case_id": "CASE-882904",
        "severity": "P3",
        "service": "Cloud Armor",
        "status": "waiting_on_customer",
        "project_id": "acme-prod-core",
        "opened_date": "2026-11-26",
        "summary": "Tuning false-positive WAF rule OWASP-CRS-942100 on GraphQL JSON mutation payloads.",
        "resolution_note": "Support provided preconfigured rule exclusion expression; awaiting Acme security sign-off in staging.",
    },
    {
        "case_id": "CASE-882511",
        "severity": "P4",
        "service": "Cloud Billing",
        "status": "resolved",
        "project_id": "acme-prod-core",
        "opened_date": "2026-11-05",
        "summary": "Clarification on flexible CUD sharing scope across acme-prod-core and acme-prod-payments.",
        "resolution_note": "Confirmed billing-account-level CUD sharing is enabled; provided utilization breakdown.",
    },
]

# ---------------------------------------------------------------------------
# 6. End of Support (EOS) & Deprecated Resources
#    Includes BOTH past-EOS (negative days_remaining) and approaching-EOS (30-90d)
# ---------------------------------------------------------------------------
EOS_RESOURCES: list[dict[str, Any]] = [
    {
        "resource_name": "sql-payments-settlement-legacy",
        "project_id": "acme-prod-payments",
        "service": "Cloud SQL",
        "current_version": "MySQL 5.7",
        "eos_date": "2026-01-31",
        "status": "past_eos",
        "days_remaining": -304,
        "recommended_target": "Cloud SQL MySQL 8.0 (Enterprise Plus)",
        "risk_level": "critical",
    },
    {
        "resource_name": "fn-staging-csv-ingestor",
        "project_id": "acme-staging-data",
        "service": "Cloud Functions",
        "current_version": "Python 3.9 (1st gen)",
        "eos_date": "2026-10-31",
        "status": "past_eos",
        "days_remaining": -31,
        "recommended_target": "Cloud Run functions (2nd gen) on Python 3.12",
        "risk_level": "high",
    },
    {
        "resource_name": "gce-prod-legacy-proxy-02",
        "project_id": "acme-prod-core",
        "service": "GCE",
        "current_version": "Ubuntu 20.04 LTS",
        "eos_date": "2026-05-31",
        "status": "past_eos",
        "days_remaining": -184,
        "recommended_target": "Ubuntu 24.04 LTS or Managed Cloud Load Balancing",
        "risk_level": "critical",
    },
    {
        "resource_name": "gke-prod-apac-edge",
        "project_id": "acme-prod-core",
        "service": "GKE",
        "current_version": "GKE 1.28 (Regular)",
        "eos_date": "2027-01-15",
        "status": "approaching_eos",
        "days_remaining": 45,
        "recommended_target": "GKE 1.30+ on Regular Release Channel",
        "risk_level": "high",
    },
    {
        "resource_name": "sql-staging-metadata-pg",
        "project_id": "acme-staging-data",
        "service": "Cloud SQL",
        "current_version": "PostgreSQL 13",
        "eos_date": "2027-01-30",
        "status": "approaching_eos",
        "days_remaining": 60,
        "recommended_target": "Cloud SQL PostgreSQL 16",
        "risk_level": "medium",
    },
    {
        "resource_name": "fn-fraud-alert-dispatcher",
        "project_id": "acme-prod-payments",
        "service": "Cloud Functions",
        "current_version": "Node.js 18 (1st gen)",
        "eos_date": "2027-02-14",
        "status": "approaching_eos",
        "days_remaining": 75,
        "recommended_target": "Cloud Run functions (2nd gen) on Node.js 22",
        "risk_level": "high",
    },
    {
        "resource_name": "gce-prod-bastion-01",
        "project_id": "acme-prod-core",
        "service": "GCE",
        "current_version": "Debian 11 (bullseye)",
        "eos_date": "2027-02-28",
        "status": "deprecated",
        "days_remaining": 89,
        "recommended_target": "Debian 12 (bookworm) with OS Login + IAP",
        "risk_level": "medium",
    },
]


# ---------------------------------------------------------------------------
# Convenience Query Helpers (used by mock-mode tools and unit tests)
# ---------------------------------------------------------------------------


def get_service_health_incidents(
    project_id: str | None = None,
    service: str | None = None,
    include_resolved: bool = True,
) -> list[dict[str, Any]]:
    """Return synthetic GCP service health incidents filtered by project/service/status."""
    results: list[dict[str, Any]] = []
    for inc in SERVICE_HEALTH_INCIDENTS:
        if not include_resolved and inc["status"] == "resolved":
            continue
        if project_id and project_id not in inc["impacted_projects"]:
            continue
        if service and service.lower() not in inc["service"].lower():
            continue
        results.append(dict(inc))
    return results


def get_org_resources(
    project_id: str | None = None,
    service: str | None = None,
    environment: str | None = None,
) -> list[dict[str, Any]]:
    """Return synthetic multi-project resource inventory items with optional filters."""
    results: list[dict[str, Any]] = []
    for res in RESOURCE_INVENTORY:
        if project_id and res["project_id"] != project_id:
            continue
        if service and service.lower() not in res["service"].lower():
            continue
        if environment and res["environment"].lower() != environment.lower():
            continue
        results.append(dict(res))
    return results


def get_daily_digest_data(project_id: str | None = None) -> dict[str, Any]:
    """Return synthetic daily digest items (features, optimizations, maintenance)."""
    features = [
        dict(f)
        for f in DAILY_NEW_FEATURES
        if not project_id or project_id in f["applicable_projects"]
    ]
    optimizations = [
        dict(o)
        for o in DAILY_OPTIMIZATIONS
        if not project_id or o["project_id"] == project_id
    ]
    maintenance = [
        dict(m)
        for m in DAILY_MAINTENANCE_NOTICES
        if not project_id or m["project_id"] == project_id
    ]
    return {
        "org_id": ORG_METADATA["org_id"],
        "digest_date": ORG_METADATA["reference_date"],
        "new_features": features,
        "optimizations": optimizations,
        "total_potential_monthly_savings_usd": round(
            sum(o["estimated_monthly_savings_usd"] for o in optimizations), 2
        ),
        "maintenance_notices": maintenance,
    }


def get_internal_tickets(
    project_id: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """Return synthetic monthly internal cloud ops tickets."""
    return [
        dict(t)
        for t in INTERNAL_TICKETS
        if (not project_id or t["project_id"] == project_id)
        and (not status or t["status"] == status)
    ]


def get_gcp_support_tickets(
    project_id: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """Return synthetic monthly GCP support cases."""
    return [
        dict(c)
        for c in GCP_SUPPORT_TICKETS
        if (not project_id or c["project_id"] == project_id)
        and (not status or c["status"] == status)
    ]


def get_eos_resources(
    project_id: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """Return synthetic End-of-Support (EOS) resources."""
    return [
        dict(e)
        for e in EOS_RESOURCES
        if (not project_id or e["project_id"] == project_id)
        and (not status or e["status"] == status)
    ]
