from __future__ import annotations

import json
from typing import Any

from core.state import reject_secrets


def validate_json_output(value: Any, *, max_bytes: int = 65536) -> dict[str, Any]:
    if not isinstance(value, dict) or max_bytes < 1:
        raise ValueError("output must be an object and max_bytes must be positive")
    reject_secrets(value)
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > max_bytes:
        raise ValueError("JSON output exceeds configured byte limit")
    return value
