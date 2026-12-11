# Phase 4 architecture

```text
Unified Runtime
  -> Shared network identity and registry
  -> DeepBoxEngine (Python executable)
  -> C++17 DeepBoxEngine (native bounded state/context/execute)
  -> Rust DeepBoxEngine (safe Result API; toolchain currently unavailable)
  -> Capability negotiation -> handler -> result/error
  -> Context/evidence refs -> experience integrity -> diagnostics
  -> Correlation ID / deadlines / cooperative cancellation
  -> 12-box aggregation and conflict reporting
```

All box implementations use contract v2 for execution output and preserve
compatibility with base v1 internal messages. Context and experience records are
bounded, source-tagged, secret-screened, and integrity-fingerprinted. Remote
authentication and distributed execution are outside the in-process baseline.
