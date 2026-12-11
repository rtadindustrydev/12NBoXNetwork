from __future__ import annotations

from collections import Counter

from core.memory import SharedMemory


class ExperienceAnalyzer:
    def __init__(self, memory: SharedMemory) -> None:
        self.memory = memory

    def summary(self) -> dict[str, object]:
        executions = [
            item["data"]
            for item in self.memory.history("episodic")
            if item["data"].get("kind") == "step_execution"
        ]
        failures = [item for item in executions if item.get("succeeded") is False]
        counts = Counter(item.get("error_type", "unknown") for item in failures)
        total = len(executions)
        succeeded = sum(item.get("succeeded") is True for item in executions)
        return {
            "execution_count": total,
            "success_count": succeeded,
            "failure_count": total - succeeded,
            "success_rate": round(succeeded / total, 6) if total else None,
            "failure_patterns": dict(sorted(counts.items())),
            "source": "recorded_execution_outcomes",
        }
