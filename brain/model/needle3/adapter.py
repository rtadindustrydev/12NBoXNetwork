from __future__ import annotations

import math
import json
import time
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from core.resources import CooperativeCancellation
from core.state import reject_secrets

from .schema import validate_schema, validate_schema_definition

BackendFactory = Callable[[], Any]


class ToolHandler(Protocol):
    def __call__(
        self,
        arguments: dict[str, Any],
        *,
        timeout_seconds: float,
        cancellation: CooperativeCancellation,
    ) -> dict[str, Any]: ...


class Needle3Unavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    returns: dict[str, Any]
    handler: ToolHandler
    external_action: bool = False

    def __post_init__(self) -> None:
        if (
            not isinstance(self.name, str)
            or not self.name
            or not isinstance(self.description, str)
            or not self.description
            or not callable(self.handler)
        ):
            raise ValueError("tool name, description, and callable handler are required")
        if not isinstance(self.external_action, bool):
            raise ValueError("external_action must be a boolean")
        validate_schema_definition(self.parameters)
        validate_schema_definition(self.returns)


class Needle3Adapter:
    """Local provider contract. No vendor package or API is assumed or imported."""

    def __init__(
        self,
        *,
        backend_factory: BackendFactory | None = None,
        audit_sink: Callable[[dict[str, Any]], None] | None = None,
        max_calls: int = 8,
        max_bytes: int = 65536,
    ) -> None:
        if max_calls < 1 or max_bytes < 1:
            raise ValueError("Needle 3 limits must be positive")
        self._factory = backend_factory
        self._backend: Any = None
        self._tools: dict[str, ToolSpec] = {}
        self._audit_sink = audit_sink
        self.max_calls = max_calls
        self.max_bytes = max_bytes

    @property
    def available(self) -> bool:
        return self._factory is not None

    def register_tool(self, tool: ToolSpec) -> None:
        if tool.name in self._tools:
            raise ValueError(f"duplicate Needle tool: {tool.name}")
        if tool.parameters.get("type") != "object":
            raise ValueError("tool parameter schema must describe an object")
        self._tools[tool.name] = tool

    def _load(self) -> Any:
        if self._backend is not None:
            return self._backend
        if self._factory is None:
            raise Needle3Unavailable(
                "Needle 3 is unavailable; install a provider that implements the local adapter contract"
            )
        backend = self._factory()
        if not all(callable(getattr(backend, name, None)) for name in ("engine", "extract", "embed")):
            raise Needle3Unavailable("provider does not implement engine, extract, and embed")
        self._backend = backend
        self._audit("provider_loaded")
        return backend

    def engine(
        self,
        prompt: str,
        *,
        timeout_seconds: float = 10.0,
        cancellation: CooperativeCancellation | None = None,
        approved_external_actions: bool = False,
    ) -> dict[str, Any]:
        cancellation = cancellation or CooperativeCancellation()
        self._validate_call(prompt, timeout_seconds)
        if not isinstance(approved_external_actions, bool):
            raise ValueError("approved_external_actions must be a boolean")
        reject_secrets(prompt)
        backend = self._load()
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        tool_call_count = 0
        deadline = time.monotonic() + timeout_seconds
        for _ in range(self.max_calls + 1):
            self._check(cancellation)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Needle 3 engine exceeded its workflow timeout")
            response = self._invoke(
                backend.engine,
                {"messages": messages, "tools": [self._tool_description(tool) for tool in self._tools.values()]},
                timeout_seconds=remaining,
                cancellation=cancellation,
            )
            if not isinstance(response, dict) or set(response) - {"tool_calls", "final"}:
                raise ValueError("engine response must contain only tool_calls and/or final")
            calls = response.get("tool_calls", [])
            if not isinstance(calls, list) or tool_call_count + len(calls) > self.max_calls:
                raise ValueError("engine tool_calls must be a bounded list")
            if not calls:
                final = response.get("final")
                if not isinstance(final, str) or not final:
                    raise ValueError("engine response requires a non-empty final string")
                self._validate_size({"final": final})
                self._audit("engine_completed")
                return {"final": final, "tool_call_count": tool_call_count}
            messages.append({"role": "assistant", "tool_calls": calls})
            for call in calls:
                self._check(cancellation)
                if (
                    not isinstance(call, dict)
                    or set(call) != {"name", "arguments"}
                    or not isinstance(call["name"], str)
                    or not call["name"]
                    or not isinstance(call["arguments"], dict)
                ):
                    raise ValueError("tool call requires exactly name and arguments")
                tool = self._tools.get(call["name"])
                if tool is None:
                    raise PermissionError("engine requested an unregistered tool")
                if tool.external_action and not approved_external_actions:
                    self._audit("external_tool_denied", tool=tool.name)
                    raise PermissionError(f"external tool {tool.name!r} requires explicit approval")
                validate_schema(call["arguments"], tool.parameters)
                reject_secrets(call["arguments"])
                tool_remaining = deadline - time.monotonic()
                if tool_remaining <= 0:
                    raise TimeoutError("Needle 3 engine exceeded its workflow timeout")
                tool_started = time.monotonic()
                try:
                    result = tool.handler(
                        call["arguments"],
                        timeout_seconds=tool_remaining,
                        cancellation=cancellation,
                    )
                except Exception as error:
                    self._audit("tool_failed", tool=tool.name, error_type=type(error).__name__)
                    raise
                if time.monotonic() - tool_started > tool_remaining:
                    self._audit("tool_timeout", tool=tool.name)
                    raise TimeoutError("Needle 3 tool exceeded its timeout contract")
                if not isinstance(result, dict):
                    raise ValueError("tool handler must return a JSON object")
                validate_schema(result, tool.returns)
                reject_secrets(result)
                self._validate_size(result)
                self._audit(
                    "tool_invoked",
                    tool=tool.name,
                    external_action=tool.external_action,
                    approved=approved_external_actions,
                )
                messages.append({"role": "tool", "name": tool.name, "result": result})
                tool_call_count += 1
        raise TimeoutError("Needle 3 engine exceeded the configured tool-call limit")

    def extract(
        self,
        text: str,
        schema: dict[str, Any],
        *,
        timeout_seconds: float = 10.0,
        cancellation: CooperativeCancellation | None = None,
    ) -> dict[str, Any]:
        cancellation = cancellation or CooperativeCancellation()
        self._validate_call(text, timeout_seconds)
        reject_secrets(text)
        backend = self._load()
        result = self._invoke(
            backend.extract,
            {"text": text, "schema": schema},
            timeout_seconds=timeout_seconds,
            cancellation=cancellation,
        )
        if not isinstance(result, dict):
            raise ValueError("extraction backend must return a JSON object")
        validate_schema(result, schema)
        reject_secrets(result)
        self._validate_size(result)
        self._audit("extraction_completed")
        return result

    def embed(
        self,
        texts: list[str],
        *,
        timeout_seconds: float = 10.0,
        cancellation: CooperativeCancellation | None = None,
    ) -> list[list[float]]:
        cancellation = cancellation or CooperativeCancellation()
        if not texts or len(texts) > 256 or any(not isinstance(text, str) or not text for text in texts):
            raise ValueError("embedding requires 1..256 non-empty texts")
        self._validate_call(" ".join(texts), timeout_seconds)
        for text in texts:
            reject_secrets(text)
        backend = self._load()
        vectors = self._invoke(
            backend.embed,
            {"texts": texts},
            timeout_seconds=timeout_seconds,
            cancellation=cancellation,
        )
        if (
            not isinstance(vectors, list)
            or len(vectors) != len(texts)
            or not vectors
            or any(not isinstance(vector, list) or not vector for vector in vectors)
        ):
            raise ValueError("embedding backend returned an invalid vector set")
        dimensions = len(vectors[0])
        for vector in vectors:
            if len(vector) != dimensions or any(
                isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                for value in vector
            ):
                raise ValueError("embedding vectors must be finite and have equal dimensions")
        self._audit("embedding_completed", vector_count=len(vectors), dimensions=dimensions)
        return vectors

    def similarity_search(
        self,
        query: str,
        documents: list[str],
        *,
        limit: int = 5,
        timeout_seconds: float = 10.0,
        cancellation: CooperativeCancellation | None = None,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= len(documents):
            raise ValueError("similarity search limit must be within document count")
        vectors = self.embed(
            [query, *documents],
            timeout_seconds=timeout_seconds,
            cancellation=cancellation,
        )
        query_vector = vectors[0]
        query_norm = math.sqrt(sum(value * value for value in query_vector))
        ranked = []
        for index, vector in enumerate(vectors[1:]):
            norm = math.sqrt(sum(value * value for value in vector))
            similarity = (
                sum(left * right for left, right in zip(query_vector, vector))
                / (query_norm * norm)
                if query_norm and norm
                else 0.0
            )
            ranked.append({"text": documents[index], "similarity": round(similarity, 6)})
        return sorted(ranked, key=lambda item: (-item["similarity"], item["text"]))[:limit]

    @staticmethod
    def _tool_description(tool: ToolSpec) -> dict[str, Any]:
        return {"name": tool.name, "description": tool.description, "parameters": tool.parameters}

    def _invoke(
        self,
        method: Callable[..., Any],
        request: dict[str, Any],
        *,
        timeout_seconds: float,
        cancellation: CooperativeCancellation,
    ) -> Any:
        self._validate_size(request)
        started = time.monotonic()
        try:
            response = method(
                request,
                timeout_seconds=timeout_seconds,
                cancellation=cancellation,
            )
        except Exception as error:
            self._audit(
                "provider_call_failed",
                method=getattr(method, "__name__", "unknown"),
                error_type=type(error).__name__,
            )
            raise
        self._check(cancellation)
        if time.monotonic() - started > timeout_seconds:
            self._audit(
                "provider_call_timeout",
                method=getattr(method, "__name__", "unknown"),
            )
            raise TimeoutError("Needle 3 provider exceeded its timeout contract")
        self._validate_size(response)
        return response

    def _validate_call(self, text: str, timeout_seconds: float) -> None:
        if not isinstance(text, str) or not text or len(text.encode("utf-8")) > self.max_bytes:
            raise ValueError("Needle 3 input must be non-empty and within the byte limit")
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be finite and positive")

    def _validate_size(self, value: Any) -> None:
        reject_secrets(value)
        encoded = json.dumps(
            value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
        if len(encoded.encode("utf-8")) > self.max_bytes:
            raise ValueError("Needle 3 message exceeds the configured byte limit")

    @staticmethod
    def _check(cancellation: CooperativeCancellation) -> None:
        cancellation.check()

    def _audit(self, event: str, **fields: Any) -> None:
        record = {"event": event, **fields}
        if self._audit_sink is not None:
            self._audit_sink(record)
