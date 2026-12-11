from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.state import reject_secrets


@dataclass(frozen=True)
class ContextPackage:
    network_id: str
    goal_id: str
    input_summary: str
    retrieved_memory: tuple[dict[str, Any], ...]
    completed_steps: dict[str, dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        result = {
            "network_id": self.network_id,
            "goal_id": self.goal_id,
            "input_summary": self.input_summary,
            "retrieved_memory": list(self.retrieved_memory),
            "completed_steps": self.completed_steps,
        }
        reject_secrets(result)
        return result
