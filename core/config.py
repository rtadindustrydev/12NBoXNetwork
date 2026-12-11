from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from .resources import ResourceBudget
from .state import reject_json_constant, reject_secrets
from .memory import MEMORY_TYPES


class ConfigurationManager:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if self.path.exists():
            self._config = json.loads(
                self.path.read_text(encoding="utf-8"),
                parse_constant=reject_json_constant,
            )
        else:
            self._config: dict[str, Any] = {
                "schema_version": 1,
                "network_id": None,
                "resource_mode": "BALANCED",
                "resource_budget": {
                    "max_cpu_percent": 80,
                    "max_ram_bytes": 536870912,
                    "max_active_components": 4,
                },
                "model_path": None,
                "model_provider": "local",
                "model_name": "smollm2:135m",
                "ollama_base_url": "http://127.0.0.1:11434",
            }
        if not isinstance(self._config, dict):
            raise ValueError("configuration document must be a JSON object")
        if self._config.get("schema_version") != 1:
            raise ValueError("unsupported configuration schema")
        if self._config.get("network_id") is not None and not isinstance(self._config["network_id"], str):
            raise ValueError("network_id must be a string or null")
        if self._config.get("model_path") is not None and not isinstance(self._config["model_path"], str):
            raise ValueError("model_path must be a string or null")
        model_provider = self._config.get("model_provider", "local")
        if not isinstance(model_provider, str) or model_provider not in {"local", "ollama"}:
            raise ValueError("model_provider must be local or ollama")
        if self._config.get("model_name") is not None and not isinstance(
            self._config["model_name"], str
        ):
            raise ValueError("model_name must be a string or null")
        model_name = self._config.get("model_name")
        if model_provider == "ollama" and (
            not isinstance(model_name, str) or not model_name.strip()
        ):
            raise ValueError("model_name is required when model_provider is ollama")
        if self._config.get("ollama_base_url") is not None and not isinstance(
            self._config["ollama_base_url"], str
        ):
            raise ValueError("ollama_base_url must be a string or null")
        if self._config.get("resource_mode", "BALANCED") not in {"LIGHT", "BALANCED", "FULL"}:
            raise ValueError("resource_mode must be LIGHT, BALANCED, or FULL")
        reject_secrets(self._config)
        self.budget()
        retention = self._config.get("memory_retention", {})
        if not isinstance(retention, dict) or set(retention) - MEMORY_TYPES:
            raise ValueError("memory_retention must contain supported memory categories")
        if any(
            isinstance(limit, bool) or not isinstance(limit, int) or limit < 1
            for limit in retention.values()
        ):
            raise ValueError("memory_retention limits must be positive integers")

    def budget(self) -> ResourceBudget:
        return ResourceBudget(**self._config["resource_budget"])

    def get(self, key: str, default: Any = None) -> Any:
        return self._config.get(key, default)

    def ensure_network_id(self) -> str:
        if not self._config.get("network_id"):
            self._config["network_id"] = str(uuid4())
            self.save()
        return self._config["network_id"]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(self._config, indent=2, sort_keys=True) + "\n"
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
