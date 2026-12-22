"""Context compaction configuration and deterministic event summarization utility."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from google.adk.apps.app import EventsCompactionConfig

from agent.config import settings
from agent.observability.pii_scrubber import scrub_pii

_FACT_PATTERN = re.compile(
    r"\b(?:acme-[a-z0-9\-]+|SH-\d{4}-\d{4}-\d{2}|OPS-\d{4}|CASE-\d{6}|OPT-\d{3}|MNT-\d{4}-\d{4}|roles/[a-zA-Z0-9._]+)\b"
)


def build_compaction_config(
    compaction_interval: int | None = None,
    overlap_size: int | None = None,
) -> EventsCompactionConfig:
    """Create the Google ADK ``EventsCompactionConfig`` for sliding-window compaction.

    Args:
        compaction_interval: Number of user-agent invocations between compaction runs.
            Defaults to ``settings.compaction_interval`` (6).
        overlap_size: Number of overlapping recent events retained across boundaries.
            Defaults to ``settings.compaction_overlap_size`` (2).

    Returns:
        Configured :class:`EventsCompactionConfig` ready for ``App(...)``.
    """
    interval = compaction_interval if compaction_interval is not None else settings.compaction_interval
    overlap = overlap_size if overlap_size is not None else settings.compaction_overlap_size
    if interval < 1:
        raise ValueError("compaction_interval must be >= 1")
    if overlap < 0 or overlap >= interval:
        raise ValueError("overlap_size must satisfy 0 <= overlap_size < compaction_interval")
    return EventsCompactionConfig(
        compaction_interval=interval,
        overlap_size=overlap,
    )


def _normalize_event(event: Any) -> dict[str, Any]:
    """Normalize an ADK Event or dict into a compact dictionary representation."""
    if isinstance(event, dict):
        author = str(event.get("author") or event.get("role") or "unknown")
        text = str(event.get("text") or event.get("content") or "")
        tools = list(event.get("tools", []))
        return {
            "author": author,
            "text": scrub_pii(text),
            "tools": tools,
        }

    author = str(getattr(event, "author", "unknown") or "unknown")
    content = getattr(event, "content", None)
    text_parts: list[str] = []
    tools: list[str] = []
    if content is not None and getattr(content, "parts", None):
        for part in content.parts:
            if getattr(part, "text", None):
                text_parts.append(str(part.text))
            func_call = getattr(part, "function_call", None)
            if func_call and getattr(func_call, "name", None):
                tools.append(str(func_call.name))
    return {
        "author": author,
        "text": scrub_pii(" ".join(text_parts).strip()),
        "tools": tools,
    }


def compact_conversation_events(
    events: Sequence[Any],
    max_events: int = 12,
    overlap: int = 2,
) -> list[dict[str, Any]]:
    """Deterministically compact older conversation events while preserving operational facts.

    When ``len(events) <= max_events``, all events are returned in normalized,
    PII-scrubbed form. When ``len(events) > max_events``, older turns are folded
    into a single ``compacted_summary`` record capturing key GCP identifiers
    (project IDs, incident IDs, tickets, IAM roles, tools invoked) alongside the
    most recent turns with ``overlap`` continuity.

    Args:
        events: Chronological sequence of ADK ``Event`` objects or event dicts.
        max_events: Maximum number of entries in the returned list (must be >= 3).
        overlap: Number of boundary events echoed in the summary context for continuity.

    Returns:
        Compacted list of PII-scrubbed event dictionaries.
    """
    if max_events < 3:
        raise ValueError("max_events must be >= 3")
    if overlap < 0:
        raise ValueError("overlap must be >= 0")

    normalized = [_normalize_event(ev) for ev in events]
    if len(normalized) <= max_events:
        return normalized

    retain_count = max_events - 1
    split_idx = len(normalized) - retain_count
    older_events = normalized[:split_idx]
    recent_events = normalized[split_idx:]

    # Include overlap window when extracting preserved operational facts.
    summary_scope = older_events + recent_events[: min(overlap, len(recent_events))]

    preserved_entities: list[str] = []
    tools_used: list[str] = []
    snippets: list[str] = []

    for item in summary_scope:
        for match in _FACT_PATTERN.findall(item["text"]):
            if match not in preserved_entities:
                preserved_entities.append(match)
        for tool_name in item.get("tools", []):
            if tool_name not in tools_used:
                tools_used.append(tool_name)
        if item["text"] and len(snippets) < 4:
            snippet = item["text"][:140].replace("\n", " ").strip()
            snippets.append(f"{item['author']}: {snippet}")

    summary_parts = [
        f"Compacted {len(older_events)} earlier conversation turns (overlap={overlap})."
    ]
    if preserved_entities:
        summary_parts.append(
            "Key operational entities: " + ", ".join(preserved_entities[:15]) + "."
        )
    if tools_used:
        summary_parts.append("Tools invoked earlier: " + ", ".join(tools_used) + ".")
    if snippets:
        summary_parts.append("Highlights: " + " | ".join(snippets))

    summary_event: dict[str, Any] = {
        "author": "system_compactor",
        "compacted": True,
        "compacted_event_count": len(older_events),
        "overlap_size": overlap,
        "preserved_entities": preserved_entities,
        "tools": tools_used,
        "text": scrub_pii(" ".join(summary_parts)),
    }
    return [summary_event, *recent_events]
