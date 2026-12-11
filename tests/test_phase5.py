from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import main as control_board
from core.application import RuntimeServices
from core.memory import SharedMemory
from brain.model import ModelUnavailable
from evaluation.scoring import score_verified_tests


ROOT = Path(__file__).resolve().parents[1]


class Phase5CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.environment = mock.patch.dict(
            os.environ,
            {
                "NBOX_CONFIG": str(self.root / "config.json"),
                "NBOX_STATE": str(self.root / "state.json"),
                "NBOX_MEMORY": str(self.root / "memory.sqlite"),
                "NBOX_BUILD_DIR": str(self.root / "build"),
                "CARGO_TARGET_DIR": str(self.root / "cargo-target"),
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.addCleanup(self.temporary.cleanup)

    @staticmethod
    def parse_documents(output: str) -> list[dict]:
        decoder = json.JSONDecoder()
        documents = []
        index = 0
        while index < len(output):
            while index < len(output) and output[index].isspace():
                index += 1
            if index >= len(output):
                break
            if not output.startswith("{", index):
                # The interactive prompt/progress line is not a JSON document.
                newline = output.find("\n", index)
                index = len(output) if newline < 0 else newline + 1
                continue
            document, index = decoder.raw_decode(output, index)
            documents.append(document)
        return documents

    def run_cli(self, *args: str, stdin: str | None = None) -> tuple[int, str, str]:
        output = io.StringIO()
        errors = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            if stdin is not None:
                with mock.patch("builtins.input", side_effect=lambda prompt="": (output.write(prompt), stdin)[1]):
                    code = control_board.run(args)
            else:
                code = control_board.run(args)
        return code, output.getvalue(), errors.getvalue()

    def test_help_exits_before_runtime_initialization(self) -> None:
        process = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "--help"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(process.returncode, 0)
        self.assertIn("--goal", process.stdout)
        self.assertIn("--dry-run", process.stdout)
        self.assertIn("--mode {LIGHT,BALANCED,FULL}", process.stdout)
        self.assertNotIn("network_id", process.stdout)

    def test_secret_screening_precedes_goal_preview_and_persistence(self) -> None:
        code, output, error = self.run_cli("--goal", "send this token: Bearer sensitive-value")
        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn("secret screening", error)
        self.assertFalse((self.root / "memory.sqlite").exists())

    def test_dry_run_reports_preview_without_goal_execution(self) -> None:
        code, output, error = self.run_cli(
            "--goal", "analyze a local planning request", "--dry-run", "--mode", "LIGHT"
        )
        self.assertEqual(code, 0, error)
        documents = self.parse_documents(output)
        startup = documents[0]["startup"]
        preview = documents[1]["plan_preview"]
        result = documents[2]["result"]
        self.assertEqual(startup["registered_boxes"], 12)
        self.assertEqual(len(startup["boxes"]), 12)
        self.assertEqual(startup["readiness"]["status"], "READY")
        self.assertTrue(startup["readiness"]["offline_capable"])
        self.assertEqual(startup["resource_mode"], "LIGHT")
        environment = startup["startup_checks"]["environment"]
        self.assertTrue(environment["python_version"])
        self.assertTrue(environment["python_executable"])
        self.assertIn("deployment_target", environment)
        self.assertTrue(environment["dependencies"]["stdlib_only"])
        self.assertEqual(environment["dependencies"]["required_external_python_packages"], [])
        self.assertEqual(len(preview["candidate_boxes"]), 12)
        self.assertIn("dependencies", preview["tasks"][0])
        self.assertIn("limits", preview)
        self.assertFalse(result["executed"])
        self.assertEqual(result["status"], "DRY_RUN")

        with SharedMemory(self.root / "memory.sqlite") as memory:
            histories = [
                record for record in memory.history("long_term")
                if record["data"].get("kind") == "goal_history"
            ]
            checkpoints = [
                record for record in memory.history("long_term")
                if record["data"].get("kind") == "main_shutdown_checkpoint"
            ]
        self.assertEqual(histories, [])
        self.assertEqual(len(checkpoints), 1)

    def test_all_box_language_statuses_are_explicit_and_unverified_stays_unverified(self) -> None:
        code, output, error = self.run_cli(
            "--goal", "inspect local state", "--dry-run"
        )
        self.assertEqual(code, 0, error)
        startup = self.parse_documents(output)[0]["startup"]
        self.assertEqual(len(startup["boxes"]), 12)
        for box in startup["boxes"]:
            languages = box["languages"]
            self.assertEqual(languages["python"]["runtime"], "INITIALIZED")
            self.assertEqual(languages["python"]["tests"]["source"], "PRESENT")
            self.assertEqual(languages["python"]["tests"]["execution"], "NOT_RUN_AT_STARTUP")
            self.assertEqual(languages["cpp"]["runtime"], "NOT_LOADED_BY_PYTHON_CONTROL_BOARD")
            self.assertEqual(languages["cpp"]["tests"]["source"], "PRESENT")
            self.assertEqual(languages["rust"]["runtime"], "NOT_LOADED_BY_PYTHON_CONTROL_BOARD")
        self.assertEqual(startup["startup_checks"]["language_verification"],
                         "SOURCE_TOOLCHAIN_BUILD_TEST_RUNTIME_SEPARATED")

    def test_interactive_prompt_and_modes_are_supported(self) -> None:
        for mode in ("BALANCED", "FULL"):
            code, output, error = self.run_cli(
                "--dry-run", "--mode", mode, stdin="describe local objective"
            )
            self.assertEqual(code, 0, error)
            self.assertIn("What is your goal?", output)
            startup = self.parse_documents(output)[0]["startup"]
            self.assertIn(startup["resource_mode"], {"LIGHT", "BALANCED", "FULL"})
            self.assertEqual(startup["mode_selection"]["requested"], mode)
        self.assertEqual(control_board._selected_mode(None, 512 * 1024**2, 8)[0], "LIGHT")
        self.assertEqual(control_board._selected_mode(None, 2 * 1024**3, 8)[0], "BALANCED")
        self.assertEqual(control_board._selected_mode(None, 8 * 1024**3, 8)[0], "FULL")
        self.assertEqual(control_board._selected_mode(None, None, 1)[0], "LIGHT")

    def test_self_check_goal_treats_the_local_12_box_network_as_internal(self) -> None:
        goal = (
            "Keep yourself running autonomously for up to 5 minutes across the "
            "12-box network, perform bounded self-checks/tasks using your own "
            "capabilities and smollm2:135m where appropriate, record outcomes, "
            "and evaluate and score yourself at the end."
        )
        self.assertFalse(control_board.interpret_goal(goal)["sensitive_or_external"])
        self.assertEqual(control_board._autonomy_seconds("300"), 300)
        with self.assertRaises(control_board.argparse.ArgumentTypeError):
            control_board._autonomy_seconds("301")
        spec = control_board._goal_spec(goal, False, False, autonomy_seconds=300)
        self.assertEqual(spec.timeout_seconds, 300.0)
        self.assertEqual(spec.deadline_seconds, 300.0)
        self.assertEqual(spec.steps[0].payload["autonomy_seconds"], 300)

    def test_unapproved_sensitive_goal_is_never_executed(self) -> None:
        code, output, error = self.run_cli("--goal", "send an email externally")
        self.assertEqual(code, 4, error)
        documents = self.parse_documents(output)
        preview = next(item["plan_preview"] for item in documents if "plan_preview" in item)
        result = next(item["result"] for item in documents if "result" in item)
        self.assertTrue(preview["sensitive_actions"]["approval_required"])
        self.assertFalse(result["executed"])
        self.assertEqual(result["status"], "APPROVAL_REQUIRED")

    def test_approved_sensitive_goal_only_runs_local_pipeline_and_does_not_claim_fulfillment(self) -> None:
        code, output, error = self.run_cli(
            "--goal", "send an email externally", "--approve-sensitive"
        )
        self.assertEqual(code, 6, error)
        result = self.parse_documents(output)[-1]["result"]
        self.assertTrue(result["executed"])
        self.assertFalse(result["goal_fulfillment_verified"])
        self.assertEqual(result["status"], "PARTIAL_FAILURE")
        self.assertIn("not verified", result["message"])

    def test_study_timetable_uses_offline_fallback_after_all_twelve_boxes(self) -> None:
        goal = (
            "Create a practical 1-day study timetable with study blocks, short "
            "breaks, and a revision slot, and return a clean structured summary."
        )
        with mock.patch(
            "brain.model.adapter.ModelAdapter.infer",
            side_effect=ModelUnavailable("Ollama model smollm2:135m is unavailable"),
        ):
            code, output, error = self.run_cli("--goal", goal)
        self.assertEqual(code, 0, error)
        result = self.parse_documents(output)[-1]["result"]
        self.assertEqual(result["status"], "SUCCEEDED")
        self.assertTrue(result["goal_fulfillment_verified"])
        task = result["result"]["results"]["process_request"]["result"]
        self.assertEqual(task["collaboration"]["participants"], 12)
        self.assertEqual(task["executor"], "offline_timetable_fallback")
        self.assertIn("smollm2:135m", task["fallback_reason"])
        self.assertTrue(task["summary"])
        self.assertGreaterEqual(len(task["schedule"]), 3)
        self.assertTrue(
            {"study", "break", "revision"}.issubset(
                {item["type"] for item in task["schedule"]}
            )
        )

    def test_smollm2_generation_runs_after_twelve_box_collaboration(self) -> None:
        config = json.loads((ROOT / "config" / "default.json").read_text(encoding="utf-8"))
        config["network_id"] = None
        config_path = self.root / "config.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        os.environ["NBOX_CONFIG"] = str(config_path)
        schedule = [
            {"time": "09:00-10:00", "activity": "Focused study", "type": "study"},
            {"time": "10:00-10:15", "activity": "Short break", "type": "break"},
            {"time": "15:00-15:30", "activity": "Review notes", "type": "revision"},
        ]
        generated = {
            "title": "Practical 1-day study timetable",
            "summary": "Study, take short breaks, and revise.",
            "schedule": schedule,
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return None

            def read(self):
                return json.dumps({"response": json.dumps(generated)}).encode("utf-8")

        with mock.patch("brain.model.adapter.urlopen", return_value=FakeResponse()) as open_url:
            code, output, error = self.run_cli(
                "--goal",
                "Create a practical 1-day study timetable with study blocks, short breaks, and a revision slot.",
            )
        self.assertEqual(code, 0, error)
        result = self.parse_documents(output)[-1]["result"]
        task = result["result"]["results"]["process_request"]["result"]
        self.assertTrue(result["goal_fulfillment_verified"])
        self.assertEqual(task["collaboration"]["participants"], 12)
        self.assertEqual(task["executor"], "ollama")
        self.assertEqual(task["model"], "smollm2:135m")
        self.assertEqual(task["schedule"], schedule)
        request = open_url.call_args.args[0]
        self.assertEqual(json.loads(request.data)["model"], "smollm2:135m")
        self.assertEqual(open_url.call_args.kwargs["timeout"], 12.0)

    def test_autonomous_self_check_runs_boxes_scores_evidence_and_respects_cap(self) -> None:
        config = json.loads((ROOT / "config" / "default.json").read_text(encoding="utf-8"))
        config["network_id"] = None
        config_path = self.root / "config.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        os.environ["NBOX_CONFIG"] = str(config_path)
        goal = (
            "Keep yourself running autonomously for up to 5 minutes across the "
            "12-box network, perform bounded self-checks/tasks using your own "
            "capabilities and smollm2:135m where appropriate, record outcomes, "
            "and evaluate and score yourself at the end."
        )
        with mock.patch(
            "brain.model.adapter.ModelAdapter.infer",
            return_value="The local self-check is healthy.",
        ) as infer:
            code, output, error = self.run_cli(
                "--goal", goal, "--autonomy-seconds", "10"
            )
        self.assertEqual(code, 0, error)
        result = self.parse_documents(output)[-1]["result"]
        self.assertEqual(result["status"], "SUCCEEDED")
        task = result["result"]["results"]["process_request"]["result"]
        self.assertEqual(task["executor"], "autonomous_local_self_check")
        self.assertTrue(task["goal_fulfillment_verified"])
        report = task["self_evaluation"]
        self.assertLessEqual(report["elapsed_seconds"], 10)
        self.assertGreaterEqual(report["cycles"], 1)
        self.assertEqual(report["model_usage"]["status"], "used")
        self.assertEqual(report["model_usage"]["model"], "smollm2:135m")
        self.assertEqual(report["checks_per_cycle"]["registered_boxes"], 12)
        self.assertTrue(report["checks_per_cycle"]["resource_usage"]["within_budget"])
        self.assertEqual(
            report["dimension_scores"],
            score_verified_tests(report["verified_tests"]),
        )
        self.assertEqual(
            report["overall_score"],
            round(sum(report["dimension_scores"].values()) / len(report["dimension_scores"]), 6),
        )
        self.assertLessEqual(
            infer.call_args.kwargs["timeout_seconds"],
            12.0,
        )
        with SharedMemory(self.root / "memory.sqlite") as memory:
            self_checks = [
                item for item in memory.history("experience", limit=100)
                if item["data"].get("kind") == "autonomous_self_check_cycle"
            ]
            evaluations = [
                item for item in memory.history("experience", limit=100)
                if item["data"].get("kind") == "autonomous_self_evaluation"
            ]
        self.assertGreaterEqual(len(self_checks), 1)
        self.assertEqual(len(evaluations), 1)

    def test_autonomous_self_check_scores_offline_fallback_after_model_timeout(self) -> None:
        config = json.loads((ROOT / "config" / "default.json").read_text(encoding="utf-8"))
        config["network_id"] = None
        config_path = self.root / "config.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        os.environ["NBOX_CONFIG"] = str(config_path)
        goal = (
            "Keep yourself running autonomously for up to 5 minutes across the "
            "12-box network, perform bounded self-checks/tasks using your own "
            "capabilities and smollm2:135m where appropriate, record outcomes, "
            "and evaluate and score yourself at the end."
        )
        with mock.patch(
            "brain.model.adapter.ModelAdapter.infer",
            side_effect=ModelUnavailable("Ollama inference failed: timed out"),
        ):
            code, output, error = self.run_cli(
                "--goal", goal, "--autonomy-seconds", "5"
            )
        self.assertEqual(code, 0, error)
        result = self.parse_documents(output)[-1]["result"]
        report = result["result"]["results"]["process_request"]["result"]["self_evaluation"]
        self.assertLessEqual(report["elapsed_seconds"], 5)
        self.assertEqual(report["model_usage"]["status"], "offline_fallback")
        self.assertIn("timed out", report["model_usage"]["reason"])
        self.assertTrue(report["goal_fulfillment_verified"])
        self.assertEqual(report["dimension_scores"]["adaptability"], 0.5)

    def test_offline_execution_checkpoint_and_goal_history(self) -> None:
        code, output, error = self.run_cli("--goal", "review a local objective")
        self.assertEqual(code, 6, error)
        result = self.parse_documents(output)[-1]["result"]
        self.assertFalse(result["goal_fulfillment_verified"])
        collaboration = result["result"]["results"]["process_request"]["result"]["collaboration"]
        self.assertEqual(collaboration["participants"], 12)
        self.assertEqual(len(collaboration["contributions"]), 12)
        self.assertEqual(
            {item["box_id"] for item in collaboration["contributions"]},
            {f"box{number:02d}" for number in range(1, 13)},
        )
        with SharedMemory(self.root / "memory.sqlite") as memory:
            history = [
                item for item in memory.history("long_term")
                if item["data"].get("kind") == "goal_history"
            ]
            checkpoint = [
                item for item in memory.history("long_term")
                if item["data"].get("kind") == "main_shutdown_checkpoint"
            ]
        self.assertTrue(history)
        self.assertEqual(history[-1]["data"]["status"], "partial_failure")
        self.assertEqual(len(checkpoint), 1)

    def test_keyboard_interrupt_cancels_and_checkpoints_without_success(self) -> None:
        with mock.patch(
            "core.goals.engine.AutonomousGoalEngine.run",
            side_effect=KeyboardInterrupt,
        ):
            code, output, error = self.run_cli("--goal", "review a local objective")
        self.assertEqual(code, 130, error)
        result = self.parse_documents(output)[-1]["result"]
        self.assertEqual(result["status"], "CANCELLED")
        with SharedMemory(self.root / "memory.sqlite") as memory:
            history = [
                item for item in memory.history("long_term")
                if item["data"].get("kind") == "goal_history"
            ]
            checkpoint = [
                item for item in memory.history("long_term")
                if item["data"].get("kind") == "main_shutdown_checkpoint"
            ]
        self.assertEqual(history[-1]["data"]["status"], "cancelled")
        self.assertTrue(checkpoint[-1]["data"]["interrupted"])

    def test_readiness_distinguishes_degraded_and_blocked_from_ready(self) -> None:
        runtime = mock.MagicMock()
        runtime.network.registry.all.return_value = tuple(range(12))
        degraded = control_board._readiness(
            runtime,
            [{"box_id": f"box{number:02d}", "init_result": "INITIALIZED"} for number in range(1, 13)],
            [{"component": "resource_monitor", "status": "DEGRADED"}],
        )
        blocked = control_board._readiness(
            runtime,
            [{"box_id": f"box{number:02d}", "init_result": "INITIALIZED"} for number in range(1, 13)],
            [{"component": "memory", "status": "FAILED"}],
        )
        self.assertEqual(degraded["status"], "DEGRADED")
        self.assertIn("degraded:resource_monitor", degraded["reasons"])
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertIn("failed:memory", blocked["reasons"])


class Phase5StartupModeTests(unittest.TestCase):
    def test_runtime_services_accepts_mode_override_without_persisting_cli_choice(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = root / "config.json"
            with RuntimeServices.start(
                config_path=config,
                state_path=root / "state.json",
                memory_path=root / "memory.sqlite",
                inspect_path=root,
                mode_override="LIGHT",
            ) as runtime:
                self.assertEqual(runtime.mode.mode.value, "LIGHT")
                self.assertEqual(runtime.mode.budget.max_active_components, 1)


if __name__ == "__main__":
    unittest.main()
