# SteelSections Rust and WASM structural solver

This experimental workspace exposes a standalone structural solver through a Rust CLI, a WASM package, and a PyO3 extension. The existing SteelSections application still uses its Python solver in both Single Support and 3D Workbench. The standalone JSON adapters use their own schemas and provide elastic results for those two input shapes. STAAD input carries separate design metadata for bulk EC3 and serviceability review.

## Scope

- Linear 3D frame and truss analysis, with Euler-Bernoulli and Timoshenko elements, member releases, support constraints, springs, and force recovery.
- Small-rotation P-Delta and buckling in the qualified Euler-Bernoulli scope. Prescribed support movement is held in P-Delta. Buckling requires qualified elastic and axial states.
- Independent Winkler sleeper, rigid footing contact, and first-order coupled frame-sleeper analysis through the Rust soil library. These routines require their own soil inputs. Coupled contact currently requires free sleeper ends and supports without prescribed movement. Combined P-Delta and soil contact, continuum soil, and pile analysis remain outside this scope.
- Supported STAAD text import, re-export, and local benchmark comparison. The section and command coverage is limited to supported input. The EC3, BS 5950, AISC 360, and SLS witnesses cover specific checks.

## Build and run

From this directory on Linux or WSL:

```sh
cargo test --locked --workspace --exclude ss-py
make verify-refs
make build-wasm   # requires wasm-pack
make build-py     # requires an active Python 3.11-3.13 environment with maturin and NumPy
```

The bundled scripts read the WASM package from `web/packages/solver-wasm/pkg` by default. The session step API executes the solve synchronously. Host applications can run it inside a worker to keep their UI responsive.

```sh
target/release/ss-cli solve --input /path/to/model.std --out benchmark_results/solve.json
target/release/ss-cli staad-audit --std-file /path/to/model.std --out benchmark_results/audit.json
```

## Local STAAD verification

Use the private Pipe Support archive with a current Node.js runtime and an environment containing NumPy. The suite compares native STAAD results where companions exist, re-solves all five exports, and compares CLI results with WASM and the Python extension. The QSP deck is input-only.

```sh
make parity-gate STAAD_ZIP="/path/to/Pipe Support.zip" PYTHON="/path/to/venv/bin/python"
```

The report and temporary results are written under `benchmark_results/`. For custom standalone JSON workloads, run `python3 scripts/rust_parity_gate.py --workloads-dir /path/to/payloads` after building the CLI and WASM package.
