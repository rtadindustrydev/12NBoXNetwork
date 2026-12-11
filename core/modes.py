from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .resources import EnvironmentSnapshot, ResourceBudget


class ResourceMode(str, Enum):
    LIGHT = "LIGHT"
    BALANCED = "BALANCED"
    FULL = "FULL"


@dataclass(frozen=True)
class ModeProfile:
    mode: ResourceMode
    budget: ResourceBudget
    context_limit: int


_MODE_LIMITS = {
    ResourceMode.LIGHT: (25.0, 64 * 1024 * 1024, 1, 3),
    ResourceMode.BALANCED: (50.0, 256 * 1024 * 1024, 2, 8),
    ResourceMode.FULL: (80.0, 512 * 1024 * 1024, 4, 16),
}


def select_mode(
    requested: str,
    environment: EnvironmentSnapshot,
    configured_budget: ResourceBudget,
) -> ModeProfile:
    try:
        mode = ResourceMode(requested.upper())
    except (AttributeError, ValueError) as error:
        raise ValueError("resource_mode must be LIGHT, BALANCED, or FULL") from error
    available_ram = environment.available_ram_bytes
    if available_ram is not None:
        if available_ram < 384 * 1024 * 1024:
            mode = ResourceMode.LIGHT
        elif available_ram <= 1536 * 1024 * 1024 and mode is ResourceMode.FULL:
            mode = ResourceMode.BALANCED
    cpu, ram, active, context = _MODE_LIMITS[mode]
    return ModeProfile(
        mode=mode,
        budget=ResourceBudget(
            max_cpu_percent=min(cpu, configured_budget.max_cpu_percent),
            max_ram_bytes=min(ram, configured_budget.max_ram_bytes),
            max_active_components=min(active, configured_budget.max_active_components),
        ),
        context_limit=context,
    )
