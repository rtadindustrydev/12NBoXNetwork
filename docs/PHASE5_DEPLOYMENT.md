# Phase 5 deployment

## Local-first launch

The control board needs Python 3 and the standard-library runtime dependencies.
No network connection, paid API, Needle provider, or model is required for
startup, dry-run, diagnostics, local collaboration, or history.

```sh
python3 main.py --help
python3 main.py --goal "review a local objective" --dry-run
python3 main.py --goal "review a local objective" --mode LIGHT
python3 -m unittest discover -s tests -v
cmake -S . -B /tmp/12nbxnetwork-build
cmake --build /tmp/12nbxnetwork-build --parallel 2
ctest --test-dir /tmp/12nbxnetwork-build --output-on-failure
```

Path overrides support isolated deployments/tests:

```text
NBOX_CONFIG=/path/config.json
NBOX_STATE=/path/state.json
NBOX_MEMORY=/path/memory.sqlite
NBOX_BUILD_DIR=/path/native-build
CARGO_TARGET_DIR=/path/cargo-target
```

## Mode policy

Automatic mode is LIGHT at <=1 GiB available RAM or <=2 cores, BALANCED up to
3 GiB available RAM or <=4 cores, otherwise FULL. The existing runtime applies
configured caps and may reduce a CLI request (notably FULL on a constrained
host). A low-resource or unknown environment does not cause unbounded defaults.

## Platform status

Linux AArch64 Python and C++ were executed. Android/Termux and Rust were not
available. Android is not deployment-verified. Keep native builds separate
from Python operation; the Python main board does not claim C++/Rust runtime
execution.

Ctrl+C cancels the current goal state and writes a checkpoint before closing
SQLite. Shutdown failure is emitted to stderr and exits nonzero.
