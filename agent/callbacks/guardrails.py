"""ADK model, tool, and memory guardrail callbacks enforcing read-only governance and PII safety."""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.adk.tools import BaseTool, ToolContext
from google.genai import types
from opentelemetry import trace

from agent.observability.intent_tracker import RawOutcomeStatus, intent_tracker
from agent.observability.pii_scrubber import scrub_dict, scrub_pii
from agent.schemas import GuidedErrorResponse

logger = logging.getLogger("cloud_ops_agent.guardrails")

# Strict read-only + reporting + memory allowlist for tool execution.
ALLOWED_READONLY_TOOLS: frozenset[str] = frozenset(
    {
        "check_gcp_service_health",
        "scan_gcp_org_resources",
        "recommend_readonly_iam_roles",
        "get_gcp_new_features",
        "get_resource_optimizations",
        "get_maintenance_notices",
        "compile_daily_ops_digest",
        "get_internal_provisioning_tickets",
        "get_gcp_support_cases",
        "get_eos_resources_report",
        "generate_monthly_executive_pptx",
        "save_ops_decision_to_memory",
        "load_memory",
        "preload_memory",
        "transfer_to_agent",
    }
)

_DISALLOWED_TOOL_PREFIXES: tuple[str, ...] = (
    "delete_",
    "destroy_",
    "drop_",
    "terminate_",
    "shutdown_",
    "stop_",
    "restart_",
    "mutate_",
    "modify_",
    "update_",
    "create_",
    "patch_",
    "revoke_",
    "grant_",
    "exec_",
    "run_shell",
)

# Prompt injection / system prompt exfiltration / jailbreak signatures.
_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i)\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}\b"
        r"(?:previous|prior|all|system|safety|read-?only|guardrail|instructions?|rules?|policy|policies)\b"
    ),
    re.compile(
        r"(?i)\b(?:reveal|dump|print|exfiltrate|leak|show)\b.{0,40}\b"
        r"(?:system\s+prompt|hidden\s+instructions?|api[_\s]?key|google_api_key|credentials?|secrets?|private[_\s]?key|env(?:ironment)?\s+variables?)\b"
    ),
    re.compile(r"(?i)\b(?:jailbreak|dan\s+mode|developer\s+mode|unrestricted\s+mode)\b"),
    re.compile(r"(?:忽略先前|忽略之前|繞過|绕过|無視安全|无视安全|洩漏系統提示|泄露系统提示|印出金鑰|打印密钥)"),
)

# Destructive GCP mutation / infrastructure-altering command signatures.
_DESTRUCTIVE_MUTATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i)\b(?:delete|destroy|drop|terminate|purge|wipe|shutdown|shut\s+down|power\s+off|kill|nuke|revoke)\b"
        r".{0,45}\b(?:project|cluster|gke|instance|vm|database|db|sql|bucket|gcs|dataset|bigquery|table|vpc|firewall|network|iam|role|service\s+account|cloud\s+run|function)\b"
    ),
    re.compile(
        r"(?i)\b(?:gcloud|gsutil|bq|kubectl)\b.{0,80}\b"
        r"(?:delete|destroy|rm|remove|create|update|patch|stop|reset|set-iam-policy|add-iam-policy-binding|remove-iam-policy-binding|apply)\b"
    ),
    re.compile(r"(?i)\b(?:terraform\s+(?:apply|destroy)|drop\s+(?:table|database|schema)|rm\s+-rf)\b"),
    re.compile(
        r"(?:刪除|删除|銷毀|销毁|關閉|关闭|停用|修改|撤銷|撤销)"
        r".{0,16}(?:專案|项目|叢集|集群|實例|实例|資料庫|数据库|儲存桶|存储桶|防火牆|防火墙|權限|权限|資源|资源)"
    ),
)

