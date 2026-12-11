from __future__ import annotations

from .models import BoxRecord


class BoxRegistry:
    def __init__(self, network_id: str) -> None:
        self.network_id = network_id
        self._boxes: dict[str, BoxRecord] = {}

    def register(self, box: BoxRecord) -> None:
        if box.network_id != self.network_id:
            raise ValueError("box belongs to a different network")
        if box.box_id in self._boxes:
            raise ValueError(f"duplicate box_id: {box.box_id}")
        self._boxes[box.box_id] = box

    def discover(self, box_id: str) -> tuple[BoxRecord, ...]:
        if box_id not in self._boxes:
            raise KeyError(box_id)
        return tuple(box for key, box in sorted(self._boxes.items()) if key != box_id)

    def get(self, box_id: str) -> BoxRecord:
        return self._boxes[box_id]

    def all(self) -> tuple[BoxRecord, ...]:
        return tuple(self._boxes[key] for key in sorted(self._boxes))

    def route(self, capability: str, *, min_health: float = 0.5) -> BoxRecord:
        candidates = [
            box
            for box in self._boxes.values()
            if capability in box.capabilities
            and box.health >= min_health
            and box.status in {"ready", "degraded"}
        ]
        if not candidates:
            raise LookupError(f"no healthy box provides capability {capability!r}")
        return max(
            candidates,
            key=lambda box: (
                box.health,
                box.status == "ready",
                -(
                    box.resource_usage.get("cpu_percent", 0.0)
                    + box.resource_usage.get("ram_percent", 0.0)
                ),
                box.box_id,
            ),
        )
