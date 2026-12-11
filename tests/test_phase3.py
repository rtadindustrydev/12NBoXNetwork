from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path

from collaboration.protocol import CollaborationBus, CollaborationMessage
from core.adaptive import AdaptiveRouter
from core.application import RuntimeServices
from core.cognitive_engine import CognitiveEngine
from core.diagnostics import RecoveryAdvisor, RuntimeDiagnostics
from core.evolution import ControlledEvolution, EvolutionProposal
from core.goals import AutonomousGoalEngine, GoalSpec, GoalStatus
from core.memory import SharedMemory
from core.orchestration import CognitiveRequest, CognitiveStep
from core.planning import AdaptivePlanningEngine
from core.resources import ResourceBudget, ResourceMonitor
from core.runtime import create_network
from learning.pattern_detection import RegressionChecker


class AutonomousGoalTests(unittest.TestCase):
    def _setup_goal_engine(self, root: Path):
        network = create_network("phase3-goals", {"box01": ["work"], "box02": ["work"]})
        memory = SharedMemory(root / "goals.sqlite")
        monitor = ResourceMonitor(ResourceBudget(60, 128 * 1024 * 1024, 2))
        cognitive = CognitiveEngine(network.registry, memory, monitor)
        cognitive.register_handler(
            "box01",
            "work",
            lambda context, _token: {
                "done": True,
                "external_action_approved": context["external_action_approved"],
            },
        )
        return memory, AutonomousGoalEngine(cognitive, memory)

    def test_goal_registration_dependency_progress_and_success_criteria(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            memory, goals = self._setup_goal_engine(Path(temporary))
            first = goals.register(
                GoalSpec(
                    "analyze and complete first bounded operation",
                    (CognitiveStep("work", "work"),),
                    priority=70,
                    success_criteria={"work": {"path": "result.done", "equals": True}},
                )
            )
            self.assertEqual(first.classification, "analysis")
            self.assertEqual(first.priority, 70)
            second = goals.register(
                GoalSpec(
                    "continue after prerequisite",
                    (CognitiveStep("work2", "work"),),
                    depends_on=(first.goal_id,),
                )
            )
            self.assertEqual(second.status, GoalStatus.PENDING)
            self.assertEqual(goals.run(second.goal_id)[0].status, GoalStatus.PENDING)
            completed, result = goals.run(first.goal_id)
            self.assertEqual(completed.status, GoalStatus.SUCCEEDED)
            self.assertEqual(completed.progress, 1)
            self.assertIsNotNone(result)
            self.assertEqual(goals.run(second.goal_id)[0].status, GoalStatus.SUCCEEDED)
            history = [
                event["data"]["event"]
                for event in memory.history("long_term")
                if event["data"].get("kind") == "goal_history"
            ]
            self.assertIn("goal_succeeded", history)
            memory.close()

    def test_goal_pause_resume_cancel_sensitive_approval_and_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            memory, goals = self._setup_goal_engine(Path(temporary))
            step = (CognitiveStep("work", "work"),)
            sensitive = goals.register(
                GoalSpec("sensitive action", step, sensitive=True, conflict_key="external")
            )
            self.assertEqual(sensitive.status, GoalStatus.APPROVAL_REQUIRED)
            self.assertEqual(goals.approve(sensitive.goal_id, approved=True).status, GoalStatus.PENDING)
            conflict = goals.register(
                GoalSpec("duplicate sensitive action", step, sensitive=True, approved=True, conflict_key="external")
            )
            self.assertEqual(conflict.status, GoalStatus.BLOCKED)
            paused = goals.pause(sensitive.goal_id)
            self.assertEqual(paused.status, GoalStatus.PAUSED)
            resumed = goals.resume(sensitive.goal_id)
            self.assertEqual(resumed.status, GoalStatus.PENDING)
            self.assertEqual(goals.cancel(sensitive.goal_id).status, GoalStatus.CANCELLED)
            external = goals.register(
                GoalSpec(
                    "send a message",
                    (CognitiveStep("send", "work", external_action=True),),
                )
            )
            self.assertEqual(external.status, GoalStatus.APPROVAL_REQUIRED)
            rejected = goals.register(
                GoalSpec("approval rejected", step, sensitive=True)
            )
            self.assertEqual(goals.approve(rejected.goal_id, approved=False).status, GoalStatus.CANCELLED)
            memory.close()

    def test_explicit_goal_approval_reaches_the_cognitive_handler(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            memory, goals = self._setup_goal_engine(Path(temporary))
            sensitive = goals.register(
                GoalSpec(
                    "approved external action",
                    (CognitiveStep("send", "work", external_action=True),),
                    sensitive=True,
                )
            )
            self.assertEqual(sensitive.status, GoalStatus.APPROVAL_REQUIRED)
            self.assertEqual(goals.approve(sensitive.goal_id, approved=True).status, GoalStatus.PENDING)
            completed, result = goals.run(sensitive.goal_id)
            self.assertEqual(completed.status, GoalStatus.SUCCEEDED)
            self.assertTrue(result.steps["send"]["result"]["external_action_approved"])
            memory.close()

    def test_goal_detects_impossible_capability_dependency_and_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            memory, goals = self._setup_goal_engine(Path(temporary))
            impossible = goals.register(
                GoalSpec("unavailable service", (CognitiveStep("missing", "unknown"),))
            )
            self.assertEqual(impossible.status, GoalStatus.BLOCKED)
            self.assertIn("no_healthy_provider", impossible.reason)
            first = goals.register(
                GoalSpec("prerequisite", (CognitiveStep("one", "work"),))
            )
            dependent = goals.register(
                GoalSpec("dependent", (CognitiveStep("two", "work"),), depends_on=(first.goal_id,))
            )
            goals.cancel(first.goal_id)
            status, result = goals.run(dependent.goal_id)
            self.assertEqual(status.status, GoalStatus.BLOCKED)
            self.assertIsNone(result)
            with self.assertRaises(KeyError):
                goals.register(
                    GoalSpec("unknown prerequisite", (CognitiveStep("three", "work"),), depends_on=("not-registered",))
                )
            memory.close()


class PlanningAndCollaborationTests(unittest.TestCase):
    def test_planner_generates_scored_plans_replans_and_reports_impossibility(self) -> None:
        network = create_network(
            "planning",
            {f"box{index:02d}": ["parse", "save"] for index in range(1, 13)},
        )
        with tempfile.TemporaryDirectory() as temporary, SharedMemory(
            Path(temporary) / "memory.sqlite"
        ) as memory:
            router = AdaptiveRouter(network.registry, memory)
            planner = AdaptivePlanningEngine(
                router,
                ResourceMonitor(ResourceBudget(80, 512 * 1024 * 1024, 4)),
            )
            steps = (
                CognitiveStep("parse", "parse", priority=10),
                CognitiveStep("save", "save", requires=("parse",), priority=100),
                CognitiveStep("audit", "parse", priority=50),
            )
            plans = planner.generate(
                steps, deadline_seconds=2, estimated_cpu_percent=10, estimated_ram_bytes=1024
            )
            self.assertGreaterEqual(len(plans), 1)
            for plan in plans:
                ordered_ids = [step.step_id for step in plan.steps]
                self.assertLess(ordered_ids.index("parse"), ordered_ids.index("save"))
                self.assertGreater(plan.score.total, 0)
                self.assertTrue(plan.rationale)
            replanned = planner.replan(
                steps,
                failed_box="box01",
                deadline_seconds=2,
                estimated_cpu_percent=10,
                estimated_ram_bytes=1024,
            )
            self.assertTrue(replanned)
            impossible = planner.generate(
                (CognitiveStep("impossible", "absent"),),
                deadline_seconds=1,
                estimated_cpu_percent=1,
                estimated_ram_bytes=1024,
            )
            self.assertTrue(impossible[0].blocked_steps)
            deadline_blocked = planner.generate(
                (CognitiveStep("too_slow", "parse"),),
                deadline_seconds=0.001,
                estimated_cpu_percent=1,
                estimated_ram_bytes=1024,
            )
            self.assertIn("deadline_infeasible", deadline_blocked[0].blocked_steps.values())
            memory.close()

    def test_collaboration_protocol_validates_correlation_priority_ttl_and_timeout(self) -> None:
        network = create_network("bus")
        bus = CollaborationBus(network.registry, max_queue=2)
        message = CollaborationMessage(
            network_id="bus",
            correlation_id="request-1",
            source_box="box01",
            target_box="box02",
            kind="evidence_request",
            payload={"question": "what evidence supports this?"},
            ttl_ms=500,
            priority=90,
        )
        self.assertEqual(CollaborationMessage.decode(message.encode()), message)
        bus.send(message)
        self.assertEqual(
            bus.receive("box02", timeout_seconds=0.1, correlation_id="request-1"),
            message,
        )
        response = bus.response_to(
            message,
            kind="clarification_response",
            payload={"evidence": "verified fixture"},
        )
        bus.send(response)
        self.assertEqual(
            bus.receive("box01", timeout_seconds=0.1, correlation_id=message.correlation_id).kind,
            "clarification_response",
        )
        with self.assertRaises(TimeoutError):
            bus.receive("box01", timeout_seconds=0)
        with self.assertRaises(ValueError):
            CollaborationMessage(
                network_id="bus", correlation_id="x", source_box="box01", target_box="box02",
                kind="unknown", payload={}, ttl_ms=10,
            )
        with self.assertRaises(ValueError):
            CollaborationMessage.decode('{"schema_version":1}')

    def test_collaboration_request_round_trip_uses_correlation_and_deadline(self) -> None:
        network = create_network("roundtrip")
        bus = CollaborationBus(network.registry)
        request_result = []

        def request_worker():
            request_result.append(
                bus.request(
                    "box01", "box02", "task_offer", {"capability": "parse"},
                    response_kind="task_bid", timeout_seconds=1,
                )
            )

        worker = threading.Thread(target=request_worker)
        worker.start()
        request = bus.receive("box02", timeout_seconds=0.5)
        self.assertEqual(request.kind, "task_offer")
        bus.send(bus.response_to(request, kind="task_bid", payload={"accepted": True}))
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(request_result[0].payload, {"accepted": True})
        with self.assertRaises(TimeoutError):
            bus.request(
                "box01", "box02", "task_offer", {},
                response_kind="task_bid", timeout_seconds=0.01,
            )


class DiagnosticsAndMemoryIntegrityTests(unittest.TestCase):
    def test_memory_dedup_retention_integrity_and_box_recovery_recommendation(self) -> None:
        network = create_network("diagnostics")
        with tempfile.TemporaryDirectory() as temporary, SharedMemory(
            Path(temporary) / "memory.sqlite"
        ) as memory:
            first = memory.record_unique(
                "episodic", {"kind": "lesson", "text": "safe fallback"},
                provenance={"source": "verified-suite", "version": 1},
            )
            duplicate = memory.record_unique(
                "episodic", {"kind": "lesson", "text": "safe fallback"},
                provenance={"source": "verified-suite", "version": 1},
            )
            self.assertEqual(first, duplicate)
            memory.record("episodic", {"kind": "lesson", "text": "another fallback"})
            self.assertEqual(memory.integrity_check(), "ok")
            self.assertEqual(memory.enforce_retention({"episodic": 1})["episodic"], 1)
            self.assertEqual(memory.integrity_check(), "ok")
            network.registry.get("box03").health = 0.1
            diagnostics = RuntimeDiagnostics().inspect(
                network.registry,
                memory,
                ResourceMonitor(ResourceBudget(50, 1024, 1)),
            )
            recommendations = RecoveryAdvisor.recommend(diagnostics)
            self.assertIn(
                "exclude_provider_and_reassign",
                {item["action"] for item in recommendations},
            )
            self.assertTrue(all(not item["requires_human"] for item in recommendations))
            memory.close()

    def test_runtime_service_wires_goal_collaboration_and_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with RuntimeServices.start(
                config_path=root / "config.json",
                state_path=root / "state.json",
                memory_path=root / "runtime.sqlite",
                inspect_path=root,
            ) as runtime:
                self.assertEqual(len(runtime.network.registry.all()), 12)
                self.assertIs(runtime.goals.cognitive, runtime.cognitive_engine)
                self.assertEqual(
                    runtime.diagnostics.inspect(
                        runtime.network.registry, runtime.memory, runtime.monitor
                    )[0].component,
                    "memory",
                )
                self.assertEqual(runtime.collaboration.registry, runtime.network.registry)


class ControlledEvolutionTests(unittest.TestCase):
    def test_multi_axis_evolution_is_measured_provenanced_bounded_and_reversible(self) -> None:
        network = create_network("evolution", {"box01": ["work"], "box02": ["work"]})
        with tempfile.TemporaryDirectory() as temporary, SharedMemory(
            Path(temporary) / "memory.sqlite"
        ) as memory:
            monitor = ResourceMonitor(ResourceBudget(60, 128 * 1024 * 1024, 2))
            cognitive = CognitiveEngine(network.registry, memory, monitor)
            for box_id in ("box01", "box02"):
                cognitive.register_handler(
                    box_id, "work", lambda _context, _cancellation: {"done": True}
                )
            for index in range(6):
                cognitive.run(
                    CognitiveRequest(
                        f"collect measured execution evidence {index}",
                        steps=(CognitiveStep(f"evidence-{index}", "work"),),
                    )
                )
            measured = [
                entry["id"]
                for entry in memory.history("episodic")
                if entry["data"].get("source") == "cognitive_engine"
                and entry["data"].get("kind") == "step_execution"
            ]
            baseline_ids = tuple(measured[:3])
            candidate_ids = tuple(measured[3:6])
            baseline_report = RegressionChecker.compare(3, 3, 3, 3)
            candidate_report = RegressionChecker.compare(3, 3, 3, 3)
            forged_report = RegressionChecker.compare(3, 3, 0, 3)
            evolution = ControlledEvolution(
                cognitive, memory, provenance="verified-integration-suite", minimum_samples=3
            )
            proposed = EvolutionProposal(
                routing_weights={
                    "health": 0.25,
                    "reliability": 0.45,
                    "readiness": 0.15,
                    "workload": 0.15,
                },
                scheduling_priority_bias=0.2,
                planning_weights={
                    "coverage": 0.30,
                    "reliability": 0.40,
                    "resources": 0.20,
                    "deadline": 0.10,
                },
                allocation_budget=ResourceBudget(50, 96 * 1024 * 1024, 1),
                collaboration_fallback_limit=2,
            )
            with self.assertRaises(PermissionError):
                evolution.apply(
                    proposed,
                    baseline=baseline_report,
                    candidate=candidate_report,
                    baseline_evidence_ids=baseline_ids,
                    candidate_evidence_ids=candidate_ids,
                    approved=False,
                )
            with self.assertRaises(ValueError):
                evolution.apply(
                    EvolutionProposal(
                        routing_weights={
                            "health": 0.25,
                            "reliability": 0.45,
                            "readiness": 0.15,
                            "workload": 0.15,
                        },
                        scheduling_priority_bias=0.2,
                        planning_weights={
                            "coverage": 0.30,
                            "reliability": 0.40,
                            "resources": 0.20,
                            "deadline": 0.10,
                        },
                        allocation_budget=ResourceBudget(50, 96 * 1024 * 1024, 1),
                        collaboration_fallback_limit=2,
                    ),
                    baseline=baseline_report,
                    candidate=forged_report,
                    baseline_evidence_ids=baseline_ids,
                    candidate_evidence_ids=candidate_ids,
                    approved=True,
                )
            applied = evolution.apply(
                proposed,
                baseline=baseline_report,
                candidate=candidate_report,
                baseline_evidence_ids=baseline_ids,
                candidate_evidence_ids=candidate_ids,
                approved=True,
            )
            self.assertEqual(applied.version, 2)
            self.assertEqual(cognitive.router.weights, proposed.routing_weights)
            self.assertEqual(cognitive.negotiator.priority_bias, 0.2)
            self.assertEqual(cognitive.planner.score_weights, proposed.planning_weights)
            self.assertEqual(monitor.budget, proposed.allocation_budget)
            self.assertEqual(cognitive.max_provider_attempts, 2)
            self.assertEqual(
                memory.history("procedural")[-1]["data"]["provenance"],
                "verified-integration-suite",
            )
            with self.assertRaises(ValueError):
                evolution.apply(
                    EvolutionProposal(
                        routing_weights=proposed.routing_weights,
                        scheduling_priority_bias=0.2,
                        planning_weights=proposed.planning_weights,
                        allocation_budget=ResourceBudget(100, 1024**3, 10),
                        collaboration_fallback_limit=2,
                    ),
                    baseline=baseline_report,
                    candidate=candidate_report,
                    baseline_evidence_ids=baseline_ids,
                    candidate_evidence_ids=candidate_ids,
                    approved=True,
                )
            with self.assertRaises(PermissionError):
                evolution.rollback(applied.update_id, approved=False)
            evolution.rollback(applied.update_id, approved=True)
            self.assertEqual(monitor.budget, ResourceBudget(60, 128 * 1024 * 1024, 2))
            self.assertEqual(cognitive.max_provider_attempts, 3)
            events = [entry["data"]["event"] for entry in memory.history("procedural")]
            self.assertEqual(events, ["applied", "rolled_back"])
            memory.close()


if __name__ == "__main__":
    unittest.main()
