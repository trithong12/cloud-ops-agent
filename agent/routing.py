"""Tiered Gemini 4 model routing for cost- and latency-aware orchestration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Literal

from agent.config import FAST_MODEL, PRO_MODEL

TaskComplexity = Literal[
    "fast",
    "standard",
    "scanning",
    "collection",
    "triage",
    "complex",
    "executive",
    "orchestration",
    "finops_strategy",
    "monthly_synthesis",
]

ALLOWED_PUBLIC_GA_MODELS: frozenset[str] = frozenset(
    {
        "gemini-4-hydrogen",
        "gemini-4-neon",
        "gemini-4-carbon",
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
    }
)

_PRO_TASKS: frozenset[str] = frozenset(
    {
        "complex",
        "executive",
        "orchestration",
        "finops_strategy",
        "monthly_synthesis",
    }
)


def _default_fast_model() -> str:
    return os.environ.get("FAST_MODEL", FAST_MODEL).strip() or "gemini-4-hydrogen"


def _default_pro_model() -> str:
    return os.environ.get("PRO_MODEL", PRO_MODEL).strip() or "gemini-4-neon"


@dataclass(frozen=True)
class ModelRouter:
    """Explicit tiered router selecting between fast Hydrogen and executive Neon Gemini 4 models.

    - ``fast_model`` (``gemini-4-hydrogen``): high-throughput scanning, daily data
      collection, health triage, and structured artifact invocation.
    - ``pro_model`` (``gemini-4-neon``): root coordinator orchestration, FinOps
      trade-off reasoning, and executive monthly narrative synthesis.
    """

    fast_model: str = field(default_factory=_default_fast_model)
    pro_model: str = field(default_factory=_default_pro_model)

    def __post_init__(self) -> None:
        if self.fast_model not in ALLOWED_PUBLIC_GA_MODELS:
            raise ValueError(
                f"Unsupported fast_model '{self.fast_model}'. "
                f"Allowed Gemini models: {sorted(ALLOWED_PUBLIC_GA_MODELS)}"
            )
        if self.pro_model not in ALLOWED_PUBLIC_GA_MODELS:
            raise ValueError(
                f"Unsupported pro_model '{self.pro_model}'. "
                f"Allowed Gemini models: {sorted(ALLOWED_PUBLIC_GA_MODELS)}"
            )

    def select_model(self, task_complexity: str = "fast") -> str:
        """Select the optimal Gemini model for the given task tier.

        Args:
            task_complexity: Logical complexity or workflow stage name
                (e.g., ``"fast"``, ``"scanning"``, ``"triage"``, ``"complex"``,
                ``"executive"``, ``"orchestration"``, ``"monthly_synthesis"``).

        Returns:
            Model identifier string (defaults to ``gemini-4-hydrogen`` or ``gemini-4-neon``).
        """
        normalized = (task_complexity or "fast").strip().lower()
        if normalized in _PRO_TASKS:
            return self.pro_model
        return self.fast_model


model_router = ModelRouter()


def select_model(task_complexity: str = "fast") -> str:
    """Module-level convenience wrapper around :meth:`ModelRouter.select_model`."""
    return model_router.select_model(task_complexity)
