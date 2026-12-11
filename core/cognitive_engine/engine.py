from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Callable

from collaboration.conflict_resolution import ConflictResolver
from collaboration.task_negotiation import TaskNegotiator
from core.adaptive import AdaptiveRouter
from core.context_manager import ContextManager
from core.decision_engine import Evidence, EvidenceKind, ReasoningEngine
from core.memory import SharedMemory
from core.orchestration import CognitiveRequest, CognitiveStep
from core.planning import AdaptivePlanningEngine
from core.registry import BoxRegistry
from core.resources import CooperativeCancellation, ResourceMonitor
from core.state import reject_secrets
from evaluation.validation import validate_json_output

Handler = Callable[[dict[str, Any], CooperativeCancellation], dict[str, Any]]

_PHASES = (
    "INPUT",
    "UNDERSTANDING",
    "CONTEXT_RETRIEVAL",
    "TASK_DECOMPOSITION",
    "REASONING",
    "PLANNING",
    "BOX_COLLABORATION",
    "EXECUTION",
    "EVALUATION",
    "FINAL_OUTPUT",
)


@dataclass(frozen=True)
class CognitiveResult:
    goal_id: str
    status: str
    output: dict[str, Any]
    steps: dict[str, dict[str, Any]]
    reasoning: dict[str, Any]
    trace: tuple[str, ...]
    elapsed_ms: float


