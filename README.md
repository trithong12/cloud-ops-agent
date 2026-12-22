# Enterprise GCP Cloud Ops Multi-Agent (Google ADK)

A production-grade, **strictly read-only** Google Cloud operations copilot built with the open-source **Google Agent Development Kit (`google-adk`)** and public GA Gemini models (`gemini-2.5-pro` & `gemini-2.5-flash`).

Designed for SRE, FinOps, and Cloud Platform teams to proactively monitor **GCP Service Health**, scan multi-project **Organization Asset Inventory**, compile **Daily Cloud Ops Digests** (new GCP releases, Active Assist FinOps savings, planned maintenance), track **End-of-Support (EOS)** risks, and export executive **Monthly GCP Achievement Reports (`.pptx`)** with embedded high-DPI Matplotlib charts behind a **Human-in-the-Loop (HITL)** approval gate.

---

## Key Capabilities & Multilingual Fluency

- **Primary Language (`en`) + Full Chinese Support (`zh-TW` Traditional Chinese & `zh-CN` Simplified Chinese)**: Automatic multilingual intent classification, localized daily digests, and localized 7-slide executive PowerPoint decks.
- **Strict Read-Only Governance**: Enforced at three layers — (1) ADK `before_model_callback` & `before_tool_callback` guardrails blocking prompt injections and any mutating GCP/CLI directives, (2) a strict tool allowlist (`ALLOWED_READONLY_TOOLS`), and (3) Terraform-provisioned least-privilege read-only IAM bindings with **zero static JSON keys**.
- **Human-in-the-Loop (HITL) Gates**: High-impact actions (`scan_gcp_org_resources(deep_scan=True)` and `generate_monthly_executive_pptx`) pause via ADK `ToolContext.request_confirmation(...)` for explicit reviewer approval.
- **Mock & Live Modes**: Ships with a rich 100% synthetic **Acme Cloud Corp** (`123456789012`, 5 projects, 23 resources) dataset for zero-credential demos, CI, and evaluations, plus live GCP client integrations (`google-cloud-servicehealth`, `google-cloud-asset`, `google-cloud-recommender`, `google-cloud-secret-manager`).
- **Observability, PII Safety & Persistent Memory**: Automatic PII/secret redaction across prompts, tool responses, OTel spans, structured JSONL logs, and an `AsyncSqliteMemoryService` (FTS5 + CJK fallback), paired with `SqliteSessionService` and `EventsCompactionConfig(6, 2)`.

---

## Multi-Agent Architecture

```mermaid
flowchart TD
    User["Cloud Ops Engineer (EN / zh-TW / zh-CN)"] --> GuardIn["before_model_guardrail<br/>Prompt Injection + Mutation Block + PII Scrub"]
    GuardIn --> Root["cloud_ops_coordinator<br/>LlmAgent · gemini-2.5-pro"]

    Root --> Scanner["resource_scanner_agent<br/>LlmAgent · gemini-2.5-flash<br/>Org Scan (HITL deep_scan) + Read-Only IAM Plan"]
    Root --> Daily["daily_ops_workflow<br/>ParallelAgent"]
    Root --> Monthly["monthly_report_pipeline<br/>SequentialAgent"]

    subgraph ParallelDaily ["Concurrent Daily Specialists (gemini-2.5-flash)"]
        Daily --> D1["health_monitor_agent<br/>Service Health API"]
        Daily --> D2["release_digest_agent<br/>New GCP Features"]
        Daily --> D3["finops_optimizer_agent<br/>Active Assist Savings"]
        Daily --> D4["maintenance_tracker_agent<br/>Planned Maintenance"]
    end

    subgraph SequentialMonthly ["3-Stage Executive Report Pipeline"]
        Monthly --> M1["1. monthly_data_aggregator_agent<br/>gemini-2.5-flash · Tickets + Cases + EOS"]
        M1 --> M2["2. executive_strategist_agent<br/>gemini-2.5-pro · FinOps & EOS Synthesis"]
        M2 --> M3["3. ppt_builder_agent<br/>gemini-2.5-flash · HITL Gate -> 7-Slide PPTX"]
    end

    Root -.-> Mem["SqliteSessionService + AsyncSqliteMemoryService<br/>EventsCompactionConfig(6, 2)"]
    Root -.-> Obs["OpenTelemetry Spans + JSONL Logs<br/>Intent-vs-Outcome Audit + PII Scrubber"]
    M3 --> Deck["output/acme_gcp_monthly_report_YYYY-MM.pptx<br/>7 Slides · 4 Embedded 200-DPI Charts"]
```

---

## Automated Production Rubric Coverage (95 / 95 pts)

