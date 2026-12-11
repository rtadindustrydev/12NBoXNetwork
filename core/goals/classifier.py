from __future__ import annotations

from core.orchestration import CognitiveStep


class GoalClassifier:
    """Small, deterministic, explainable request classifier; no model dependency."""

    @staticmethod
    def classify(
        description: str,
        steps: tuple[CognitiveStep, ...],
        *,
        sensitive: bool,
    ) -> tuple[str, int]:
        content = description.lower()
        capabilities = " ".join(step.capability.lower() for step in steps)
        if sensitive:
            category, priority = "sensitive_action", 90
        elif any(step.external_action for step in steps):
            category, priority = "external_action", 85
        elif any(word in content for word in ("incident", "recover", "failure", "diagnostic")):
            category, priority = "recovery", 80
        elif any(word in content for word in ("analyze", "reason", "compare", "evaluate")):
            category, priority = "analysis", 60
        elif any(word in content or word in capabilities for word in ("collaborate", "coordinate", "share")):
            category, priority = "coordination", 55
        else:
            category, priority = "general", 50
        if any(word in content for word in ("urgent", "critical", "immediately")):
            priority = min(100, priority + 15)
        return category, priority
