# Phase 3 architecture and collaboration flow

```text
Local application
  -> RuntimeServices (one network ID, shared DB/state, mode, diagnostics)
  -> AutonomousGoalEngine
       register/classify -> dependencies/conflicts/capabilities/budget/deadline
       pause/resume/cancel/approve -> bounded run_ready()
  -> AdaptivePlanningEngine
       up to 3 topological plans -> scored rationale / blocked reason
  -> CognitiveEngine (one pipeline and shared context)
       TaskNegotiator -> AdaptiveRouter -> ConflictResolver
       capability handler selected from live 12-box registry
       fallback on missing/failing provider, bounded by deadline/attempt limits
       verified output -> goals/evaluation/episodic/error/trace records
  -> diagnostics/recovery advice and controlled evolution proposal review
```

## Twelve-box task exchange

1. A local application registers a `GoalSpec` with description, capabilities,
   optional dependencies, criteria, deadline, resource estimates, and
   sensitivity.
2. The goal engine derives explainable classification/priority defaults (or
   honors explicit values), detects unknown prerequisites/conflicting keys,
   checks capabilities/resources/deadline, and persists the registration.
3. Planning generates distinct topological orders for priority, reliability,
   and workload strategies. It scores coverage/reliability/resource/deadline
   fit, selects a plan with rationale, or returns blocked step reasons.
4. Negotiation ranks capable, healthy boxes by recorded reliability, health,
   readiness, and reported load. No numbered box has a permanent role.
5. A selected local capability handler receives a bounded request, shared
   redacted-safe context, goal/step correlation, deadline, and cancellation
   token. Internal adapters use versioned JSON contracts.
6. Success/failure/progress/evidence and clarification envelopes can be sent
   over the in-process priority collaboration bus. Request/reply pairs must
   match correlation ID, endpoints, kind, schema version, and TTL.
7. Failures are recorded and the coordinator may try another eligible box
   within the configured attempt/deadline/resource caps. Disagreement is
   reported, not silently merged.
8. Evaluation checks requested criteria and validates bounded JSON output.
   Goal status, step outcome, latency, phase trace, and error metadata are
   persisted without storing raw prompts or action arguments.

The collaboration bus is a bounded in-process mailbox; it is not a distributed
network or remote worker transport.

## Plan score

Each feasible plan receives a weighted score: capability coverage `.30`,
observed reliability `.35`, resource fit `.20`, deadline fit `.15` by default.
Plan-order alternatives are deduplicated and dependencies are topologically
respected. The current latency estimate is a configurable constant per step,
not a learned percentile model. Replanning excludes failed providers and
re-scores currently available alternatives.

## Evolution lifecycle

1. Measure execution outcomes and compare baseline/candidate results with
   `RegressionChecker`; the controller verifies sample IDs and rates against
   locally recorded cognitive execution episodes, including measured latency
   and resource estimates.
2. Submit explicit proposed routing, scheduling, planning, allocation, and
   collaboration fallback parameters with provenance.
3. Validate finite/ranged weights, minimum sample counts, passing regression
   gate, approval, and initial resource ceilings.
4. Persist versioned before/after procedural evidence, then apply runtime-only
   parameters.
5. Human reviewer can explicitly rollback if the proposal remains the active
   version. A stale rollback is rejected.

Evolution does not modify source files, model weights, user data, or cloud
settings. It is not automatically reloaded as a trusted policy after restart.

## Memory and failure visibility

SQLite schema v2 supports typed working/episodic/semantic/procedural/context and
long-term records plus Phase 1 categories. Category/time/version indexes,
integrity checks, bounded keyword retrieval, provenance, explicit deduplication,
retention, consolidation, and backup/restore are local. `RuntimeDiagnostics`
surfaces component health, memory integrity, error history, buses, scheduler,
budget, and configuration. Automatic recovery is restricted to bounded
provider fallback/reassignment; unsafe/irrecoverable states recommend human
escalation.