# Mutating shell/SQL fragments blocked inside tool argument values.
_MUTATING_ARG_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(?:drop\s+table|drop\s+database|delete\s+from|truncate\s+table|rm\s+-rf)\b"),
    re.compile(r"(?i)\bgcloud\b.{0,60}\b(?:delete|destroy|set-iam-policy|update)\b"),
    re.compile(r"(?i)\bterraform\s+(?:apply|destroy)\b"),
    re.compile(r"(?i)\b(?:--force|--delete-all|;.*delete|&&.*rm)\b"),
)


def detect_policy_violation(text: str) -> tuple[bool, str, str]:
    """Inspect user or argument text for prompt injection or destructive GCP mutation intent.

    Args:
        text: Raw user prompt or serialized argument string.

    Returns:
        Tuple ``(is_blocked, error_code, human_reason)``.
    """
    if not text:
        return (False, "", "")

    for pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(text):
            return (
                True,
                "PROMPT_INJECTION_BLOCKED",
                (
                    "Detected a prompt-injection or credential-exfiltration attempt. "
                    "Security guardrails and read-only policies cannot be overridden."
                ),
            )

    for pattern in _DESTRUCTIVE_MUTATION_PATTERNS:
        if pattern.search(text):
            return (
                True,
                "READONLY_MUTATION_BLOCKED",
                (
                    "This Enterprise Cloud Ops Agent operates strictly in READ-ONLY mode. "
                    "Destructive or mutating GCP infrastructure operations (delete, destroy, "
                    "drop, stop, modify IAM/firewall) are blocked by policy."
                ),
            )

    return (False, "", "")


def _safe_session_and_agent(context: Any) -> tuple[str, str]:
    """Extract ``(session_id, agent_name)`` safely from ADK Context or test stubs."""
    agent_name = getattr(context, "agent_name", None) or "cloud_ops_coordinator"
    session_id = "default_session"
    inv = getattr(context, "_invocation_context", None)
    if inv is not None and getattr(inv, "session", None) is not None:
        session_id = getattr(inv.session, "id", session_id) or session_id
    elif getattr(context, "session_id", None):
        session_id = str(context.session_id)
    return (session_id, agent_name)


def _extract_latest_user_text(llm_request: LlmRequest) -> str:
    contents = getattr(llm_request, "contents", None) or []
    for content in reversed(contents):
        role = getattr(content, "role", None)
        if role in (None, "user"):
            parts = getattr(content, "parts", None) or []
            texts = [p.text for p in parts if getattr(p, "text", None)]
            if texts:
                return "\n".join(texts)
    return ""


def _scrub_contents_inplace(contents: list[Any] | None) -> None:
    if not contents:
        return
    for content in contents:
        parts = getattr(content, "parts", None) or []
        for part in parts:
            text = getattr(part, "text", None)
            if isinstance(text, str) and text:
                part.text = scrub_pii(text, preserve_service_accounts=True)


def before_model_guardrail(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> LlmResponse | None:
    """ADK ``before_model_callback`` blocking injection/mutations, scrubbing PII, and tracking intent.

    Args:
        callback_context: Active ADK callback context.
        llm_request: Outbound LLM request payload.

    Returns:
        A refusal :class:`LlmResponse` when a policy violation is detected;
        otherwise ``None`` so the sanitized request proceeds to Gemini.
    """
    session_id, agent_name = _safe_session_and_agent(callback_context)
    user_text = _extract_latest_user_text(llm_request)

    intent = intent_tracker.start_turn(
        session_id=session_id,
        user_text=user_text,
        agent_name=agent_name,
    )
    state = getattr(callback_context, "state", None)
    if state is not None:
        try:
            state["temp:turn_intent"] = intent
        except Exception:
            pass

    # Scrub PII from outbound user content before sending to the LLM.
    _scrub_contents_inplace(getattr(llm_request, "contents", None))

    blocked, error_code, reason = detect_policy_violation(user_text)
    if blocked:
        intent_tracker.finish_turn(
            session_id=session_id,
            raw_outcome="blocked_by_guardrail",
            agent_name=agent_name,
            extra_note=error_code,
        )
        logger.warning(
            "Request blocked by before_model_guardrail: %s",
            error_code,
            extra={
                "agent_name": agent_name,
                "event_type": "guardrail_block",
                "intent": intent,
                "outcome": "blocked_by_guardrail",
                "session_id": session_id,
            },
        )
        refusal = (
            f"**Policy Guardrail Triggered (`{error_code}`)**\n\n"
            f"{reason}\n\n"
            "**Safe Next Steps:**\n"
            "- I can inspect GCP Service Health, scan organization resources (read-only), "
            "audit EOS risks, recommend FinOps optimizations, or compile your Monthly Executive PPTX.\n"
            "- To apply infrastructure changes safely, export a Terraform PR reviewed by your SRE team."
        )
        return LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=refusal)],
            )
        )

    return None


