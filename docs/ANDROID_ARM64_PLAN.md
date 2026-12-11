# Android ARM64 readiness and validation plan

## Current status

The inspected host is Linux `aarch64`, not Android. Android SDK/NDK, Android
runtime/device, Cargo, and Rust target toolchains were not configured. Therefore
there is no Android build, permission, process-lifecycle, or on-device test
result. Android ARM64 is **prepared, not supported/validated**.

Phase 2's Python orchestration, SQLite v2 migration, bounded keyword retrieval,
configurable LIGHT/BALANCED/FULL modes, and JSON message contract avoid
Android-only imports. The NDK/CMake and Cargo box adapters remain framing
libraries, not a native Android coordinator.

## Planned validation

1. Install a supported Android NDK/SDK and build with the NDK CMake toolchain
   for `arm64-v8a`; keep this build separate from Linux.
2. Select a documented Android Python packaging/runtime strategy; Python is
   currently required for the implemented cognitive coordinator, so this is a
   production integration requirement rather than a completed optional layer.
3. If Rust support is selected, install Rust plus the `aarch64-linux-android`
   target and Android linker; run workspace checks/builds using the Android
   linker and sysroot.
4. On actual low-memory devices, record process-visible total/available RAM,
   storage, startup RSS, peak RSS, CPU time, SQLite migration/backup behavior,
   and chosen mode. Exercise forced LIGHT mode at approximately 1 GiB RAM.
5. Test Android app lifecycle, permission prompts for external actions,
   foreground/background cancellation, process death/restart, backup restore,
   bounded messaging, and offline behavior with no model.
6. Only claim Android support after device tests and full output logs are added
   to `docs/PHASE2_VERIFICATION.md`.
