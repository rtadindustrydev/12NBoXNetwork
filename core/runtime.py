from __future__ import annotations

from dataclasses import dataclass

from .capabilities import CapabilityRegistry
from .config import ConfigurationManager
from .identity import UnifiedIdentityManager
from .models import BoxRecord
from .registry import BoxRegistry

BOX_IDS = tuple(f"box{number:02d}" for number in range(1, 13))
BASE_CAPABILITIES = ("json_messages", "shared_memory", "task_execution")


@dataclass(frozen=True)
class Network:
    identity: UnifiedIdentityManager
    registry: BoxRegistry
    capabilities: CapabilityRegistry


def create_network(
    network_id: str | None = None,
    capability_assignments: dict[str, list[str]] | None = None,
) -> Network:
    identity = UnifiedIdentityManager(network_id)
    registry = BoxRegistry(identity.network_id)
    capabilities = CapabilityRegistry()
    assignments = capability_assignments or {}
    unknown_ids = set(assignments) - set(BOX_IDS)
    if unknown_ids:
        raise ValueError(f"unknown box ids in capability assignments: {sorted(unknown_ids)}")
    for box_id in BOX_IDS:
        box = BoxRecord(
            box_id=box_id,
            network_id=identity.network_id,
            language="python",
            status="ready",
            capabilities=list(assignments.get(box_id, BASE_CAPABILITIES)),
            resource_usage={"cpu_percent": 0.0, "ram_percent": 0.0},
            comm_endpoint=f"internal://{identity.network_id}/{box_id}",
            health=1.0,
            version="1.0.0",
        )
        registry.register(box)
        capabilities.register(box)
    return Network(identity, registry, capabilities)


def create_configured_network(config_path: str) -> Network:
    config = ConfigurationManager(config_path)
    return create_network(config.ensure_network_id())
