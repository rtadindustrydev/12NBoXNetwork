# Phase 3 pre-change baseline audit

Audit executed before Phase 3 implementation on 2026-11-29.

## Existing repository and Phase 1/2

- Root had no `README.md`; Phase 3 added one.
- Twelve box directories and all 36 Python/C++/Rust language folders were
  present. The tagged `boxes/box12/cpp/contract.cpp` was inspected and contains
  its `box12` ID export and bounded call to the shared JSON-frame adapter.
- Phase 1/2 already included a single shared registry, SQLite v2 categorized
  memory, cognitive pipeline, capability router, fake/real Needle boundary,
  CMake native framing targets, and 34 baseline Python tests (one optional real
  Needle skip).
- Configuration was local JSON with a persisted network ID and resource caps.
  No paid/cloud SDK dependency was required by core.

## Commands and baseline results

```text
python3 -m unittest discover -s tests -v
Ran 34 tests in 3.366s
OK (skipped=1)
```

The sole skipped test was the separately isolated real-Needle provider test;
no provider factory was configured. This is not reported as a passing real
provider test.

```text
cmake -S . -B /tmp/12nbxnetwork-build
cmake --build /tmp/12nbxnetwork-build --parallel 2
ctest --test-dir /tmp/12nbxnetwork-build --output-on-failure
```

Result: all 12 C++ adapter targets built; CTest **1/1 passed**.

`command -v cargo` and `command -v rustc` found no toolchain. Android NDK/device
were not configured. Consequently, no Rust or Android/Termux baseline run was
possible. Existing Phase 2 metrics and limitations are retained in
[PHASE2_VERIFICATION.md](./PHASE2_VERIFICATION.md).

## Baseline failure / gap list

No Python test or available C++ build/test failed in the pre-change baseline.
Before Phase 3, the repository had no persistent goal lifecycle, multi-plan
scorer, versioned correlated collaboration envelope, multi-axis evolution
controller, retention/dedup API, runtime diagnostics/recovery advisor, Phase 3
README, or Phase 3 documents. Rust, Android, Termux, and real Needle were
unavailable environments/providers, not successful tests.
