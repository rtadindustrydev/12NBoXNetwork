# Phase 1 verification log

Validation ran in the project root on Linux `aarch64` (kernel `4.14.186`).
Reported host capacity at the final runtime start: 8 CPU cores, 6,002,434,048
bytes total RAM, 892,334,080 bytes available RAM, and 9,893,396,480 bytes free
storage. Available runtimes: Python 3, CMake, and G++; Cargo/Rust and Android
NDK were unavailable. The application correctly entered reduced-resource mode.

## Python test suite

Command:

```text
python3 -m unittest discover -s tests -v
```

Final output:

```text
Ran 15 tests in 0.465s

OK
```

The tests cover runtime-service composition, 12 unique identities and shared
network identity, 11-peer discovery, registration validation, internal message
delivery/contracts/limits, JSON state persistence, SQLite categories and
backup/restore, secret rejection, environment inspection, reduced mode and CPU/
RAM/component budgets, capability routing, cancellation and timeout behavior,
external-action approval, seven-dimension scoring, lazy model failure, and all
36 language adapters' file/contract wiring.

## Python compile check

Command:

```text
python3 -m compileall -q core brain evaluation boxes tests
```

Result: exit status `0`.

## C++ adapters and message contract

Commands:

```text
cmake -S . -B /tmp/12nbxnetwork-build
cmake --build /tmp/12nbxnetwork-build --parallel 2
ctest --test-dir /tmp/12nbxnetwork-build --output-on-failure
```

Result: all 12 box C++ adapter targets built successfully; `nbox_message_contract_test`
passed (`100% tests passed, 0 tests failed`).

## Runtime bootstrap

Command:

```text
python3 -m core
```

Observed result: 12 registered boxes; one persisted network ID shared across
startup; `reduced_resource_mode: true`; configured limits of 50 CPU percent,
268,435,456 bytes RAM, and two active components.

## Not run

`cargo check --workspace` could not run because Cargo/Rust is not installed.
No Android NDK was configured, so no Android cross-build or device validation
was run. These remain documented limitations, not passing checks.
