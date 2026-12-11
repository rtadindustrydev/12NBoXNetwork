from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from enum import Enum
from typing import Any
from uuid import uuid4

from core.cognitive_engine import CognitiveEngine, CognitiveResult
from core.memory import SharedMemory
from core.orchestration import CognitiveRequest, CognitiveStep
from core.resources import CooperativeCancellation
from core.state import reject_secrets
from .classifier import GoalClassifier


class GoalStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    SUCCEEDED = "succeeded"
    PARTIAL_FAILURE = "partial_failure"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"
    APPROVAL_REQUIRED = "approval_required"


_TERMINAL = {
    GoalStatus.SUCCEEDED,
    GoalStatus.PARTIAL_FAILURE,
    GoalStatus.BLOCKED,
    GoalStatus.CANCELLED,
}


@dataclass(frozen=True)
class GoalSpec:
    description: str
    steps: tuple[CognitiveStep, ...]
    classification: str | None = None
    priority: int | None = None
    depends_on: tuple[str, ...] = ()
    success_criteria: dict[str, dict[str, Any]] = field(default_factory=dict)
    deadline_seconds: float = 300.0
    timeout_seconds: float = 30.0
    estimated_cpu_percent: float = 5.0
    estimated_ram_bytes: int = 16 * 1024 * 1024
    conflict_key: str | None = None
    sensitive: bool = False
    approved: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("goal description must be non-empty")
        if not isinstance(self.steps, tuple) or not self.steps:
            raise ValueError("goal requires a non-empty tuple of task steps")
        if self.classification is not None and (
            not isinstance(self.classification, str) or not self.classification.strip()
        ):
            raise ValueError("goal classification must be non-empty when supplied")
        if self.priority is not None and (
            isinstance(self.priority, bool)
            or not isinstance(self.priority, int)
            or not 0 <= self.priority <= 100
        ):
            raise ValueError("goal priority must be between 0 and 100")
        if not isinstance(self.depends_on, tuple) or len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("goal dependencies must be a tuple of unique goal IDs")
        if not isinstance(self.success_criteria, dict):
            raise ValueError("success_criteria must be an object")
        reject_secrets(self.success_criteria)
        if not isinstance(self.sensitive, bool) or not isinstance(self.approved, bool):
            raise ValueError("sensitive and approved flags must be booleans")
        if self.conflict_key is not None and (
            not isinstance(self.conflict_key, str) or not self.conflict_key
        ):
            raise ValueError("conflict_key must be non-empty when supplied")
        if (
            isinstance(self.deadline_seconds, bool)
            or not isinstance(self.deadline_seconds, (int, float))
            or not math.isfinite(self.deadline_seconds)
            or isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or self.deadline_seconds <= 0
            or self.timeout_seconds <= 0
        ):
            raise ValueError("goal deadline and execution timeout must be positive")
        if (
            isinstance(self.estimated_cpu_percent, bool)
            or not isinstance(self.estimated_cpu_percent, (int, float))
            or not math.isfinite(self.estimated_cpu_percent)
            or self.estimated_cpu_percent < 0
            or isinstance(self.estimated_ram_bytes, bool)
            or not isinstance(self.estimated_ram_bytes, int)
            or self.estimated_ram_bytes < 0
        ):
            raise ValueError("goal resource estimates must be non-negative")
        for step_id, criterion in self.success_criteria.items():
            if not isinstance(step_id, str) or not isinstance(criterion, dict):
                raise ValueError("success criteria must map step ids to objects")
            if set(criterion) != {"path", "equals"}:
                raise ValueError("each success criterion requires exactly path and equals")
            if not isinstance(criterion["path"], str) or not criterion["path"]:
                raise ValueError("success criterion path must be non-empty")
        json.dumps(self.success_criteria, allow_nan=False)
        step_ids = {step.step_id for step in self.steps}
        if set(self.success_criteria) - step_ids:
            raise ValueError("success criteria reference unknown task steps")
        if not self.steps or len(self.steps) > 32:
            raise ValueError("goal requires between 1 and 32 task steps")
        reject_secrets(self.description)
        CognitiveRequest(
            input_text=self.description,
            steps=self.steps,
            timeout_seconds=self.timeout_seconds,
            max_steps=32,
            estimated_cpu_percent=self.estimated_cpu_percent,
            estimated_ram_bytes=self.estimated_ram_bytes,
            approved_external_actions=self.approved,
        )


