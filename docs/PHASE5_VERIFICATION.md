# Phase 5 verification

## Final status vocabulary

- **IMPLEMENTED**: source/code path exists.
- **TESTED**: an applicable automated test was executed and passed.
- **VERIFIED**: the environment/build/runtime behavior was directly executed.
- **PARTIALLY VERIFIED**: some layers passed, but a required runtime/platform
  layer is unavailable.
- **UNVERIFIED**: not executed in this environment.
- **NOT IMPLEMENTED**: explicitly out of current scope.

## 12-box × 3-language matrix

| Box | Python | C++17 | Rust |
|---|---|---|---|
| box01 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box02 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box03 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box04 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box05 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box06 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box07 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box08 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box09 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box10 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box11 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |
| box12 | VERIFIED: imported/initialized and participated in 12-box CLI tests | VERIFIED: target built; shared C++ engine test executed on box12 | IMPLEMENTED source; UNVERIFIED build/test/runtime |

## Commands and results

Baseline, before Phase 5 changes:

```text
python3 -m unittest discover -s tests -v
Ran 50 tests in 6.963s
OK (skipped=1)
```

```text
cmake -S . -B /tmp/12nbxnetwork-phase5-baseline
cmake --build /tmp/12nbxnetwork-phase5-baseline --parallel 2
ctest --test-dir /tmp/12nbxnetwork-phase5-baseline --output-on-failure
100% tests passed, 0 tests failed out of 1
```

Phase 5 targeted tests:

```text
python3 -m unittest tests.test_phase5 -v
Ran 11 tests in 5.579s
OK
```

Additional approval regression:

```text
python3 -m unittest tests.test_phase5 tests.test_phase3.AutonomousGoalTests.test_explicit_goal_approval_reaches_the_cognitive_handler -v
Ran 11 tests in 5.143s
OK
```

Final complete suite:

```text
python3 -m unittest discover -s tests -v
Ran 62 tests in 11.277s
OK (skipped=1)
```

The one skipped test is real Needle: no provider factory is configured.
`python3 -m compileall -q main.py core brain collaboration learning evaluation tests boxes`
also passed.

CLI help was directly executed and displayed:

```text
usage: main.py [-h] [--goal GOAL] [--dry-run] [--mode {LIGHT,BALANCED,FULL}]
               [--approve-sensitive]
```

Before local model execution was connected, an isolated run of
`python3 main.py --goal "review a local offline objective"` returned exit code
6 by design: startup readiness `READY`, 12/12 box contributions, and
`goal_status=PARTIAL_FAILURE`. This was the pre-integration behavior.

## Previous timetable execution verification

The earlier implementation requested `Sumo-2` from loopback Ollama. The
previous live run received HTTP 404 because that model was not installed, then
returned the deterministic offline timetable. This historical result motivated
the model correction below.

The full suite after the previous timetable implementation:

```text
python3 -m unittest discover -s tests -v
Ran 66 tests in 12.296s
OK (skipped=1)
```

The skipped test requires a real Needle 3 provider factory. The targeted
Phase 5 tests include both an Ollama-generated timetable (mocked API response)
and offline fallback across all twelve boxes.

Live CLI verification used isolated state and memory:

```sh
NBOX_STATE=/tmp/12nbxnetwork-final-state.json \
NBOX_MEMORY=/tmp/12nbxnetwork-final-memory.sqlite \
python3 main.py --goal "Create a practical 1-day study timetable with study blocks, short breaks, and a revision slot, and return a clean structured summary."
```

Observed result:

```text
exit_code=0
box_contributions=12
goal_status=SUCCEEDED
goal_fulfillment_verified=true
executor=offline_timetable_fallback
fallback_reason="Ollama inference failed: HTTP Error 404: Not Found"
```

The fallback returned a 10-entry structured day plan with study blocks, three
short breaks, lunch, and a revision slot. Ollama `/api/tags` listed
`smollm2:135m`, not `Sumo-2`; consequently that live run did not use Sumo-2.

## Bounded autonomous self-check verification

The default model now matches the locally installed Ollama tag:

```text
config/default.json: model_name=smollm2:135m
GET http://127.0.0.1:11434/api/tags: smollm2:135m
```

The fresh `main.py` process was guarded by a 300-second timeout and used a
295-second goal deadline:

```sh
timeout --foreground --signal=INT --kill-after=2s 300s \
  python3 main.py \
  --goal "Keep yourself running autonomously for up to 5 minutes across the 12-box network, perform bounded self-checks/tasks using your own capabilities and smollm2:135m where appropriate, record outcomes, and evaluate and score yourself at the end." \
  --autonomy-seconds 295
```

Observed live result:

