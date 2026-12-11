# Phase 5 baseline audit

Audit date: 2026-11-29. This audit was run before Phase 5 code changes.

## Baseline commands and actual results

```text
python3 -m unittest discover -s tests -v
Ran 50 tests in 6.963s
OK (skipped=1)
```

The skipped test is the real Needle provider contract; no real provider factory
was configured.

```text
cmake -S . -B /tmp/12nbxnetwork-phase5-baseline
cmake --build /tmp/12nbxnetwork-phase5-baseline --parallel 2
ctest --test-dir /tmp/12nbxnetwork-phase5-baseline --output-on-failure
```

All twelve C++ box targets plus the shared message and deep-engine libraries
built. CTest reported `100% tests passed, 0 tests failed out of 1`.

Runtime/environment checks:

```text
Python 3.13.5
cmake present
Termux unavailable
Android NDK unavailable
```

Cargo/rustc were not available. The host is Linux AArch64, not Android.

## Existing implementation and gaps found

- Phase 1–4 already provide a shared runtime, registry, memory, cognitive and
  goal engines, adaptive planner, collaboration bus, resource modes, diagnostics,
  C++17 and Rust source trees, and 12 box identities.
- No root `main.py` existed. Users launched `python3 -m core`; there was no
  control-board CLI for goals, dry-run, or mode selection.
- Startup did not provide one report separating Python/native source,
  toolchain, build, test, and runtime verification.
- No integrated shutdown checkpoint or CLI Ctrl+C test existed.
- Phase 4's generic box engine intentionally did not satisfy arbitrary user
  goals. Claiming arbitrary goal completion without an application-specific
  executor would be misleading.
- Existing mode selection applied safe caps but did not automatically select a
  mode from measured available memory/CPU.

## Phase 5 implementation order

1. Add the control-board CLI and mode override on the existing runtime.
2. Produce startup diagnostics, per-box/language status, and bounded plan
   preview; do not compile native code at startup.
3. Gate sensitive operations, route local collaboration via the existing bus,
   and clearly distinguish local request processing from goal fulfillment.
4. Persist clean shutdown checkpoints; cancel active work on Ctrl+C.
5. Add CLI, 12-box, mode, permissions, history, and interruption tests and
   capture only actually executed results.
