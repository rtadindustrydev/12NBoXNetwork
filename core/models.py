from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import math
from typing import Any
from uuid import uuid4


@dataclass
class BoxRecord:
    box_id: str
    network_id: str
    language: str
    status: str
    capabilities: list[str]
    resource_usage: dict[str, float]
    comm_endpoint: str
    health: float
    version: str

    def __post_init__(self) -> None:
        if not self.box_id or not self.network_id:
            raise ValueError("box_id and network_id are required")
        if self.language not in {"python", "cpp", "rust"}:
            raise ValueError("unsupported box language")
        if self.status not in {"ready", "busy", "degraded", "offline"}:
            raise ValueError("unsupported box status")
        if not 0.0 <= self.health <= 1.0:
            raise ValueError("health must be between 0 and 1")
        if any(not isinstance(item, str) or not item for item in self.capabilities):
            raise ValueError("capabilities must be non-empty strings")
        if any(
            not math.isfinite(value) or value < 0
            for value in self.resource_usage.values()
        ):
            raise ValueError("resource usage cannot be negative")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Message:
    network_id: str
    source_box: str
    target_box: str
    message_type: str
    payload: dict[str, Any]
    message_id: str = field(default_factory=lambda: str(uuid4()))
    schema_version: int = 1
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def __post_init__(self) -> None:
        if self.schema_version not in {1, 2} or isinstance(self.schema_version, bool):
            raise ValueError("unsupported message schema version")
        for value in (
            self.network_id,
            self.source_box,
            self.target_box,
            self.message_type,
            self.message_id,
            self.created_at,
        ):
            if not isinstance(value, str) or not value:
                raise ValueError("message string fields must be non-empty strings")
        if not isinstance(self.payload, dict):
            raise ValueError("message payload must be an object")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Message":
        required = {
            "network_id",
            "source_box",
            "target_box",
            "message_type",
            "payload",
            "message_id",
            "schema_version",
            "created_at",
        }
        if set(raw) != required:
            raise ValueError("message does not match the v1 JSON contract")
        if type(raw["schema_version"]) is not int or raw["schema_version"] not in {1, 2} or not isinstance(raw["payload"], dict):
            raise ValueError("unsupported message version or payload")
        if not all(isinstance(raw[key], str) and raw[key] for key in required - {"payload", "schema_version"}):
            raise ValueError("message string fields must be non-empty strings")
        return cls(**raw)
