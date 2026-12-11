# Phase 4 security

Every input is classified as untrusted unless the application supplies
verified context. Secret values and credential-like keys are rejected from
context and experience payloads. Sensitive execution requires an explicit
approval argument.

Python handlers receive untrusted payload context, output is secret-screened,
messages and context are bounded, and cancellation remains cooperative.
Capability, error, and context APIs do not expose arbitrary overwrite.
Events and diagnostics omit raw secrets and payload arguments.

C++ uses C++17 value/vector ownership and no manual heap release. Rust uses
`Result` and checked collections. Cross-process authentication, OS sandboxes,
encrypted memory, and remote replay protection remain pre-production work.
