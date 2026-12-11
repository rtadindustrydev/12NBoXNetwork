# Phase 5 main board

## Control flow

```text
main.py
  -> Environment / auto-mode inspection
  -> existing RuntimeServices (network, memory, state, buses, planner, goals)
  -> initialize and inspect Python entrypoints for box01..box12
  -> inspect C++/Rust source, toolchains, artifacts, tests and runtime separately
  -> report READY / DEGRADED / BLOCKED and warnings
  -> read goal (CLI argument or exact interactive prompt)
  -> deterministic interpretation and bounded plan preview
  -> sensitive-action permission gate
  -> caller-invoked goal engine and correlated 12-box local processing
  -> verified-or-unverified final status, persistent history and shutdown checkpoint
```

## CLI

```sh
python3 main.py --help
python3 main.py --goal "review local project status" --dry-run
python3 main.py --goal "review local project status" --mode LIGHT
python3 main.py --goal "send an email" --approve-sensitive
python3 main.py
```

`--dry-run` shows tasks, dependencies, candidate boxes, resource estimates,
constraints, caps, and sensitive-action approval needs. It does not register or
execute a goal. Startup still initializes local runtime dependencies and the
shutdown checkpoint is persisted.

For generic requests, the control board runs only a bounded local intake step;
no user-specified file/network/shell operation is performed. It reports
`PARTIAL_FAILURE` / `goal_fulfillment_verified=false` unless a future
goal-specific, verified executor is integrated.
