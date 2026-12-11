# 12 NBX Network Phase 2: Adaptive Cognitive Intelligence

Phase 2 extends the Phase 1 shared runtime into a **single coordinated
capability network**. It does not create 12 independent agents, prescribe
permanent box roles, ship a chatbot, train model weights, or enable source
self-modification.

## What is implemented

- One bounded request pipeline:
  `Input -> Understanding -> Context Retrieval -> Task Decomposition ->
  Reasoning -> Planning -> Box Collaboration -> Execution -> Evaluation ->
  Final Output`.
- Conditional task steps with dependency checking, deterministic priority
  scheduling, per-request step/attempt/input/output limits, a deadline, and a
  cooperative cancellation token.
- An independent reasoning engine that keeps caller-verified facts, retrieved
  memory, model suggestions, and hypotheses in distinct evidence channels.
  Confidence is conservative, evidence-linked, and accompanied by uncertainty;
  retrieved/model-only support is never labelled verified.
- Dynamic provider negotiation by advertised capability, health, status,
  measured success history, and reported CPU/RAM workload. Failed providers are
  recorded and bounded fallback attempts can select another provider.
- Bounded priority message delivery (0-100; default FIFO), bid selection,
  shared execution context, unresolved conflict reporting, and structured
  result aggregation.
- Cognitive steps marked as external actions are blocked unless the calling
  application explicitly supplies approval; Needle tools use a separate
  per-tool external-action approval gate.
- SQLite schema v2 with backward migration from Phase 1 and typed
  `working`, `episodic`, `semantic`, `procedural`, `long_term`, `context`,
  `short_term`, `experience`, `error`, and `capability` entries. Retrieval uses
  bounded keyword similarity over recent entries and indexed category/time
  lookup; consolidation makes linked copies without removing source records.
- Measurable provider reliability from recorded attempts and controlled
  routing-policy changes with explicit approval, regression gating, stored
  before/after weights, and explicit rollback. This changes in-memory routing
  preferences only; it is not model training.
- `LIGHT`, `BALANCED`, and `FULL` resource profiles, configurable caps, and
  automatic degradation when available RAM is low. An approximately 1-GiB
  low-memory Android/Linux target clamps FULL mode to BALANCED and clamps to
  LIGHT below 384 MiB available RAM.
- An isolated, lazy Needle 3 **adapter contract** under
  `brain/model/needle3/`: engine/tool workflows, schema-checked extraction,
  vector validation and cosine similarity. No real Needle vendor package/API
  was present or assumed. Missing provider means explicit unavailability;
  orchestration does not depend on the adapter.

## Launch and integration

Runtime/environment/12-box smoke check:

```sh
python3 -m core
```

Run Python and C++ tests:

```sh
python3 -m unittest discover -s tests -v
cmake -S . -B /tmp/12nbxnetwork-build
cmake --build /tmp/12nbxnetwork-build --parallel 2
ctest --test-dir /tmp/12nbxnetwork-build --output-on-failure
cargo check --workspace
```

The Rust command is conditional on Cargo being installed; Rust results are
reported as unavailable when it is not. It does not claim that Rust boxes host
the cognitive engine.

The cognitive interface is embedded in an application through
`RuntimeServices.cognitive_engine`. Applications register bounded handlers for
capabilities they implement, rather than assigning a cognitive role to a box:

```python
from core.application import RuntimeServices
from core.orchestration import CognitiveRequest, CognitiveStep

with RuntimeServices.start() as runtime:
    provider = runtime.network.registry.route("task_execution")

    def execute(context, cancellation):
        cancellation.check()
        return application_specific_operation(context["step_payload"])

    runtime.cognitive_engine.register_handler(
        provider.box_id, "task_execution", execute
    )
    result = runtime.cognitive_engine.run(
        CognitiveRequest(
            "Run the requested application operation",
            steps=(CognitiveStep("operation", "task_execution", {"operation": "your-operation"}),),
        )
    )
```

The example handler is an application integration point, not a built-in model,
action, or chatbot. Treat an application handler as trusted local code; callbacks
must honor the passed cancellation token and monotonic deadline. See
[architecture](./PHASE2_ARCHITECTURE.md),
[Needle integration](./NEEDLE3_INTEGRATION.md),
[Android plan](./ANDROID_ARM64_PLAN.md), and
[measured verification](./PHASE2_VERIFICATION.md).

For externally visible work, set `CognitiveStep(external_action=True)` and
leave `CognitiveRequest.approved_external_actions=False` until the user has
explicitly approved it. The default is deny.

## Phase 2 completion checklist

- [x] Preserve and rerun Phase 1 behavior; pre-change audit and baseline.
- [x] Single cognitive pipeline, explicit task dependencies/conditions,
  reasoning/evidence separation, dynamic negotiation and fallback.
- [x] Shared context, priority messages, conflict reporting, output validation.
- [x] Typed searchable memory, Phase 1 migration, indexed records and
  non-destructive consolidation.
- [x] Measured, regression-gated, explicitly approved, reversible routing
  preference changes.
- [x] Three selectable resource modes and low-memory degradation.
- [x] Lazy Needle engine/extraction/embedding adapter contracts and separate
  fake-provider versus real-provider test files.
- [x] 12-box integration test runs one shared cognitive engine across all twelve
  registered identities.
- [x] Python and C++ checks run and reported.
- [ ] Real Needle 3 provider validation: no provider/vendor SDK was supplied;
  real-provider test is explicitly skipped.
- [ ] Cargo/Rust compile and Android NDK/device validation: tools/device
  unavailable; not marked complete.
- [ ] C++/Rust full cognitive coordinator parity and Python-optional production
  deployment are not implemented.

Phase 3 has not been started.

## Directory additions

```text
core/{cognitive_engine,orchestration,decision_engine,context_manager}/
brain/{model/needle3,reasoning,inference,perception,planning}/
memory/{working,episodic,semantic,procedural,consolidation}/
collaboration/{task_negotiation,context_sharing,conflict_resolution}/
learning/{experience_analysis,pattern_detection,improvement_engine}/
evaluation/{benchmarking,validation,regression}/
runtime/{linux,android}/  security/  tests/  config/  docs/
boxes/box01..box12/{python,cpp,rust}/
```
