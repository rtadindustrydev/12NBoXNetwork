from __future__ import annotations

import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

from collaboration.conflict_resolution import ConflictResolver
from collaboration.task_negotiation import TaskNegotiator
from core.adaptive import AdaptiveRouter
from core.cognitive_engine import CognitiveEngine
from core.decision_engine import Evidence, EvidenceKind, ReasoningEngine
from core.memory import MEMORY_TYPES, SharedMemory
from core.modes import ResourceMode, select_mode
from core.orchestration import CognitiveRequest, CognitiveStep
from core.resources import EnvironmentSnapshot, ResourceBudget, ResourceMonitor
from core.runtime import create_network
from core.resources import CooperativeCancellation
from learning.experience_analysis import ExperienceAnalyzer
from learning.improvement_engine import ReversibleRoutingPolicy
from learning.pattern_detection import RegressionChecker
from evaluation.benchmarking import summarize_latencies
from evaluation.validation import validate_json_output


class Phase2MemoryTests(unittest.TestCase):
    def test_v1_memory_migrates_without_losing_records_and_adds_categories(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "legacy.sqlite"
            with closing(sqlite3.connect(path)) as database, database:
                database.execute(
                    """CREATE TABLE memory (
                        id INTEGER PRIMARY KEY,
                        schema_version INTEGER NOT NULL,
                        category TEXT NOT NULL CHECK(category IN
                            ('short_term','long_term','experience','error','capability')),
                        created_at TEXT NOT NULL,
                        data_json TEXT NOT NULL
                    )"""
                )
                database.execute("CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                database.execute("INSERT INTO metadata VALUES('schema_version','1')")
                database.execute(
                    "INSERT INTO memory VALUES(1,1,'experience','2026-01-01T00:00:00+00:00','{\"task\":\"green field\"}')"
                )
            with SharedMemory(path) as memory:
                self.assertEqual(memory.SCHEMA_VERSION, 2)
                self.assertEqual(memory.history("experience")[0]["data"]["task"], "green field")
                for category in ("working", "episodic", "semantic", "procedural", "context"):
                    memory.record(category, {"terms": ["green", "field"]})
                self.assertTrue({"working", "episodic", "semantic", "procedural", "context"}.issubset(MEMORY_TYPES))
                matches = memory.search("green field")
                self.assertGreaterEqual(len(matches), 2)
                self.assertGreater(matches[0]["similarity"], 0)
                consolidated = memory.consolidate([2], target_type="semantic")
                self.assertEqual(memory.history("semantic")[-1]["data"]["source_record_id"], 2)
                self.assertEqual(len(consolidated), 1)

    def test_memory_search_validates_categories_and_consolidation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, SharedMemory(
            Path(temporary) / "memory.sqlite"
        ) as memory:
            memory.record("episodic", {"topic": "weather patterns"})
            with self.assertRaises(ValueError):
                memory.search("weather", categories={"not-a-memory-type"})
            with self.assertRaises(ValueError):
                memory.consolidate([1], target_type="working")
            with self.assertRaises(KeyError):
                memory.consolidate([99])


class AdaptiveRoutingAndLearningTests(unittest.TestCase):
    def test_benchmark_and_output_validation_are_measurable_and_bounded(self) -> None:
        summary = summarize_latencies([2.0, 1.0, 3.0, 4.0])
        self.assertEqual(summary["sample_count"], 4)
        self.assertEqual(summary["median_ms"], 2.5)
        self.assertEqual(validate_json_output({"ok": True}), {"ok": True})
        with self.assertRaises(ValueError):
            summarize_latencies([float("nan")])
        with self.assertRaises(ValueError):
            validate_json_output({"api_key": "must not be output"})

    def test_reasoner_keeps_evidence_classes_and_confidence_separate(self) -> None:
        reasoner = ReasoningEngine()
        result = reasoner.assess(
            "verify the bounded operation",
            [
                Evidence(
                    "bounded operation verified",
                    EvidenceKind.VERIFIED_FACT,
                    "test-record",
                    0.8,
                    "verification-abc",
                ),
                Evidence(
                    "bounded operation might succeed",
                    EvidenceKind.HYPOTHESIS,
                    "reasoning",
                    0.4,
                ),
                Evidence(
                    "model suggests bounded operation",
                    EvidenceKind.MODEL_SUGGESTION,
                    "adapter-proposal",
                    0.95,
                ),
            ],
            proposed_conclusion="bounded operation verified",
            context={"retrieved_count": 0},
            decomposition=("step-a:validate",),
        )
        self.assertEqual(len(result.verified_facts), 1)
        self.assertEqual(len(result.hypotheses), 1)
        self.assertEqual(len(result.model_suggestions), 1)
        self.assertEqual(result.confidence, 0.8)
        self.assertAlmostEqual(result.uncertainty, 0.2)
        self.assertEqual(result.verification, "supported_by_verified_fact")
        retrieved_only = reasoner.assess(
            "weather", [
                Evidence("weather is sunny", EvidenceKind.RETRIEVED, "memory:1", 0.9)
            ], proposed_conclusion="weather is sunny",
        )
        self.assertLess(retrieved_only.confidence, 0.5)

    def test_health_workload_history_and_capability_drive_dynamic_routing(self) -> None:
        network = create_network(
            "adaptive",
            {f"box{number:02d}": ["summarize"] for number in range(1, 13)},
        )
        with tempfile.TemporaryDirectory() as temporary, SharedMemory(
            Path(temporary) / "memory.sqlite"
        ) as memory:
            for _ in range(6):
                memory.record(
                    "episodic",
                    {"kind": "step_execution", "box_id": "box03", "capability": "summarize", "succeeded": True},
                )
            network.registry.get("box01").resource_usage["cpu_percent"] = 95
            router = AdaptiveRouter(network.registry, memory)
            self.assertEqual(router.candidates("summarize")[0].box_id, "box03")
            network.registry.get("box03").health = 0.2
            self.assertNotIn("box03", {candidate.box_id for candidate in router.candidates("summarize")})
            negotiator = TaskNegotiator(router)
            bids = negotiator.negotiate("summarize", priority=90)
            self.assertEqual(ConflictResolver.choose_bid(bids).priority, 90)
            self.assertEqual(router.candidates("missing"), [])

    def test_experience_analysis_and_reversible_policy_updates_are_gated(self) -> None:
        network = create_network("policy")
        with tempfile.TemporaryDirectory() as temporary, SharedMemory(
            Path(temporary) / "memory.sqlite"
        ) as memory:
            router = AdaptiveRouter(network.registry, memory)
            policy = ReversibleRoutingPolicy(router, memory)
            report = RegressionChecker.compare(8, 10, 9, 10, minimum_samples=3)
            self.assertTrue(report.passed)
            updated = {
                "health": 0.25,
                "reliability": 0.45,
                "readiness": 0.15,
                "workload": 0.15,
            }
            with self.assertRaises(PermissionError):
                policy.apply(updated, report=report, approved=False)
            update_id = policy.apply(updated, report=report, approved=True)
            self.assertEqual(router.weights, updated)
            self.assertEqual(ExperienceAnalyzer(memory).summary()["execution_count"], 0)
            newer = {
                "health": 0.20,
                "reliability": 0.50,
                "readiness": 0.15,
                "workload": 0.15,
            }
            newer_id = policy.apply(newer, report=report, approved=True)
            with self.assertRaises(ValueError):
                policy.rollback(update_id, approved=True)
            policy.rollback(newer_id, approved=True)
            policy.rollback(update_id, approved=True)
            self.assertEqual(sum(router.weights.values()), 1)
            self.assertNotEqual(router.weights, updated)
            self.assertEqual(
                [item["data"]["kind"] for item in memory.history("procedural")],
                [
                    "routing_policy_update",
                    "routing_policy_update",
                    "routing_policy_rollback",
                    "routing_policy_rollback",
                ],
            )
            failing = RegressionChecker.compare(9, 10, 2, 10, allowed_drop=0.05)
            with self.assertRaises(ValueError):
                policy.apply(updated, report=failing, approved=True)

    def test_resource_modes_are_limited_and_degrade_for_low_available_ram(self) -> None:
        normal = EnvironmentSnapshot(
            "Linux", "r", "aarch64", 8, 2 * 1024**3, 1800 * 1024**2, 1000, {}
        )
        low = EnvironmentSnapshot(
            "Linux", "r", "aarch64", 8, 1024**3, 200 * 1024**2, 1000, {}
        )
        budget = ResourceBudget(80, 512 * 1024 * 1024, 4)
        light = select_mode("LIGHT", normal, budget)
        balanced = select_mode("BALANCED", normal, budget)
        full = select_mode("FULL", normal, budget)
        forced_light = select_mode("FULL", low, budget)
        self.assertEqual(light.mode, ResourceMode.LIGHT)
        self.assertEqual(balanced.mode, ResourceMode.BALANCED)
        self.assertEqual(full.mode, ResourceMode.FULL)
        self.assertEqual(forced_light.mode, ResourceMode.LIGHT)
        self.assertLess(light.budget.max_ram_bytes, balanced.budget.max_ram_bytes)
        self.assertLess(balanced.budget.max_active_components, full.budget.max_active_components)
        with self.assertRaises(ValueError):
            select_mode("unbounded", normal, budget)


class CognitiveIntegrationTests(unittest.TestCase):
    def _engine(self, root: str, network_id: str = "cognitive"):
        network = create_network(
            network_id,
            {f"box{number:02d}": ["transform"] for number in range(1, 13)},
        )
        memory = SharedMemory(Path(root) / "memory.sqlite")
        monitor = ResourceMonitor(ResourceBudget(60, 256 * 1024 * 1024, 2))
        return network, memory, monitor, CognitiveEngine(network.registry, memory, monitor)

    def test_full_twelve_box_pipeline_collaboration_and_conditional_step(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            network, memory, _monitor, engine = self._engine(temporary, "twelve-box")

            def execute(context, _cancellation):
                box_id = context["box_id"]
                network.registry.get(box_id).health = 0.4
                return {"box_id": box_id, "continue": True}

            for box in network.registry.all():
                engine.register_handler(box.box_id, "transform", execute)
            steps = tuple(
                CognitiveStep(f"step{index:02d}", "transform", {"index": index})
                for index in range(12)
            ) + (
                CognitiveStep(
                    "conditional",
                    "transform",
                    requires=("step00",),
                    condition={"path": "steps.step00.result.continue", "equals": False},
                ),
            )
            result = engine.run(
                CognitiveRequest(
                    "coordinate a unified shared task",
                    steps=steps,
                    max_steps=16,
                    verified_facts=(
                        Evidence(
                            "prepared capability-routed work steps are authorized",
                            EvidenceKind.VERIFIED_FACT,
                            "test-fixture",
                            0.9,
                            "fixture-authorization-1",
                        ),
                    ),
                )
            )
            self.assertEqual(result.status, "succeeded")
            selected = {
                result.steps[f"step{index:02d}"]["box_id"] for index in range(12)
            }
            self.assertEqual(selected, {f"box{index:02d}" for index in range(1, 13)})
            self.assertEqual(result.steps["conditional"]["reason"], "condition_not_met")
            self.assertEqual(
                result.trace,
                (
                    "INPUT", "UNDERSTANDING", "CONTEXT_RETRIEVAL", "TASK_DECOMPOSITION",
                    "REASONING", "PLANNING", "BOX_COLLABORATION", "EXECUTION",
                    "EVALUATION", "FINAL_OUTPUT",
                ),
            )
            self.assertEqual(result.reasoning["verification"], "supported_by_verified_fact")
            self.assertEqual(len(memory.history("episodic")), 13)
            self.assertTrue(all(box.network_id == "twelve-box" for box in network.registry.all()))
            memory.close()

    def test_provider_failure_falls_back_and_updates_future_routing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            network, memory, monitor, engine = self._engine(temporary, "fallback")
            for number in range(2, 13):
                network.registry.get(f"box{number:02d}").resource_usage["cpu_percent"] = 100
            engine.register_handler(
                "box01", "transform",
                lambda _context, _cancellation: (_ for _ in ()).throw(RuntimeError("safe test failure")),
            )
            engine.register_handler(
                "box02", "transform",
                lambda _context, _cancellation: {"result": "recovered"},
            )
            for number in range(3, 13):
                engine.register_handler(
                    f"box{number:02d}", "transform",
                    lambda _context, _cancellation: {"result": "recovered"},
                )
            request = CognitiveRequest(
                "perform a bounded operation",
                steps=(CognitiveStep("one", "transform"),),
            )
            first = engine.run(request)
            self.assertEqual(first.steps["one"]["status"], "succeeded")
            self.assertEqual(first.steps["one"]["attempts"][0]["box_id"], "box01")
            self.assertEqual(first.steps["one"]["box_id"], "box02")
            second = engine.run(
                CognitiveRequest(
                    "perform a bounded operation again",
                    steps=(CognitiveStep("two", "transform"),),
                )
            )
            self.assertEqual(second.steps["two"]["box_id"], "box02")
            self.assertTrue(ExperienceAnalyzer(memory).summary()["failure_count"] >= 1)
            self.assertEqual(monitor.allow_activation(0, 1, 1), True)
            self.assertEqual(len(memory.history("error")), 1)
            memory.close()

    def test_cancel_timeout_failure_output_and_dependency_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            network, memory, monitor, engine = self._engine(temporary, "bounds")
            cancellation = CooperativeCancellation()

            def cancel_handler(_context, token):
                token.cancel()
                return {"done": True}

            engine.register_handler("box01", "transform", cancel_handler)
            with self.assertRaises(InterruptedError):
                engine.run(
                    CognitiveRequest(
                        "cancel the current bounded operation",
                        steps=(CognitiveStep("cancel", "transform"),),
                    ),
                    cancellation=cancellation,
                )
            with self.assertRaises(ValueError):
                CognitiveRequest(
                    "invalid plan",
                    steps=(
                        CognitiveStep("a", "transform", requires=("b",)),
                        CognitiveStep("b", "transform", requires=("a",)),
                    ),
                )
            self.assertTrue(monitor.allow_activation(0, 16 * 1024 * 1024, 5))
            working = memory.history("working")
            self.assertEqual(working[-1]["data"]["state"], "cancelled_or_timed_out")
            memory.close()

    def test_request_deadline_is_checked_after_a_cooperative_handler_returns(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            network, memory, monitor, engine = self._engine(temporary, "timeout")
            invoked = []

            def slow_handler(_context, _cancellation):
                invoked.append(True)
                time.sleep(0.35)
                return {"finished": True}

            engine.register_handler("box01", "transform", slow_handler)
            with self.assertRaises(TimeoutError):
                engine.run(
                    CognitiveRequest(
                        "execute a bounded slow operation",
                        steps=(CognitiveStep("slow", "transform"),),
                        timeout_seconds=0.3,
                    )
                )
            self.assertEqual(invoked, [True])
            self.assertTrue(monitor.allow_activation(0, 16 * 1024 * 1024, 5))
            self.assertEqual(memory.history("working")[-1]["data"]["state"], "cancelled_or_timed_out")
            memory.close()

    def test_conflicting_results_are_not_silently_combined(self) -> None:
        outcome = ConflictResolver.resolve_values([{"status": "ok"}, {"status": "denied"}])
        self.assertEqual(outcome["status"], "conflict")
        self.assertEqual(outcome["resolution"], "unresolved_requires_verification")

    def test_external_handler_is_blocked_without_explicit_request_approval(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            _network, memory, _monitor, engine = self._engine(temporary, "external-gate")
            invoked = []
            engine.register_handler(
                "box01", "transform",
                lambda _context, _cancellation: invoked.append(True) or {"sent": True},
            )
            step = CognitiveStep("send", "transform", external_action=True)
            denied = engine.run(CognitiveRequest("send the approved operation", steps=(step,)))
            self.assertEqual(denied.steps["send"]["status"], "permission_denied")
            self.assertEqual(invoked, [])
            approved = engine.run(
                CognitiveRequest(
                    "send the approved operation",
                    steps=(step,),
                    approved_external_actions=True,
                )
            )
            self.assertEqual(approved.steps["send"]["status"], "succeeded")
            self.assertEqual(invoked, [True])
            memory.close()


if __name__ == "__main__":
    unittest.main()