```text
Ollama was reachable and the requested model tag was present, but inference did
not return within the adapter's 12-second request timeout. The self-check then
completed through its local fallback; this run did **not** use a generated
`smollm2:135m` response.
```

The self-score is computed with the existing `score_verified_tests` helper from
correlated box responses, SQLite integrity, resource-monitor readings, model
fallback status, and elapsed/cycle evidence. The score dimensions were:

```text
adaptability=0.5
communication_quality=1.0
error_recovery=1.0
execution_quality=0.989715
goal_completion=1.0
reliability=1.0
resource_efficiency=1.0
```

The CLI persisted `autonomous_self_check_cycle` and
`autonomous_self_evaluation` records in `memory/experience/experiences.sqlite3`;
the persisted aggregate score matches the CLI result. The application uses
cooperative cancellation between one-second checks and retains configured
cognitive resource reservations. The separate Ollama service's actual CPU/RAM
use is not measured or controlled by the coordinator.

## Latest repeat run

```text
timeout bound=300 seconds
main.py --autonomy-seconds 265
exit_code=0
wall_elapsed_seconds=262.042
goal_status=SUCCEEDED
goal_fulfillment_verified=true
box_contributions=12/12; failed_boxes=0
self_check_cycles=250
self_check_elapsed_seconds=258.780 (cap=265)
model_status=offline_fallback
model_detail="Ollama inference failed: <urlopen error [Errno 111] Connection refused>"
overall_self_score=0.926895
```

At this repeat run, the Ollama service was no longer reachable; `ollama list`
reported that it could not connect. Earlier inventory confirmed the installed
model tag was `smollm2:135m`. The corrected config uses that tag, but this latest
live execution used the existing offline fallback rather than model inference.
Persisted state has a successful checkpoint, 250 cycles, and score `0.926895`.

Final regression after the model correction and self-check integration:

```text
python3 -m unittest discover -s tests -v
Ran 70 tests in 28.524s
OK (skipped=1)
```

The skipped test still requires an optional real Needle 3 provider factory.

## Platform execution status

| Target | Status |
|---|---|
| Linux AArch64 / Python 3.13.5 | TESTED; baseline and Phase 5 test runs |
| Linux AArch64 / CMake + C++ | VERIFIED; all 12 targets built and CTest passed |
| Rust / Cargo | UNVERIFIED; Cargo/rustc unavailable |
| Android ARM64 | UNVERIFIED; host is Linux, no NDK/device |
| Android Termux | UNVERIFIED; Termux environment unavailable |
| Offline core | TESTED; startup and local workflow perform no network probe |
| Real Needle provider | UNVERIFIED; provider factory not configured |

Rust build attempt:

```text
cargo check --workspace
/bin/bash: line 1: cargo: command not found
exit_code: 127
```

Android/Termux probe: NDK was not configured (`ndk_configured_exit=1`),
`TERMUX_VERSION=unavailable`; host `uname -a` identified Linux AArch64. No
Android or Termux build/test was attempted because the required environment
was absent.

## Pre-model-integration resource note (historical)

Final isolated full run:

```text
exit_code: 6
elapsed_seconds: 3.0599
peak_child_rss_kib: 19728
readiness: READY
resource_mode: LIGHT
boxes_registered: 12
collaboration_participants: 12
goal_status: PARTIAL_FAILURE
goal_fulfillment_verified: False
deployment_target: LINUX
python_version: 3.13.5
cpu_cores: 8
total_ram_bytes: 6002434048
available_ram_bytes: 1065193472
free_storage_bytes: 8168185856
sqlite_version: 3.46.1
required_external_python_packages: []
```

Exit code 6 is intentional: the generic local processing completed, but no
goal-specific executor is configured to prove arbitrary goal fulfillment.
Resource readings vary by host load and are not Android benchmarks.
Host probes varied during testing, so these are run-time samples, not fixed
hardware guarantees or Android benchmarks.

## Checklist

- [x] Run baseline tests/build before changes
- [x] Add `main.py` primary entrypoint above the twelve boxes
- [x] Add CLI help, goal, dry-run, mode override and interactive prompt
- [x] Inspect all twelve Python modules and report three-language verification
- [x] Use runtime resource-aware mode selection and safe caps
- [x] Add plan preview and sensitive-action approval gate
- [x] Execute correlated local contributions across all twelve boxes
- [x] Add KeyboardInterrupt cancellation-path, goal history, checkpoint and
  clean-close tests (OS signal delivery itself was not tested)
- [ ] Execute Rust/Cargo builds/tests
- [ ] Execute Android ARM64/Termux validation
- [x] Add bounded local-content execution and a verified offline timetable fallback
- [x] Verify the local Ollama adapter is timeout-bounded and lazy
