# Phase 4 baseline audit

Date: 2026-11-29

## Audited baseline

- Baseline Python suite: 43 tests executed; 43 passed and 1 real-Needle test
  skipped because no provider was configured.
- Baseline Linux CMake build: all 12 C++ box targets and the shared JSON contract
  library built; CTest 1/1 passed.
- Rust/Cargo and Android/Termux toolchains were unavailable. No successful
  Rust or Android build is claimed.
- The repository preserved Phases 1-3: shared identity/registry, JSON contracts,
  SQLite memory, goal/planning/evolution, diagnostics, Linux runtime code,
  12 box directories, and 36 Python/C++/Rust folders.

## Findings and gaps

- Each Python box entrypoint only created a `BoxRecord`; it had no lifecycle,
  bounded memory/context, negotiation, execution, audit, or diagnostics logic.
- C++ entrypoints only validated a size-limited JSON frame and exported a box
  ID. They did not have stateful context, capability, execution, cancellation,
  or experience APIs.
- Rust entrypoints only validated JSON framing. Cargo manifests existed, but
  the source did not expose a reusable deep engine or result-driven execution
  API.
- C++ had no deep box engine library in CMake and Rust had no shared
  workspace-level box engine module.
- Existing `core/message.schema.json` was schema version 1 while Phase 3
  protocol data already used version 2 in selected modules.
- Existing tests exercised the unified runtime but did not have per-box
  language implementations or C++/Rust contract compatibility tests.
- In-process collaboration and application-level resource bounds were preserved;
  authenticated remote transport and hard process isolation remain limitations.

## Implementation order

1. Establish a validated version-2 cross-language envelope and shared deep engine
   modules for Python, C++, and Rust.
2. Replace every box language entrypoint with a thin adapter over its shared
   deep implementation; never assign permanent business roles.
3. Add per-box capability registration, negotiation, context/evidence refs,
   cancellation, diagnostics, and result/error contract tests.
4. Add 12-box collaboration integration and resource/failure-isolation tests.
5. Run all available Python/C++ suites, document Rust/Android commands and
   unavailable results, then create the Phase 4 verification matrix.

## Risks

- Rewriting all native implementations without one contract can create silent
  language drift; JSON framing and version constants are therefore shared.
- Uncontrolled retries or external side effects can exceed local resource
  bounds; Phase 4 keeps handlers cooperative and approval-gated.
- Cargo/Rust and Android remain unverified until a toolchain/device is present.
  No claimed build or test status will be fabricated.
