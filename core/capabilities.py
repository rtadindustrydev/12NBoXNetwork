from __future__ import annotations

from collections import defaultdict

from .models import BoxRecord


class CapabilityRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, set[str]] = defaultdict(set)

    def register(self, box: BoxRecord) -> None:
        for capability in box.capabilities:
            self._providers[capability].add(box.box_id)

    def providers(self, capability: str) -> tuple[str, ...]:
        return tuple(sorted(self._providers.get(capability, ())))
