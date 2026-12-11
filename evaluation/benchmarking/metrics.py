from __future__ import annotations

import math
import statistics
from collections.abc import Iterable


def summarize_latencies(samples_ms: Iterable[float]) -> dict[str, float | int]:
    samples = list(samples_ms)
    if not samples or len(samples) > 10000:
        raise ValueError("benchmark requires 1..10000 latency samples")
    if any(not math.isfinite(value) or value < 0 for value in samples):
        raise ValueError("latency samples must be finite and non-negative")
    ordered = sorted(samples)
    p95_index = max(0, math.ceil(len(ordered) * 0.95) - 1)
    return {
        "sample_count": len(ordered),
        "mean_ms": round(statistics.fmean(ordered), 3),
        "median_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(ordered[p95_index], 3),
        "max_ms": round(ordered[-1], 3),
    }
