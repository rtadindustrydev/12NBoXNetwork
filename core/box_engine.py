from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable
from uuid import uuid4

from .models import BoxRecord, Message
from .state import reject_secrets


CONTRACT_VERSION = 2
MAX_MESSAGE_BYTES = 65_536
MAX_CONTEXT_REFS = 32
MAX_EVENTS = 256


@dataclass
class BoxMetrics:
    cpu_percent: float = 0.0
    ram_bytes: int = 0
    tasks_started: int = 0
    tasks_succeeded: int = 0
    tasks_failed: int = 0
    cancellations: int = 0

    def snapshot(self) -> dict[str, Any]:
        return {
            "cpu_percent": round(max(0.0, min(100.0, self.cpu_percent)), 3),
            "ram_bytes": max(0, self.ram_bytes),
            "tasks_started": self.tasks_started,
            "tasks_succeeded": self.tasks_succeeded,
            "tasks_failed": self.tasks_failed,
            "cancellations": self.cancellations,
        }


class BoxEngine:
    """Stateful, in-process implementation shared by all Python box entrypoints."""

    def __init__(
        self,
        box_id: str,
        network_id: str | None = None,
        *,
        capabilities: Iterable[str] = (),
        memory_limit_bytes: int = 16 * 1024 * 1024,
        cpu_limit_percent: float = 100.0,
    ) -> None:
        if not isinstance(memory_limit_bytes, int) or memory_limit_bytes < 1:
            raise ValueError("memory_limit_bytes must be positive")
        if not isinstance(cpu_limit_percent, (int, float)) or not math.isfinite(cpu_limit_percent):
            raise ValueError("cpu_limit_percent must be finite")
        if not 1 <= int(cpu_limit_percent) <= 100:
            raise ValueError("cpu_limit_percent must be between 1 and 100")
        if not box_id or not box_id.startswith("box") or len(box_id) != 5:
            raise ValueError("invalid box_id")

        offered = {str(item) for item in capabilities if isinstance(item, str) and item}
        offered.update({"json_messages", "shared_memory", "task_execution"})
        self.box_id = box_id
        self.network_id = network_id or f"network-{box_id}"
        self.capabilities = set(offered)
        self.status = "ready"
        self.health = 1.0
        self.version = "4.0.0"
        self.memory_limit_bytes = memory_limit_bytes
        self.cpu_limit_percent = float(cpu_limit_percent)
        self.metrics = BoxMetrics()
        self._context: dict[str, dict[str, Any]] = {}
        self._events: list[dict[str, Any]] = []
        self._memory: list[dict[str, Any]] = []
        self._cancelled = False
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}

    def record(self, box_record: BoxRecord) -> BoxRecord:
        box_record.language = "python"
        box_record.status = self.status
        box_record.health = self.health
        box_record.capabilities = sorted(self.capabilities)
        box_record.resource_usage = self.metrics.snapshot()
        box_record.version = self.version
        return box_record

    def register_capabilities(self, capabilities: Iterable[str]) -> tuple[str, ...]:
        for capability in capabilities:
            if not isinstance(capability, str) or not capability or len(capability) > 128:
                raise ValueError("invalid capability")
            self.capabilities.add(capability)
        self._event("capabilities_updated", {"count": len(self.capabilities)})
        return tuple(sorted(self.capabilities))

    def register_capability(self, capability: str) -> tuple[str, ...]:
        return self.register_capabilities((capability,))

    def unregister_capability(self, capability: str) -> tuple[str, ...]:
        protected = {"json_messages", "shared_memory", "task_execution"}
        if capability not in protected:
            self.capabilities.discard(capability)
        return tuple(sorted(self.capabilities))

    def register_handler(
        self, capability: str, handler: Callable[[dict[str, Any]], dict[str, Any]]
    ) -> None:
        if capability not in self.capabilities:
            raise ValueError("capability is not registered")
        if not callable(handler):
            raise TypeError("handler must be callable")
        self._handlers[capability] = handler

    def negotiate(self, required: Iterable[str]) -> dict[str, Any]:
        required_set = set(required)
        unknown = sorted(required_set - self.capabilities)
        workload = self.metrics.snapshot()["tasks_started"] - self.metrics.snapshot()["tasks_succeeded"] - self.metrics.snapshot()["tasks_failed"]
        return {
            "box_id": self.box_id,
            "network_id": self.network_id,
            "accepted": not unknown and self.status in {"ready", "degraded"},
            "missing": unknown,
            "confidence": 1.0 if not unknown and self.health >= 0.5 else 0.0,
            "health": self.health,
            "workload": max(0, workload),
            "version": self.version,
        }

    def set_context(self, context_id: str, data: dict[str, Any], *, source: str) -> str:
        reject_secrets(data)
        if not isinstance(context_id, str) or not context_id:
            raise ValueError("context_id is required")
        if len(self._context) >= MAX_CONTEXT_REFS:
            raise ValueError("context reference limit reached")
        if context_id in self._context:
            raise ValueError("context exists; use evidence or replace API")
        encoded = json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
        if len(encoded) > MAX_MESSAGE_BYTES:
            raise ValueError("context exceeds bounded size")
        self._context[context_id] = {
            "data": data,
            "source": source,
            "created_at": time.time(),
            "integrity": __import__("hashlib").sha256(encoded).hexdigest(),
        }
        self._event("context_added", {"context_id": context_id, "source": source})
        return context_id

    def get_context(self, context_id: str) -> dict[str, Any]:
        if context_id not in self._context:
            raise KeyError("unknown context reference")
        item = self._context[context_id]
        return {"context_id": context_id, **item}

    def record_experience(self, category: str, record: dict[str, Any], evidence_refs: Iterable[str] = ()) -> int:
        if category not in {"experience", "error", "goal", "collaboration"}:
            raise ValueError("unsupported experience category")
        reject_secrets(record)
        if len(self._memory) >= 1024:
            raise ValueError("box memory retention limit reached")
        refs = tuple(dict.fromkeys(evidence_refs))
        if any(ref not in self._context for ref in refs):
            raise ValueError("unknown evidence context reference")
        payload = json.dumps(record, sort_keys=True, ensure_ascii=False)
        item = {
            "id": len(self._memory) + 1,
            "category": category,
            "record": record,
            "evidence_refs": list(refs),
            "integrity": __import__("hashlib").sha256(payload.encode()).hexdigest(),
        }
        self._memory.append(item)
        self._event("experience_recorded", {"category": category, "id": item["id"]})
        return item["id"]

    def execute(
        self,
        request: dict[str, Any],
        *,
        cancellation: Callable[[], bool] | None = None,
        approved_sensitive: bool = False,
    ) -> dict[str, Any]:
        started = time.monotonic()
        self.metrics.tasks_started += 1
        self._cancelled = False
        try:
            message = Message.from_dict(request) if "network_id" in request else None
            if message is None:
                raise ValueError("valid v1 message is required")
            payload = message.payload
            reject_secrets(payload)
            if payload.get("sensitive", False) and not approved_sensitive:
                raise PermissionError("sensitive operation requires approval")
            capability = payload.get("capability")
            if not isinstance(capability, str) or capability not in self.capabilities:
                raise LookupError("capability unavailable")
            context_refs = payload.get("context_refs", [])
            if not isinstance(context_refs, list) or len(context_refs) > MAX_CONTEXT_REFS:
                raise ValueError("invalid context_refs")
            if any(ref not in self._context for ref in context_refs):
                raise ValueError("unknown context reference")
            if cancellation and cancellation():
                self.metrics.cancellations += 1
                self._cancelled = True
                raise InterruptedError("cancelled")
            handler = self._handlers.get(capability)
            if handler is None:
                raise LookupError("handler unavailable")
            result = handler(
                {
                    "box_id": self.box_id,
                    "network_id": self.network_id,
                    "payload": payload,
                    "context_refs": context_refs,
                    "untrusted": payload.get("untrusted", True),
                }
            )
            reject_secrets(result)
            elapsed_ms = round((time.monotonic() - started) * 1000.0, 3)
            self.metrics.tasks_succeeded += 1
            self.metrics.cpu_percent = min(self.cpu_limit_percent, 100.0)
            self._event("task_succeeded", {"message_id": message.message_id, "elapsed_ms": elapsed_ms})
            return {
                "status": "succeeded",
                "box_id": self.box_id,
                "network_id": self.network_id,
                "message_id": str(uuid4()),
                "correlation_id": message.message_id,
                "schema_version": CONTRACT_VERSION,
                "elapsed_ms": elapsed_ms,
                "result": result,
                "uncertainty": 0.1,
                "help_required": False,
                "conflicts": [],
                "context_refs": context_refs,
            }
        except Exception as exc:
            self.metrics.tasks_failed += 1
            if isinstance(exc, InterruptedError):
                if not self._cancelled:
                    self.metrics.cancellations += 1
            elapsed_ms = round((time.monotonic() - started) * 1000.0, 3)
            self._event("task_failed", {"error_type": type(exc).__name__, "elapsed_ms": elapsed_ms})
            return {
                "status": "failed",
                "box_id": self.box_id,
                "network_id": self.network_id,
                "message_id": str(uuid4()),
                "correlation_id": request.get("message_id", ""),
                "schema_version": CONTRACT_VERSION,
                "elapsed_ms": elapsed_ms,
                "error": {"type": type(exc).__name__, "safe_message": str(exc)[:512]},
                "uncertainty": 1.0,
                "help_required": True,
                "conflicts": [],
                "context_refs": [],
            }

    def cancel(self) -> None:
        self._cancelled = True
        self.metrics.cancellations += 1
        self.status = "degraded"
        self._event("cancelled", {})

    def shutdown(self) -> dict[str, Any]:
        self.status = "offline"
        self._event("shutdown", {})
        return self.diagnostics()

    def diagnostics(self) -> dict[str, Any]:
        return {
            "box_id": self.box_id,
            "network_id": self.network_id,
            "status": self.status,
            "health": self.health,
            "version": self.version,
            "metrics": self.metrics.snapshot(),
            "context_count": len(self._context),
            "experience_count": len(self._memory),
            "recovery": "continue" if self.status != "offline" else "restart_explicitly",
            "cancellations": self.metrics.cancellations,
            "tasks_started": self.metrics.tasks_started,
            "tasks_succeeded": self.metrics.tasks_succeeded,
            "tasks_failed": self.metrics.tasks_failed,
        }

    def _event(self, kind: str, data: dict[str, Any]) -> None:
        self._events.append(
            {
                "kind": kind,
                "data": data,
                "time": time.time(),
                "box_id": self.box_id,
            }
        )
        if len(self._events) > MAX_EVENTS:
            del self._events[: len(self._events) - MAX_EVENTS]

    def events(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._events]
