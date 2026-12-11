# Phase 3 security boundaries

## Local-first and data handling

- Core imports no cloud client or paid API. Needle 3 is an optional injected
  provider protocol; no vendor SDK, download, or guessed API is used.
- User input is bounded, secret-screened, tagged
  `untrusted_user_content`, and never persisted as raw prompt by the cognitive
  pipeline. Handlers must treat all input/context/model output as untrusted.
- Memory and JSON envelopes reject credential-like keys/values and non-finite
  JSON numbers. Records include structured source/goal/step provenance where
  applicable; audit messages intentionally omit payloads and tool arguments.
- SQLite migration, integrity checks, backups, configured per-category
  retention, and bounded retrieval are local. There is no encryption-at-rest or
  OS-keystore integration in this phase.

## Permissions and execution

- External/sensitive goals require explicit approval; an unapproved goal stays
  `approval_required`. External cognitive steps default deny. Needle tools
  marked external independently require approval.
- Goal step count, handler attempts, message queue/depth/bytes/TTL, input/output
  sizes, budgets, and execution deadlines are bounded.
- In-process handlers and synchronous optional providers are trusted extensions:
  Python cannot safely preempt arbitrary running code. A handler can overrun
  its deadline before it returns. Use approved, isolated, timeout-bounded
  subprocesses for work requiring hard preemption.
- Never register arbitrary command execution, filesystem mutation, network
  access, or self-editing callbacks as an unreviewed capability.
- The runtime never changes its own source or model weights. Evolution applies
  only explicitly approved runtime policy values and records versioned evidence
  plus reversible before/after state.

## Messaging and trust

The collaboration envelope validates schema version, source/target identities,
network identity, message kind, correlation ID, priority, TTL, size, and
secret-screened JSON payload. It is an in-process bus, not an authenticated
remote protocol. Never expose it directly on an untrusted network without
adding transport authentication, replay prevention, and remote authorization.

## Audit and recovery

Goal/status transitions, phase traces, step outcomes, controlled evolution,
and bus metadata are persisted locally. Audit records omit raw user text and
handler arguments. Diagnostics are read-only; unsafe recovery recommends human
escalation. SQLite integrity failure is not auto-repaired and must not be hidden.