@dataclass
class _Goal:
    goal_id: str
    spec: GoalSpec
    status: GoalStatus
    created_at: str
    deadline_at: str
    reason: str | None = None
    progress: float = 0.0
    cancellation: CooperativeCancellation = field(default_factory=CooperativeCancellation)


@dataclass(frozen=True)
class GoalView:
    goal_id: str
    description: str
    classification: str
    priority: int
    status: GoalStatus
    progress: float
    depends_on: tuple[str, ...]
    deadline_at: str
    reason: str | None


class AutonomousGoalEngine:
    """Bounded, persistent goal lifecycle over one shared cognitive engine."""

    def __init__(self, cognitive: CognitiveEngine, memory: SharedMemory) -> None:
        self.cognitive = cognitive
        self.memory = memory
        self._goals: dict[str, _Goal] = {}
        self._active_conflicts: dict[str, str] = {}

    def register(self, spec: GoalSpec) -> GoalView:
        classification, priority = GoalClassifier.classify(
            spec.description, spec.steps, sensitive=spec.sensitive
        )
        spec = replace(
            spec,
            classification=spec.classification or classification,
            priority=spec.priority if spec.priority is not None else priority,
        )
        for dependency in spec.depends_on:
            if dependency not in self._goals:
                raise KeyError(f"unknown goal dependency: {dependency}")
        goal_id = str(uuid4())
        now = datetime.now(timezone.utc)
        deadline = now + timedelta(seconds=spec.deadline_seconds)
        reason = None
        status = GoalStatus.PENDING
        needs_approval = spec.sensitive or any(step.external_action for step in spec.steps)
        if needs_approval and not spec.approved:
            status, reason = GoalStatus.APPROVAL_REQUIRED, "explicit_human_approval_required"
        elif any(
            dependency in self._goals
            and self._goals[dependency].status in _TERMINAL
            and self._goals[dependency].status is not GoalStatus.SUCCEEDED
            for dependency in spec.depends_on
        ):
            status, reason = GoalStatus.BLOCKED, "dependency_cannot_succeed"
        elif spec.conflict_key and spec.conflict_key in self._active_conflicts:
            status, reason = GoalStatus.BLOCKED, "conflicting_goal_already_active"
        else:
            plans = self.cognitive.planner.generate(
                spec.steps,
                deadline_seconds=min(spec.deadline_seconds, spec.timeout_seconds),
                estimated_cpu_percent=spec.estimated_cpu_percent,
                estimated_ram_bytes=spec.estimated_ram_bytes,
            )
            if plans[0].blocked_steps:
                status, reason = GoalStatus.BLOCKED, f"plan_infeasible:{plans[0].blocked_steps}"
        goal = _Goal(
            goal_id=goal_id,
            spec=spec,
            status=status,
            created_at=now.isoformat(),
            deadline_at=deadline.isoformat(),
            reason=reason,
        )
        self._goals[goal_id] = goal
        if status is GoalStatus.PENDING and spec.conflict_key:
            self._active_conflicts[spec.conflict_key] = goal_id
        self._record(goal, "registered")
        return self.view(goal_id)

    def view(self, goal_id: str) -> GoalView:
        goal = self._get(goal_id)
        return GoalView(
            goal_id=goal.goal_id,
            description=goal.spec.description,
            classification=goal.spec.classification,
            priority=goal.spec.priority,
            status=goal.status,
            progress=goal.progress,
            depends_on=goal.spec.depends_on,
            deadline_at=goal.deadline_at,
            reason=goal.reason,
        )

    def list(self) -> tuple[GoalView, ...]:
        return tuple(
            self.view(goal_id)
            for goal_id in sorted(
                self._goals,
                key=lambda item: (-self._goals[item].spec.priority, self._goals[item].created_at),
            )
        )

    def history(self, goal_id: str | None = None, *, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("goal history limit must be between 1 and 1000")
        records = self.memory.history("long_term", limit=min(10000, max(1, limit * 20)))
        events = [
            record
            for record in records
            if record["data"].get("kind") == "goal_history"
            and (goal_id is None or record["data"].get("goal_id") == goal_id)
        ]
        return events[-limit:]

    def approve(self, goal_id: str, *, approved: bool) -> GoalView:
        goal = self._get(goal_id)
        if goal.status is not GoalStatus.APPROVAL_REQUIRED:
            raise ValueError("goal is not waiting for approval")
        if not approved:
            return self.cancel(goal_id)
        goal.spec = replace(goal.spec, approved=True)
        if goal.spec.conflict_key and goal.spec.conflict_key in self._active_conflicts:
            goal.status, goal.reason = GoalStatus.BLOCKED, "conflicting_goal_already_active"
        else:
            goal.status, goal.reason = GoalStatus.PENDING, None
            if goal.spec.conflict_key:
                self._active_conflicts[goal.spec.conflict_key] = goal_id
        self._record(goal, "approval_decision")
        return self.view(goal_id)

    def pause(self, goal_id: str) -> GoalView:
        goal = self._get(goal_id)
        if goal.status not in {GoalStatus.PENDING, GoalStatus.RUNNING}:
            raise ValueError(f"cannot pause goal in {goal.status.value} state")
        if goal.status is GoalStatus.RUNNING:
            goal.cancellation.cancel()
        goal.status = GoalStatus.PAUSED
        self._release_conflict(goal)
        self._record(goal, "paused")
        return self.view(goal_id)

    def resume(self, goal_id: str) -> GoalView:
        goal = self._get(goal_id)
        if goal.status is not GoalStatus.PAUSED:
            raise ValueError("only paused goals can be resumed")
        if self._expired(goal):
            return self._block(goal, "goal_deadline_expired")
        for dependency in goal.spec.depends_on:
            if self._goals[dependency].status is not GoalStatus.SUCCEEDED:
                return self._block(goal, f"dependency_not_succeeded:{dependency}")
        if goal.spec.conflict_key and goal.spec.conflict_key in self._active_conflicts:
            return self._block(goal, "conflicting_goal_already_active")
        goal.cancellation = CooperativeCancellation()
        goal.status, goal.reason = GoalStatus.PENDING, None
        if goal.spec.conflict_key:
            self._active_conflicts[goal.spec.conflict_key] = goal_id
        self._record(goal, "resumed")
        return self.view(goal_id)

    def cancel(self, goal_id: str) -> GoalView:
        goal = self._get(goal_id)
        if goal.status in _TERMINAL:
            raise ValueError(f"cannot cancel terminal goal in {goal.status.value} state")
        goal.cancellation.cancel()
        goal.status, goal.reason, goal.progress = GoalStatus.CANCELLED, "cancelled_by_controller", 0.0
        self._release_conflict(goal)
        self._record(goal, "cancelled")
        return self.view(goal_id)

    def run(self, goal_id: str) -> tuple[GoalView, CognitiveResult | None]:
        goal = self._get(goal_id)
        if goal.status is not GoalStatus.PENDING:
            raise ValueError(f"goal is not runnable in {goal.status.value} state")
        for dependency in goal.spec.depends_on:
            dependency_status = self._goals[dependency].status
            if dependency_status is not GoalStatus.SUCCEEDED:
                if dependency_status in _TERMINAL:
                    return self._block(goal, f"dependency_cannot_succeed:{dependency}"), None
                return self.view(goal_id), None
        if self._expired(goal):
            return self._block(goal, "goal_deadline_expired"), None
        remaining = self._remaining_seconds(goal)
        if remaining <= 0:
            return self._block(goal, "goal_deadline_expired"), None
        goal.status, goal.reason = GoalStatus.RUNNING, None
        self._record(goal, "execution_started")
        request = CognitiveRequest(
            input_text=goal.spec.description,
            steps=goal.spec.steps,
            goal_id=goal.goal_id,
            timeout_seconds=min(goal.spec.timeout_seconds, remaining),
            estimated_cpu_percent=goal.spec.estimated_cpu_percent,
            estimated_ram_bytes=goal.spec.estimated_ram_bytes,
            approved_external_actions=goal.spec.approved,
        )
        try:
            result = self.cognitive.run(request, cancellation=goal.cancellation)
        except (InterruptedError, TimeoutError) as error:
            if goal.status is GoalStatus.PAUSED:
                self._record(goal, "execution_paused")
                return self.view(goal_id), None
            if goal.status is GoalStatus.CANCELLED:
                return self.view(goal_id), None
            if self._expired(goal):
                self._block(goal, "goal_deadline_expired")
            else:
                goal.status, goal.reason = GoalStatus.PARTIAL_FAILURE, type(error).__name__
                self._release_conflict(goal)
                self._record(goal, "execution_failed")
            return self.view(goal_id), None
        except Exception as error:
            goal.status, goal.reason = GoalStatus.PARTIAL_FAILURE, type(error).__name__
            self._release_conflict(goal)
            self._record(goal, "execution_failed")
            raise
        goal.progress = self._progress(result)
        if result.status == "succeeded" and self._criteria_met(goal.spec, result):
            goal.status, goal.reason, goal.progress = GoalStatus.SUCCEEDED, None, 1.0
            event = "goal_succeeded"
        else:
            goal.status = GoalStatus.PARTIAL_FAILURE
            goal.reason = "success_criteria_not_met" if result.status == "succeeded" else result.status
            event = "goal_partial_failure"
        self._release_conflict(goal)
        self._record(goal, event, result_status=result.status)
        return self.view(goal_id), result

    def run_ready(self, *, max_goals: int = 4) -> tuple[tuple[GoalView, CognitiveResult | None], ...]:
        if not 1 <= max_goals <= 12:
            raise ValueError("max_goals must be between 1 and 12")
        ready = [
            self._goals[goal_id]
            for goal_id in self._goals
            if self._goals[goal_id].status is GoalStatus.PENDING
            and all(self._goals[dep].status is GoalStatus.SUCCEEDED for dep in self._goals[goal_id].spec.depends_on)
        ]
        for goal in self._goals.values():
            if (
                goal.status is GoalStatus.PENDING
                and any(
                    self._goals[dependency].status in _TERMINAL
                    and self._goals[dependency].status is not GoalStatus.SUCCEEDED
                    for dependency in goal.spec.depends_on
                )
            ):
                self._block(goal, "dependency_cannot_succeed")
        ready.sort(key=lambda goal: (-goal.spec.priority, goal.created_at))
        results = []
        for goal in ready[:max_goals]:
            results.append(self.run(goal.goal_id))
        return tuple(results)

    def _criteria_met(self, spec: GoalSpec, result: CognitiveResult) -> bool:
        for step_id, criteria in spec.success_criteria.items():
            outcome = result.steps.get(step_id, {})
            if outcome.get("status") != "succeeded":
                return False
            expected_path = criteria.get("path", "")
            if not isinstance(expected_path, str) or "equals" not in criteria:
                raise ValueError("success criterion requires path and equals")
            value: Any = outcome
            for component in expected_path.split("."):
                if not isinstance(value, dict) or component not in value:
                    return False
                value = value[component]
            if value != criteria["equals"]:
                return False
        return True

    @staticmethod
    def _progress(result: CognitiveResult) -> float:
        if not result.steps:
            return 0.0
        done = sum(item.get("status") in {"succeeded", "skipped"} for item in result.steps.values())
        return round(done / len(result.steps), 6)

    def _block(self, goal: _Goal, reason: str) -> GoalView:
        goal.status, goal.reason = GoalStatus.BLOCKED, reason
        self._release_conflict(goal)
        self._record(goal, "blocked")
        return self.view(goal.goal_id)

    def _record(self, goal: _Goal, event: str, **details: Any) -> None:
        self.memory.record(
            "long_term",
            {
                "kind": "goal_history",
                "event": event,
                "goal_id": goal.goal_id,
                "status": goal.status.value,
                "progress": goal.progress,
                "description": goal.spec.description[:512],
                "classification": goal.spec.classification,
                "priority": goal.spec.priority,
                "depends_on": list(goal.spec.depends_on),
                "created_at": goal.created_at,
                "deadline_at": goal.deadline_at,
                "reason": goal.reason,
                "provenance": "autonomous_goal_engine",
                "steps": [
                    {
                        "step_id": step.step_id,
                        "capability": step.capability,
                        "requires": list(step.requires),
                        "priority": step.priority,
                        "external_action": step.external_action,
                    }
                    for step in goal.spec.steps
                ],
                **details,
            },
        )

    def _release_conflict(self, goal: _Goal) -> None:
        if goal.spec.conflict_key and self._active_conflicts.get(goal.spec.conflict_key) == goal.goal_id:
            del self._active_conflicts[goal.spec.conflict_key]

    def _expired(self, goal: _Goal) -> bool:
        return datetime.now(timezone.utc) >= datetime.fromisoformat(goal.deadline_at)

    def _remaining_seconds(self, goal: _Goal) -> float:
        return (
            datetime.fromisoformat(goal.deadline_at) - datetime.now(timezone.utc)
        ).total_seconds()

    def _get(self, goal_id: str) -> _Goal:
        if goal_id not in self._goals:
            raise KeyError(goal_id)
        return self._goals[goal_id]
