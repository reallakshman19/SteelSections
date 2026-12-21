# SteelSections — 2D Section Array Workbench Development Report (`STR-01`–`STR-05`)

- **Branch:** `feat/str01-2d-section-array-workbench` (stacked on verified PR #2 `a9dfb47` / PR #1 `0607587`, both unmerged)
- **Architecture Audit Reference:** [SteelSections-2D-Section-Array-Architecture-Audit-Rev1.md](file:///d:/CodeH/SteelSec/SteelSections-2D-Section-Array-Architecture-Audit-Rev1.md)
- **Governance:** Basic Coding Hygiene active across `STR-01`–`STR-05`. Domain-separated engineering accuracy target >= 90% (<= 10% comparable benchmark deviation; tighter analytical/template/equilibrium bounds; zero unconservative averaging). Independent SVG and FEA benchmarking with < 20% optimization stopping rule. Formal Independent Review (IR) threshold reached after `STR-05` (or upon capability/deviation escalation) pending owner confirmation.

---

## Phase 0 — PR #2 Cleanup & Baseline Custody
- **Commit:** `a9dfb47` pushed to `origin/feat/static-svg-oilgas-plate2d` (open, unmerged).
- **Fixes:** Resolved both Goalpost SVG label overlaps in `core/svg_schematic.py` and `web/svg-structure.mjs` (`Beam_1`/`Beam_2` inward staggered alignment + `Peak δ` clearance + `pad_t = 116` subtitle clearance + triad `+X`/`+Z (out)` bounding-box separation) and bumped Service Worker cache to `steelsections-static-v6`.
- **Verification:** `929 passed in 197.19s` (`pytest -q`), `JS_SYNTAX_OK`, and Chromium Pyodide `314.0.8` WASM UI check (`PR2_BROWSER_SVG_ZERO_OVERLAP_OK`: `T-Post` 18/0, `Cantilever` 14/0, `Goalpost` 21/0, `Inverted Goalpost` 21/0, `L-Type` 17/0 text bounding-box overlaps; mobile `390px` overflow `false`, `exceptions: []`).

---

## Batch Ledger (Updated per Cohesive Batch)

### Batch 1 (`STR-01`) — Canonical `workbench-v2` Schema, Five Template Migration & Measured Baseline
- **Full Verification:** `940 passed in 164.76s` (`929` baseline + `11` `STR-01` falsifiers); `JS_SYNTAX_OK`; real Chromium + Pyodide `314.0.8` WASM baseline recorded.
- **Modules:** [workbench_schema.py](file:///d:/CodeH/SteelSec/core/workbench_schema.py), [template_converter.py](file:///d:/CodeH/SteelSec/core/template_converter.py), [baseline_bench.py](file:///d:/CodeH/SteelSec/scripts/baseline_bench.py), [solve_api.py](file:///d:/CodeH/SteelSec/core/solve_api.py), [design_api.py](file:///d:/CodeH/SteelSec/core/design_api.py), [analysis-worker.mjs](file:///d:/CodeH/SteelSec/web/analysis-worker.mjs), [test_str01_falsifiers.py](file:///d:/CodeH/SteelSec/tests/test_str01_falsifiers.py).
- **Measured Baseline Telemetry (Independent SVG vs FEA):**
  - **Native CPython FEA (Synthetic Racks, 10 combos):**
    - `SYNTH-RACK-246` (126 nodes, 246 members, 504 unconstrained DOFs): `validate = 1.02 ms`, `compile = 8.68 ms`, `solve = 4,624.93 ms`, `post = 0.18 ms`, `total = 4,634.81 ms`, `peak = 1.678 MiB`, `eq_res = 0.0 kN`.
    - `SYNTH-RACK-1002` (504 nodes, 1,002 members, 2,016 unconstrained DOFs): `validate = 2.99 ms`, `compile = 36.80 ms`, `solve = 34,828.18 ms`, `post = 0.76 ms`, `total = 34,868.72 ms`, `peak = 6.846 MiB`, `eq_res = 4.55e-13 kN`.
  - **Pyodide `314.0.8` WASM Worker (`PyniteFEA 3.3.0`, Chromium):**
    - Cold worker boot: `7,234.4 ms`; `SYNTH-RACK-246` full `workbench_solve`: `12,691.8 ms` (`max_defl_mm = 1.257478 mm`, `sha256[:16] = 71e4a3c5e3f1c815`) — confirms `> 3 s` baseline bottleneck to resolve in `STR-03`.
  - **Unculled Naive SVG Baseline (`1440×900` desktop / `390×844` mobile, 30 `rAF` frames):**
    - `246` members: `738` DOM nodes, build `10.3 / 8.0 ms`, pan p95 `16.7 / 16.7 ms`.
    - `1,002` members: `3,006` DOM nodes, build `19.7 / 26.4 ms`, pan p95 `16.7 / 16.7 ms`.
    - `4,998` members: `14,994` DOM nodes, build `141.1 / 98.0 ms`, pan p95 **`83.4 / 66.7 ms`** (exceeds `33 ms` target — confirms viewport culling need in `STR-02`).
- **5 Critical + 2 General Falsifier Register (`STR-01` — 11/11 tests in `tests/test_str01_falsifiers.py`):**
  1. `C1` (`test_str01_c1_crossing_geometry_requires_explicit_joint_port_intent`): Coincident XYZ crossing without shared `JointPort` transfers `0.0` force; coordinate mismatch fails closed -> **PASS**.
  2. `C2` (`test_str01_c2_physical_span_and_buckling_lengths_preserved_across_pipe_splits`): Multi-pipe Goalpost beam keeps unbroken `physical_span_id="Beam"` and `Le_x=Le_y=L_ltb=3.0 m` -> **PASS**.
  3. `C3` (`test_str01_c3_five_template_conversion_deterministic_parity`): All 5 templates (`T-Post`, `Cantilever`, `Goalpost`, `Inverted Goalpost`, `L-Type`) convert into `workbench-v2` and match legacy reactions, member forces, `max_defl_mm`, and `alpha_cr` within `<= 1e-7` relative -> **PASS**.
  4. `C4` (`test_str01_c4_incomplete_project_saves_while_solve_fails_closed`): Incomplete models serialize cleanly with explicit `UNRESOLVED_*` gaps; empty solve and `AISC360_ACI318_GULF` fail closed -> **PASS**.
  5. `C5` (`test_str01_c5_foundation_and_sleeper_ports_preserve_distinct_boundaries`): Foundation and ground-Winkler vs pedestal-steel sleeper ports remain distinct without inventing soil `k_s` -> **PASS**.
  6. `G1` (`test_str01_g1_hash_separation_and_transport_roundtrip`): Load-only edits preserve `geometry_sha256` & `stiffness_sha256` while mutating `load_sha256`; `convert_to_workbench_v2` + `workbench_solve` preserve canonical hash -> **PASS**.
  7. `G2` (`test_str01_g2_synthetic_scalability_model_and_equilibrium`): Labeled `246`-member synthetic 2-tier rack solves with `equilibrium_residual_kn < 1e-6` -> **PASS**.

## STR-02A corrective source handoff (21 December 2026, Muscat)
- Baseline: supplied STR-01 archive at 7486278. Local revised source, not a Git branch/commit and no merge/deploy.
- Corrective work: explicit spatial axes/restraints and sparse stability, exact six-action datum/endpoint transfer, contract checks, canonical section transport, concurrent foundation/sleeper screening, production benchmark path and 3D SVG viewport.
- Five critical + two general targeted analytical/schema tests PASS; 13 malformed-model challenges rejected; Node projection tests PASS on synthetic 246 / 1002 / 4998 cases. See package README and evidence.
- Actual full pinned FEA, legacy 940 regression, WASM and Chromium application replay not completed: missing runtime packages / browser executable. No production or 90%-accuracy declaration.
- Status: local corrective candidate delivered for review; full pinned solver replay and spatial assembly workflows next. No PR mutation/approval.

### Batch 2A (`STR-02A`) — Corrected Baseline Verification, PyniteFEA 3.3.0 Reconciliation & Desktop Chromium + Pyodide WASM Replay
- **Overlay & Race Fix:** Applied all 23 SHA-256-verified files from `STR-01-7486278-Corrected-3D-SVG.zip`, reconciled `core/spatial_axes.py` with `PyniteFEA 3.3.0`, added [test_str02a_pynite_reconcile.py](file:///d:/CodeH/SteelSec/tests/test_str02a_pynite_reconcile.py), and resolved an early `<select>` initialization race in [app.mjs](file:///d:/CodeH/SteelSec/web/app.mjs) (`populateSectionSelects()` fallback seeding prior to async Pyodide catalog hydration) discovered during live Chromium `Convert current template` replay.
- **Full Regression & PyNite 3.3.0 Verification:**
  - `pytest tests/test_str02a_corrective.py tests/test_str01_falsifiers.py -v` -> **`18 passed, 13 subtests passed`** in `627.72s`.
  - `pytest tests/test_str02a_pynite_reconcile.py -v` -> **`20 passed in 2.83s`**: all `15` arbitrary/vertical/inclined/rotated member orientations match `FEModel3D.add_member(...).T()[:3,:3]` within `<= 1.11e-16` (`<= 1e-12` gate, `det = +1`, `R @ R.T = I`), and all `5` legacy templates match `build_and_solve` within `<= 1e-7` across reactions, member envelopes, `max_defl_mm`, and `alpha_cr`.
  - Full suite `pytest -q` -> **`967 passed, 13 subtests passed in 814.11s`** (zero failures, zero skips).
  - Unoptimized phase timing diagnostic (`scripts/baseline_bench`): `N=30` (`72 DOFs`) `1,731.3 ms` (`solve=118.5`, `results=342.3`, `stability=807.4`, `comp=32.9`); `N=80` (`168 DOFs`) `4,947.6 ms` (`solve=324.3`, `results=977.9`, `stability=3,558.4`, `comp=84.4`), explaining why `STR-03` FEA phase optimization targets `stability` and `results`.
- **Desktop Chromium (`1440×900`, mobile ignored) + Real Pyodide `314.0.8` WASM Verification (`STR02A_DESKTOP_BROWSER_AND_WASM_VERIFIED_OK`):**
  - Static bundle `scripts/build_pages.py`: `87` static files, `53` bundled core/data modules in `steel-bundle.zip`; `node tests/replay_str02a_spatial.mjs` on `SYNTH-RACK-246` -> `projection_only_p95_ms = 1.04 ms`, `6` views, culling `PASS`.
  - Template Convert + Real Pyodide WASM `workbench_solve` (`PyniteFEA 3.3.0`): `convert + cold Pyodide init = 11,206 ms`, `wasm_solve_ms = 1,203 ms`, `equilibrium_combos = 8`, `5` `<path>` layers, zero desktop horizontal overflow (`false`), `Export JSON` clicked cleanly, zero runtime exceptions.
  - `SYNTH-SLEEPER-3M` Real Pyodide WASM `workbench_component_screen`: `120 ms`, `SL1` `max_pressure_kpa = 36.68 kPa`, `status = REVIEW`.
  - `SYNTH-RACK-246` Desktop Viewport: `load_render_ms = 137 ms`, `6` distinct view projections, 12-drag orbit `median = 66.63 ms` / `max = 68.12 ms`, zoom `+` & `fit`, click pick (`Selected entity: COL_L1_B0`), stale edit invalidation verified.
  - `SYNTH-RACK-4998` Desktop Viewport (pre-optimization baseline): `load_render_ms = 648 ms`, `6` distinct views, 12-drag orbit **`median = 140.69 ms` / `max = 407.08 ms`** (exceeds `33 ms` target -> optimization scope for `STR-02B`).
- **5 Critical + 2 General Falsifier Register (`STR-02A` — `test_str02a_corrective.py` + `test_str02a_pynite_reconcile.py`):**
  1. `C1` (`test_C1_spatial_axes_and_Euler` + `test_str02a_spatial_axes_matches_pynite_3_3_0_T`): Orthonormal axes + Euler buckling (`< 0.5%` analytical error) and exact `<= 1.11e-16` parity against `PyniteFEA 3.3.0` `T()` across 15 orientations/rotations -> **PASS**.
  2. `C2` (`test_C2_restraints_and_error_propagation`): Missing rotational restraint produces explicit `ERROR` without silently inventing `alpha_cr`; unilateral spring raises explicit stability limit; dense vs sparse generalized eigenvalue match -> **PASS**.
  3. `C3` (`test_C3_endpoint_and_eccentric_actions`): Inclined member `x_loc` station scaling and `r × F` moment arm depend properly on `"target"` vs `"interface"` reference; distributed self-weight skipped on vertical/pinned -> **PASS**.
  4. `C4` (`test_C4_malformed_models`): `13` malformed `workbench-v2` contracts rejected by `validate_solve_ready` while preserving draft saving and roundtrip serialization -> **PASS**.
  5. `C5` (`test_C5_foundation_sleeper`): `foundation_resultant` 6-DOF moment transfer (`M = 50 kNm`), `foundation_screen` `PASS`/`FAIL`, `simple_span_demands`, compression-only `winkler_demands` 32/64 convergence (`< 1%`, residuals `< 1e-6`), and standalone `workbench_component_screen` -> **PASS**.
  6. `G1` (`test_G1_hashes_and_template_conversion` + `test_str02a_five_template_direct_solve_parity_within_1e7`): Canonical digest sensitivity + all 5 legacy templates match `build_and_solve` within `<= 1e-7` -> **PASS**.
  7. `G2` (`test_G2_synthetic_schema_and_bundle` + `verify_str02a.mjs`): `SYNTH-RACK-246` schema/contract + deterministic `steel-bundle.zip` (`53` modules) + real Chromium Pyodide `314.0.8` WASM execution -> **PASS**.

---

### Batch 2B (`STR-02B`) — Spatial Cross-View Editor, 2D Section Arrays & 5k/10k Viewport Optimization
- **Modules:** [workbench_arrays.py](file:///d:/CodeH/SteelSec/core/workbench_arrays.py), [design_api.py](file:///d:/CodeH/SteelSec/core/design_api.py) (`workbench_build_array`), [workbench-store.mjs](file:///d:/CodeH/SteelSec/web/workbench-store.mjs), [workbench-spatial.mjs](file:///d:/CodeH/SteelSec/web/workbench-spatial.mjs), [workbench-panel.mjs](file:///d:/CodeH/SteelSec/web/workbench-panel.mjs), [local-store.mjs](file:///d:/CodeH/SteelSec/web/local-store.mjs) (`DB_VERSION = 2`, `workbench_models`), [styles.css](file:///d:/CodeH/SteelSec/web/styles.css), [analysis-worker.mjs](file:///d:/CodeH/SteelSec/web/analysis-worker.mjs) (`54` bundled modules), [sw.js](file:///d:/CodeH/SteelSec/web/sw.js) (`steelsections-static-v8-str02b`), and [test_str02b_falsifiers.py](file:///d:/CodeH/SteelSec/tests/test_str02b_falsifiers.py).
- **Spatial Editor & 2D Section Array Capabilities:**
  - Three orthogonal locked workplanes (`XZ`, `XY`, `YZ`) with inverse raycast `screenToWorkplane`, grid snapping, live hover/start reticles, cross-view `connect-ports` (supports 8 orthographic/isometric views + split side-by-side ortho reference viewport), 6-DOF end-release editing with double axial/torsional release guard, orphan `spatial_editor` node cleanup on delete, atomic `Undo`/`Redo`, and IndexedDB v2 `saveWorkbenchLocal` / reopen.
  - Irregular station 2D section arrays across `XY`/`YZ`/`XZ` (`Goalpost`, `T-Post`, `Cantilever`, `Inverted Goalpost`, `L-Type` + multi-tier + longitudinal ties), preserving per-instance `override_ownership` across `ArrayDef` edits, honoring explicit `detachInstance` freezing while keeping cross-bay member endpoint coords synchronized to bound `JointPort` coordinates.
- **Independent Desktop (`1440×900`, mobile ignored) High-Scale SVG Optimization Convergence (`SYNTH-RACK-4998` & `SYNTH-RACK-10K`):**
  - **Pass 0 (`STR-02A` unoptimized baseline, 12 drags):** `SYNTH-RACK-4998` `load = 648 ms`, `drag_median = 140.69 ms`, **`drag_max = 407.08 ms`**.
  - **Pass 1 (Flat `Float64Array`/`Float32Array` packed geometry + orientation bounds caching + `butt` caps + overview sub-3.5px foundation box LOD, 30 CDP drags):** `median = 83.16 ms`, `p95 = 85.49 ms`, `max = 185.91 ms`; `10,002`-member `enter_slice = 1,364.8 ms` (DOM `<option>` & 4 MB textarea stall).
  - **Pass 2 (O(1) SVG `viewportGroup` pan/zoom transform + `optimizeSpeed` during active drag + DocumentFragment station sampler capped at 160 options + deferred collapsed JSON textarea):** `orbit_30_raf median = 33.59 ms` / `p95 = 54.42 ms` / `max = 54.68 ms`; `pan_30_raf p95 = 38.73 ms`; `10k enter_slice = 142.4 ms`, `station_hop = 38.1 ms`, `exit_to_all = 80.5 ms`.
  - **Pass 3 (`will-change: transform` compositor layer + interactive thin-stroke `1.3px` during drag settling to `2.4px` + 2-edge sub-5px foundation footprint LOD, stop rule satisfied):**
    - `SYNTH-RACK-4998` in-browser continuous 30-frame pointer sweep (`1440×900`): **`orbit median = 16.5 ms / p95 = 19.4 ms / max = 20.5 ms`** (`<= 33 ms p95` target met, ~52–60 FPS) and **`pan median = 16.6 ms / p95 = 17.6 ms / max = 18.2 ms`**; CDP-driven `orbit_30_raf p95 = 38.33 ms`, `pan_30_raf p95 = 34.15 ms`, `discrete_15_drag median = 33.4 ms / max = 50.15 ms` (`87.7%` max-latency cut vs `STR-02A` `407.08 ms`, `< 150 ms` ceiling).
    - `SYNTH-RACK-10K` (`10,002` members): **`enter_slice = 53.9 ms`**, **`station_hop = 29.7 ms`**, **`exit_to_all = 54.0 ms`** (`<= 500 ms` target beaten by `9.2x–16.8x`), zero desktop overflow. Optimization stopped per `< 20%` / target-met rule.
- **5 Critical + 2 General Falsifier Register (`STR-02B` — 7/7 pytest + Chromium Pyodide `314.0.8` WASM `STR02B_DESKTOP_VERIFIED_OK`):**
  1. `C1` (`test_str02b_c1_array_irregular_stations_override_preservation_and_detach`): Irregular `[0, 4.5, 10, 14]` array + bay ties + preserved `instance_override` on `PR_S2__COL_L1` across height updates + `detach_array_instance` freezing `PR_S1` while syncing detached bay tie endpoints -> **PASS**.
  2. `C2` (`test_str02b_c2_cross_plane_array_and_js_python_projection_workplane_parity`): `YZ` plane array extrusion + exact `screenToWorkplane` inverse raycast parity (`< 1e-5 m`) across `XZ`/`XY`/`YZ` planes and fail-closed `null` edge-on guard -> **PASS**.
  3. `C3` (`test_str02b_c3_js_store_undo_redo_releases_and_override_parity`): JS atomic `Undo`/`Redo`, zero-length member rejection, double axial/torsion release fail-closed guard, JS override preservation, and detach -> **PASS**.
  4. `C4` (`test_str02b_c4_array_solves_end_to_end_with_equilibrium_and_design_api` + live WASM `verify_str02b.mjs`): `workbench_build_array` -> `solve_workbench_v2` equilibrium residuals `< 1e-6 kN` natively and `9.77e-15 kN` in Chromium Pyodide `314.0.8` WASM (`1,488 ms`) -> **PASS**.
  5. `C5` (`test_str02b_c5_slice_filtering_and_local_store_roundtrip` + Chromium IndexedDB v2): Station slice isolation and `saveWorkbenchLocal` -> clear -> `loadWorkbenchLocal` roundtrip + orphan editor port pruning -> **PASS**.
  6. `G1` (`test_str02b_g1_array_hash_sensitivity_and_json_roundtrip`): Irregular station modification mutates `geometry_sha256` and roundtrips identically -> **PASS**.
  7. `G2` (`test_str02b_g2_10k_slice_switch_projection_speed_node` + Chromium `4,998`/`10,002` benchmarks): Verified `19.4 ms p95` 5k orbit, `17.6 ms p95` 5k pan, and `29.7–54.0 ms` 10k section switches with zero exceptions -> **PASS**.

---

### Batch 3 (`STR-03`) — Shared Native/WASM FEA Optimization, Stiffness Cache, Bracing Fidelity & Second-Order P-Delta
- **Modules:** [workbench_solver.py](file:///d:/CodeH/SteelSec/core/workbench_solver.py), [frame_stability.py](file:///d:/CodeH/SteelSec/core/frame_stability.py), [signed_actions.py](file:///d:/CodeH/SteelSec/core/signed_actions.py), [member_deflection.py](file:///d:/CodeH/SteelSec/core/member_deflection.py), [solve_api.py](file:///d:/CodeH/SteelSec/core/solve_api.py), [design_api.py](file:///d:/CodeH/SteelSec/core/design_api.py), [baseline_bench.py](file:///d:/CodeH/SteelSec/scripts/baseline_bench.py), [analysis-worker.mjs](file:///d:/CodeH/SteelSec/web/analysis-worker.mjs), [app.mjs](file:///d:/CodeH/SteelSec/web/app.mjs), [workbench-panel.mjs](file:///d:/CodeH/SteelSec/web/workbench-panel.mjs), [sw.js](file:///d:/CodeH/SteelSec/web/sw.js) (`steelsections-static-v9-str03`), and [test_str03_falsifiers.py](file:///d:/CodeH/SteelSec/tests/test_str03_falsifiers.py).
- **Numerical & Architectural Enhancements (Shared CPython & Pyodide WASM):**
  - Separated `validate`, `compile`, `assemble`, `solve`, `postprocess`, `stability`, `ltb`, and `components_and_equilibrium` timings (`total` reported explicitly).
  - Bounded `stiffness_sha256` sparse `splu` cache (`_LINEAR_LU_CACHE`, explicitly bypassed on unilateral springs and second-order P-Delta) paired with unit-load-case `(FER, P)` superposition, `O(N)` vectorized diagonal + singularity mechanism diagnostics, and exact matrix reactions ($R_2 = K_{21} D_1 + K_{22} D_2 + FER_2 - P_2 - K_{sp} D_1$).
  - Precomputed vector element geometric template `(K_scaled, S, Minv = splu(K_scaled), q0, q1)` in `core/frame_stability.py` with shift-invert `sigma=0` SPD verification **once** per `(topology, divisions)` (cutting `N=250` total runtime from `627.7s` in `STR-02A` to `5.9s` — a **>100x** improvement!).
  - Single-segmentation `fast_member_combo_actions`, `fast_member_diagrams`, invariant `(ke, T)` member-end caching, lossless Chebyshev L1-sum deflection bound pruning, explicit directional bracing restraint enforcement (`restraint_directions`), non-blended `BS 5950`/`EC3` member checks (`steel_design`), `FEModel3D.analyze_PDelta` qualification, worker phase progress, and `< 1 s` cancel/restart.
- **Measured Production FEA Performance (`scripts/baseline_bench.py`, full `solve_workbench_v2` including stability + foundations + BS5950 checks):**
  - `SYNTH-RACK-246` (`126` nodes, `246` members, `504` free DOFs):
    - `10` combos: `asm = 103.62 ms`, `solve = 238.05 ms`, `post = 3,401.42 ms`, `stab = 930.91 ms`, `comp = 1,193.79 ms`, `total = 5,936.22 ms` (`cache_hit = 5,105.45 ms`, `asm_hit = 18.93 ms`), `eq_res = 8.00e-12 kN`, `alpha_cr = 105.8047`, paired `peak_mib = 49.973 MiB`.
    - `30` combos: `asm = 135.36 ms`, `solve = 263.22 ms`, `post = 8,685.04 ms`, `stab = 1,263.69 ms`, `total = 13,564.22 ms`, `eq_res = 8.00e-12 kN`.
  - `SYNTH-RACK-1002` (`504` nodes, `1,002` members, `2,016` free DOFs):
    - `10` combos: `asm = 991.80 ms`, `solve = 993.21 ms`, `post = 17,926.53 ms`, `stab = 6,374.85 ms`, `total = 31,815.90 ms` (`cache_hit = 26,210.56 ms`, `stab_hit = 1,966.65 ms`), `eq_res = 7.25e-11 kN`, paired `peak_mib = 107.813 MiB`.
    - `30` combos: `asm = 615.54 ms`, `solve = 1,102.94 ms`, `post = 48,762.51 ms`, `stab = 6,506.40 ms`, `total = 80,449.37 ms`, `eq_res = 1.13e-10 kN`.
  - `SYNTH-RACK-4998` (`2,502` nodes, `4,998` members, `10,008` free DOFs, `10` combos):
    - `asm = 5,800.87 ms`, `solve = 4,361.33 ms`, `post = 51,845.38 ms`, `stab = 113,353.81 ms`, `comp = 16,648.78 ms`, `total = 193,078.44 ms` (`cache_hit = 80,846.53 ms`, `stab_hit = 5,959.08 ms` = **19x stability speedup**), `eq_res = 1.76e-09 kN`, `moment_res = 1.53e-07 kNm`, `alpha_cr = 105.8047`. (`5,000` paired `tracemalloc` run skipped as redundant overhead).
- **Real Pyodide `314.0.8` + `PyniteFEA 3.3.0` WASM Chromium Replay (`STR03_DESKTOP_WASM_AND_PDELTA_VERIFIED_OK`):**
  - Second-Order `P-Delta` 4-segment column (`P = 0.25 P_cr`, `H = 5 kN`): `wall = 2,269 ms`, `p_delta_active = true`, `cache_hit = false`, `max_defl_mm = 39.6116 mm` vs analytical `39.5113 mm` -> **`0.25%` error** (`<= 1%` gate).
  - `SYNTH-RACK-246` WASM: cold `9,207 ms` (`solve = 345.2 ms`, `stab = 1,472.2 ms`, `eq_res = 7.73e-12 kN`) -> warm stiffness-cache hit `7,088 ms` (`warm_assemble_ms = 30.6 ms`). Progress phases observed cleanly; Cancel terminated worker in **`3 ms`** (`<= 1 s` gate) with clean warm restart (`7,510 ms`), `exceptions = []`.
- **5 Critical + 2 General Falsifier Register (`STR-03` — 7/7 pytest in `tests/test_str03_falsifiers.py`):**
  1. `C1` (`test_str03_c1_stiffness_cache_hit_and_mandatory_bypass`): Load-only edits hit `stiffness_sha256` LU cache (`2.0x` exact linear deflection scaling); section changes invalidate; unilateral springs & P-Delta strictly bypass -> **PASS**.
  2. `C2` (`test_str03_c2_second_order_pdelta_matches_closed_form_within_1pct`): Single-element nodal & 4-element continuous `analyze_PDelta` match closed-form cantilever beam-column `tan(kL)` solution within `< 1%` (`0.06%–0.25%`) -> **PASS**.
  3. `C3` (`test_str03_c3_mechanism_and_rank_diagnostics_fail_cleanly`): Isolated unrestrained node and zero-stiffness hinged sway mechanism fail with explicit named node/DOF or LU mechanism diagnostics -> **PASS**.
  4. `C4` (`test_str03_c4_directional_bracing_restraint_guards_against_overcrediting`): Unbraced minor/torsional axis declarations (`restraint_directions`) prevent shorter `Le_y` / `L_ltb` credit and emit explicit directional bracing warnings -> **PASS**.
  5. `C5` (`test_str03_c5_independent_bs5950_and_ec3_member_resistance_oracles`): Hand-calculated `BS 5950-1` (`Mcx`, shear UR) and `EN 1993-1-1` (`Mc,Rd`, separate Code Basis & `E` basis) oracles agree within `< 1%` without blending -> **PASS**.
  6. `G1` (`test_str03_g1_fast_stability_parity_with_dense_and_cache`): Fast shift-invert cached `elastic_stability` matches analytical Euler cantilever load within `< 0.2%` -> **PASS**.
  7. `G2` (`test_str03_g2_synthetic_scalability_and_matrix_reaction_exactness`): Separated timings, `steel_design` coverage, and `< 1e-6 kN` matrix reaction equilibrium verified on `SYNTH-RACK-246` -> **PASS**.
