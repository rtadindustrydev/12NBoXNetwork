from __future__ import annotations

from uuid import uuid4

from core.adaptive import AdaptiveRouter
from core.memory import SharedMemory
from learning.pattern_detection.regression import RegressionReport


class ReversibleRoutingPolicy:
    """Apply explicitly approved, evidence-backed routing weight changes."""

    def __init__(self, router: AdaptiveRouter, memory: SharedMemory) -> None:
        self.router = router
        self.memory = memory
        self._active: dict[str, dict[str, dict[str, float]]] = {}

    def apply(
        self,
        weights: dict[str, float],
        *,
        report: RegressionReport,
        approved: bool,
    ) -> str:
        if not approved:
            raise PermissionError("routing policy changes require explicit approval")
        if not report.passed:
            raise ValueError("routing policy failed its regression gate")
        if report.sample_count < 3:
            raise ValueError("at least three candidate observations are required")
        AdaptiveRouter(self.router.registry, self.memory, weights=weights)
        update_id = str(uuid4())
        previous = dict(self.router.weights)
        updated = dict(weights)
        self.memory.record(
            "procedural",
            {
                "kind": "routing_policy_update",
                "update_id": update_id,
                "previous": previous,
                "updated": updated,
                "candidate_success_rate": report.candidate_success_rate,
                "baseline_success_rate": report.baseline_success_rate,
                "sample_count": report.sample_count,
            },
        )
        self._active[update_id] = {"previous": previous, "updated": updated}
        self.router.weights = updated
        return update_id

    def rollback(self, update_id: str, *, approved: bool) -> None:
        if not approved:
            raise PermissionError("routing policy rollback requires explicit approval")
        if update_id not in self._active:
            raise KeyError(update_id)
        update = self._active[update_id]
        if self.router.weights != update["updated"]:
            raise ValueError("cannot rollback a stale update over a newer routing policy")
        previous = update["previous"]
        self.memory.record(
            "procedural",
            {
                "kind": "routing_policy_rollback",
                "update_id": update_id,
                "restored": previous,
            },
        )
        self.router.weights = previous
        del self._active[update_id]
