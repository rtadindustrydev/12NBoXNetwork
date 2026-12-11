# Phase 3 autonomy: scope and bounds

## What “autonomous” means here

The system can register a goal, classify it using transparent local rules,
derive and score plans, find eligible providers, run bounded steps, detect
failure/deadline/dependency conflicts, measure outcomes, propose gated policy
changes, and expose progress/history. Callers explicitly invoke `run()` or
bounded `run_ready()`; there is no background daemon, unsupervised goal
ingestion, or self-triggering external action.

## Goal controls

- Goals have IDs, classification, priority, dependency IDs, capability-bearing
  steps, success criteria, resource estimates, timeout/deadline, sensitivity,
  status, progress, and persisted transition history.
- Unregistered dependencies, dependency cycles, missing providers, insufficient
  resource budgets, impossible estimated deadlines, and active conflict keys
  are rejected or marked blocked.
- Lifecycle operations support pause, resume, cancel, explicit approval, and
  terminal-state checks. A deadline continues to elapse while paused.
- External/sensitive goals remain approval-required until approved. Approval is
  a local API decision flag; product UI must bind it to a real human identity
  and confirmation flow.

## Recovery and task idempotency

Provider selection is dynamic. Failed/missing providers are measured and
bounded alternate-provider attempts occur before failure is surfaced.
Diagnostics recommend reassignment, throttling, retry, or human escalation.
Phase 3 does not automatically repeat whole goals after they may have performed
side effects. Applications must declare/idempotently implement side-effecting
handlers before adding any whole-goal retry policy.

## Learning versus model training

The system learns only from recorded task success/failure, latency, and health/
resource observations to score candidates and review runtime policies.
Multi-axis changes are explicit, sample-gated, regression-gated, versioned,
provenanced, ceiling-bounded, and reversible. This is a controlled runtime
configuration update—not neural evolution, autonomous model training, a claim
of emergent intelligence, or source-code self-modification.
