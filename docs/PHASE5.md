# Phase 5: Final Integration, Main Board & Deployment

Phase 5 adds root `main.py` as the primary control board over the existing
shared runtime. It is not a thirteenth box and does not create twelve agents.
`--help`, `--goal`, `--dry-run`, and `--mode {LIGHT,BALANCED,FULL}` are
supported; omitting `--goal` prompts with `What is your goal?`.

Startup performs local network/memory/bus initialization, diagnostics, twelve
Python box initializations, per-language source/toolchain/build/test/runtime
status inspection, environment inspection, and readiness reporting. Native
builds and tests are never silently run during startup.

The built-in executor correlates responses across all twelve boxes and can
generate safe local text through the lazy Ollama adapter. The default model is
`smollm2:135m`; when Ollama or that model is unavailable, study-timetable
requests use a deterministic offline schedule, while other requests report a
non-success. Goal success requires a validated local result.
Sensitive/external actions are never executed, even when approval is granted,
and no shell execution is exposed.

Recognized local self-check goals run for at most 300 seconds by default
(`--autonomy-seconds` can lower the cap), cooperatively check cancellation,
and stay within the configured cognitive resource reservation. The coordinator
requires all twelve correlated box contributions. It records local memory and
resource-health checks, optionally makes a short loopback Ollama call, and
computes its self-score using `score_verified_tests` from execution-backed
evidence; an unavailable model uses an explicit local fallback.

See [main-board flow](./PHASE5_MAIN_BOARD.md),
[deployment](./PHASE5_DEPLOYMENT.md), [baseline audit](./PHASE5_BASELINE_AUDIT.md),
and [verification](./PHASE5_VERIFICATION.md).
