# 12 NBX Network

<p align="center">
  <img src="assets/12-nbx-network-logo.svg" alt="12 NBX Network logo: twelve connected boxes around a shared core" width="720">
</p>

**Compact identifier:** `12NBXNetwork`

12 NBX Network is a local-first, bounded intelligence runtime built around
exactly twelve mutually aware, adaptive boxes (`box01`–`box12`). The boxes are
dynamic capability providers, not independent agents with fixed roles. They
share one identity, memory, coordinator, and capability registry; `main.py`
remains the central control board above them.

## Project structure

- `main.py`: central command-line entry point and runtime coordinator.
- `boxes/box01`–`boxes/box12`: all twelve box identities, each retaining its
  Python, C++, and Rust implementation folders (36 language folders total).
- `core/`, `brain/`, `collaboration/`, `memory/`, `learning/`, and
  `evaluation/`: shared runtime, model boundary, coordination, persistence,
  learning, and evaluation components.
- `config/`: default runtime configuration.
- `runtime/`: platform notes and deployment-specific material.
- `docs/`: architecture, phase reports, security boundaries, limitations, and
  verification records.
- `tests/`: Python test suite; native C++ contract tests are configured through
  CMake.

Python hosts the implemented control board and cognitive runtime. The C++ and
Rust box implementations and shared engine surfaces are retained, but are not
loaded as runtime coordinators by the Python control board. See
[Phase 4 verification](./docs/PHASE4_VERIFICATION.md) and
[Phase 5 limitations](./docs/PHASE5_LIMITATIONS.md) for platform-specific
status.

## Requirements

- Python 3 and its standard library for the core runtime and tests.
- CMake 3.16 or newer and a C++17 compiler to build the native C++ targets.
- Rust and Cargo only if building or testing the Rust workspace.

There is no required Python package installation and no `requirements.txt`:
core orchestration and persistence use Python's standard library and SQLite.
Ollama is optional and is not installed or downloaded by the project.

## Run locally

From the project directory:

```sh
python3 main.py --help
python3 main.py --goal "review a local objective" --dry-run
python3 main.py --goal "review a local objective" --mode LIGHT
python3 -m core
python3 -m unittest discover -s tests -v
```

The dry run previews a goal without executing it. Runtime uses local
configuration, shared state, and SQLite history. To build and test the optional
C++ targets:

```sh
cmake -S . -B /tmp/12nbxnetwork-build
cmake --build /tmp/12nbxnetwork-build --parallel 2
ctest --test-dir /tmp/12nbxnetwork-build --output-on-failure
```

Rust workspace checks, when the Rust toolchain is installed:

```sh
cargo test --workspace
```

Configuration and runtime paths can be overridden with `NBOX_CONFIG`,
`NBOX_STATE`, `NBOX_MEMORY`, and `NBOX_BUILD_DIR`. These are existing
compatibility environment-variable names.

## Offline operation and optional model

The core runtime does not require network access or an AI model for startup,
dry runs, diagnostics, coordination, or history. Text generation can use an
optional local Ollama service at the configured loopback endpoint. Install
Ollama separately, then obtain a compatible model through its documented
process; model weights are not included in this repository. For example, the
current default model name is `smollm2:135m`. Its model license and any other
model's license are separate from this project's license.

The model adapter does not provide tool calling or embeddings. A few supported
flows have deterministic offline fallbacks; unavailable generation for other
goals is reported as unavailable rather than claimed as successful. Sensitive
goals require approval for local processing, but approval does not enable
external actions. See [Phase 5 main board](./docs/PHASE5_MAIN_BOARD.md),
[deployment](./docs/PHASE5_DEPLOYMENT.md), and
[limitations](./docs/PHASE5_LIMITATIONS.md).

## Configuration and local data

`config/default.json` contains runtime defaults; its network identity is
generated and persisted on first startup. Runtime state and experience history
under `memory/` are local data and should not be published. Local configuration
overrides, secrets, build output, Python caches, databases, and downloaded
model files are excluded by `.gitignore`. Review the staged file list before
publishing.

## License and third-party components

© 2026 RTAD Industry. RTAD Industry is the project owner and copyright holder
of the original 12 NBX Network materials in this repository. The project is
licensed under the Apache License, Version 2.0; see [LICENSE](./LICENSE).

Third-party libraries, optional services such as Ollama, model weights, and
other external components are not owned or relicensed by this project and
retain their respective licenses and notices. No model weights or third-party
SDK are bundled here. Needle 3 remains an optional provider boundary rather
than a bundled SDK; see [Needle 3 integration](./docs/NEEDLE3_INTEGRATION.md).
