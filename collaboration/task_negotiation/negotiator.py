from __future__ import annotations

from dataclasses import dataclass

from core.adaptive import AdaptiveRouter


@dataclass(frozen=True)
class TaskBid:
    box_id: str
    capability: str
    priority: int
    expected_reliability: float
    estimated_workload: float
    score: float


class TaskNegotiator:
    def __init__(self, router: AdaptiveRouter, *, priority_bias: float = 0.1) -> None:
        if not 0 <= priority_bias <= 0.5:
            raise ValueError("priority_bias must be between 0 and 0.5")
        self.router = router
        self.priority_bias = priority_bias

    def negotiate(
        self,
        capability: str,
        *,
        priority: int,
        exclude: set[str] | None = None,
    ) -> tuple[TaskBid, ...]:
        if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 100:
            raise ValueError("task priority must be between 0 and 100")
        bids = [
            TaskBid(
                box_id=candidate.box_id,
                capability=capability,
                priority=priority,
                expected_reliability=candidate.reliability,
                estimated_workload=candidate.workload,
                score=round(candidate.score * (1 + self.priority_bias * priority / 100), 6),
            )
            for candidate in self.router.candidates(capability, exclude=exclude)
        ]
        return tuple(sorted(bids, key=lambda bid: (-bid.score, bid.box_id)))
