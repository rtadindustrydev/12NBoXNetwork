from __future__ import annotations

import json
import heapq
import threading
from collections import defaultdict
from typing import Any

from .models import Message
from .registry import BoxRegistry


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant is not allowed: {value}")


class InternalCommunicationLayer:
    def __init__(self, registry: BoxRegistry, *, max_queue: int = 64, max_bytes: int = 65536):
        if max_queue < 1 or max_bytes < 1:
            raise ValueError("message limits must be positive")
        self.registry = registry
        self.max_queue = max_queue
        self.max_bytes = max_bytes
        self._queues: dict[str, list[tuple[int, int, Message]]] = defaultdict(list)
        self._lock = threading.Lock()
        self._sequence = 0

    def send(self, message: Message, *, priority: int = 0) -> None:
        if not isinstance(priority, int) or isinstance(priority, bool) or not 0 <= priority <= 100:
            raise ValueError("message priority must be an integer between 0 and 100")
        if message.network_id != self.registry.network_id:
            raise ValueError("message belongs to a different network")
        self.registry.get(message.source_box)
        self.registry.get(message.target_box)
        encoded = json.dumps(
            message.to_dict(), separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
        if len(encoded.encode("utf-8")) > self.max_bytes:
            raise ValueError("message exceeds configured byte limit")
        self.decode(encoded, max_bytes=self.max_bytes)
        with self._lock:
            queue = self._queues[message.target_box]
            if len(queue) >= self.max_queue:
                raise BufferError("recipient message queue is full")
            heapq.heappush(queue, (-priority, self._sequence, message))
            self._sequence += 1

    def receive(self, box_id: str) -> Message | None:
        self.registry.get(box_id)
        with self._lock:
            queue = self._queues[box_id]
            return heapq.heappop(queue)[2] if queue else None

    def metrics(self) -> dict[str, int]:
        with self._lock:
            depths = [len(queue) for queue in self._queues.values()]
            return {
                "queued_messages": sum(len(queue) for queue in self._queues.values()),
                "mailboxes": len(self._queues),
                "queue_capacity_per_mailbox": self.max_queue,
                "max_message_bytes": self.max_bytes,
                "saturated_mailboxes": sum(depth >= self.max_queue for depth in depths),
            }

    @staticmethod
    def encode(message: Message) -> str:
        return json.dumps(
            message.to_dict(), separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )

    @staticmethod
    def decode(payload: str, *, max_bytes: int = 65536) -> Message:
        if len(payload.encode("utf-8")) > max_bytes:
            raise ValueError("message exceeds configured byte limit")
        raw: Any = json.loads(payload, parse_constant=_reject_json_constant)
        if not isinstance(raw, dict):
            raise ValueError("message must be a JSON object")
        return Message.from_dict(raw)
