# SteelSections Rust and WASM structural solver

The workspace provides a Rust CLI, a browser WASM package, and a PyO3 extension. The SteelSections application uses the solver through its existing analysis and engineering review workflows.

## Use in SteelSections

Python is the default. In Single Support, choose **Rust (linear)**. In 3D Workbench, choose **Rust** under **Frame solver** or **Soil solver**. The frame selector uses the current analysis method. The soil selector covers the following numerical review paths.

| Application path | Rust integration |
| --- | --- |
| Single Support | Prepared linear Euler-Bernoulli frames and their existing design checks |
| 3D Workbench linear | Euler-Bernoulli and Timoshenko + EC3, including supported STAAD rebuilds |
| 3D Workbench P-Delta | Small-rotation Euler-Bernoulli frames, with supported bilateral and signed directional springs |
| 3D Workbench soil review | Rigid footing bearing contact, independent Winkler sleepers, reviewed one-way frame reaction transfer, and reviewed first-order coupled frame-sleeper studies |

Explicit Rust selections use the Rust runtime and report unsupported inputs. Coupled soil is a separate review of elastic load redistribution. The ordinary frame result and existing engineering checks retain their own basis. Use a case with reviewed seat bindings and loads within the documented solver scope.

To build a local Rust-enabled static site, run `make build-wasm` here, then run from the repository root:

```sh
python scripts/build_pages.py --runtime runtime --wheels wheels \
  --rust-wasm steelsections-rs/web/packages/solver-wasm/pkg --out _site
```

For native callers, install the PyO3 extension in the same environment as the repository's locked dependencies. Set `solver_backend` or `soil_backend` to `"rust"` on a Workbench request to select the corresponding numerical backend. The standard model and result schemas still apply. To compare the integrated and existing solver paths against the local Pipe Support references, run from the repository root:

```sh
python -m scripts.benchmark_rust_integration "/path/to/Pipe Support" --out /path/to/comparison.json --repeats 3
```

Run the independent Workbench comparisons from the repository root with the extension installed:

```sh
python -m scripts.verify_workbench_pdelta --staad-dir "/path/to/Pipe Support" --out /path/to/pdelta.json
python -m scripts.verify_workbench_soil --out /path/to/soil.json
```

The P-Delta comparison uses beam-column closed forms and published Bentley reference examples. The soil comparison uses a published STAAD Foundation Advanced rigid footing result and analytical controls for contact, settlement, and force balance. The supplied Pipe Support results cover first-order steel-frame response.

## Scope

- Linear 3D frame and truss analysis, with Euler-Bernoulli and Timoshenko elements, member releases, support constraints, springs, and force recovery.
- Small-rotation P-Delta and buckling in the qualified Euler-Bernoulli scope. Prescribed support movement is held in P-Delta. Buckling requires qualified elastic and axial states.
- Independent Winkler sleeper, rigid footing contact, and first-order coupled frame-sleeper analysis through the Rust soil library. These routines require explicit soil inputs. Coupled contact requires free sleeper ends and supports without prescribed movement. The frame-soil coupling study is first-order. Continuum soil and pile analysis remain outside this scope.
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
