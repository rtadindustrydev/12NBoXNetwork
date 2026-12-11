from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from brain.model import ModelAdapter
from brain.model.needle3 import Needle3Adapter
from collaboration.protocol import CollaborationBus
from .config import ConfigurationManager
from .cognitive_engine import CognitiveEngine
from .coordinator import RuntimeCoordinator
from .diagnostics import RuntimeDiagnostics
from .evolution import ControlledEvolution
from .goals import AutonomousGoalEngine
from .memory import SharedMemory
from .messaging import InternalCommunicationLayer
from .modes import ModeProfile, select_mode
from .resources import (
    EnvironmentInspector,
    EnvironmentSnapshot,
    ResourceMonitor,
)
from .runtime import Network, create_network
from .state import SharedStateManager


@dataclass
class RuntimeServices:
    network: Network
    communication: InternalCommunicationLayer
    collaboration: CollaborationBus
    state: SharedStateManager
    memory: SharedMemory
    monitor: ResourceMonitor
    mode: ModeProfile
    coordinator: RuntimeCoordinator
    cognitive_engine: CognitiveEngine
    goals: AutonomousGoalEngine
    diagnostics: RuntimeDiagnostics
    evolution: ControlledEvolution
    config: ConfigurationManager
    needle3: Needle3Adapter
    model: ModelAdapter
    environment: EnvironmentSnapshot

    @classmethod
    def start(
        cls,
        *,
        config_path: str | Path = "config/default.json",
        state_path: str | Path = "memory/short_term/shared_state.json",
        memory_path: str | Path = "memory/experience/experiences.sqlite3",
        inspect_path: str | Path = ".",
        mode_override: str | None = None,
    ) -> "RuntimeServices":
        environment = EnvironmentInspector().inspect(inspect_path)
        config = ConfigurationManager(config_path)
        mode = select_mode(
            mode_override or config.get("resource_mode", "BALANCED"),
            environment,
            config.budget(),
        )
        monitor = ResourceMonitor(mode.budget)
        network = create_network(config.ensure_network_id())
        state = SharedStateManager(state_path)
        state.set("network_id", network.identity.network_id)
        memory = SharedMemory(memory_path)
        memory.enforce_retention(config.get("memory_retention", {
            "working": 2048,
            "episodic": 10000,
            "semantic": 10000,
            "procedural": 2048,
            "long_term": 10000,
            "context": 4096,
            "short_term": 2048,
            "experience": 10000,
            "error": 4096,
            "capability": 2048,
        }))
        communication = InternalCommunicationLayer(network.registry)
        collaboration = CollaborationBus(
            network.registry,
            audit_sink=lambda event: memory.record("experience", event),
        )
        coordinator = RuntimeCoordinator(network.registry, monitor)
        cognitive_engine = CognitiveEngine(
            network.registry,
            memory,
            monitor,
            retrieval_limit=mode.context_limit,
        )
        goals = AutonomousGoalEngine(cognitive_engine, memory)
        diagnostics = RuntimeDiagnostics()
        evolution = ControlledEvolution(
            cognitive_engine, memory, provenance="local_verified_execution_history"
        )
        needle3 = Needle3Adapter(
            audit_sink=lambda event: memory.record(
                "experience", {"kind": "needle3_audit", **event}
            )
        )
        model = ModelAdapter(
            model_path=config.get("model_path"),
            provider=config.get("model_provider", "local"),
            model_name=config.get("model_name"),
            base_url=config.get("ollama_base_url"),
            timeout_seconds=12.0,
            max_tokens=256,
        )
        return cls(
            network,
            communication,
            collaboration,
            state,
            memory,
            monitor,
            mode,
            coordinator,
            cognitive_engine,
            goals,
            diagnostics,
            evolution,
            config,
            needle3,
            model,
            environment,
        )

    def close(self) -> None:
        self.memory.close()

    def __enter__(self) -> "RuntimeServices":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
