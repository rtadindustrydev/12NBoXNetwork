# 12 NBX Network Phase 1: Core Foundation

## Architecture

One configured `network_id` is shared by the 12 registered identities (`box01`
through `box12`). The registry lets each box discover the other 11. All boxes
share a single memory/state layer, internal message transport, coordinator, and
capability registry; they are not independent AI agents. Responsibilities are
selected from advertised capabilities and current health/resource reports,
not fixed box-number roles. Each runtime record contains identity, language,
status, capabilities, resource usage, communication endpoint, health, and
version. The record's `language` is the currently active implementation
(`python`); native adapters are separate.

The versioned JSON object in `core/message.schema.json` is the language-neutral
contract. Messages are bounded and routed only between registered boxes.
Configuration and common structured state are versioned JSON. SQLite stores
categorized experiences/history, including error and capability records; score
snapshots can be stored in `experience`. SQLite online backup and integrity-
checked restore are implemented.

## Requirements implemented

- Unified identity, box/capability registry, internal messaging, goal interface,
  runtime coordinator, environment/resource inspection, configuration, and
  shared state.
- `RuntimeServices.start()` inspects the environment before creating the shared
  runtime and composes one communication layer, JSON state manager, SQLite
  memory, resource monitor, and coordinator against the same box registry.
- Capability-based routing considers health/readiness and resource pressure.
  Active goal allocations are reserved/released against configurable CPU,
  memory, and component-count budgets.
- Reduced-resource mode is determined from inspected memory; unknown memory is
  reported as unknown rather than presumed sufficient. Components can be kept
  inactive unless a goal requires them.
- SQLite persistence supports categories `short_term`, `long_term`,
  `experience`, `error`, and `capability`; Phase 2 adds typed working,
  episodic, semantic, procedural, and context categories via a v2 migration.
  JSON/SQLite persistence rejects secret-like keys and bearer-token strings.
- Evaluation accepts only explicitly verified test evidence and computes the
  seven requested dimensions. Scores are historical measurements, not learning.
- Needle 3 access is isolated and lazy. It uses a configurable local model path,
  never downloads a model, and reports missing model/backend clearly.
- External actions require an approval flag. Execution is timeout-bounded,
  messaging is size/queue bounded, cancellation is cooperative, and runtime
  self-modification is absent.

## Directory tree

```text
core/                         shared Python runtime and message schema
boxes/box01..box12/
  python/                     box registration entrypoint
  cpp/                        CMake native JSON-frame adapter
  rust/                       Cargo native JSON-frame adapter
brain/{model,reasoning,inference}/
memory/{short_term,long_term,experience,memory_index}/
learning/
evaluation/{scoring,improvement}/
runtime/{linux,android}/
security/  tests/  config/  docs/
```

All 36 language directories exist. The Python core is the complete, executable
Phase 1 coordinator and shared-state implementation. The C++ and Rust box
targets implement bounded JSON-object framing and per-box entry points, not
full parity with Python orchestration or the complete JSON Schema validator.
Rust compilation was unavailable in the inspected environment, and Android
cross-compilation/on-device execution is not claimed complete.

## Build and test

From the project root:

```sh
python3 -m unittest discover -s tests -v
python3 -m core
cmake -S . -B build
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
```

Rust build when Cargo is installed:

```sh
cargo check --workspace
```

The Python implementation uses only the standard library. The runtime command
persists one network identity in `config/default.json`; keep that file local if
the identity should not be shared. Do not put credentials in configuration.
Subprocess execution through `run_bounded` also requires explicit approval.

## Verification log

See [VERIFICATION.md](./VERIFICATION.md) for measured runtime capacity and the
actual Phase 1 baseline commands/results. Automated tests cover unique identities, shared network identity,
discovery, messaging, shared state, SQLite persistence and backup/restore,
environment/resource budgets, capability routing, scoring, error handling, and
the three language entrypoint/contract layout. CTest validates bounded JSON
framing for valid, malformed, truncated, and non-object messages.

## Known limitations

- No trained model is included; the model adapter is intentionally unavailable
  until a local backend is supplied and explicitly integrated.
- Python currently hosts the working coordinator. Native adapters only validate
  bounded JSON-object framing; they do not yet host a Python-free production
  coordinator or full contract schema parsing.
- Native frame checking is intentionally lightweight, not a general JSON parser;
  it bounds nesting to 256 levels and validates matching object/array delimiters.
- Rust was not installed, so Cargo manifests/source could not be compiled here.
- Environment inspection reads Linux `/proc/meminfo`; unsupported platforms
  report missing RAM information. CPU/RAM budgets govern application-level
  activation estimates, not kernel-enforced process quotas.
- Cancellation is cooperative for Python code and polled for approved
  subprocesses; arbitrary Python threads cannot be safely force-stopped.
  Subprocess timeout is enforced by the standard library.
- Memory has no retention, compaction, encryption, or semantic/vector index.
- Android ARM64 is a build/on-device validation plan only.

## Phase 1 completion checklist

- [x] One shared network identity, 12 unique boxes, registry discovery.
- [x] Bounded internal communication and capability-based dynamic routing.
- [x] Shared state/configuration and categorized persistent SQLite memory.
- [x] Backup/restore with SQLite integrity check and secret rejection.
- [x] Environment inspection and configurable application-level resource caps.
- [x] Verified-test-only seven-dimension scoring and historical comparison.
- [x] Lazy, local-only model adapter with explicit unavailable behavior.
- [x] Safety boundaries for approval, cancellation, bounded messages/execution,
  and no self-modification.
- [x] 36 Python/C++/Rust box language directories and shared JSON contract.
- [x] Python tests, C++ build and native framing test run; unavailable Rust/Android work
  is explicitly documented rather than marked complete.
- [ ] Full native C++/Rust coordinator parity and Python-optional production
  runtime (not claimed complete in this foundation phase).
- [ ] Android ARM64 cross-build and device validation.

Phase 2 has not been started.
