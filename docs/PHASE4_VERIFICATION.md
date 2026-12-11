# Phase 4 verification

## Executed results

### Python

```text
python3 -m unittest discover -s tests -v
Ran 50 tests in 5.263s
OK (skipped=1)
```

The 50-test suite is the complete Phase 1-4 suite. The one skip is the
separate real-Needle provider test. No real provider was configured.

The Phase 4 suite alone:

```text
python3 -m unittest tests.test_phase4 -v
Ran 7 tests
OK
```

Python compile check passed:

```text
python3 -m compileall -q core brain collaboration learning evaluation tests boxes
```

### C++17

```text
cmake -S . -B /tmp/12nbxnetwork-phase4
cmake --build /tmp/12nbxnetwork-phase4 --parallel 2
ctest --test-dir /tmp/12nbxnetwork-phase4 --output-on-failure
```

All 12 box targets, the shared contract, and the deep C++ engine built.
CTest ran 1 test and passed.

### Runtime

`python3 -m core` exited 0 in 1.2742 seconds. The child peak RSS was 17,528
KiB on an 8-core Linux AArch64 host with 791,044 KiB available RAM at sample
time.

## 12-box × 3-language status

| Box | Python | C++17 | Rust |
|---|---|---|---|
| box01 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box02 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box03 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box04 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box05 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box06 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box07 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box08 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box09 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box10 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box11 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |
| box12 | Executable deep engine tested | Native target and deep engine linked, built | Shared engine source; Cargo unavailable |

## Environment status

- Linux AArch64 Python/C++: executed
- Cargo/Rust: unavailable
- Android ARM64: unavailable
- Termux: unavailable
- Real Needle 3: unavailable/provider not configured
- Offline core: executed and no mandatory provider dependency

## Checklist

- [x] Baseline audit written
- [x] Contract v2 cross-language fields defined
- [x] Stateful Python deep engines for all 12 boxes
- [x] C++17 shared deep engine and all 12 native targets
- [x] Rust shared deep engine source linked to all 12 crates
- [x] Dynamic capability, context, experience, cancellation, diagnostics APIs
- [x] 12-box Python integration and failure-isolation tests
- [x] Complete Python suite and C++ build/CTest executed
- [ ] Rust/Cargo build and tests (toolchain unavailable)
- [ ] Android/Termux device tests (environment unavailable)
- [ ] Real Needle 3 (provider unavailable)
- [ ] Remote authenticated collaboration and hard isolation (remaining work)

Phase 5 has not been started.
