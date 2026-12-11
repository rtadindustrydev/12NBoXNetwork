from __future__ import annotations

import json
import math
import os
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from typing import Any


class ModelUnavailable(RuntimeError):
    pass


class ModelAdapter:
    """Lazy local model boundary; this adapter never downloads models."""

    def __init__(
        self,
        model_path: str | Path | None = None,
        *,
        provider: str | None = None,
        model_name: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float = 90.0,
        max_tokens: int = 64,
    ) -> None:
        self.model_path = Path(model_path or os.environ.get("NBOX_MODEL_PATH", "models/needle3"))
        self.provider = (
            provider if provider is not None else os.environ.get("NBOX_MODEL_PROVIDER", "local")
        )
        self.model_name = (
            model_name if model_name is not None else os.environ.get("NBOX_OLLAMA_MODEL")
        )
        self.base_url = (
            base_url
            if base_url is not None
            else os.environ.get("NBOX_OLLAMA_HOST", "http://127.0.0.1:11434")
        )
        self.timeout_seconds = timeout_seconds
        self.max_tokens = max_tokens
        self._loaded: Any = None
        if not isinstance(self.provider, str) or self.provider not in {"local", "ollama"}:
            raise ValueError("model provider must be local or ollama")
        if self.provider == "ollama":
            if (
                not isinstance(self.model_name, str)
                or not self.model_name.strip()
                or any(character.isspace() for character in self.model_name)
            ):
                raise ValueError("an Ollama model name is required")
            if not isinstance(self.base_url, str):
                raise ValueError("Ollama endpoint must be a loopback URL")
            parsed_url = urlsplit(self.base_url)
            if (
                parsed_url.scheme not in {"http", "https"}
                or parsed_url.hostname not in {"localhost", "127.0.0.1", "::1"}
                or parsed_url.username is not None
                or parsed_url.password is not None
                or parsed_url.path not in {"", "/"}
                or parsed_url.query
                or parsed_url.fragment
            ):
                raise ValueError("Ollama endpoint must be a loopback URL")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be finite and positive")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise ValueError("max_tokens must be a positive integer")

    @property
    def loaded(self) -> bool:
        return self._loaded is not None

    def load(self) -> Any:
        if self._loaded is not None:
            return self._loaded
        if not self.model_path.is_file():
            raise ModelUnavailable(f"configured local model is missing: {self.model_path}")
        raise ModelUnavailable(
            "no Needle 3 backend is configured; model loading remains isolated and opt-in"
        )

    def infer(self, prompt: str, *, timeout_seconds: float | None = None) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        if self.provider == "ollama":
            timeout = self.timeout_seconds
            if timeout_seconds is not None:
                if (
                    isinstance(timeout_seconds, bool)
                    or not isinstance(timeout_seconds, (int, float))
                    or not math.isfinite(timeout_seconds)
                    or timeout_seconds <= 0
                ):
                    raise ValueError("timeout_seconds must be finite and positive")
                timeout = min(timeout, float(timeout_seconds))
            return self._infer_ollama(prompt, timeout_seconds=timeout)
        backend = self.load()
        return backend.infer(prompt)

    def _infer_ollama(self, prompt: str, *, timeout_seconds: float) -> str:
        request = Request(
            f"{self.base_url.rstrip('/')}/api/generate",
            data=json.dumps(
                {
                    "model": self.model_name,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"num_predict": self.max_tokens},
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError, OSError) as error:
            raise ModelUnavailable(f"Ollama inference failed: {error}") from error
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ModelUnavailable("Ollama returned an invalid response") from error
        result = payload.get("response") if isinstance(payload, dict) else None
        if not isinstance(result, str) or not result.strip():
            raise ModelUnavailable("Ollama response did not contain generated text")
        return result