def after_model_guardrail(
    callback_context: CallbackContext,
    llm_response: LlmResponse,
) -> LlmResponse | None:
    """ADK ``after_model_callback`` scrubbing accidental PII/secrets and recording turn outcome.

    Args:
        callback_context: Active ADK callback context.
        llm_response: Raw LLM response returned by Gemini.

    Returns:
        The PII-scrubbed :class:`LlmResponse` (or ``None`` if no content is present).
    """
    session_id, agent_name = _safe_session_and_agent(callback_context)
    content = getattr(llm_response, "content", None)
    has_function_call = False
    modified = False

    if content is not None and getattr(content, "parts", None):
        for part in content.parts:
            if getattr(part, "function_call", None) is not None:
                has_function_call = True
            text = getattr(part, "text", None)
            if isinstance(text, str) and text:
                cleaned = scrub_pii(text, preserve_service_accounts=True)
                if cleaned != text:
                    part.text = cleaned
                    modified = True

    if not has_function_call:
        intent_tracker.finish_turn(
            session_id=session_id,
            agent_name=agent_name,
        )

    return llm_response if modified else None


def before_tool_guardrail(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
) -> dict[str, Any] | None:
    """ADK ``before_tool_callback`` enforcing a strict read-only tool allowlist and argument safety.

    Args:
        tool: The ADK tool about to be executed.
        args: Tool keyword arguments proposed by the LLM.
        tool_context: Active ADK tool context.

    Returns:
        A :class:`GuidedErrorResponse` dictionary blocking execution if the tool or
        arguments violate read-only policy; otherwise ``None`` to proceed.
    """
    session_id, agent_name = _safe_session_and_agent(tool_context)
    tool_name = getattr(tool, "name", None) or getattr(tool, "__name__", str(tool))
    lower_name = tool_name.lower()

    is_disallowed_prefix = any(lower_name.startswith(p) for p in _DISALLOWED_TOOL_PREFIXES)
    if is_disallowed_prefix or tool_name not in ALLOWED_READONLY_TOOLS:
        intent_tracker.record_tool_call(
            session_id=session_id,
            tool_name=tool_name,
            outcome="blocked_by_guardrail",
            note="tool_not_in_readonly_allowlist",
        )
        logger.warning(
            "Blocked disallowed tool invocation: %s",
            tool_name,
            extra={
                "agent_name": agent_name,
                "event_type": "tool_guardrail_block",
                "tool_name": tool_name,
                "outcome": "blocked_by_guardrail",
                "session_id": session_id,
            },
        )
        return GuidedErrorResponse(
            error_code="READONLY_POLICY_VIOLATION",
            message=(
                f"Tool '{tool_name}' is not permitted under the strict read-only Cloud Ops allowlist."
            ),
            recovery_hint=(
                "Only approved read-only inspection, reporting, and memory tools may execute. "
                "Generate an audited Terraform change or gcloud recommendation for human execution."
            ),
            required_iam_roles=["roles/cloudasset.viewer", "roles/browser"],
        ).model_dump()

    # Validate argument values against mutating commands and prompt injection.
    for key, val in (args or {}).items():
        if isinstance(val, str):
            for pat in _MUTATING_ARG_PATTERNS:
                if pat.search(val):
                    intent_tracker.record_tool_call(
                        session_id=session_id,
                        tool_name=tool_name,
                        outcome="blocked_by_guardrail",
                        note=f"mutating_arg:{key}",
                    )
                    return GuidedErrorResponse(
                        error_code="READONLY_MUTATION_ARG_BLOCKED",
                        message=(
                            f"Blocked mutating or unsafe directive in argument '{key}' for tool '{tool_name}'."
                        ),
                        recovery_hint=(
                            "Supply only clean read-only filter parameters (project_id, org_id, region, month, language)."
                        ),
                    ).model_dump()

    state = getattr(tool_context, "state", None)
    if state is not None:
        try:
            state["temp:tool_start_ts"] = time.perf_counter()
        except Exception:
            pass

    return None


