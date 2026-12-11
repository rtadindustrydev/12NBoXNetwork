from __future__ import annotations

from uuid import uuid4


class UnifiedIdentityManager:
    def __init__(self, network_id: str | None = None) -> None:
        self.network_id = network_id or str(uuid4())

    def box_id(self, number: int) -> str:
        if not 1 <= number <= 12:
            raise ValueError("box number must be between 1 and 12")
        return f"box{number:02d}"
