# Phase 2 verification report

Validation completed 2026-11-28 on Linux `aarch64`, kernel `4.14.186`.

## Phase 1 baseline audit

Before Phase 2 changes:

- Python: 15 tests passed.
- C++: all 12 box adapter targets built; CTest 1/1 passed.
- Rust: Cargo/Rust unavailable; not run.
- Android: Android NDK/device unavailable; not run.
- Observed baseline failures: none.

See [PHASE2_AUDIT.md](./PHASE2_AUDIT.md).

## Final Python tests

Command:

```sh
python3 -m unittest discover -s tests -v
```

Final result:

```text
Ran 34 tests in 4.577s

OK (skipped=1)
```

The one skipped test is the separately maintained real-Needle provider
integration check: no provider factory is configured. The separate fake-provider
test module ran. The Phase 1 suite remained green.

Coverage includes Phase 1 identity/registry/state/backup/score/resource checks;
v1-to-v2 SQLite migration, typed-memory search/consolidation and secret
rejection; evidence separation/confidence; workload/history/health routing;
controlled reversible policy updates and regression gates; all three resource
modes; cancellation/deadline handling; explicit external-action approval;
priority messaging, JSON validation and benchmark metrics; lazy Needle
tool/extraction/embedding contracts; and a **single cognitive-engine
integration run that registered and exercised all 12 boxes**.

`python3 -m compileall -q core brain collaboration learning evaluation tests boxes`
also completed with exit status 0.

## C++ build and tests

Commands:

```sh
cmake -S . -B /tmp/12nbxnetwork-build
cmake --build /tmp/12nbxnetwork-build --parallel 2
ctest --test-dir /tmp/12nbxnetwork-build --output-on-failure
```

Result: all 12 per-box C++ adapter targets built. Native JSON-frame CTest:
**1/1 passed**, zero failures. This verifies adapter framing/builds, not a C++
cognitive coordinator.

## Rust

`cargo` and `rustc` were not installed (`command -v cargo` and
`command -v rustc` returned no executable). `cargo check --workspace` and Rust
tests were **not run**. All 12 Rust crate manifests and box entrypoints exist;
Rust compile/runtime success is not claimed.

## Needle 3

- Fake contract mechanics: separate fake tests ran successfully.
- Real provider test: **skipped** because `NBOX_NEEDLE3_TEST_FACTORY` and a
  real Needle provider were not supplied.
- Runtime smoke output reported `needle3_available: false`; the 12-box runtime
  initialized without the adapter provider.
- No Needle model quality, vendor API compatibility, or real embedding results
  are claimed.

## Runtime and resource measurements

One instrumented `RuntimeServices.start()` smoke run reported:

| Metric | Measurement |
|---|---:|
| Host | Linux `aarch64`, kernel `4.14.186` |
| CPU cores | 8 |
| Host total RAM | 6,002,434,048 bytes |
| Host available RAM at sample | 895,115,264 bytes |
| Free storage at sample | 8,959,713,280 bytes |
| Registered box identities | 12 |
| Selected mode | `BALANCED` |
| Effective application CPU cap | 50% |
| Effective application RAM cap | 268,435,456 bytes |
| Effective active-component cap | 2 |
| Context retrieval limit | 8 records |
| Runtime startup elapsed | 287.498 ms |
| Python process RSS / peak RSS | 17,539,072 / 17,539,072 bytes |
| Needle provider | unavailable |

These are a single host smoke-test sample, not performance guarantees, device
limits, per-box measurements, or Android results. A separate final bootstrap
also selected BALANCED mode and reported 1,072,734,208 bytes available RAM;
available host memory fluctuated between samples.
Resource budgets are application-level admission caps, not OS-enforced CPU/RAM
quotas.

## ARM64 / Android status

The host is Linux ARM64 (`aarch64`), not Android; Android NDK, Android runtime,
and device were unavailable. Linux ARM64 startup and C++ host build were
verified. No Android APK, Android cross-build, Rust target build, Android
permissions, or on-device low-memory tests were run. The Android preparation
plan is in [ANDROID_ARM64_PLAN.md](./ANDROID_ARM64_PLAN.md).

## Known limitations and incomplete items

- Python hosts the cognitive pipeline. C++ and Rust adapters only expose bounded
  JSON-object framing; native coordinator parity and Python-optional production
  runtime remain incomplete.
- A registered Python handler/provider must cooperate with cancellation and
  deadlines. In-process Python code cannot be forcibly terminated safely; the
  engine detects over-deadline handlers after they return. Use bounded
  subprocesses for work requiring hard preemption.
- The Needle adapter defines a local provider protocol; no real Needle
  vendor/backend was integrated. A synchronous provider must enforce its
  supplied timeout/cancellation contract; Python can detect an overrun only
  after a synchronous provider returns.
- Memory retrieval uses indexed category/time records and bounded keyword
  similarity, not semantic/vector retrieval. Needle vector search is unavailable
  until a real backend is supplied.
- Routing adaptation uses recorded success/failure observations. Approved
  policy changes affect the current router, persist before/after records, and
  can be rolled back explicitly; policy weights are not automatically loaded
  after restart. There is no model training or source self-modification.
- Android ARM64, Rust compilation, real Needle integration, and native
  coordinator parity remain unchecked/incomplete.

## Phase 2 checklist

- [x] Phase 1 audit captured before implementation and baseline rerun.
- [x] One bounded cognitive pipeline with explicit phases, conditions,
  dependencies, shared context, and structured evaluation/output.
- [x] Separate evidence channels, conservative confidence, uncertainty, and
  explicit verification provenance.
- [x] Dynamic 12-box capability negotiation using health, workload, and
  measured experience; fallback, priority, and conflict handling.
- [x] SQLite v2 migration, typed memory, bounded search, indexes, consolidation,
  integrity checks, backup/restore, secret blocking.
- [x] Measured experience analysis, regression checks, explicit/reversible
  policy updates, LIGHT/BALANCED/FULL modes.
- [x] Lazy Needle 3 engine/extraction/embedding adapter; fake and real tests
  isolated; no fabricated provider/API.
- [x] Python tests, C++ build/CTest, and 12-box integration test passed.
- [ ] Rust build/tests; Cargo unavailable.
- [ ] Real Needle 3 provider/model validation; provider unavailable.
- [ ] Android ARM64 cross-build/device validation; NDK/device unavailable.
- [ ] Native C++/Rust cognitive coordinator and production Python-optional
  runtime parity.
- [x] Phase 3 not started.
