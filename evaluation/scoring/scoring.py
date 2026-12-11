from __future__ import annotations

from typing import Iterable

DIMENSIONS = (
    "goal_completion",
    "reliability",
    "resource_efficiency",
    "adaptability",
    "communication_quality",
    "error_recovery",
    "execution_quality",
)


def score_verified_tests(
    results: Iterable[dict[str, object]],
) -> dict[str, float]:
    totals = {dimension: 0.0 for dimension in DIMENSIONS}
    counts = {dimension: 0 for dimension in DIMENSIONS}
    for result in results:
        if result.get("verified") is not True:
            raise ValueError("scores may only use verified test results")
        if not isinstance(result.get("test_id"), str) or not result["test_id"]:
            raise ValueError("each result requires a test_id")
        passed = result.get("passed")
        if not isinstance(passed, bool):
            raise ValueError("each result requires a boolean passed value")
        evidence = result.get("dimensions")
        if not isinstance(evidence, dict) or not evidence:
            raise ValueError("each verified test requires dimension scores")
        for dimension, raw_score in evidence.items():
            if dimension not in DIMENSIONS:
                raise ValueError(f"unknown scoring dimension: {dimension}")
            if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
                raise ValueError(f"invalid score for {dimension}")
            if not 0 <= raw_score <= 1:
                raise ValueError(f"score for {dimension} must be between 0 and 1")
            totals[dimension] += float(raw_score)
            counts[dimension] += 1
    if not any(counts.values()):
        raise ValueError("at least one verified test result is required")
    return {
        dimension: round(totals[dimension] / counts[dimension], 6)
        for dimension in DIMENSIONS
        if counts[dimension]
    }


def compare_scores(current: dict[str, float], historical: dict[str, float]) -> dict[str, float]:
    if set(current) - set(DIMENSIONS) or set(historical) - set(DIMENSIONS):
        raise ValueError("unknown scoring dimension")
    return {
        dimension: round(current[dimension] - historical[dimension], 6)
        for dimension in current.keys() & historical.keys()
    }
