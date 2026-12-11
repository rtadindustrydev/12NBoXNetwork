from __future__ import annotations

import json
import importlib.util
import subprocess
import threading
import time
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from brain.model import ModelAdapter, ModelUnavailable
from core.application import RuntimeServices
from core.config import ConfigurationManager
from core.coordinator import ExternalActionPermission, Goal, RuntimeCoordinator
from core.identity import UnifiedIdentityManager
from core.memory import SharedMemory
from core.messaging import InternalCommunicationLayer
from core.models import BoxRecord, Message
from core.registry import BoxRegistry
from core.resources import (
    CooperativeCancellation,
    EnvironmentInspector,
    EnvironmentSnapshot,
    ResourceBudget,
    ResourceMonitor,
    run_bounded,
)
from core.runtime import BOX_IDS, create_network
from core.state import SharedStateManager
from evaluation.scoring import DIMENSIONS, score_verified_tests
from evaluation.scoring.scoring import compare_scores

ROOT = Path(__file__).resolve().parents[1]


class IdentityAndRegistryTests(unittest.TestCase):
    def test_composed_runtime_shares_identity_memory_state_and_routing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with RuntimeServices.start(
                config_path=root / "config.json",
                state_path=root / "state.json",
                memory_path=root / "memory.sqlite",
                inspect_path=root,
            ) as runtime:
                self.assertEqual(len(runtime.network.registry.discover("box01")), 11)
                self.assertEqual(
                    runtime.state.get("network_id"), runtime.network.identity.network_id
                )
                self.assertIs(runtime.communication.registry, runtime.network.registry)
                self.assertIs(runtime.coordinator.registry, runtime.network.registry)
                runtime.memory.record("short_term", {"shared": True})
                self.assertEqual(len(runtime.memory.history("short_term")), 1)

    def test_twelve_unique_boxes_share_identity_and_discover_eleven(self) -> None:
        network = create_network("shared-network")
        boxes = network.registry.all()
        self.assertEqual(len(boxes), 12)
        self.assertEqual({box.box_id for box in boxes}, set(BOX_IDS))
        self.assertEqual(len({box.box_id for box in boxes}), 12)
        self.assertEqual({box.network_id for box in boxes}, {"shared-network"})
        for box in boxes:
            self.assertEqual(len(network.registry.discover(box.box_id)), 11)
            self.assertTrue(all(peer.box_id != box.box_id for peer in network.registry.discover(box.box_id)))
            self.assertEqual(
                set(box.to_dict()),
                {
                    "box_id", "network_id", "language", "status", "capabilities",
                    "resource_usage", "comm_endpoint", "health", "version",
                },
            )

    def test_identity_validation_registration_and_discovery_errors(self) -> None:
        identity = UnifiedIdentityManager("network")
        self.assertEqual(identity.box_id(1), "box01")
        with self.assertRaises(ValueError):
            identity.box_id(13)
        network = create_network("network")
        with self.assertRaises(ValueError):
            network.registry.register(network.registry.get("box01"))
        with self.assertRaises(ValueError):
            network.registry.register(
                BoxRecord("foreign", "other-network", "python", "ready", [], {}, "local", 1.0, "1")
            )
        with self.assertRaises(KeyError):
            network.registry.discover("unknown")

    def test_capability_routing_uses_health_and_resource_pressure(self) -> None:
        network = create_network(
            "routing",
            {"box01": ["search"], "box02": ["search"], "box03": ["other"]},
        )
        network.registry.get("box01").resource_usage["cpu_percent"] = 30
        network.registry.get("box02").resource_usage["cpu_percent"] = 5
        self.assertEqual(network.registry.route("search").box_id, "box02")
        network.registry.get("box02").health = 0.1
        self.assertEqual(network.registry.route("search").box_id, "box01")
        with self.assertRaises(LookupError):
            network.registry.route("missing")


