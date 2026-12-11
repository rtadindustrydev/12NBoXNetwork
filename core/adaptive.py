from __future__ import annotations

import math
from dataclasses import dataclass

from core.memory import SharedMemory
from core.registry import BoxRegistry


@dataclass(frozen=True)
class RouteCandidate:
    box_id: str
    capability: str
    score: float
    health: float
    reliability: float
    workload: float
    resource_load: float


class AdaptiveRouter:
    """Choose currently healthy providers using measured outcomes and live load."""

    def __init__(
        self,
        registry: BoxRegistry,
        memory: SharedMemory,
        *,
        weights: dict[str, float] | None = None,
    ) -> None:
        self.registry = registry
        self.memory = memory
        self.weights = (
            {
                "health": 0.30,
                "reliability": 0.35,
                "readiness": 0.15,
                "workload": 0.20,
            }
            if weights is None
            else dict(weights)
        )
        if set(self.weights) != {"health", "reliability", "readiness", "workload"}:
            raise ValueError("routing weights must define health/reliability/readiness/workload")
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
            for value in self.weights.values()
        ) or abs(sum(self.weights.values()) - 1) > 1e-9:
            raise ValueError("routing weights must be non-negative and sum to 1")

    def candidates(self, capability: str, *, exclude: set[str] | None = None) -> list[RouteCandidate]:
        excluded = exclude or set()
        history = self.memory.history("episodic", limit=500)
        candidates: list[RouteCandidate] = []
        for box in self.registry.all():
            if (
                capability not in box.capabilities
                or box.box_id in excluded
                or box.status not in {"ready", "degraded"}
                or not math.isfinite(box.health)
                or box.health < 0.5
            ):
                continue
            outcomes = [
                item["data"]
                for item in history
                if item["data"].get("kind") == "step_execution"
                and item["data"].get("box_id") == box.box_id
                and item["data"].get("capability") == capability
                and isinstance(item["data"].get("succeeded"), bool)
            ]
            successes = sum(item["succeeded"] for item in outcomes)
            reliability = (successes + 1) / (len(outcomes) + 2)
            cpu = min(100.0, max(0.0, box.resource_usage.get("cpu_percent", 0.0)))
            ram = min(100.0, max(0.0, box.resource_usage.get("ram_percent", 0.0)))
            workload = (cpu + ram) / 200.0
            readiness = 1.0 if box.status == "ready" else 0.5
            score = (
                self.weights["health"] * box.health
                + self.weights["reliability"] * reliability
                + self.weights["readiness"] * readiness
                + self.weights["workload"] * (1.0 - workload)
            )
            candidates.append(
                RouteCandidate(
                    box_id=box.box_id,
                    capability=capability,
                    score=round(score, 6),
                    health=box.health,
                    reliability=round(reliability, 6),
                    workload=round(workload, 6),
                    resource_load=round(max(cpu, ram) / 100.0, 6),
                )
            )
        return sorted(candidates, key=lambda candidate: (-candidate.score, candidate.box_id))
