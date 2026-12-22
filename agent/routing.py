"""Tiered public GA Gemini model routing for cost- and latency-aware orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from agent.config import FAST_MODEL, PRO_MODEL, settings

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
        "gemini-2.5-flash",
        "gemini-2.5-pro",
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


@dataclass(frozen=True)
class ModelRouter:
    """Explicit tiered router selecting between fast Flash and executive Pro GA models.

    - ``fast_model`` (``gemini-2.5-flash``): high-throughput scanning, daily data
      collection, health triage, and structured artifact invocation.
    - ``pro_model`` (``gemini-2.5-pro``): root coordinator orchestration, FinOps
      trade-off reasoning, and executive monthly narrative synthesis.
    """

    fast_model: str = settings.fast_model or FAST_MODEL
    pro_model: str = settings.pro_model or PRO_MODEL

    def __post_init__(self) -> None:
        if self.fast_model not in ALLOWED_PUBLIC_GA_MODELS:
            raise ValueError(
                f"Unsupported fast_model '{self.fast_model}'. "
                f"Allowed public GA models: {sorted(ALLOWED_PUBLIC_GA_MODELS)}"
            )
        if self.pro_model not in ALLOWED_PUBLIC_GA_MODELS:
            raise ValueError(
                f"Unsupported pro_model '{self.pro_model}'. "
                f"Allowed public GA models: {sorted(ALLOWED_PUBLIC_GA_MODELS)}"
            )

    def select_model(self, task_complexity: str = "fast") -> str:
        """Select the optimal public GA Gemini model for the given task tier.

        Args:
            task_complexity: Logical complexity or workflow stage name
                (e.g., ``"fast"``, ``"scanning"``, ``"triage"``, ``"complex"``,
                ``"executive"``, ``"orchestration"``, ``"monthly_synthesis"``).

        Returns:
            Model identifier string (``gemini-2.5-flash`` or ``gemini-2.5-pro``).
        """
        normalized = (task_complexity or "fast").strip().lower()
        if normalized in _PRO_TASKS:
            return self.pro_model
        return self.fast_model


model_router = ModelRouter()


def select_model(task_complexity: str = "fast") -> str:
    """Module-level convenience wrapper around :meth:`ModelRouter.select_model`."""
    return model_router.select_model(task_complexity)