class MessagingAndStateTests(unittest.TestCase):
    def test_internal_message_contract_routing_and_queue_bounds(self) -> None:
        network = create_network("messages")
        comms = InternalCommunicationLayer(network.registry, max_queue=1)
        message = Message("messages", "box01", "box02", "goal", {"text": "hello"})
        encoded = comms.encode(message)
        self.assertEqual(comms.decode(encoded), message)
        comms.send(message)
        with self.assertRaises(BufferError):
            comms.send(message)
        self.assertEqual(comms.receive("box02"), message)
        priority_comms = InternalCommunicationLayer(network.registry, max_queue=3)
        priority_comms.send(Message("messages", "box01", "box02", "low", {}), priority=5)
        priority_comms.send(Message("messages", "box01", "box02", "high", {}), priority=90)
        self.assertEqual(priority_comms.receive("box02").message_type, "high")
        self.assertEqual(priority_comms.receive("box02").message_type, "low")
        with self.assertRaises(ValueError):
            priority_comms.send(message, priority=101)
        with self.assertRaises(ValueError):
            comms.send(Message("foreign", "box01", "box02", "goal", {}))
        small_comms = InternalCommunicationLayer(network.registry, max_bytes=100)
        with self.assertRaises(ValueError):
            small_comms.send(Message("messages", "box01", "box02", "goal", {"x": "z" * 100}))
        with self.assertRaises(ValueError):
            comms.decode("[]")
        with self.assertRaises(ValueError):
            comms.decode('{"network_id":"messages","source_box":"box01","target_box":"box02","message_type":"x","payload":{"n":NaN},"message_id":"x","schema_version":1,"created_at":"now"}')
        with self.assertRaises(ValueError):
            Message.from_dict({"schema_version": True})

    def test_shared_json_state_persists_versions_and_rejects_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "state.json"
            state = SharedStateManager(path)
            state.set("goal", {"phase": 1})
            state = SharedStateManager(path)
            self.assertEqual(state.get("goal"), {"phase": 1})
            with self.assertRaises(ValueError):
                state.set("nested", {"settings": {"api_key": "do-not-store"}})
            with self.assertRaises(ValueError):
                state.set("note", "Bearer credential-is-not-stored")
            document = json.loads(path.read_text())
            document["schema_version"] = 999
            path.write_text(json.dumps(document))
            with self.assertRaises(ValueError):
                SharedStateManager(path)

    def test_memory_persistence_categories_secret_block_and_backup_restore(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "memory.sqlite"
            backup = Path(temporary) / "backup.sqlite"
            restored_path = Path(temporary) / "restored.sqlite"
            memory = SharedMemory(database)
            memory.record("experience", {"goal": "test", "score": {"reliability": 1.0}})
            memory.record("error", {"error_type": "timeout"})
            memory.record("capability", {"name": "search"})
            with self.assertRaises(ValueError):
                memory.record("short_term", {"token": "must not persist"})
            with self.assertRaises(ValueError):
                memory.record("short_term", {"not_json": float("nan")})
            with self.assertRaises(ValueError):
                memory.record("short_term", {"note": "AKIA1234567890ABCDEF"})
            self.assertEqual(len(memory.history()), 3)
            self.assertEqual(len(memory.history("error")), 1)
            memory.backup(backup)
            memory.close()
            with SharedMemory.restore(backup, restored_path) as restored:
                self.assertEqual(len(restored.history()), 3)
                self.assertEqual(restored.history("experience")[0]["data"]["goal"], "test")
            with self.assertRaises(FileNotFoundError):
                SharedMemory.restore(Path(temporary) / "missing.sqlite", restored_path)

    def test_configuration_identity_is_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "config.json"
            config = ConfigurationManager(path)
            identity = config.ensure_network_id()
            self.assertEqual(ConfigurationManager(path).ensure_network_id(), identity)
            self.assertEqual(config.get("model_name"), "smollm2:135m")
            self.assertGreater(config.budget().max_ram_bytes, 0)
            path.write_text('{"schema_version": 2}')
            with self.assertRaises(ValueError):
                ConfigurationManager(path)


class ResourcesAndSafetyTests(unittest.TestCase):
    def test_environment_inspection_reports_platform_resources_and_runtimes(self) -> None:
        snapshot = EnvironmentInspector().inspect(ROOT)
        self.assertTrue(snapshot.os_name)
        self.assertTrue(snapshot.architecture)
        self.assertGreater(snapshot.cpu_cores, 0)
        self.assertGreater(snapshot.free_storage_bytes, 0)
        self.assertIn("python3", snapshot.runtimes)

    def test_reduced_mode_and_cpu_ram_component_budgets_are_enforced(self) -> None:
        budget = ResourceBudget(max_cpu_percent=50, max_ram_bytes=100, max_active_components=2)
        monitor = ResourceMonitor(budget, reduced_ram_threshold=1024)
        snapshot = EnvironmentSnapshot("Linux", "test", "aarch64", 4, 4096, 0, 1000, {})
        self.assertTrue(monitor.reduced_mode(snapshot))
        self.assertTrue(monitor.allow_activation(0, 80, 40))
        self.assertFalse(monitor.allow_activation(0, 101, 10))
        monitor.reserve("one", 40, 80)
        self.assertFalse(monitor.allow_activation(1, 21, 1))
        with self.assertRaises(RuntimeError):
            monitor.reserve("two", 11, 10)
        monitor.release("one")
        monitor.reserve("two", 10, 10)
        monitor.release("two")
        with self.assertRaises(ValueError):
            ResourceBudget(max_cpu_percent=101)

    def test_runtime_coordinator_routes_and_releases_budget(self) -> None:
        network = create_network("coordinator", {"box01": ["summarize"]})
        monitor = ResourceMonitor(ResourceBudget(30, 128, 1))
        coordinator = RuntimeCoordinator(network.registry, monitor)
        goal = Goal("summarize", {"text": "bounded"}, 96, 25, "goal-1")
        self.assertEqual(coordinator.assign(goal).box_id, "box01")
        with self.assertRaises(RuntimeError):
            coordinator.assign(Goal("summarize", {}, 40, 10, "goal-2"))
        coordinator.complete("goal-1")
        self.assertEqual(coordinator.assign(Goal("summarize", {}, 40, 10, "goal-2")).box_id, "box01")

    def test_external_approval_cancellation_and_timeout_fail_explicitly(self) -> None:
        with self.assertRaises(PermissionError):
            ExternalActionPermission.require_approval("send email", approved=False)
        ExternalActionPermission.require_approval("send email", approved=True)
        cancellation = CooperativeCancellation()
        with self.assertRaises(PermissionError):
            run_bounded(
                ["python3", "-c", "pass"],
                timeout_seconds=1,
                cancellation=cancellation,
                approved=False,
            )
        cancellation.cancel()
        with self.assertRaises(InterruptedError):
            run_bounded(
                ["python3", "-c", "pass"],
                timeout_seconds=1,
                cancellation=cancellation,
                approved=True,
            )
        with self.assertRaises(subprocess.TimeoutExpired):
            run_bounded(
                ["python3", "-c", "import time; time.sleep(1)"],
                timeout_seconds=0.01,
                cancellation=CooperativeCancellation(),
                approved=True,
            )
        active_cancellation = CooperativeCancellation()
        outcome: list[BaseException] = []

        def cancellable_work() -> None:
            try:
                run_bounded(
                    ["python3", "-c", "import time; time.sleep(2)"],
                    timeout_seconds=3,
                    cancellation=active_cancellation,
                    approved=True,
                )
            except BaseException as error:
                outcome.append(error)

        worker = threading.Thread(target=cancellable_work)
        worker.start()
        time.sleep(0.05)
        active_cancellation.cancel()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(outcome), 1)
        self.assertIsInstance(outcome[0], InterruptedError)