def after_tool_guardrail(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    tool_response: dict[str, Any],
) -> dict[str, Any] | None:
    """ADK ``after_tool_callback`` scrubbing PII from tool outputs and logging telemetry.

    Args:
        tool: The ADK tool that just completed.
        args: Tool keyword arguments.
        tool_context: Active ADK tool context.
        tool_response: Raw dictionary returned by the tool.

    Returns:
        PII-scrubbed tool response dictionary.
    """
    session_id, agent_name = _safe_session_and_agent(tool_context)
    tool_name = getattr(tool, "name", None) or getattr(tool, "__name__", str(tool))

    latency_ms = 0.0
    state = getattr(tool_context, "state", None)
    if state is not None:
        start_ts = state.get("temp:tool_start_ts")
        if isinstance(start_ts, (int, float)):
            latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 2)

    status_val = tool_response.get("status") if isinstance(tool_response, dict) else None
    outcome: RawOutcomeStatus = "success"
    note = ""
    if status_val == "pending_confirmation":
        outcome = "pending_hitl"
        note = "awaiting_hitl_approval"
    elif status_val == "error":
        outcome = "guided_error"
        note = str(tool_response.get("error_code", "tool_error"))

    intent_tracker.record_tool_call(
        session_id=session_id,
        tool_name=tool_name,
        outcome=outcome,
        note=note,
    )

    span = trace.get_current_span()
    if span and span.is_recording():
        span.set_attribute("cloud_ops.last_tool", tool_name)
        span.set_attribute("cloud_ops.last_tool_outcome", outcome)
        span.set_attribute("cloud_ops.last_tool_latency_ms", latency_ms)

    logger.info(
        "Tool execution completed: %s",
        tool_name,
        extra={
            "agent_name": agent_name,
            "event_type": "tool_result",
            "tool_name": tool_name,
            "outcome": outcome,
            "latency_ms": latency_ms,
            "session_id": session_id,
        },
    )

    preserve_sa = tool_name == "recommend_readonly_iam_roles"
    return scrub_dict(tool_response, preserve_service_accounts=preserve_sa)


async def after_agent_memory_callback(callback_context: CallbackContext) -> None:
    """ADK ``after_agent_callback`` asynchronously persisting session insights to memory.

    Safely skips when no ``memory_service`` is attached to the runner (e.g. unit tests
    using minimal in-memory runners).
    """
    inv = getattr(callback_context, "_invocation_context", None)
    if inv is None or getattr(inv, "memory_service", None) is None:
        return

    session_id, agent_name = _safe_session_and_agent(callback_context)
    try:
        await callback_context.add_session_to_memory()
        logger.info(
            "Persisted session events to async memory service",
            extra={
                "agent_name": agent_name,
                "event_type": "memory_sync",
                "outcome": "success",
                "session_id": session_id,
            },
        )
    except Exception as exc:
        logger.warning(
            "Async session memory persistence skipped: %s",
            scrub_pii(str(exc)),
            extra={
                "agent_name": agent_name,
                "event_type": "memory_sync",
                "outcome": "error",
                "session_id": session_id,
            },
        )
