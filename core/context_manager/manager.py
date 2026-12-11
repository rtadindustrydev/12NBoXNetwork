from __future__ import annotations

from typing import Any

from collaboration.context_sharing import ContextPackage
from core.memory import SharedMemory


class ContextManager:
    def __init__(self, memory: SharedMemory, *, retrieval_limit: int = 8) -> None:
        if not 1 <= retrieval_limit <= 100:
            raise ValueError("retrieval_limit must be between 1 and 100")
        self.memory = memory
        self.retrieval_limit = retrieval_limit

    def retrieve(self, query: str) -> list[dict[str, Any]]:
        return self.memory.search(query, limit=self.retrieval_limit)

    @staticmethod
    def share(
        network_id: str,
        goal_id: str,
        input_summary: str,
        retrieved: list[dict[str, Any]],
        completed: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        return ContextPackage(
            network_id=network_id,
            goal_id=goal_id,
            input_summary=input_summary,
            retrieved_memory=tuple(retrieved),
            completed_steps=completed,
        ).to_dict()
