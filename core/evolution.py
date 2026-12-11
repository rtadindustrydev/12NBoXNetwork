from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from core.adaptive import AdaptiveRouter
from core.cognitive_engine import CognitiveEngine
from core.memory import SharedMemory
from core.resources import ResourceBudget
from learning.pattern_detection.regression import RegressionReport


@dataclass(frozen=True)
class EvolutionProposal:
    routing_weights: dict[str, float]
    scheduling_priority_bias: float
    planning_weights: dict[str, float]
    allocation_budget: ResourceBudget
    collaboration_fallback_limit: int


@dataclass(frozen=True)
class AppliedEvolution:
    update_id: str
    version: int
    provenance: str
    previous: EvolutionProposal
    applied: EvolutionProposal


class ControlledEvolution:
    """Evidence-gated, auditable and reversible runtime-policy evolution."""

    def __init__(
        self,
        cognitive: CognitiveEngine,
        memory: SharedMemory,
        *,
        provenance: str,
        policy_version: int = 1,
        minimum_samples: int = 3,
    ) -> None:
        if not provenance.strip() or policy_version < 1 or minimum_samples < 3:
            raise ValueError("evolution requires provenance, positive version, and >=3 samples")
        self.cognitive = cognitive
        self.memory = memory
        self.provenance = provenance
        self.policy_version = policy_version
        self.minimum_samples = minimum_samples
        self._initial_budget = cognitive.monitor.budget
        self._active: dict[str, AppliedEvolution] = {}
        self._lock = threading.RLock()

    def current(self) -> EvolutionProposal:
        return EvolutionProposal(
            routing_weights=dict(self.cognitive.router.weights),
            scheduling_priority_bias=self.cognitive.negotiator.priority_bias,
            planning_weights=dict(self.cognitive.planner.score_weights),
            allocation_budget=self.cognitive.monitor.budget,
            collaboration_fallback_limit=self.cognitive.max_provider_attempts,
        )

    def apply(
        self,
        proposal: EvolutionProposal,
        *,
        baseline: RegressionReport,
        candidate: RegressionReport,
        baseline_evidence_ids: tuple[int, ...],
        candidate_evidence_ids: tuple[int, ...],
        approved: bool,
    ) -> AppliedEvolution:
        if not approved:
            raise PermissionError("runtime evolution requires explicit human approval")
        if not baseline.passed or not candidate.passed:
            raise ValueError("baseline and candidate must pass their regression checks")
        if candidate.sample_count < self.minimum_samples:
            raise ValueError("candidate evolution has insufficient verified observations")
        baseline_records = self._verified_records(baseline_evidence_ids)
        candidate_records = self._verified_records(candidate_evidence_ids)
        baseline_success = sum(record["succeeded"] is True for record in baseline_records)
        candidate_success = sum(record["succeeded"] is True for record in candidate_records)
        expected_baseline = baseline_success / len(baseline_records)
        expected_candidate = candidate_success / len(candidate_records)
        if (
            baseline.sample_count != len(baseline_records)
            or candidate.sample_count != len(candidate_records)
            or baseline.baseline_success_rate != round(expected_baseline, 6)
            or baseline.candidate_success_rate != round(expected_baseline, 6)
            or candidate.baseline_success_rate != round(expected_baseline, 6)
            or candidate.candidate_success_rate != round(expected_candidate, 6)
        ):
            raise ValueError("regression scores do not match referenced execution evidence")
        if candidate.candidate_success_rate < baseline.candidate_success_rate - baseline.allowed_drop:
            raise ValueError("candidate evolution regresses beyond the baseline threshold")
        self._validate(proposal)
        with self._lock:
            previous = self.current()
            update_id = str(uuid4())
            version = self.policy_version + 1
            self.memory.record(
                "procedural",
                {
                    "kind": "controlled_evolution",
                    "event": "applied",
                    "update_id": update_id,
                    "version": version,
                    "provenance": self.provenance,
                    "baseline_success_rate": baseline.candidate_success_rate,
                    "candidate_success_rate": candidate.candidate_success_rate,
                    "baseline_samples": baseline.sample_count,
                    "candidate_samples": candidate.sample_count,
                    "baseline_evidence_ids": list(baseline_evidence_ids),
                    "candidate_evidence_ids": list(candidate_evidence_ids),
                    "candidate_mean_latency_ms": round(
                        sum(record["elapsed_ms"] for record in candidate_records)
                        / len(candidate_records),
                        3,
                    ),
                    "candidate_mean_estimated_cpu_percent": round(
                        sum(record["estimated_cpu_percent"] for record in candidate_records)
                        / len(candidate_records),
                        3,
                    ),
                    "candidate_mean_estimated_ram_bytes": round(
                        sum(record["estimated_ram_bytes"] for record in candidate_records)
                        / len(candidate_records),
                        3,
                    ),
                    "candidate_fallback_attempts": sum(
                        record.get("attempt_number", 1) > 1 for record in candidate_records
                    ),
                    "previous": self._serialize(previous),
                    "applied": self._serialize(proposal),
                },
            )
            try:
                self.cognitive.monitor.update_budget(proposal.allocation_budget)
                self.cognitive.router.weights = dict(proposal.routing_weights)
                self.cognitive.negotiator.priority_bias = proposal.scheduling_priority_bias
                self.cognitive.planner.set_score_weights(proposal.planning_weights)
                self.cognitive.max_provider_attempts = proposal.collaboration_fallback_limit
            except Exception:
                self.cognitive.monitor.update_budget(previous.allocation_budget)
                self.cognitive.router.weights = dict(previous.routing_weights)
                self.cognitive.negotiator.priority_bias = previous.scheduling_priority_bias
                self.cognitive.planner.set_score_weights(previous.planning_weights)
                self.cognitive.max_provider_attempts = previous.collaboration_fallback_limit
                self.memory.record(
                    "error",
                    {
                        "kind": "controlled_evolution_apply_failed",
                        "update_id": update_id,
                        "version": version,
                        "provenance": self.provenance,
                    },
                )
                raise
            record = AppliedEvolution(update_id, version, self.provenance, previous, proposal)
            self._active[update_id] = record
            self.policy_version = version
            return record

    def _verified_records(self, record_ids: tuple[int, ...]) -> list[dict[str, Any]]:
        if (
            not isinstance(record_ids, tuple)
            or len(record_ids) < self.minimum_samples
            or len(set(record_ids)) != len(record_ids)
        ):
            raise ValueError("evolution requires unique referenced execution records")
        selected = set(record_ids)
        found = {
            entry["id"]: entry["data"]
            for entry in self.memory.history("episodic", limit=10000)
            if entry["id"] in selected
        }
        if selected - found.keys():
            raise ValueError("evolution evidence references missing/non-episodic records")
        records = [found[record_id] for record_id in record_ids]
        for item in records:
            if (
                item.get("kind") != "step_execution"
                or item.get("source") != "cognitive_engine"
                or not isinstance(item.get("succeeded"), bool)
                or not isinstance(item.get("box_id"), str)
                or not isinstance(item.get("capability"), str)
            ):
                raise ValueError("evolution evidence is not a recorded execution outcome")
            for metric in ("elapsed_ms", "estimated_cpu_percent", "estimated_ram_bytes"):
                value = item.get(metric)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or value < 0
                ):
                    raise ValueError(f"execution evidence has invalid {metric}")
        return records

    def rollback(self, update_id: str, *, approved: bool) -> None:
        if not approved:
            raise PermissionError("evolution rollback requires explicit human approval")
        with self._lock:
            record = self._active.get(update_id)
            if record is None:
                raise KeyError(update_id)
            if self.current() != record.applied:
                raise ValueError("cannot rollback stale evolution over a newer policy")
            self.cognitive.monitor.update_budget(record.previous.allocation_budget)
            self.cognitive.router.weights = dict(record.previous.routing_weights)
            self.cognitive.negotiator.priority_bias = record.previous.scheduling_priority_bias
            self.cognitive.planner.set_score_weights(record.previous.planning_weights)
            self.cognitive.max_provider_attempts = record.previous.collaboration_fallback_limit
            self.policy_version += 1
            self.memory.record(
                "procedural",
                {
                    "kind": "controlled_evolution",
                    "event": "rolled_back",
                    "update_id": update_id,
                    "version": self.policy_version,
                    "provenance": self.provenance,
                    "restored": self._serialize(record.previous),
                },
            )
            del self._active[update_id]

    def _validate(self, proposal: EvolutionProposal) -> None:
        if not isinstance(proposal, EvolutionProposal):
            raise TypeError("proposal must be an EvolutionProposal")
        AdaptiveRouter(
            self.cognitive.registry,
            self.memory,
            weights=proposal.routing_weights,
        )
        if (
            isinstance(proposal.scheduling_priority_bias, bool)
            or not isinstance(proposal.scheduling_priority_bias, (int, float))
            or not math.isfinite(proposal.scheduling_priority_bias)
            or not 0 <= proposal.scheduling_priority_bias <= 0.5
        ):
            raise ValueError("scheduling priority bias must be between 0 and 0.5")
        planner = self.cognitive.planner
        old_weights = planner.score_weights
        try:
            planner.set_score_weights(proposal.planning_weights)
        finally:
            planner.score_weights = old_weights
        budget, ceiling = proposal.allocation_budget, self._initial_budget
        if (
            budget.max_cpu_percent > ceiling.max_cpu_percent
            or budget.max_ram_bytes > ceiling.max_ram_bytes
            or budget.max_active_components > ceiling.max_active_components
        ):
            raise ValueError("evolution cannot exceed configured resource ceilings")
        if (
            isinstance(proposal.collaboration_fallback_limit, bool)
            or not isinstance(proposal.collaboration_fallback_limit, int)
            or not 1 <= proposal.collaboration_fallback_limit <= 12
        ):
            raise ValueError("collaboration fallback limit must be between 1 and 12")

    @staticmethod
    def _serialize(proposal: EvolutionProposal) -> dict[str, Any]:
        return {
            "routing_weights": proposal.routing_weights,
            "scheduling_priority_bias": proposal.scheduling_priority_bias,
            "planning_weights": proposal.planning_weights,
            "allocation_budget": {
                "max_cpu_percent": proposal.allocation_budget.max_cpu_percent,
                "max_ram_bytes": proposal.allocation_budget.max_ram_bytes,
                "max_active_components": proposal.allocation_budget.max_active_components,
            },
            "collaboration_fallback_limit": proposal.collaboration_fallback_limit,
        }
