# SteelSections Rust and WASM structural solver

The workspace provides a Rust CLI, a browser WASM package, and a PyO3 extension. Single Support and 3D Workbench can use Rust for the linear frame solve. They retain the application's engineering checks and result formats. The standalone adapters and STAAD audit remain available independently.

## Use in SteelSections

Choose **Rust (linear)** beside the normal solve button. Python is the default. The result identifies the backend that actually ran. An explicitly selected Rust solve reports unsupported inputs or unavailable runtime assets as an error.

| Application path | Rust integration |
| --- | --- |
| Single Support | Prepared linear Euler-Bernoulli frames and their existing design checks |
| 3D Workbench | Linear Euler-Bernoulli and Linear Timoshenko + EC3, including supported STAAD rebuilds |
| Second-order, directional restraints and coupled soil | Separate qualification paths. Use Python for these Workbench analyses. |

To build a local Rust-enabled static site, run `make build-wasm` here, then run from the repository root:

```sh
python scripts/build_pages.py --runtime runtime --wheels wheels \
  --rust-wasm steelsections-rs/web/packages/solver-wasm/pkg --out _site
```

For native callers, install the PyO3 extension in the same environment as the repository's locked dependencies. Set `solver_backend` to `"rust"` on a `design_json` or `solve_json` request. The standard model and result schemas still apply. To compare the integrated and existing solver paths against the local Pipe Support references, run from the repository root:

```sh
python -m scripts.benchmark_rust_integration "/path/to/Pipe Support" --out /path/to/comparison.json --repeats 3
```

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

STAAD comparison here qualifies linear analysis. Run the second-order and soil witnesses separately:

```sh
cargo test --locked --release -p ss-solver --test stability_witnesses
cargo test --locked --release -p ss-soil --test soil_witnesses
```

The report and temporary results are written under `benchmark_results/`. For custom standalone JSON workloads, run `python3 scripts/rust_parity_gate.py --workloads-dir /path/to/payloads` after building the CLI and WASM package.