class CognitiveEngine:
    """A single coordinator operating capabilities over a shared 12-box network."""

    def __init__(
        self,
        registry: BoxRegistry,
        memory: SharedMemory,
        monitor: ResourceMonitor,
        *,
        retrieval_limit: int = 8,
        max_output_bytes: int = 65536,
    ) -> None:
        if max_output_bytes < 1:
            raise ValueError("max_output_bytes must be positive")
        self.registry = registry
        self.memory = memory
        self.monitor = monitor
        self.context = ContextManager(memory, retrieval_limit=retrieval_limit)
        self.router = AdaptiveRouter(registry, memory)
        self.negotiator = TaskNegotiator(self.router)
        self.planner = AdaptivePlanningEngine(self.router, monitor)
        self.reasoner = ReasoningEngine()
        self.conflicts = ConflictResolver()
        self.max_output_bytes = max_output_bytes
        self.max_provider_attempts = 3
        self._handlers: dict[tuple[str, str], Handler] = {}

    def register_handler(self, box_id: str, capability: str, handler: Handler) -> None:
        box = self.registry.get(box_id)
        if capability not in box.capabilities:
            raise ValueError(f"{box_id} does not advertise capability {capability!r}")
        if not callable(handler):
            raise TypeError("handler must be callable")
        key = (box_id, capability)
        if key in self._handlers:
            raise ValueError(f"a handler is already registered for {box_id}/{capability}")
        self._handlers[key] = handler

    def run(
        self,
        request: CognitiveRequest,
        *,
        cancellation: CooperativeCancellation | None = None,
    ) -> CognitiveResult:
        cancellation = cancellation or CooperativeCancellation()
        started = time.monotonic()
        deadline = started + request.timeout_seconds
        trace: list[str] = []
        results: dict[str, dict[str, Any]] = {}
        self._phase(trace, "INPUT")
        self.memory.record(
            "working",
            {
                "goal_id": request.goal_id,
                "state": "running",
                "step_count": len(request.steps),
            },
        )
        try:
            self._check_bounds(cancellation, deadline)
            tokens = request.input_text.split()
            understanding = {
                "word_count": len(tokens),
                "input_bytes": len(request.input_text.encode("utf-8")),
                "network_id": self.registry.network_id,
            }

            self._phase(trace, "UNDERSTANDING")
            self._phase(trace, "CONTEXT_RETRIEVAL")
            retrieved = self.context.retrieve(request.input_text)
            evidence = list(request.verified_facts)
            evidence.extend(
                Evidence(
                    content=json.dumps(item["data"], ensure_ascii=False, sort_keys=True),
                    kind=EvidenceKind.RETRIEVED,
                    source=f"memory:{item['category']}:{item['id']}",
                    confidence=min(0.49, item["similarity"]),
                )
                for item in retrieved
            )

            self._phase(trace, "TASK_DECOMPOSITION")
            steps = request.steps or (
                CognitiveStep("goal", "task_execution", {"input": request.input_text}),
            )
            plans = self.planner.generate(
                steps,
                deadline_seconds=request.timeout_seconds,
                estimated_cpu_percent=request.estimated_cpu_percent,
                estimated_ram_bytes=request.estimated_ram_bytes,
            )
            if plans[0].blocked_steps:
                raise LookupError(f"goal has blocked steps: {plans[0].blocked_steps}")
            plan = list(plans[0].steps)

            self._phase(trace, "REASONING")
            reasoning = self.reasoner.assess(
                request.input_text,
                evidence,
                proposed_conclusion=f"Prepared {len(plan)} capability-routed work steps.",
                context={
                    "network_id": self.registry.network_id,
                    "retrieved_memory_count": len(retrieved),
                    "verified_fact_count": len(request.verified_facts),
                },
                decomposition=tuple(
                    f"{step.step_id}:{step.capability}" for step in plan
                ),
            )
            self._phase(trace, "PLANNING")
            self._phase(trace, "BOX_COLLABORATION")
            self._phase(trace, "EXECUTION")

            base_context: dict[str, Any] = {
                "input": {
                    "text": request.input_text,
                    "trust": "untrusted_user_content",
                    **understanding,
                },
                "retrieved_memory": retrieved,
            }
            all_succeeded = True
            for step in plan:
                self._check_bounds(cancellation, deadline)
                if step.requires and any(
                    results.get(required, {}).get("status") != "succeeded"
                    for required in step.requires
                ):
                    results[step.step_id] = {"status": "skipped", "reason": "dependency_failed"}
                    continue
                if not self._condition_matches(step.condition, base_context, results):
                    results[step.step_id] = {"status": "skipped", "reason": "condition_not_met"}
                    continue
                if step.external_action and not request.approved_external_actions:
                    results[step.step_id] = {
                        "status": "permission_denied",
                        "error_type": "PermissionError",
                    }
                    all_succeeded = False
                    self.memory.record(
                        "error",
                        {
                            "kind": "external_action_denied",
                            "goal_id": request.goal_id,
                            "step_id": step.step_id,
                        },
                    )
                    continue
                outcome = self._execute_step(
                    request,
                    step,
                    base_context,
                    results,
                    cancellation,
                    deadline,
                )
                results[step.step_id] = outcome
                if outcome["status"] != "succeeded":
                    all_succeeded = False

            self._check_bounds(cancellation, deadline)
            self._phase(trace, "EVALUATION")
            output = {
                "goal_id": request.goal_id,
                "status": "succeeded" if all_succeeded else "partial_failure",
                "results": results,
                "verified_fact_count": len(reasoning.verified_facts),
                "retrieved_item_count": len(retrieved),
                "plan": {
                    "plan_id": plans[0].plan_id,
                    "score": plans[0].score.total,
                    "rationale": list(plans[0].rationale),
                },
            }
            self._validate_output(output)
            self._phase(trace, "FINAL_OUTPUT")
            status = "succeeded" if all_succeeded else "partial_failure"
            elapsed_ms = round((time.monotonic() - started) * 1000, 3)
            self.memory.record(
                "episodic",
                {
                    "kind": "goal_execution",
                    "goal_id": request.goal_id,
                    "succeeded": all_succeeded,
                    "elapsed_ms": elapsed_ms,
                    "step_count": len(plan),
                },
            )
            self.memory.record(
                "experience",
                {
                    "kind": "cognitive_trace",
                    "goal_id": request.goal_id,
                    "phases": trace,
                    "status": status,
                    "elapsed_ms": elapsed_ms,
                    "step_count": len(plan),
                    "retrieved_item_count": len(retrieved),
                },
            )
            self.memory.record(
                "working",
                {"goal_id": request.goal_id, "state": status},
            )
            return CognitiveResult(
                goal_id=request.goal_id,
                status=status,
                output=output,
                steps=results,
                reasoning=self._reasoning_dict(reasoning),
                trace=tuple(trace),
                elapsed_ms=elapsed_ms,
            )
        except (InterruptedError, TimeoutError):
            elapsed_ms = round((time.monotonic() - started) * 1000, 3)
            self.memory.record(
                "working",
                {"goal_id": request.goal_id, "state": "cancelled_or_timed_out"},
            )
            self.memory.record(
                "experience",
                {
                    "kind": "cognitive_trace",
                    "goal_id": request.goal_id,
                    "phases": trace,
                    "status": "cancelled_or_timed_out",
                    "elapsed_ms": elapsed_ms,
                },
            )
            raise
        except Exception as error:
            self.memory.record(
                "working",
                {
                    "goal_id": request.goal_id,
                    "state": "failed",
                    "error_type": type(error).__name__,
                },
            )
            self.memory.record(
                "experience",
                {
                    "kind": "cognitive_trace",
                    "goal_id": request.goal_id,
                    "phases": trace,
                    "status": "failed",
                    "error_type": type(error).__name__,
                    "elapsed_ms": round((time.monotonic() - started) * 1000, 3),
                },
            )
            raise

    def _execute_step(
        self,
        request: CognitiveRequest,
        step: CognitiveStep,
        base_context: dict[str, Any],
        completed: dict[str, dict[str, Any]],
        cancellation: CooperativeCancellation,
        deadline: float,
    ) -> dict[str, Any]:
        bids = self.negotiator.negotiate(step.capability, priority=step.priority)
        if not bids:
            return {"status": "failed", "error_type": "NoEligibleProvider"}
        excluded: set[str] = set()
        attempts: list[dict[str, Any]] = []
        for attempt_index in range(
            min(request.max_attempts_per_step, self.max_provider_attempts, len(bids))
        ):
            self._check_bounds(cancellation, deadline)
            remaining_bids = tuple(bid for bid in bids if bid.box_id not in excluded)
            if not remaining_bids:
                break
            bid = self.conflicts.choose_bid(remaining_bids)
            excluded.add(bid.box_id)
            handler = self._handlers.get((bid.box_id, step.capability))
            if handler is None:
                self._record_attempt(
                    request, step, bid.box_id, False, 0.0, "HandlerUnavailable",
                    attempt_number=attempt_index + 1,
                )
                self.memory.record(
                    "error",
                    {
                        "kind": "step_handler_unavailable",
                        "goal_id": request.goal_id,
                        "step_id": step.step_id,
                        "box_id": bid.box_id,
                    },
                )
                attempts.append({"box_id": bid.box_id, "error_type": "HandlerUnavailable"})
                continue
            allocation_id = f"{request.goal_id}:{step.step_id}:{attempt_index}"
            self.monitor.reserve(
                allocation_id,
                request.estimated_cpu_percent,
                request.estimated_ram_bytes,
            )
            attempt_started = time.monotonic()
            try:
                context = {
                    **base_context,
                    "shared_context": self.context.share(
                        self.registry.network_id,
                        request.goal_id,
                        request.input_text[:512],
                        base_context["retrieved_memory"],
                        completed,
                    ),
                    "goal_id": request.goal_id,
                    "step_id": step.step_id,
                    "step_payload": step.payload,
                    "completed_steps": completed,
                    "deadline_monotonic": deadline,
                    "box_id": bid.box_id,
                    "external_action_approved": request.approved_external_actions,
                }
                reject_secrets(context)
                cancellation.check()
                result = handler(context, cancellation)
                if time.monotonic() > deadline:
                    raise TimeoutError("cognitive request deadline exceeded during handler execution")
                cancellation.check()
                if not isinstance(result, dict):
                    raise ValueError("step handler must return a JSON object")
                self._validate_output(result)
                elapsed_ms = (time.monotonic() - attempt_started) * 1000
                self._record_attempt(
                    request, step, bid.box_id, True, elapsed_ms, None,
                    attempt_number=attempt_index + 1,
                )
                return {
                    "status": "succeeded",
                    "box_id": bid.box_id,
                    "capability": step.capability,
                    "result": result,
                    "attempts": attempts,
                    "elapsed_ms": round(elapsed_ms, 3),
                }
            except (InterruptedError, TimeoutError):
                raise
            except Exception as error:
                elapsed_ms = (time.monotonic() - attempt_started) * 1000
                error_type = type(error).__name__
                self._record_attempt(
                    request, step, bid.box_id, False, elapsed_ms, error_type,
                    attempt_number=attempt_index + 1,
                )
                self.memory.record(
                    "error",
                    {
                        "kind": "step_execution_error",
                        "goal_id": request.goal_id,
                        "step_id": step.step_id,
                        "box_id": bid.box_id,
                        "error_type": error_type,
                    },
                )
                attempts.append({"box_id": bid.box_id, "error_type": error_type})
            finally:
                self.monitor.release(allocation_id)
        return {
            "status": "failed",
            "capability": step.capability,
            "error_type": "AllProvidersFailed",
            "attempts": attempts,
        }

    def _record_attempt(
        self,
        request: CognitiveRequest,
        step: CognitiveStep,
        box_id: str,
        succeeded: bool,
        elapsed_ms: float,
        error_type: str | None,
        *,
        attempt_number: int,
    ) -> None:
        self.memory.record(
            "episodic",
            {
                "kind": "step_execution",
                "source": "cognitive_engine",
                "goal_id": request.goal_id,
                "step_id": step.step_id,
                "box_id": box_id,
                "capability": step.capability,
                "succeeded": succeeded,
                "elapsed_ms": round(elapsed_ms, 3),
                "estimated_cpu_percent": request.estimated_cpu_percent,
                "estimated_ram_bytes": request.estimated_ram_bytes,
                "attempt_number": attempt_number,
                "error_type": error_type,
                "external_action": step.external_action,
            },
        )

    @staticmethod
    def _condition_matches(
        condition: dict[str, Any] | None,
        context: dict[str, Any],
        completed: dict[str, dict[str, Any]],
    ) -> bool:
        if condition is None:
            return True
        path = condition["path"].split(".")
        if path[0] == "steps" and len(path) >= 3:
            value: Any = completed.get(path[1], {})
            path = path[2:]
            for component in path:
                if not isinstance(value, dict) or component not in value:
                    return False
                value = value[component]
        else:
            value = context
            for component in path:
                if not isinstance(value, dict) or component not in value:
                    return False
                value = value[component]
        return value == condition["equals"]

    def _check_bounds(
        self, cancellation: CooperativeCancellation, deadline: float
    ) -> None:
        cancellation.check()
        if time.monotonic() >= deadline:
            raise TimeoutError("cognitive request deadline exceeded")

    def _validate_output(self, output: dict[str, Any]) -> None:
        validate_json_output(output, max_bytes=self.max_output_bytes)

    @staticmethod
    def _reasoning_dict(result: Any) -> dict[str, Any]:
        def summarize(items: tuple[Evidence, ...]) -> list[dict[str, Any]]:
            return [
                {
                    "content": item.content,
                    "source": item.source,
                    "confidence": item.confidence,
                    "verification_id": item.verification_id,
                }
                for item in items
            ]

        return {
            "question": result.question,
            "conclusion": result.conclusion,
            "context": result.context,
            "decomposition": list(result.decomposition),
            "logic": list(result.logic),
            "verified_facts": summarize(result.verified_facts),
            "retrieved_information": summarize(result.retrieved_information),
            "model_suggestions": summarize(result.model_suggestions),
            "hypotheses": summarize(result.hypotheses),
            "supporting_evidence_count": len(result.supporting_evidence),
            "confidence": result.confidence,
            "uncertainty": result.uncertainty,
            "verification": result.verification,
        }

    @staticmethod
    def _phase(trace: list[str], phase: str) -> None:
        if phase not in _PHASES or (trace and _PHASES.index(phase) <= _PHASES.index(trace[-1])):
            raise RuntimeError(f"invalid cognitive phase transition: {phase}")
        trace.append(phase)
