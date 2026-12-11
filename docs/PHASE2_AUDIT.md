# Phase 1 audit before Phase 2

Audit captured before Phase 2 implementation on 2026-11-28.

## Baseline checks

- `python3 -m unittest discover -s tests -v`: **15 tests passed**, exit status 0.
- `cmake -S . -B /tmp/12nbxnetwork-build`: succeeded.
- `cmake --build /tmp/12nbxnetwork-build --parallel 2`: all 12 C++ adapter targets built.
- `ctest --test-dir /tmp/12nbxnetwork-build --output-on-failure`: **1/1 passed**.
- Cargo/Rust and Android NDK were unavailable; Rust compilation and Android
  device tests were not run.

## Baseline failures

No Phase 1 test or available native C++ build failures were observed in the
pre-change baseline. Rust and Android results are unavailable checks, not
failures and not passing results. The historic Phase 1 verification record is
preserved in [VERIFICATION.md](./VERIFICATION.md).

## Preserved behavior and Phase 1 limitations

The existing 12-box identity/registry, internal JSON contract, shared state,
SQLite backup/restore, resource budgets, local-only lazy model boundary,
verified-test scoring, external approval, CMake adapters, and Phase 1 test suite
are retained and rerun after implementation.

Phase 1 exposed only basic capability/health/resource routing; it did not yet
provide an end-to-end cognitive pipeline, evidence-classified reasoning,
adaptive provider reliability, prioritized collaboration, semantic/episodic
memory taxonomy, or distinct LIGHT/BALANCED/FULL modes. Native adapters validate
bounded JSON framing but do not host the Python coordinator. The Needle 3
provider/backend, Cargo toolchain, and Android NDK were not present at audit
time.
