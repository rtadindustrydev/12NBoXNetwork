from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RegressionReport:
    passed: bool
    baseline_success_rate: float
    candidate_success_rate: float
    allowed_drop: float
    sample_count: int


class RegressionChecker:
    @staticmethod
    def compare(
        baseline_successes: int,
        baseline_count: int,
        candidate_successes: int,
        candidate_count: int,
        *,
        allowed_drop: float = 0.05,
        minimum_samples: int = 1,
    ) -> RegressionReport:
        if (
            baseline_count < 1
            or candidate_count < 1
            or not 0 <= baseline_successes <= baseline_count
            or not 0 <= candidate_successes <= candidate_count
            or not 0 <= allowed_drop <= 1
            or minimum_samples < 1
        ):
            raise ValueError("invalid regression comparison inputs")
        baseline = baseline_successes / baseline_count
        candidate = candidate_successes / candidate_count
        passed = (
            candidate_count >= minimum_samples
            and candidate >= baseline - allowed_drop
        )
        return RegressionReport(
            passed=passed,
            baseline_success_rate=round(baseline, 6),
            candidate_success_rate=round(candidate, 6),
            allowed_drop=allowed_drop,
            sample_count=candidate_count,
        )
