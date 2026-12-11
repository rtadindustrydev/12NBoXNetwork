from __future__ import annotations

import math
import json
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from core.decision_engine import Evidence, EvidenceKind
from core.state import reject_secrets


@dataclass(frozen=True)
class CognitiveStep:
    step_id: str
    capability: str
    payload: dict[str, Any] = field(default_factory=dict)
    requires: tuple[str, ...] = ()
    priority: int = 50
    condition: dict[str, Any] | None = None
    external_action: bool = False

    def __post_init__(self) -> None:
        if (
            not isinstance(self.step_id, str)
            or not self.step_id
            or not isinstance(self.capability, str)
            or not self.capability
        ):
            raise ValueError("step_id and capability are required")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int) or not 0 <= self.priority <= 100:
            raise ValueError("step priority must be between 0 and 100")
        if not isinstance(self.payload, dict):
            raise ValueError("step payload must be an object")
        if not isinstance(self.external_action, bool):
            raise ValueError("external_action must be a boolean")
        reject_secrets(self.payload)
        json.dumps(self.payload, allow_nan=False)
        if not isinstance(self.requires, tuple):
            raise ValueError("step dependencies must be a tuple")
        if any(not isinstance(item, str) or not item for item in self.requires):
            raise ValueError("step dependencies must be non-empty strings")
        if self.condition is not None:
            if not isinstance(self.condition, dict):
                raise ValueError("condition must be a JSON object")
            if set(self.condition) != {"path", "equals"}:
                raise ValueError("condition must contain exactly path and equals")
            if not isinstance(self.condition["path"], str) or not self.condition["path"]:
                raise ValueError("condition path must be a non-empty string")
            reject_secrets(self.condition)
            json.dumps(self.condition, allow_nan=False)


@dataclass(frozen=True)
class CognitiveRequest:
    input_text: str
    steps: tuple[CognitiveStep, ...] = ()
    verified_facts: tuple[Evidence, ...] = ()
    goal_id: str = field(default_factory=lambda: str(uuid4()))
    timeout_seconds: float = 30.0
    max_steps: int = 12
    max_attempts_per_step: int = 3
    estimated_cpu_percent: float = 5.0
    estimated_ram_bytes: int = 16 * 1024 * 1024
    approved_external_actions: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.input_text, str) or not self.input_text.strip():
            raise ValueError("input_text must be a non-empty string")
        if len(self.input_text.encode("utf-8")) > 32768:
            raise ValueError("input_text exceeds the 32768-byte limit")
        reject_secrets(self.input_text)
        if (
            not isinstance(self.goal_id, str)
            or not self.goal_id
            or isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or self.timeout_seconds <= 0
        ):
            raise ValueError("goal_id and a positive finite timeout are required")
        if (
            isinstance(self.max_steps, bool)
            or not isinstance(self.max_steps, int)
            or isinstance(self.max_attempts_per_step, bool)
            or not isinstance(self.max_attempts_per_step, int)
            or not 1 <= self.max_steps <= 32
            or not 1 <= self.max_attempts_per_step <= 12
        ):
            raise ValueError("step and attempt limits are out of range")
        if (
            isinstance(self.estimated_cpu_percent, bool)
            or not isinstance(self.estimated_cpu_percent, (int, float))
            or not math.isfinite(self.estimated_cpu_percent)
            or self.estimated_cpu_percent < 0
        ):
            raise ValueError("estimated CPU must be finite and non-negative")
        if (
            isinstance(self.estimated_ram_bytes, bool)
            or not isinstance(self.estimated_ram_bytes, int)
            or self.estimated_ram_bytes < 0
        ):
            raise ValueError("estimated RAM must be non-negative")
        if not isinstance(self.approved_external_actions, bool):
            raise ValueError("approved_external_actions must be a boolean")
        if not isinstance(self.steps, tuple):
            raise ValueError("steps must be a tuple of CognitiveStep values")
        if not isinstance(self.verified_facts, tuple):
            raise ValueError("verified_facts must be a tuple of Evidence records")
        if len(self.steps) > self.max_steps:
            raise ValueError("request exceeds max_steps")
        if any(not isinstance(fact, Evidence) for fact in self.verified_facts):
            raise ValueError("verified_facts must contain Evidence records")
        if any(fact.kind is not EvidenceKind.VERIFIED_FACT for fact in self.verified_facts):
            raise ValueError("verified_facts accepts only verification-tagged facts")
        self._validate_steps()

    def _validate_steps(self) -> None:
        by_id = {step.step_id: step for step in self.steps}
        if len(by_id) != len(self.steps):
            raise ValueError("step ids must be unique")
        for step in self.steps:
            if step.step_id in step.requires or set(step.requires) - by_id.keys():
                raise ValueError(f"step {step.step_id!r} has an invalid dependency")
        visited: set[str] = set()
        pending: set[str] = set()

        def visit(step_id: str) -> None:
            if step_id in pending:
                raise ValueError("step dependencies contain a cycle")
            if step_id in visited:
                return
            pending.add(step_id)
            for dependency in by_id[step_id].requires:
                visit(dependency)
            pending.remove(step_id)
            visited.add(step_id)

        for step_id in by_id:
            visit(step_id)