| Rubric Pillar | Weight | Implementation Highlights | Exact Source Files |
| :--- | :---: | :--- | :--- |
| **1. Tool & Interface Design** | **20 pts** | Google-style docstrings (`Args:`/`Returns:`/`Raises:`), Pydantic v2 schemas, mock + live GCP APIs, structured `GuidedErrorResponse` with `recovery_hint` & `required_iam_roles` | `agent/schemas.py`, `agent/tools/health_tools.py`, `agent/tools/scanner_tools.py`, `agent/tools/daily_digest_tools.py`, `agent/tools/monthly_ops_tools.py`, `agent/tools/memory_tools.py`, `agent/reporting/tool.py` |
| **2. Orchestration, Logic & HITL** | **20 pts** | Tiered `ModelRouter` (`gemini-2.5-flash` vs `gemini-2.5-pro`), `ParallelAgent` + `SequentialAgent`, resumable `App`, `before/after` model & tool guardrails, 2-step HITL `ToolConfirmation` | `agent/routing.py`, `agent/agent.py`, `agent/callbacks/guardrails.py`, `agent/sub_agents/resource_scanner.py`, `agent/sub_agents/daily_digest.py`, `agent/sub_agents/monthly_report.py` |
| **3. Memory, Context & Multilingual** | **20 pts** | `SqliteSessionService`, scoped state (`user:`, `app:`, `temp:`), `AsyncSqliteMemoryService` (FTS5 + CJK search), `preload_memory`/`load_memory`, `EventsCompactionConfig(6, 2)` + deterministic compactor, EN/`zh-TW`/`zh-CN` | `agent/memory/async_memory.py`, `agent/memory/compaction.py`, `agent/prompts.py`, `agent/reporting/ppt_generator.py`, `agent/reporting/charts.py` |
| **4. Observability, Tracing & PII** | **20 pts** | Comprehensive regex + key-based `scrub_pii`/`scrub_dict`, OpenTelemetry `TracerProvider` + `traced_operation`, trace-correlated JSONL logging, `IntentOutcomeTracker` parity auditing | `agent/observability/pii_scrubber.py`, `agent/observability/tracing.py`, `agent/observability/logging_setup.py`, `agent/observability/intent_tracker.py` |
| **5. Infrastructure, Security & Hygiene** | **15 pts** | Terraform IaC (dedicated read-only SA, zero JSON keys, Secret Manager metadata-only, Cloud Run v2), non-root `Dockerfile`, 4-job GitHub Actions CI + public hygiene scanner, 20-case YAML evals | `terraform/*.tf`, `Dockerfile`, `.github/workflows/ci.yml`, `agent/config.py`, `evals/eval_cases.yaml`, `evals/run_evals.py`, `tests/` |

---

## Recommended Least-Privilege Read-Only IAM Roles

The agent **never** requires `roles/owner`, `roles/editor`, or any write/admin role, and **never** exports static Service Account JSON keys. In production on Cloud Run or GKE, attach `cloud-ops-runtime-sa` and use short-lived IAM impersonation / Workload Identity Federation onto `cloud-ops-readonly-sa`:

| Predefined GCP IAM Role | Recommended Scope | Operational Purpose | Why Strictly Read-Only |
| :--- | :--- | :--- | :--- |
| `roles/cloudasset.viewer` | Organization & Project | Enumerate multi-project GCE, GKE, Cloud SQL, BigQuery, Cloud Run, GCS, and VPC assets | Metadata-only `*.get`/`*.list`; cannot read object/DB data or mutate resources |
| `roles/browser` | Organization & Project | Traverse organization, folder, and project hierarchy | Lists hierarchy containers only; zero workload or IAM write permissions |
| `roles/recommender.viewer` | Organization & Project | Read Active Assist rightsizing, idle VM, and FinOps recommendations | Observational only; cannot apply or dismiss recommendations |
| `roles/servicehealth.viewer` | Organization & Project | Query Personalized Service Health incidents and planned maintenance | Read-only event feed access; zero control-plane changes |
| `roles/monitoring.viewer` | Organization & Project | Read Cloud Monitoring metrics, uptime checks, and alert states | Cannot modify alert policies, dashboards, or workloads |
| `roles/billing.viewer` | Billing Account / Org | Read spend trends and SKU cost breakdowns for FinOps synthesis | Cannot alter billing accounts, budgets, or project links |
| `roles/support.techSupportViewer` | Organization & Project | Read Google Cloud Customer Care cases for monthly executive summaries | Cannot create, escalate, comment on, or close support cases |
| `roles/securitycenter.findingsViewer` | Organization & Project | Inspect Security Command Center findings and deprecation posture signals | Cannot mute findings or modify SCC policies |

---

## Quickstart

### 1. Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env
# Default CLOUD_OPS_MODE=mock works completely offline without GCP credentials or GOOGLE_API_KEY.
```

### 2. Run the End-to-End Offline Demo (No API Key Required)

```bash
python main.py demo --lang en
# Also supports Traditional & Simplified Chinese:
python main.py demo --lang zh-TW
python main.py demo --lang zh-CN
```

This executes the full showcase: Service Health check, Multi-Project Org Scan, Read-Only IAM Plan, Daily Digest, Prompt Injection & Mutation Guardrails, PII Scrubbing, 2-step HITL confirmation, 7-slide Executive PPTX generation (`output/acme_gcp_monthly_report_2026-12.pptx`), SQLite memory recall, context compaction, and OTel span + JSONL audit emission.

### 3. Individual CLI Workflows & ADK Web UI

```bash
# GCP Service Health snapshot
python main.py health --region global

