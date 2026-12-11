from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from core.adaptive import AdaptiveRouter
from core.orchestration import CognitiveStep
from core.resources import ResourceMonitor


@dataclass(frozen=True)
class PlanScore:
    capability_coverage: float
    expected_reliability: float
    resource_fit: float
    deadline_fit: float
    total: float


@dataclass(frozen=True)
class Plan:
    plan_id: str
    steps: tuple[CognitiveStep, ...]
    score: PlanScore
    rationale: tuple[str, ...]
    blocked_steps: dict[str, str]


class AdaptivePlanningEngine:
    """Generate bounded topological plans and explain selected trade-offs."""

    def __init__(
        self,
        router: AdaptiveRouter,
        monitor: ResourceMonitor,
        *,
        max_plans: int = 3,
        estimated_step_latency_ms: float = 25.0,
        score_weights: dict[str, float] | None = None,
    ) -> None:
        if not 1 <= max_plans <= 8 or estimated_step_latency_ms <= 0:
            raise ValueError("planning limits must be positive and bounded")
        self.router = router
        self.monitor = monitor
        self.max_plans = max_plans
        self.estimated_step_latency_ms = estimated_step_latency_ms
        self.set_score_weights(
            score_weights
            or {"coverage": 0.30, "reliability": 0.35, "resources": 0.20, "deadline": 0.15}
        )

    def set_score_weights(self, weights: dict[str, float]) -> None:
        if set(weights) != {"coverage", "reliability", "resources", "deadline"}:
            raise ValueError("planning weights must define coverage/reliability/resources/deadline")
        if any(value < 0 for value in weights.values()) or abs(sum(weights.values()) - 1) > 1e-9:
            raise ValueError("planning weights must be non-negative and sum to 1")
        self.score_weights = dict(weights)

    def generate(
        self,
        steps: tuple[CognitiveStep, ...],
        *,
        deadline_seconds: float,
        estimated_cpu_percent: float,
        estimated_ram_bytes: int,
        exclude_boxes: set[str] | None = None,
    ) -> tuple[Plan, ...]:
        if not steps:
            raise ValueError("at least one task step is required")
        by_id = {step.step_id: step for step in steps}
        if len(by_id) != len(steps):
            raise ValueError("step ids must be unique")
        if any(set(step.requires) - by_id.keys() for step in steps):
            raise ValueError("plan references an unknown dependency")
        strategies: tuple[Callable[[CognitiveStep], tuple[float, ...]], ...] = (
            lambda step: (-step.priority,),
            lambda step: (
                -self._best_reliability(step.capability, exclude_boxes),
                -step.priority,
            ),
            lambda step: (
                self._best_workload(step.capability, exclude_boxes),
                -step.priority,
            ),
        )
        candidates: list[Plan] = []
        seen: set[tuple[str, ...]] = set()
        for index, key in enumerate(strategies[: self.max_plans]):
            ordered = self._topological_order(steps, key)
            ids = tuple(step.step_id for step in ordered)
            if ids in seen:
                continue
            seen.add(ids)
            blocked = self._blocked_steps(ordered, exclude_boxes)
            if blocked:
                continue
            if not self.monitor.allow_activation(0, estimated_ram_bytes, estimated_cpu_percent):
                blocked = {step.step_id: "resource_budget_exceeded" for step in ordered}
                continue
            estimated_latency = self.estimated_step_latency_ms * len(ordered) / 1000
            if deadline_seconds < estimated_latency:
                blocked = {step.step_id: "deadline_infeasible" for step in ordered}
                continue
            reliability = sum(
                self._best_reliability(step.capability, exclude_boxes)
                for step in ordered
            ) / len(ordered)
            resource_fit = sum(
                max(0.0, 1.0 - self._best_workload(step.capability, exclude_boxes))
                for step in ordered
            ) / len(ordered)
            deadline_fit = min(1.0, deadline_seconds / estimated_latency)
            coverage = 1.0
            total = round(
                self.score_weights["coverage"] * coverage
                + self.score_weights["reliability"] * reliability
                + self.score_weights["resources"] * resource_fit
                + self.score_weights["deadline"] * deadline_fit,
                6,
            )
            candidates.append(
                Plan(
                    plan_id=f"plan-{index + 1}",
                    steps=tuple(ordered),
                    score=PlanScore(
                        capability_coverage=coverage,
                        expected_reliability=round(reliability, 6),
                        resource_fit=round(resource_fit, 6),
                        deadline_fit=round(deadline_fit, 6),
                        total=total,
                    ),
                    rationale=(
                        "All steps have an eligible capability provider.",
                        "Dependencies are topologically ordered.",
                        f"Expected latency estimate: {estimated_latency:.3f}s.",
                        f"Selection weights: {self.score_weights}.",
                    ),
                    blocked_steps={},
                )
            )
        if not candidates:
            reasons = self._blocked_steps(steps, exclude_boxes)
            if not reasons and not self.monitor.allow_activation(
                0, estimated_ram_bytes, estimated_cpu_percent
            ):
                reasons = {step.step_id: "resource_budget_exceeded" for step in steps}
            if not reasons and deadline_seconds < self.estimated_step_latency_ms * len(steps) / 1000:
                reasons = {step.step_id: "deadline_infeasible" for step in steps}
            return (
                Plan(
                    plan_id="blocked",
                    steps=(),
                    score=PlanScore(0.0, 0.0, 0.0, 0.0, 0.0),
                    rationale=("No feasible plan passed capability/resource checks.",),
                    blocked_steps=reasons or {step.step_id: "no_feasible_plan" for step in steps},
                ),
            )
        candidates.sort(key=lambda plan: (-plan.score.total, plan.plan_id))
        return tuple(candidates[: self.max_plans])

    def replan(
        self,
        steps: tuple[CognitiveStep, ...],
        *,
        failed_box: str,
        deadline_seconds: float,
        estimated_cpu_percent: float,
        estimated_ram_bytes: int,
    ) -> tuple[Plan, ...]:
        if not failed_box:
            raise ValueError("failed_box is required for replanning")
        return self.generate(
            steps,
            deadline_seconds=deadline_seconds,
            estimated_cpu_percent=estimated_cpu_percent,
            estimated_ram_bytes=estimated_ram_bytes,
            exclude_boxes={failed_box},
        )

    def _blocked_steps(
        self, steps: tuple[CognitiveStep, ...] | list[CognitiveStep], exclude: set[str] | None
    ) -> dict[str, str]:
        blocked = {}
        for step in steps:
            if not self.router.candidates(step.capability, exclude=exclude):
                blocked[step.step_id] = f"no_healthy_provider:{step.capability}"
        return blocked

    def _best_reliability(self, capability: str, exclude: set[str] | None) -> float:
        candidates = self.router.candidates(capability, exclude=exclude)
        return candidates[0].reliability if candidates else 0.0

    def _best_workload(self, capability: str, exclude: set[str] | None) -> float:
        candidates = self.router.candidates(capability, exclude=exclude)
        return candidates[0].workload if candidates else 1.0

    @staticmethod
    def _topological_order(
        steps: tuple[CognitiveStep, ...],
        key: Callable[[CognitiveStep], tuple[float, ...]],
    ) -> list[CognitiveStep]:
        remaining = {step.step_id: step for step in steps}
        completed: set[str] = set()
        result: list[CognitiveStep] = []
        while remaining:
            eligible = [
                step for step in remaining.values()
                if set(step.requires).issubset(completed)
            ]
            if not eligible:
                raise ValueError("task dependencies contain a cycle")
            selected = min(eligible, key=lambda step: (*key(step), step.step_id))
            result.append(selected)
            completed.add(selected.step_id)
            del remaining[selected.step_id]
        return result
