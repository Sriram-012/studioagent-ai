"""Tool selection: choose primary and fallback tools for a task."""
from __future__ import annotations

from ..providers.base import TOOLS, ToolSpec, calculate_cost

TIER_ORDER = {
    "fast": ("fast", "balanced", "quality"),
    "balanced": ("balanced", "fast", "quality"),
    "quality": ("quality", "balanced", "fast"),
}


def rank_tools(task: str, quality_mode: str, configured: set[str], max_cost: float,
               megapixels: float = 1.0) -> list[ToolSpec]:
    """Return eligible tools ordered by preference for the requested quality mode."""
    order = TIER_ORDER[quality_mode]
    eligible = [
        t for t in TOOLS
        if task in t.tasks and t.provider in configured and calculate_cost(t, megapixels) <= max_cost
    ]
    # For editing tasks prefer a purpose-built tool over a generalist at equal tier.
    return sorted(eligible, key=lambda t: (order.index(t.tier), len(t.tasks), calculate_cost(t, megapixels)))


def select_primary_and_fallback(ranked: list[ToolSpec]) -> tuple[ToolSpec | None, ToolSpec | None]:
    if not ranked:
        return None, None
    primary = ranked[0]
    fallback = next((t for t in ranked[1:] if t.provider != primary.provider), None)
    return primary, fallback