class ScoringAndInterfaceTests(unittest.TestCase):
    def test_verified_score_math_and_historical_comparison(self) -> None:
        first = {dimension: 0.8 for dimension in DIMENSIONS}
        second = {dimension: 0.6 for dimension in DIMENSIONS}
        scores = score_verified_tests([
            {"test_id": "suite-a", "verified": True, "passed": True, "dimensions": first},
            {"test_id": "suite-b", "verified": True, "passed": False, "dimensions": second},
        ])
        self.assertEqual(set(scores), set(DIMENSIONS))
        self.assertEqual(set(scores.values()), {0.7})
        self.assertEqual(set(compare_scores(scores, first).values()), {-0.1})
        with self.assertRaises(ValueError):
            score_verified_tests([
                {"test_id": "unverified", "verified": False, "passed": True, "dimensions": first}
            ])

    def test_model_adapter_is_lazy_and_missing_model_is_explicit(self) -> None:
        adapter = ModelAdapter("/definitely/not/a/model")
        self.assertFalse(adapter.loaded)
        with self.assertRaises(ModelUnavailable):
            adapter.infer("test prompt")
        self.assertFalse(adapter.loaded)

    def test_ollama_adapter_generates_without_downloading(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return None

            def read(self):
                return b'{"response":"Local response"}'

        adapter = ModelAdapter(
            provider="ollama",
            model_name="smollm2:135m",
            base_url="http://127.0.0.1:11434",
        )
        with patch("brain.model.adapter.urlopen", return_value=FakeResponse()) as open_url:
            self.assertEqual(adapter.infer("Say hello."), "Local response")
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/generate")
        self.assertEqual(
            json.loads(request.data),
            {
                "model": "smollm2:135m",
                "prompt": "Say hello.",
                "stream": False,
                "options": {"num_predict": 64},
            },
        )
        self.assertFalse(adapter.loaded)

    def test_ollama_adapter_is_loopback_only_and_reports_unavailable_server(self) -> None:
        with self.assertRaisesRegex(ValueError, "loopback"):
            ModelAdapter(
                provider="ollama",
                model_name="smollm2:135m",
                base_url="https://example.com",
            )
        adapter = ModelAdapter(provider="ollama", model_name="smollm2:135m")
        with patch(
            "brain.model.adapter.urlopen", side_effect=OSError("connection refused")
        ):
            with self.assertRaisesRegex(ModelUnavailable, "Ollama inference failed"):
                adapter.infer("Say hello.")

    def test_ollama_per_call_timeout_is_bounded_by_adapter_timeout(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return None

            def read(self):
                return b'{"response":"Local response"}'

        adapter = ModelAdapter(
            provider="ollama",
            model_name="smollm2:135m",
            timeout_seconds=12,
        )
        with patch("brain.model.adapter.urlopen", return_value=FakeResponse()) as open_url:
            adapter.infer("Say hello.", timeout_seconds=3)
        self.assertEqual(open_url.call_args.kwargs["timeout"], 3)
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            adapter.infer("Say hello.", timeout_seconds=0)

    def test_all_box_language_entrypoints_share_the_json_contract_layout(self) -> None:
        schema = json.loads((ROOT / "core/message.schema.json").read_text())
        required = set(schema["required"])
        box_dirs = sorted((ROOT / "boxes").glob("box[0-9][0-9]"))
        self.assertEqual(len(box_dirs), 12)
        for number, box in enumerate(box_dirs, 1):
            self.assertEqual(box.name, f"box{number:02d}")
            self.assertTrue((box / "python/box.py").is_file())
            self.assertTrue((box / "cpp/CMakeLists.txt").is_file())
            self.assertTrue((box / "cpp/contract.cpp").is_file())
            self.assertTrue((box / "rust/Cargo.toml").is_file())
            self.assertTrue((box / "rust/src/lib.rs").is_file())
            self.assertTrue(
                (box / "rust/src/../../../../core/native/rust/message_contract.rs").resolve().is_file()
            )
            module_spec = importlib.util.spec_from_file_location(
                f"{box.name}_python_box", box / "python/box.py"
            )
            self.assertIsNotNone(module_spec)
            self.assertIsNotNone(module_spec.loader)
            module = importlib.util.module_from_spec(module_spec)
            module_spec.loader.exec_module(module)
            self.assertEqual(module.create_box("contract").box_id, box.name)
        message = Message("n", "box01", "box02", "event", {})
        self.assertEqual(set(message.to_dict()), required)
        self.assertEqual(message.schema_version, 1)


if __name__ == "__main__":
    unittest.main()
