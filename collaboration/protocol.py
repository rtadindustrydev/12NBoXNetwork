from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from heapq import heappop, heappush
from typing import Any, Callable
from uuid import uuid4

from core.registry import BoxRegistry
from core.resources import CooperativeCancellation
from core.state import reject_secrets

MESSAGE_KINDS = {
    "task_offer",
    "task_bid",
    "task_assigned",
    "progress",
    "result",
    "failure",
    "evidence_request",
    "clarification_request",
    "clarification_response",
}


@dataclass(frozen=True)
class CollaborationMessage:
    network_id: str
    correlation_id: str
    source_box: str
    target_box: str
    kind: str
    payload: dict[str, Any]
    ttl_ms: int
    priority: int = 0
    message_id: str = field(default_factory=lambda: str(uuid4()))
    schema_version: int = 1
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self) -> None:
        for field_name in (
            "network_id", "correlation_id", "source_box", "target_box", "message_id", "created_at"
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{field_name} must be a non-empty string")
        if self.schema_version != 1 or isinstance(self.schema_version, bool):
            raise ValueError("unsupported collaboration message schema version")
        if self.kind not in MESSAGE_KINDS:
            raise ValueError("unsupported collaboration message kind")
        if not isinstance(self.payload, dict):
            raise ValueError("collaboration payload must be an object")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int) or not 0 <= self.priority <= 100:
            raise ValueError("message priority must be between 0 and 100")
        if isinstance(self.ttl_ms, bool) or not isinstance(self.ttl_ms, int) or not 1 <= self.ttl_ms <= 300000:
            raise ValueError("message ttl_ms must be between 1 and 300000")
        reject_secrets(self.payload)
        json.dumps(asdict(self), ensure_ascii=False, allow_nan=False)

    def encode(self, *, max_bytes: int = 65536) -> str:
        encoded = json.dumps(asdict(self), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > max_bytes:
            raise ValueError("collaboration message exceeds configured byte limit")
        return encoded

    @classmethod
    def decode(cls, encoded: str, *, max_bytes: int = 65536) -> "CollaborationMessage":
        if not isinstance(encoded, str) or len(encoded.encode("utf-8")) > max_bytes:
            raise ValueError("invalid or oversized collaboration message")
        raw = json.loads(encoded)
        required = set(cls.__dataclass_fields__)
        if not isinstance(raw, dict) or set(raw) != required:
            raise ValueError("collaboration message fields do not match schema version 1")
        return cls(**raw)


class CollaborationBus:
    """Local priority mailbox with request correlation, TTL, and bounded waits."""

    def __init__(
        self,
        registry: BoxRegistry,
        *,
        max_queue: int = 64,
        max_bytes: int = 65536,
        audit_sink: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        if max_queue < 1 or max_bytes < 1:
            raise ValueError("collaboration bus limits must be positive")
        self.registry = registry
        self.max_queue = max_queue
        self.max_bytes = max_bytes
        self.audit_sink = audit_sink
        self._queues: dict[str, list[tuple[int, int, float, CollaborationMessage]]] = {}
        self._condition = threading.Condition()
        self._sequence = 0

    def send(self, message: CollaborationMessage) -> None:
        if message.network_id != self.registry.network_id:
            raise ValueError("collaboration message belongs to another network")
        self.registry.get(message.source_box)
        self.registry.get(message.target_box)
        message.encode(max_bytes=self.max_bytes)
        with self._condition:
            queue = self._queues.setdefault(message.target_box, [])
            if len(queue) >= self.max_queue:
                raise BufferError("collaboration mailbox is full")
            expiry = time.monotonic() + message.ttl_ms / 1000
            heappush(queue, (-message.priority, self._sequence, expiry, message))
            self._sequence += 1
            self._condition.notify_all()
        self._audit("message_sent", message)

    def metrics(self) -> dict[str, int]:
        with self._condition:
            depths = [len(queue) for queue in self._queues.values()]
            return {
                "queued_messages": sum(len(queue) for queue in self._queues.values()),
                "mailboxes": len(self._queues),
                "queue_capacity_per_mailbox": self.max_queue,
                "max_message_bytes": self.max_bytes,
                "saturated_mailboxes": sum(depth >= self.max_queue for depth in depths),
            }

    def receive(
        self,
        box_id: str,
        *,
        timeout_seconds: float,
        cancellation: CooperativeCancellation | None = None,
        correlation_id: str | None = None,
    ) -> CollaborationMessage:
        if timeout_seconds < 0:
            raise ValueError("timeout_seconds cannot be negative")
        self.registry.get(box_id)
        cancellation = cancellation or CooperativeCancellation()
        deadline = time.monotonic() + timeout_seconds
        with self._condition:
            while True:
                cancellation.check()
                queue = self._queues.setdefault(box_id, [])
                if correlation_id is None and queue:
                    result = self._take_live(queue)
                    self._audit("message_received", result)
                    return result
                if correlation_id is not None:
                    for index, (_, _, expires_at, message) in enumerate(queue):
                        if message.correlation_id == correlation_id:
                            queue[index] = queue[-1]
                            queue.pop()
                            if index < len(queue):
                                import heapq

                                heapq.heapify(queue)
                            if expires_at <= time.monotonic():
                                self._audit("message_expired", message)
                                raise TimeoutError("collaboration message expired")
                            self._audit("message_received", message)
                            return message
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._audit(
                        "receive_timeout",
                        box_id=box_id,
                        correlation_id=correlation_id,
                    )
                    raise TimeoutError("collaboration receive timed out")
                self._condition.wait(min(remaining, 0.05))

    def request(
        self,
        source_box: str,
        target_box: str,
        kind: str,
        payload: dict[str, Any],
        *,
        response_kind: str,
        timeout_seconds: float,
        priority: int = 50,
        cancellation: CooperativeCancellation | None = None,
    ) -> CollaborationMessage:
        if response_kind not in MESSAGE_KINDS:
            raise ValueError("unsupported expected response kind")
        if not 0 < timeout_seconds <= 300:
            raise ValueError("request timeout must be between 0 and 300 seconds")
        correlation_id = str(uuid4())
        self.send(
            CollaborationMessage(
                network_id=self.registry.network_id,
                correlation_id=correlation_id,
                source_box=source_box,
                target_box=target_box,
                kind=kind,
                payload=payload,
                ttl_ms=max(1, int(timeout_seconds * 1000)),
                priority=priority,
            )
        )
        response = self.receive(
            source_box,
            timeout_seconds=timeout_seconds,
            cancellation=cancellation,
            correlation_id=correlation_id,
        )
        if response.source_box != target_box or response.target_box != source_box:
            raise ValueError("correlated collaboration response has wrong endpoints")
        if response.kind != response_kind:
            raise ValueError(
                f"expected response {response_kind!r}, received {response.kind!r}"
            )
        return response

    @staticmethod
    def response_to(
        request: CollaborationMessage,
        *,
        kind: str,
        payload: dict[str, Any],
        ttl_ms: int = 30000,
        priority: int = 50,
    ) -> CollaborationMessage:
        return CollaborationMessage(
            network_id=request.network_id,
            correlation_id=request.correlation_id,
            source_box=request.target_box,
            target_box=request.source_box,
            kind=kind,
            payload=payload,
            ttl_ms=ttl_ms,
            priority=priority,
        )

    def _take_live(self, queue: list[tuple[int, int, float, CollaborationMessage]]) -> CollaborationMessage:
        while queue:
            _, _, expires_at, message = heappop(queue)
            if expires_at > time.monotonic():
                return message
            self._audit("message_expired", message)
        raise TimeoutError("no live collaboration messages are available")

    def _audit(self, event: str, message: CollaborationMessage | None = None, **fields: Any) -> None:
        if self.audit_sink is None:
            return
        record: dict[str, Any] = {"kind": "collaboration_audit", "event": event, **fields}
        if message is not None:
            record.update(
                {
                    "correlation_id": message.correlation_id,
                    "message_id": message.message_id,
                    "message_kind": message.kind,
                    "source_box": message.source_box,
                    "target_box": message.target_box,
                }
            )
        self.audit_sink(record)
