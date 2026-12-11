from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

_SECRET_KEY = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential|authorization)",
    re.I,
)
_BEARER = re.compile(r"\bBearer\s+\S+", re.I)
_KNOWN_TOKEN = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16})\b")
_PRIVATE_KEY = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")


def reject_json_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant is not allowed: {value}")


def reject_secrets(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if _SECRET_KEY.search(str(key)):
                raise ValueError(f"secret-like field is not allowed at {path}.{key}")
            reject_secrets(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            reject_secrets(item, f"{path}[{index}]")
    elif isinstance(value, str) and (
        _BEARER.search(value) or _KNOWN_TOKEN.search(value) or _PRIVATE_KEY.search(value)
    ):
        raise ValueError(f"credential-like value is not allowed at {path}")


class SharedStateManager:
    SCHEMA_VERSION = 1

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._state: dict[str, Any] = {}
        if self.path.exists():
            document = json.loads(
                self.path.read_text(encoding="utf-8"),
                parse_constant=reject_json_constant,
            )
            if not isinstance(document, dict):
                raise ValueError("shared state document must be a JSON object")
            if document.get("schema_version") != self.SCHEMA_VERSION or not isinstance(document.get("state"), dict):
                raise ValueError("unsupported shared state schema")
            reject_secrets(document["state"])
            self._state = document["state"]

    def get(self, key: str, default: Any = None) -> Any:
        return self._state.get(key, default)

    def set(self, key: str, value: Any) -> None:
        reject_secrets({key: value})
        json.dumps(value, allow_nan=False)
        self._state[key] = value
        self.save()

    def snapshot(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._state))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(
            {"schema_version": self.SCHEMA_VERSION, "state": self._state},
            indent=2,
            sort_keys=True,
        )
        fd, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=f".{self.path.name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as destination:
                destination.write(content)
                destination.flush()
                os.fsync(destination.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
