from __future__ import annotations

from typing import Any


class ConflictResolver:
    @staticmethod
    def choose_bid(bids: tuple[Any, ...]) -> Any:
        if not bids:
            raise LookupError("no eligible provider bid")
        return min(
            bids,
            key=lambda bid: (
                -bid.priority,
                -bid.expected_reliability,
                bid.estimated_workload,
                -bid.score,
                bid.box_id,
            ),
        )

    @staticmethod
    def resolve_values(values: list[dict[str, Any]]) -> dict[str, Any]:
        if not values:
            raise ValueError("at least one result is required")
        if all(value == values[0] for value in values[1:]):
            return {"status": "agreed", "value": values[0]}
        return {
            "status": "conflict",
            "values": values,
            "resolution": "unresolved_requires_verification",
        }
