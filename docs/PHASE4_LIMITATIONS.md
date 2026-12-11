# Phase 4 limitations

- Python is the only executed deep box implementation in this environment.
- Rust source and C++ adapters are present, but Rust has no toolchain; no Cargo
  result is claimed.
- Android SDK/NDK/device/Termux are unavailable; no on-device ARM64 test exists.
- Collaboration remains in-process. Remote IPC, authentication, replay
  protection, process isolation, and durable claims are incomplete.
- C++ context integrity is an internal fingerprint label, not cryptographic
  signature or secret encryption.
- Rust source uses its own framing/deep-engine module and needs Cargo test
  verification when a toolchain is available.
- Handler execution is cooperative: Python cannot forcibly stop arbitrary code.
- Capability names are baseline cognitive/workflow names only; they are not
  permanent roles.

Before Phase 5:

1. Obtain Rust/Cargo and run workspace checks/tests.
2. Build Android ARM64/Termux binaries on low-memory devices.
3. Add authenticated IPC, leases, restart recovery, and hard isolation.
4. Add cryptographic integrity/signing and encrypted-at-rest options.
5. Add measured native benchmarks and native 12-box integration harnesses.
