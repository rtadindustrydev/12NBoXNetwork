from __future__ import annotations

import re

_TOKEN = re.compile(r"[a-z0-9_]{2,}", re.I)


def terms(text: str) -> set[str]:
    return {match.lower() for match in _TOKEN.findall(text)}
