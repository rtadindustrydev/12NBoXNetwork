# 12 NBX Network Phase 3: Bounded Autonomous Intelligence

Phase 3 extends the Phase 1/2 shared runtime without rebuilding it. There is
still **one local-first intelligence** coordinating twelve dynamic capability
providers—not twelve independent agents and not a chatbot. No Phase 4 work is
included.

## Implemented

- **Goal engine:** local goal registration/history, deterministic lightweight
  classification and priority defaults (caller overrides allowed), dependency
  checks, capability/deadline/resource feasibility, progress/status, pause,
  resume, cancel, conflict-key blocking, success criteria, and explicit
  approval state for sensitive or external work. `run_ready()` is a bounded,
  caller-invoked scheduler; there is no hidden background autonomy.
- **Adaptive planning:** up to three deduplicated topological plans, scoring
  capability coverage, historical provider reliability, resource fit, and
  estimated deadline fit. Blocked goals expose reasons; `replan()` excludes a
  failed provider. The Phase 2 cognitive engine uses the selected plan.
- **Twelve-box collaboration:** registry discovery and bounded provider bids
  feed one shared cognitive coordinator; failed providers are retried on other
  eligible boxes. The versioned collaboration bus adds priorities,
  correlations, message kinds, size/TTL/time bounds, request/response matching,
  progress/failure/evidence/clarification messages, and metadata-only audit
  events. The test suite executes one integrated workflow across all 12
  registered identities.
- **Controlled evolution:** evidence-gated proposals update routing,
  scheduling, planning, resource allocation, and bounded collaboration fallback
  limits together. Changes require approval, passing baseline/candidate
  regression reports that match referenced recorded execution IDs, at least
  three observations per cohort, resource ceilings, stored
  provenance/version/before-after state, and an explicit rollback. This changes
  runtime policy only; it is not neural/model training or source modification.
- **Memory intelligence:** Phase 2 SQLite v2 categories retain goal history,
  traces, execution episodes, errors, procedural policy provenance, and shared
  memory. Explicit deduplication, relevance search, source-linked consolidation,
  configurable startup retention, integrity checks, and existing backup/restore
  are available. Facts, retrieved records, model suggestions, and hypotheses
  remain separate.
- **Diagnostics/recovery advice:** reports registry/provider health, memory
  integrity/error history, bus saturation, resource/scheduler pressure, and
  configuration. Advice is bounded: provider exclusion/reassignment and
  throttling suggestions; unrecoverable integrity/configuration issues escalate.
  Cognitive execution provides bounded provider fallback.
- **Security and traces:** untrusted input is marked as such in handler context;
  JSON/secret validation, correlation/goal/phase trace records, explicit action
  approval, bounded messages/output/steps/deadlines, and local audit records are
  enforced.
- **Offline-first:** no paid API or cloud call is required. Core goals,
  planning, coordination, learning-policy review, and memory work without a
  model provider. Needle 3 remains an optional provider contract.

## Launch and tests

```sh
python3 -m core
python3 -m unittest discover -s tests -v
cmake -S . -B /tmp/12nbxnetwork-build
cmake --build /tmp/12nbxnetwork-build --parallel 2
ctest --test-dir /tmp/12nbxnetwork-build --output-on-failure
```

Rust build if Cargo is installed: `cargo check --workspace`.

## Goal lifecycle example

```python
from core.application import RuntimeServices
from core.goals import GoalSpec
from core.orchestration import CognitiveStep

with RuntimeServices.start() as runtime:
    provider = runtime.network.registry.route("task_execution")
    runtime.cognitive_engine.register_handler(
        provider.box_id,
        "task_execution",
        lambda context, cancel: {"completed": True},
    )
    goal = runtime.goals.register(
        GoalSpec(
            description="Complete a bounded local task",
            steps=(CognitiveStep("execute", "task_execution"),),
            success_criteria={
                "execute": {"path": "result.completed", "equals": True}
            },
        )
    )
    status, result = runtime.goals.run(goal.goal_id)
```

Goal and handler descriptions are application integration data. Handlers are
trusted local code, must honor cancellation, and should be idempotent if an
application chooses to retry side effects. External steps require approved
goals; the default is approval-required/deny.

## Directory map

```text
core/goals/ planning/ evolution.py diagnostics.py cognitive_engine/
collaboration/protocol.py task_negotiation/ context_sharing/ conflict_resolution/
brain/model/needle3/ reasoning/ planning/ perception/ inference/
memory/{working,episodic,semantic,procedural,consolidation}/
learning/{experience_analysis,pattern_detection,improvement_engine}/
evaluation/{benchmarking,validation,regression}/
runtime/{linux,android}/ security/ tests/ config/ docs/
boxes/box01..box12/{python,cpp,rust}/
```

See [architecture](./PHASE3_ARCHITECTURE.md),
[autonomy bounds](./PHASE3_AUTONOMY.md),
[security](./PHASE3_SECURITY.md),
[baseline audit](./PHASE3_BASELINE_AUDIT.md),
[verification](./PHASE3_VERIFICATION.md), and
[limitations / pre-Phase-4 work](./PHASE3_LIMITATIONS.md).
