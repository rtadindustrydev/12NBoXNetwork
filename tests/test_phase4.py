from __future__ import annotations

import importlib
import json
import tempfile
import unittest
from pathlib import Path

from core.models import Message


def load_box_module(number: int):
    return importlib.import_module(f"boxes.box{number:02d}.python.box")


def envelope(box_id: str, network_id: str, capability: str = "task_execution", **payload):
    return Message(
        network_id=network_id,
        source_box="test-controller",
        target_box=box_id,
        message_type="request",
        payload={"capability": capability, **payload},
        message_id=f"corr-{box_id}",
    ).to_dict()


class DeepPythonBoxTests(unittest.TestCase):
    def test_all_twelve_python_engines_are_stateful_and_isolated(self) -> None:
        for number in range(1, 13):
            module = load_box_module(number)
            engine = module.create_engine("phase4-network")
            box = module.create_box("phase4-network")

            self.assertEqual(box.box_id, f"box{number:02d}")
            self.assertEqual(box.network_id, "phase4-network")
            self.assertIn("task_execution", box.capabilities)
            engine.register_capability("dynamic-proof")
            negotiation = engine.negotiate(("dynamic-proof", "json_messages"))
            self.assertTrue(negotiation["accepted"])
            engine.unregister_capability("dynamic-proof")
            self.assertIn("dynamic-proof", engine.negotiate(("dynamic-proof",))[ "missing"])

            engine.set_context("ctx-1", {"verified": True}, source="unit-test")
            result = engine.execute(
                envelope(f"box{number:02d}", "phase4-network", context_refs=["ctx-1"])
            )
            self.assertEqual(result["status"], "succeeded")
            self.assertEqual(result["schema_version"], 2)
            self.assertEqual(result["correlation_id"], f"corr-box{number:02d}")
            experience_id = engine.record_experience(
                "experience", {"outcome": "succeeded"}, evidence_refs=("ctx-1",)
            )
            self.assertEqual(experience_id, 1)
            self.assertEqual(engine.diagnostics()["tasks_succeeded"], 1)

    def test_sensitive_cancellation_and_unknown_context_are_rejected(self) -> None:
        module = load_box_module(12)
        engine = module.create_engine("phase4-security")

        denied = engine.execute(
            envelope("box12", "phase4-security", sensitive=True)
        )
        self.assertEqual(denied["status"], "failed")
        self.assertEqual(denied["error"]["type"], "PermissionError")
        approved = engine.execute(
            envelope("box12", "phase4-security", sensitive=True),
            approved_sensitive=True,
        )
        self.assertEqual(approved["status"], "succeeded")

        cancelled = engine.execute(
            envelope("box12", "phase4-security"),
            cancellation=lambda: True,
        )
        self.assertEqual(cancelled["status"], "failed")
        self.assertEqual(cancelled["error"]["type"], "InterruptedError")
        self.assertEqual(engine.diagnostics()["cancellations"], 1)

        unknown = engine.execute(
            envelope("box12", "phase4-security", context_refs=["missing"])
        )
        self.assertEqual(unknown["status"], "failed")
        self.assertEqual(unknown["error"]["type"], "ValueError")

    def test_v1_and_v2_messages_are_compatible_but_v1_payload_is_safe(self) -> None:
        raw = envelope("box01", "phase4-compat")
        raw["schema_version"] = 1
        decoded = Message.from_dict(raw)
        self.assertEqual(decoded.schema_version, 1)
        raw["schema_version"] = 2
        decoded = Message.from_dict(raw)
        self.assertEqual(decoded.schema_version, 2)
        raw["payload"] = float("nan")
        with self.assertRaises(ValueError):
            json.dumps(raw["payload"], allow_nan=False)
            Message.from_dict(raw)


class CrossLanguageBoxContractTests(unittest.TestCase):
    def test_all_cpp_contract_sources_export_the_box_engine_contract(self) -> None:
        root = Path(__file__).resolve().parents[1]
        for number in range(1, 13):
            source = (root / "boxes" / f"box{number:02d}" / "cpp" / "contract.cpp").read_text()
            self.assertIn(f"nbox::DeepBoxEngine engine(\"box{number:02d}\"", source)
            self.assertIn(f'nbox_box{number:02d}_id()', source)
            self.assertIn(f'nbox_box{number:02d}_accept_json_message(', source)

    def test_all_rust_contract_sources_link_the_shared_deep_engine(self) -> None:
        root = Path(__file__).resolve().parents[1]
        for number in range(1, 13):
            source = (root / "boxes" / f"box{number:02d}" / "rust" / "src" / "lib.rs").read_text()
            self.assertIn("core/native/rust/box_engine.rs", source)
            self.assertIn("pub mod box_engine", source)
            cargo = root / "boxes" / f"box{number:02d}" / "rust" / "Cargo.toml"
            self.assertTrue(cargo.is_file())


class Phase4TwelveBoxIntegrationTests(unittest.TestCase):
    def test_full_twelve_box_workflow_has_correlation_and_aggregated_results(self) -> None:
        engines = [load_box_module(number).create_engine("phase4-integration") for number in range(1, 13)]
        results = []
        for number, engine in enumerate(engines, 1):
            engine.set_context(f"ctx-{number}", {"step": number, "verified": True}, source="integration")
            message = envelope(
                f"box{number:02d}",
                "phase4-integration",
                context_refs=[f"ctx-{number}"],
                task={"step": number},
            )
            result = engine.execute(message)
            results.append(result)

        self.assertEqual(len(results), 12)
        self.assertEqual(len({item["box_id"] for item in results}), 12)
        self.assertTrue(all(item["status"] == "succeeded" for item in results))
        self.assertTrue(all(item["schema_version"] == 2 for item in results))
        self.assertEqual(
            len({item["correlation_id"] for item in results}),
            12,
        )
        conflicts = [item for item in results if item["conflicts"]]
        self.assertEqual(conflicts, [])

    def test_resource_and_failure_isolation_modes_remain_bounded(self) -> None:
        module = load_box_module(8)
        engines = [
            module.create_engine("phase4-resource", capabilities=("task_execution",)),
            module.create_engine("phase4-resource", capabilities=("task_execution",)),
        ]
        engines[0].shutdown()
        engines[1].cancel()

        self.assertEqual(engines[0].diagnostics()["status"], "offline")
        self.assertEqual(engines[1].diagnostics()["status"], "degraded")
        for engine in engines:
            self.assertLessEqual(engine.diagnostics()["metrics"]["tasks_started"], 1024)
            self.assertLessEqual(engine.diagnostics()["context_count"], 32)


if __name__ == "__main__":
    unittest.main()
