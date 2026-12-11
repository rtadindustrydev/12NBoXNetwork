# Phase 5 limitations

- `main.py` has no general semantic model configured. It performs deterministic
  local intake, plan preview, and bounded correlated processing.
- The default handler does not fulfill arbitrary user goals. It returns a
  partial-failure/unverified status by design; do not interpret a successful
  intake step as completed user work.
- Sensitive approval authorizes the local processing attempt only. No external
  action executor is configured, and no shell command is run.
- C++ builds are verified as libraries/contract targets, but are not loaded by
  the Python control board. Rust remains unverified without Cargo/rustc.
- Android/Termux runtime, lifecycle, permissions, and low-memory behavior remain
  unverified.
- There is no separate process-level kill guarantee for a non-cooperative
  Python handler. The coordinator's cancellation is cooperative and deadline
  checks occur around handler invocation.
- Startup reports test source presence and does not run test suites on every
  launch. Build/test evidence is from explicit build/test commands only.
- Offline mode means no core network dependency; startup intentionally performs
  no network-connectivity probe.

## Remaining work before a production deployment

1. Supply and review domain-specific local handlers with verifiable success
   criteria; only then should the control board report user-goal success.
2. Run Rust workspace checks and tests with Cargo/rustc.
3. Validate Linux Android/Termux package strategy on real ARM64 devices.
4. Add process isolation and hard cancellation for untrusted or lengthy
   handlers, authenticated IPC for any cross-process deployment, and signed
   human approvals for external actions.
