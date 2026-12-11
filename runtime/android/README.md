# Android ARM64 preparation plan

Android code and build configuration are deliberately isolated from `runtime/linux`.

1. Select the Android NDK toolchain and target `arm64-v8a`; build the existing
   CMake adapter targets separately from the Linux host build.
2. Cross-build Rust crates for `aarch64-linux-android` only after a Rust toolchain
   and Android linker/sysroot are installed and validated.
3. Keep Python optional: package orchestration as an optional layer and expose
   native services through the versioned JSON-lines contract.
4. Inspect Android process-visible memory/storage at runtime; apply configured
   CPU/RAM limits and reduced-mode activation before enabling components.
5. Add on-device tests for cancellation, process lifecycle, permissions, storage
   backup/restore, and message framing before claiming Android support.

No Android SDK/NDK build or device run was available for Phase 1; Android support
is a preparation plan, not a validated platform implementation.
