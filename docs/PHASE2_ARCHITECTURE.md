# Phase 2 architecture

```text
Application -> RuntimeServices (one network_id, one registry, one SQLite DB)
                        |
                        +-- CognitiveEngine
                        |    Input / Understanding
                        |    ContextManager -> bounded SQLite keyword retrieval
                        |    Task decomposition -> dependency/condition scheduler
                        |    ReasoningEngine -> typed evidence + uncertainty
                        |    TaskNegotiator -> AdaptiveRouter -> ConflictResolver
                        |    registered capability handler -> validated result
                        |    Evaluator -> shared episodic/error/working memory
                        |
                        +-- priority bounded InternalCommunicationLayer
                        +-- shared JSON state and resource-mode budget
                        +-- optional Needle3Adapter (never required for core)
```

Every `box01`-`box12` remains a registry identity advertising current
capabilities/health/resources. A task request declares capabilities and
dependencies, not a box number. Router reliability is a Beta-smoothed ratio
`(successful attempts + 1) / (attempts + 2)` computed from recorded outcomes.
The score combines health, this measured reliability, readiness, and reported
CPU/RAM pressure. Missing capabilities, failed handlers, degraded health, and
budget exhaustion remain explicit results/errors.

Task negotiation returns ranked bids; the conflict resolver breaks ties
deterministically and never silently merges disagreeing results. Message
priority is queue metadata and does not change the version-1 JSON message
contract. The cognitive pipeline shares a validated context package without
writing user prompts to persistent memory.

The reasoning engine accepts evidence channels separately:

| Channel | Meaning |
|---|---|
| Verified facts | Caller supplies a non-empty verification identifier. The engine does not independently certify the caller's source. |
| Retrieved information | Memory records with category/record-id provenance. |
| Model suggestions | Separate channel; empty when no provider suggestion is supplied. |
| Hypotheses | Separate unverified channel; never promoted to facts automatically. |

Only overlapping verified facts can increase verified support confidence.
Retrieved-only evidence is capped below 0.5. Unsupported conclusions have zero
confidence and uncertainty 1.0.

Memory v2 preserves Phase 1 history during migration, checks schema versions,
indexes category/time/version, validates JSON, rejects credential-like values,
and retains SQLite backup/restore. Search ranks keyword overlap over at most the
most recent 1,000 records. It is not a vector index. Explicit consolidation
creates source-linked records; source experiences are retained.

Policy adaptation uses recorded execution outcomes. Proposed weight changes
require an explicitly approved call and passing regression report with at least
three samples. Previous and new weights are persisted as procedural evidence;
rollback is explicit. Changes are in-memory for the current router and are not
reloaded automatically as policy on restart.

Resource profiles cap application-level activation estimates; they are not
kernel cgroups or hard process quotas. Python handlers must cooperate with
cancellation/deadline. An arbitrary in-process callback cannot be forcibly
stopped safely; approved subprocesses should use the existing bounded
subprocess helper.

## Module map

- `core/cognitive_engine/`: shared end-to-end cognitive cycle.
- `core/orchestration/`: request/step contracts, limits, dependency graph.
- `core/decision_engine/`: evidence types and independent confidence assessor.
- `core/context_manager/`: bounded retrieval and context-package construction.
- `core/adaptive.py`: provider scoring from health/load/outcomes.
- `collaboration/`: negotiation, shared context, and deterministic conflict
  handling.
- `core/memory.py`: v2 SQLite store, migration, keyword retrieval, consolidation.
- `core/modes.py`: resource profile caps and low-memory degradation.
- `learning/`: outcome analysis, regression gate, approved reversible policy.
- `brain/model/needle3/`: lazy adapter/protocol/schema, no vendor implementation.
- `evaluation/`: JSON output validation, latency summary, regression re-export.
