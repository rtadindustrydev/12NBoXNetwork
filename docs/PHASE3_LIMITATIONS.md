# Phase 3 limitations and pre-Phase-4 work

## Executed environments only

Validated on the available Linux `aarch64` host with Python 3 and GNU C++/
CMake. Rust/Cargo were unavailable. The host was not Android; Android NDK,
Android device, and Termux were unavailable. No tests are claimed for those
unavailable environments. A real Needle 3 package/model/provider was not
supplied; only explicitly labelled fake protocol tests ran.

## Current incomplete areas

- Python is required for the implemented goals, planner, diagnostics, memory,
  and controlled evolution. C++/Rust folders only provide JSON framing/build
  targets, not a production language-independent autonomous runtime.
- The collaboration bus is in-process; cross-process/remote box transport and
  authentication are not implemented.
- `run_ready()` is caller-triggered. There is no persistent background
  scheduler, distributed locking, automatic crash recovery, or exactly-once
  execution. Goal transition history persists, but in-memory runnable goal
  specifications are not automatically resumed after process restart.
- The local goal classifier and planner are deterministic heuristics. Planning
  estimates a fixed latency per step and does not model exact external
  completion time or future resource contention.
- Recovery actions are diagnostic recommendations plus bounded capability
  fallback; automatic component pause, arbitrary job retry, and destructive
  state repair are not performed.
- Memory keyword relevance is bounded and not semantic embedding retrieval.
  Retention runs during runtime startup and may remove oldest records beyond
  configured per-category caps. No encryption/key management is included.
- Approval is a Boolean API boundary; application UI/authentication must
  establish that a real human approved the action.
- Python handlers/optional synchronous providers cannot be safely force-stopped
  and must cooperate with cancellation/deadlines.
- Needle adapter contracts are local interfaces only. Real provider compatibility,
  model quality, offline model packaging, and real inference results are
  unverified.
- Resource ceilings are application-level estimates, not operating-system
  quotas. The measured Linux host is not a 1-GiB Android/Termux device.
- Android, Termux, Rust-target, and Python-optional production packaging remain
  unimplemented/unverified.

## Work to do before starting Phase 4

1. Choose and test an authenticated local IPC transport before multi-process
   collaboration; add identity binding, replay protection, and permission tests.
2. Add durable goal specification restoration, transactional claims/leases,
   process-crash recovery, and idempotency keys before enabling unattended
   scheduling.
3. Validate a real approved Needle 3 provider against its vendor documentation
   and real-model tests; keep the no-provider offline path green.
4. Build and test ARM64 Android/Termux variants on real low-memory devices,
   including process lifecycle, permissions, SQLite backup, CPU/RAM telemetry,
   and actual Python/native packaging.
5. Install/use a Rust toolchain to compile and test all 12 crates; decide whether
   native orchestration parity is a supported product requirement.
6. Add signed/authenticated human approval UX, encrypted local-memory option,
   explicit retention review, and external-handler sandboxing before more
   sensitive autonomy.

Phase 4 has not been started.
