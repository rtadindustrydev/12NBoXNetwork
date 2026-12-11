# Phase 4 testing

The suite covers:

- all twelve Python box engines
- engine isolation and dynamic capability registration
- context integrity and evidence refs
- sensitive approval, cancellation, and unknown-context failure
- v1/v2 message compatibility
- full twelve-box workflow correlation
- failure/offline/degraded isolation
- all twelve C++ and Rust source entrypoints
- C++ deep-engine contract behavior

The real Needle test remains separate and skipped unless a provider factory is
configured. No fake provider is reported as real provider verification.