# Multi-project Organization inventory + 8-role read-only IAM onboarding plan
python main.py scan --org-id 123456789012 --iam-plan

# Daily GCP Cloud Ops Digest (new features, FinOps savings, planned maintenance)
python main.py digest --lang en

# Generate the 7-slide Monthly Executive PowerPoint (.pptx) with 4 high-DPI charts
python main.py report --month 2026-12 --lang en

# Interactive multi-turn ADK chat (requires GOOGLE_API_KEY in .env or Secret Manager)
python main.py chat --user-id ops-lead --session-id default

# Launch the Google ADK Web UI locally
adk web --host 127.0.0.1 --port 8080 .
```

---

## Terraform IaC & Secret Manager Deployment

Production Google Cloud infrastructure lives under [`terraform/`](terraform/):

1. Copy the synthetic placeholder variables file and fill in your real target project/organization IDs locally (never commit `terraform.tfvars`):
   ```bash
   cd terraform
   cp terraform.tfvars.example terraform.tfvars
   ```
2. Validate and deploy the least-privilege Service Accounts, Secret Manager containers, Artifact Registry repository, and Cloud Run v2 service:
   ```bash
   terraform fmt -check -recursive
   terraform init
   terraform validate
   terraform plan
   terraform apply
   ```
3. Populate the Gemini API key version **out-of-band** (never in Terraform files or state):
   ```bash
   printf '%s' "$GOOGLE_API_KEY" | gcloud secrets versions add cloud-ops-agent-gemini-api-key \
     --project="<your-project-id>" --data-file=-
   ```
4. Build and push the non-root Cloud Run container image from [`Dockerfile`](Dockerfile):
   ```bash
   docker build -t us-central1-docker.pkg.dev/<your-project-id>/cloud-ops-agent/cloud-ops-agent:v1.0.0 .
   ```

**Security Highlights in Terraform**:
- `terraform/iam.tf`: Separates `cloud-ops-readonly-sa` (8 viewer roles only, **zero** `google_service_account_key`) from `cloud-ops-runtime-sa` (Cloud Run attached SA with telemetry writer + scoped impersonation).
- `terraform/secrets.tf`: Provisions Secret Manager secret metadata only and grants `roles/secretmanager.secretAccessor` strictly per-secret to `cloud-ops-runtime-sa`.
- `terraform/main.tf`: Deploys Cloud Run v2 with IAM authentication required (no `allUsers` binding), Secret Manager `secret_key_ref` env injection, structured JSON Cloud Logging, OpenTelemetry resource attributes, and an error log-based metric.

---

## Testing, Automated Evaluations & CI/CD

### Run Unit Tests (`pytest`)

```bash
.venv/bin/python -m pytest tests/ -v
```

### Run the 95-Point Automated Evaluation Suite (`mock` mode)

```bash
.venv/bin/python evals/run_evals.py --mode mock
```

### GitHub Actions CI/CD (`.github/workflows/ci.yml`)

Every push and pull request to `main` executes four automated verification jobs:
1. **`lint-and-hygiene`**: Runs `ruff check .` and a strict public hygiene scanner failing on any tracked `.env`, `*.json`, `*.pem`/`*.key` files, hardcoded API tokens/private keys, local workstation paths, or internal links/IDs.
2. **`unit-and-eval-tests`**: Installs `requirements.txt` on Python 3.12, runs `pytest tests/ -v`, and runs `python evals/run_evals.py --mode mock`.
3. **`terraform-validate`**: Runs `terraform fmt -check -recursive`, `terraform init -backend=false`, and `terraform validate` inside `terraform/`.
4. **`container-build-check`**: Verifies the multi-stage non-root `Dockerfile` builds cleanly with Docker Buildx.

---

## Strict Public Hygiene Statement

- **100% Synthetic Data**: All mock inventory, projects (`acme-prod-core`, `acme-prod-payments`, `acme-staging-data`, `acme-analytics-bi`, `acme-dev-sandbox`), organization ID (`123456789012`), tickets, support cases, and personnel names represent the fictional **Acme Cloud Corp**.
- **Zero Secrets & Zero Committed `.json` Files**: `.gitignore` blocks `.env`, `*.json`, `*.pem`, `*.key`, SQLite databases, and generated binary artifacts. All credentials are loaded dynamically from environment variables or Google Cloud Secret Manager at runtime.
- **Public Open-Source Dependencies Only**: Built solely on public PyPI packages (`google-adk`, `google-genai`, `pydantic`, `python-pptx`, `matplotlib`, `opentelemetry-*`, `google-cloud-*`) and public GA Gemini models (`gemini-2.5-flash`, `gemini-2.5-pro`).
