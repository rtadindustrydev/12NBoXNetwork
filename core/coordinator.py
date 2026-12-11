from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from .registry import BoxRegistry
from .resources import ResourceMonitor


@dataclass(frozen=True)
class Goal:
    capability: str
    payload: dict[str, object]
    estimated_ram_bytes: int = 0
    estimated_cpu_percent: float = 0.0
    goal_id: str = ""

    def __post_init__(self) -> None:
        if not self.goal_id:
            object.__setattr__(self, "goal_id", str(uuid4()))
        if not self.capability:
            raise ValueError("goal requires a capability")


class RuntimeCoordinator:
    def __init__(self, registry: BoxRegistry, monitor: ResourceMonitor) -> None:
        self.registry = registry
        self.monitor = monitor

    def assign(self, goal: Goal):
        box = self.registry.route(goal.capability)
        self.monitor.reserve(
            goal.goal_id, goal.estimated_cpu_percent, goal.estimated_ram_bytes
        )
        return box

    def complete(self, goal_id: str) -> None:
        self.monitor.release(goal_id)


class ExternalActionPermission:
    @staticmethod
    def require_approval(action: str, *, approved: bool) -> None:
        if not action.strip():
            raise ValueError("action description is required")
        if not approved:
            raise PermissionError(f"explicit user approval required for external action: {action}")
