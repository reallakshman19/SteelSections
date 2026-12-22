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

---

### Batch 4 (`STR-04`) — Foundations, Mixed Pipe-Rack Sleepers & Selective 2D Plate Connections
- **Modules:** [workbench_foundation.py](file:///d:/CodeH/SteelSec/core/workbench_foundation.py), [workbench_sleeper.py](file:///d:/CodeH/SteelSec/core/workbench_sleeper.py), and [test_str04_falsifiers.py](file:///d:/CodeH/SteelSec/tests/test_str04_falsifiers.py).
- **Engineering & Structural Capabilities:**
  - **Four Non-Blended Foundation Families:** Explicit unified handling for `isolated`, `eccentric`, `n_column_combined`, and `continuous_strip` footings (`_evaluate_general_foundation_rc`, `N >= 1` arbitrary support offsets) with separate `BS 8110` (`1.5d` punching, `BS5950_BS8110_LEGACY`) vs `EN 1992-1-1` (`2.0d` punching, `EUROCODE_EN1993_EN1992`), free-edge-clipped 2D punching perimeter, exact 1D/strip soil minus open-area overburden equilibrium integration (`strip_force_residual_kn < 1e-13`), explicit Archimedes GWT uplift + fail-closed missing ULS dead/water factors, and separate service bearing vs explicit `soil_k_kn_m3` Winkler settlement without inventing spring stiffness.
  - **Three Pipe-Rack Sleeper Families & Friction Discipline:** `ground_winkler_rc` (compression-only Winkler 32/64 convergence, bearing SLS UR, soil sliding UR, RC biaxial flexure/shear), `pedestal_rc` (simple-span vertical & lateral flexure/shear, uplift fail unless explicit `anchor` interface), and `pedestal_steel` (non-blended `bs5950_check` / `eurocode_check` biaxial member screen); pipe `shoe` friction (`friction_mu * |FY|`) is derived ONLY when explicit lateral force (`FX`/`FZ`) is absent (`explicit_actions_not_double_counted`).
  - **Selective 2D Plate Connections (`_connection_screen`):** Simple concentric thick baseplates use fast `analytical_rigid_screen`; thin (`t/c < 0.14`), uplift (`Fy < 0`), or biaxial moment (`Mx > 1, Mz > 1`) plates automatically promote to `refined_2d_plate2d` (`core.plate2d.plate2d_screen`, explicit `E = 205/210 GPa` by `code_basis`) when `concrete_contact_k_kn_m3` & `anchor_axial_k_kn_m` are provided, or remain analytical with an explicit advisory when stiffness inputs are absent (zero fabricated stiffness).
- **Verification & Domain Benchmark Register (`12/12` independent benchmarks):**
  - `pytest tests/test_str04_falsifiers.py tests/test_str03_falsifiers.py tests/test_str02b_falsifiers.py tests/test_str02a_pynite_reconcile.py tests/test_static_v2_and_falsifiers.py tests/test_str01_falsifiers.py -q` -> **`70 passed in 29.41s`** (`7/7` `STR-04` falsifiers in `1.54s`).
  - **Desktop Chromium (`1440×900`) + Real Pyodide `314.0.8` WASM E2E (`verify_str04.mjs`, offline `build_pages.py` `89` static files / `54` bundled core modules):** `STR04-WASM-E2E` (`n_column_combined` + `ground_winkler_rc` + selective `plate2d` under `EUROCODE_EN1993_EN1992`) solved in `8,847 ms` WASM wall time with **`eq_max_kn = 7.65e-14 kN`**, **`foundation_strip_residual_kn = 9.24e-14 kN`**, `refined_2d_plate2d` triggered (`bending_ur = 1.457`), `desktop_overflow_x = false`, and `exceptions = []`.
- **5 Critical + 2 General Falsifier Register (`STR-04` — 7/7 pytest in `tests/test_str04_falsifiers.py`):**
  1. `C1` (`test_str04_c1_four_foundation_families_and_non_blended_bs8110_vs_ec2` — Benchmarks 1–5): Isolated `BS 8110` vs `EN 1992`, eccentric 1-column pad + settlement, symmetric 2-column combined midspan bending (`< 3%`, exact closed form), and 3-column asymmetric strip equilibrium (`residual < 1e-6 kN`) -> **PASS**.
  2. `C2` (`test_str04_c2_foundation_buoyancy_and_missing_uls_factors_fail_closed` — Benchmark 6): Missing `uls_dead_factor` / `uls_water_factor` fail closed as `NOT_EVALUATED`; explicit factors match Archimedes uplift `31.392 kN` to `< 1e-6 kN` -> **PASS**.
  3. `C3` (`test_str04_c3_three_sleeper_families_rc_and_steel_capacity` — Benchmarks 7–9): `ground_winkler_rc` sliding UR & EC2 RC check, `pedestal_rc` unanchored uplift `FAIL` vs `anchor` interface, and `pedestal_steel` `BS5950`/`EC3` moment (`40.0 kNm` exact) -> **PASS**.
  4. `C4` (`test_str04_c4_sleeper_shoe_friction_never_double_counted` — Benchmark 10): Explicit lateral `FZ = 4.0 kN` with `friction_mu = 0.30` retains `4.0 kN` (`explicit_actions_not_double_counted`) while missing lateral derives `0.30 * 20 = 6.0 kN` -> **PASS**.
  5. `C5` (`test_str04_c5_selective_2d_plate_connection_trigger_and_stiffness_guard` — Benchmarks 11–12): Thick axial skips `plate2d`; thin biaxial with stiffness promotes to `refined_2d_plate2d` (`residual < 1e-6`); missing stiffness emits explicit `concrete_contact_k_kn_m3` advisory -> **PASS**.
  6. `G1` (`test_str04_g1_foundation_and_sleeper_roundtrip_integrity`): Coupled sleeper (`coupled_tie_ids`) boundary fail-closed (`NOT_EVALUATED`) without fabricating FE feedback -> **PASS**.
  7. `G2` (`test_str04_g2_full_portal_frame_foundation_and_baseplate_end_to_end`): Full 3D Portal frame + `n_column_combined` + 2 baseplates under `EUROCODE_EN1993_EN1992` solves end-to-end with `force_norm_kn < 1e-7 kN` -> **PASS**.

---

### Batch 5 (`STR-05`) — Integrated Industrial Prototypes, Final Domain Audit & Formal IR Readiness Package
- **Deliverables & Modified Modules:**
  - Industrial Prototypes (`data/examples/`): [T1_2Tier_Rack_BS5950.json](file:///d:/CodeH/SteelSec/data/examples/T1_2Tier_Rack_BS5950.json), [T2_Mixed_Sleeper_Corridor_EC3.json](file:///d:/CodeH/SteelSec/data/examples/T2_Mixed_Sleeper_Corridor_EC3.json), and [T3_Equipment_Combined_Footing_Plate2D_EC3.json](file:///d:/CodeH/SteelSec/data/examples/T3_Equipment_Combined_Footing_Plate2D_EC3.json).
  - UI & Bundling: [workbench-panel.mjs](file:///d:/CodeH/SteelSec/web/workbench-panel.mjs) (industrial example dropdown + per-domain breakdown panel), [analysis-worker.mjs](file:///d:/CodeH/SteelSec/web/analysis-worker.mjs) (`57`-file offline bundle parity), [sw.js](file:///d:/CodeH/SteelSec/web/sw.js) (`steelsections-static-v10-str05`).
  - Acceptance Tests: [test_str05_falsifiers.py](file:///d:/CodeH/SteelSec/tests/test_str05_falsifiers.py).
- **Full Repository & Desktop UI + WASM Verification:**
  - **Full Solo `pytest -q`:** **`995 passed, 13 subtests passed in 211.41s`** (zero failures, zero skipped or relaxed assertions).
  - **Static Bundle (`scripts/build_pages.py`):** `92` static files, `57` deterministic core/data files (`worker_paths <= zip_paths` exact match, JS `node --check` clean).
  - **30-Run Native CPython Paired Timings (`10 × {T1, T2, T3}`):**
    - `T1` (`36` members, `6` foundations, `8` connections incl. `refined_2d_plate2d`): cold `2,501.5 ms`, warm median `1,837.2 ms`, `max |dF| = 6.87e-12 kN`, `max_defl = 37.733021 mm`, `steel max_ur = 0.814034`.
    - `T2` (`3` frame members + `3` sleeper families + `2` foundations): cold `246.2 ms`, warm median `174.6 ms`, `max |dF| = 3.38e-14 kN`, `max_defl = 3.088447 mm`, `steel max_ur = 0.574209`.
    - `T3` (`10` members, directional bracing, `2` strip/combined GWT foundations, `refined_2d_plate2d` + advisory): cold `1,388.6 ms`, warm median `1,409.6 ms`, `max |dF| = 4.07e-13 kN`, linear `max_defl = 3.992353 mm` / `P-Delta` `3.995772 mm`.
  - **Desktop Chromium (`1440×900`, mobile ignored) + Real Pyodide `314.0.8` WASM `12`-Journey Replay (`STR05_ALL_12_JOURNEYS_DESKTOP_WASM_VERIFIED_OK`):**
    - Worker boot `10,383 ms`; `desktop_overflow_x = false`; `exceptions = []`.
    - `T1` WASM solve `12,059 ms` (`eq = 5.50e-12 kN`, `steel max_ur = 0.814034`), `T2` WASM solve `377 ms` (`eq = 1.28e-14 kN`, all 3 sleeper families in domain panel), `T3` linear `5,722 ms` (`3.992353 mm`, `0.0000%` native/WASM delta) + `T3` Second-Order P-Delta `6,037 ms` (`3.995772 mm`, `refined_2d_plate2d` & `+advisory` rendered).
    - Split Ortho View (`top XZ`), SVG midpoint click-pick -> Inspector rotation edit + Undo/Redo, Z-station slicing (`4` options), `add-member` XZ workplane snap, live Array Builder (`BAYX`) + Override + Detach, IndexedDB v2 Save, legacy template Convert + Solve, mid-solve Cancel in `2 ms` + restart, and `30` live browser DOM/model swaps (`pathCount = 5`, `+2.37 MiB` JS heap delta).
- **Domain-Separated Accuracy Scorecard (>= 90% Target; Zero Unconservative Averaging):**
  | Domain | Verification Oracle | Measured Deviation / Residual | Bound | Status |
  | :--- | :--- | :--- | :--- | :--- |
  | **Global Frame & Templates** | 5 legacy templates parity & `T1`–`T3` equilibrium | `1.35e-12` rel / `<= 6.87e-12 kN` | `<= 1e-7` | **PASS** |
  | **Second-Order P-Delta & Stability** | Cantilever `tan(kL)` oracle & Euler cantilever (`N=4`) | `0.833%` (`< 0.2%` Euler) | `<= 1.0%` | **PASS** |
  | **Steel Members (`BS 5950` vs `EN 1993`)** | Independent `Mcx` / `Mc,y,Rd` & shear oracles | `0.0%` (`< 1%` full suite) | `<= 1.0%` | **PASS** |
  | **Connections (`Rigid` vs `2D Plate2D`)** | Unilateral Kirchhoff `plate2d` equilibrium residual | `5.13e-11` (`kN` / `kNm`) | `<= 1e-6` | **PASS** |
  | **Foundations (`4` families + GWT)** | Hand bearing/Archimedes/2-col bending/strip balance | `< 3%` (`5.68e-14 kN` strip res) | `<= 10.0%` | **PASS** |
  | **Sleepers (`3` families + friction)** | Winkler `32/64` & `shoe` non-double-counted `mu*N` | `< 1%` (`<= 1e-6 kN` friction) | `<= 1.0%` | **PASS** |
- **5 Critical + 2 General Falsifier Register (`STR-05` — 7/7 pytest in `tests/test_str05_falsifiers.py`):**
  1. `C1` (`test_str05_c1_industrial_prototypes_all_load_validate_and_solve_cleanly`): `T1`–`T3` validate, preserve non-blended codes, array overrides/detach, all 3 sleepers, 4 footing families, selective `plate2d`, and P-Delta (`< 1e-7 kN`) -> **PASS**.
  2. `C2` (`test_str05_c2_domain_separated_steel_resistance_accuracy_bs5950_and_ec3`): `BS 5950` / `EN 1993` capacities & 4-segment P-Delta cantilever match hand oracles within `< 1%` -> **PASS**.
  3. `C3` (`test_str05_c3_domain_separated_foundation_and_sleeper_accuracy_oracles`): 2-col combined midspan bending `< 3%` (`strip_res < 1e-9`), `pedestal_steel` biaxial & `explicit_actions_not_double_counted` exact -> **PASS**.
  4. `C4` (`test_str05_c4_connection_plate2d_vs_classical_and_stiffness_contract`): Biaxial thin EC3 baseplate promotes to `refined_2d_plate2d` with `< 1e-6` residual -> **PASS**.
  5. `C5` (`test_str05_c5_domain_accuracy_gate_scorecard_no_unconservative_averaging`): Individual non-averaged check across all 5 engineering domains passes (`100%` pass rate, max oracle deviation `0.833% <= 10%`) -> **PASS**.
  6. `G1` (`test_str05_g1_bundle_and_worker_source_parity`): `analysis-worker.mjs` `57` files match `build_steel_bundle` cleanly and SW cache is `steelsections-static-v10-str05` -> **PASS**.
  7. `G2` (`test_str05_g2_30_model_swap_memory_leak_check_and_deterministic_roundtrip`): 30 alternating `T1`/`T2`/`T3` Python checks (`< 15 MiB` `tracemalloc`) + Node `workbench-store`/`spatial` 30 swaps (`< 20 MiB`) + canonical SHA-256 identity -> **PASS**.

---

## Formal Independent Review (IR) Readiness Checklist
- **PR Custody:** Open PR #1 (`0607587`) and PR #2 (`a9dfb47`) remain unmerged as requested; `STR-01`–`STR-05` live cleanly on stacked branch `feat/str01-2d-section-array-workbench`.
- **Verification Custody:** Full solo repo `pytest -q` (`995 passed, 13 subtests passed`), independent CPython vs Pyodide `314.0.8` WASM execution (`PyniteFEA 3.3.0`), `5k`/`10k` SVG optimization (stop rule met at `< 33 ms p95` orbit), and 12-journey Desktop Chromium validation complete.
- **Status:** Development paused at Formal IR handoff gate — awaiting owner confirmation prior to initiating Formal Independent Review or merging any branch.

## Corrective candidate STR-06–10 against archived STR-05 7e832c1

Private development candidate; retain 3D SVG. No remote branch was written, published, merged or deployed. The archived commit is not available as a fetchable ref in the configured repository; the attached archive is the delivery base. Native PyNiteFEA pinned to 3.3.0 for validation. No solver default was changed.

| Batch | Implemented in this candidate | Not closed |
|---|---|---|
| STR-06 | Persistent station identifiers across insertion, deletion and re-import; detach survives repeated builds; existing support payload retained; both generated array engines split parent members at intended knee-brace joints; explicitly connected edges only in canonical PyNite; unique same-location load rebind; pure bilateral support reactions and non-colliding internal combinations; component-only hydro registration; exact piecewise axial loads for eigen assembly; edit/solve/export data and stale-result invalidation. | Dedicated station-move workflow, broad dependency migration, legacy-model graph audit, 100-operation browser history and the full topology/stability register. Ambiguous load targets are retained as unresolved, not remapped by proximity. |
| STR-07 | Orientation-relative force/couple transport, piecewise simple-span and Winkler vertical moments, no assumed friction direction, separated pedestal uplift and pipe anchors, signed per-face reinforcement, explicit qualified limits. | Ground lateral resistance, explicit axial/torsional restraint, coupled frame–soil/sleeper transfer, biaxial reinforced-concrete interaction and corresponding held-out verification. Unsupported or missing resistance is not assigned a passing utilization. |
| STR-08 | Exact soil-pressure cut integrals, signed foundation top/bottom demands and supplied top bars, explicit missing punching/EC2 pedestal results, project anchor data transport, analytical plus refined case-by-case envelopes. | Clipped/overlap and column-face punching resistance, qualified EC2 pedestal design, local transverse strip validation, non-baseplate joints and 12+12 benchmark set. No soil feedback is implied. |
| STR-09 | Explicit graph compile avoids incidental PyNite subdivision scans, stability keeps vectorized linear cases, large result JSON is formatted only on demand. | Data is still transferred as one result; worker paging, large-model undo, timings at 5k/30 and 50k-store tests remain unqualified. |
| STR-10 | Three supplied project examples rerun through native production solver. All 12 case force/moment balances close; example engineering statuses are FAIL/REVIEW/FAIL. | Supplied examples are not blind owner-originals. Full held-out matrix and desktop journey register remain open; no production design sign-off. |

Known limits are explicit. Numbers in independent engineering tests are hand-derived or source-bound controls, not evidence of broad physical or code accuracy. A corrected regression for the pipe anchor distinguishes pipe restraint from pedestal tie-down. A corrected regression for friction permits a known applied force but does not invent one from the coefficient. Footing strength labels explicitly identify the incomplete checks rather than substituting an unrelated code clause.

The workstream queue is maintained separately. Exact run outcomes and rerun instructions travel with the corrective package.

### Checkpoint verification

- Archived custody: 152 matching manifest entries and 7 evidence-file entries. Pinned native STR-05 regression: 995 passed, 13 subtests.
- Revised focused native controls: 41 passed. Chromium with the pinned Pyodide/PyNite runtime replayed the 27 kN load, obtained 27.00000000000001 kN total support reaction, and cleared old coverage when the model method changed.
- Found and corrected a further browser custody defect: opening the original was rewriting its canonical grid, changing its SHA despite unchanged reactions. The view now derives slice stations separately; opening/exporting the file does not rewrite the declared grid. Do not compare pre-fix browser hash results to the corrected browser build.
- STR-09 sampled 246-member and 1,002-member models with 10 combinations and checked equilibrium/eigenvalue parity. Only one paired cold/warm sequence was observed while other tasks were running; 1,002-member warm time increased. This is not controlled speed qualification or evidence of the 5,000/50,000 targets.
- Acceptance of an individual “protected” calculation is not implied by frame equilibrium. The independent audit scripts include baseline emulations of omitted hydro actions and reserved-combo behavior; the corrected production paths have separate direct native tests. Missing side reinforcement is NOT_EVALUATED; an explicit three-T12 lateral mat fails the 70 kNm case.

### Desktop-only scope decision (22 December 2026, 03:37 Muscat)
The owner removed mobile mode and mobile validation from this project. Keep 3D SVG, desktop browser checks, all engineering qualification and native performance criteria unchanged. Mobile historical results are not an acceptance condition. STR-10 example replay expects three exact-hash desktop rows only. Existing responsive styles have not been removed.

### Pinned portal conversion follow-up (22 December 2026)
- [x] Replayed the frozen offset-load holdout and all five workbook-bound models through native and desktop Chromium 158/Pyodide. All 6 canonical input hashes, 282 numeric reaction fields and deflection verdicts matched; 19 equilibrium cases passed. Pinned Goalpost returned 18.8406116 mm at 1.0334815 m vs 18.8398820 mm independent reference; unchanged 15 mm limit correctly FAILS.
- [x] 18 focused native tests passed, including 6 exact member-end release cases covering Goalpost and Inverted Goalpost (rigid / major-axis / biaxial combinations). Physical cleat label retained in provenance. No solver defaults or code basis changed.

The historical-reference view separately matched 290 numerical workbook cells in native and Chromium. That comparison does not validate full 3D resistance: four of six workbench engineering screens returned FAIL, two REVIEW. No release approval.

### STR-09 stiffness safety follow-up (22 Dec 2026, Muscat)
- Addressed both paths that used a mode nearest zero as evidence of positive stiffness. Such a mode can be positive even when another mode is negative (analytic regression: +0.001 selected although the minimum is −0.5). Reject confirmed negative elastic stiffness; if positivity is not verified, do not perform the generalized stability eigenproblem or issue a critical factor.
- Small matrices use the smallest algebraic eigenvalue. The sparse path checks a shifted symmetric factorization against the original stiffness, including a residual margin; a suspect pivot is not itself proof of negative stiffness, so negative classification requires checking an actual negative-energy direction. No package dependency or solver default changed; the offline banded speed shortcut was not adopted.
- Workbench legacy and canonical outputs retain FAIL versus NOT VERIFIED and omit an unsupported factor. An unverified stability check is flagged incomplete, including batch and autosizing paths, rather than mistaken for a valid selection.
- Desktop-only replay: three workbench projects with the unmodified candidate and two separately labeled test-only stiffness fault injections through Chromium/Pyodide. The negative and near-singular cases showed FAIL and NOT VERIFIED respectively, both with no factor. The native 4,998-member control retained factor 105.80465030549237 and all 10 equilibrium checks. This is an engineering parity check, not performance qualification.
- No GitHub commit, merge, deployment, production sign-off, mobile replay, 5k × 30 or 50k-store qualification.

### STR-09 follow-up: distinguish a failed stiffness proof from a negative mode
- Scope is a private desktop development delta, not design sign-off. No merge, deployment, banded optimization, default changes, or mobile work.
- In a sparse positivity-proof failure, check a local principal pair and, if necessary, run a bounded smallest-algebraic search with at most 160 matvecs. The search only proposes a direction. The unshifted matrix energy, not the Ritz value or shift, decides whether negative stiffness is confirmed. If none is verified the result still withholds a factor; neither failure path can certify positivity. Successful positivity follows the prior path without running this fallback. The existing conservative sparse verification margin remains.
- Stiffness status and modal coverage are separate. A failed stiffness proof prevents a modal solve. Modal nonconvergence after stiffness verification is reported by combination; a computed factor from partial coverage is labeled for evaluated combinations only.
- Gates: exact archive overlays; focused analytical falsifiers; locked native regression; 3 unmodified desktop WASM models and clearly isolated diagnostic fault replays. The independent return is separate from implementer evidence.

### STR-09 follow-up: version the static solver on desktop upgrades
- Goal: the regular reload of a returning desktop client must use the current solver, with the service worker and its old cache left intact. No solver formula, tolerance, data or defaults change.
- The static builder emits one bundle whose filename includes its bytes' SHA-256 and binds the generated runtime config to that relative URL. The worker validates the downloaded bytes before hydrating; a missing, corrupt or unversioned configured ZIP stops the calculation instead of fetching unbundled source. Direct source fetches remain available only for explicit unbundled preview.
- A same-origin Chromium falsifier showed that an old cache-first service worker could retain wrong 200-response bytes under the correct new URL. A measured mismatch now evicts only that exact wrong entry from SteelSections caches and retries the same version once. Correct bytes are still mandatory. Other cached assets and browser data are untouched.
- Verify deterministic packaging and manifest consistency, clean and returning Chromium entry, offline replay after warm-up, and negative bundle controls including recovery after the origin is repaired. No mobile or rollout.

### STR-09 desktop member history and rendering follow-up
- A member edit copies only its edited record, shallow member table, and model root. History entries carry
  reversible before/after member values and the revision, not a deep model snapshot. General structural
  actions retain the transactional full-draft behavior; Undo/Redo swap full revisions without cloning them.
- Sections, releases, and rotation do not affect the spatial centerline or layer. Reuse the scene and
  slice for such edits. A brace/steel role transition relayers the affected segment in place. Changed
  topology or coordinates still invalidate and rebuild the scene. Stale analysis is still invalidated
  for all edits, and JSON custody/defaults are unchanged. No Python, WASM solver, deployment or mobile edits.
- Acceptance: re-run the exact 50,000-member desktop UI harness; confirm three exact storage round trips,
  30 actions per scope, 1,000-visible edit/undo p95 ≤150 ms, existing pan/zoom thresholds, and canonical
  revision/field parity after edit and undo. Browser solver phase profiling is a separate test-only evidence track.
- Follow-up trace on the member-delta draft found a 157.7 ms Undo window containing ~59.8 ms of
  HTML parsing inside the Undo event and ~49.0 ms of layout-tree update. This was not whole-model
  cloning. The final draft also keeps same-member Inspector controls mounted and updates just values,
  so repeated selection/Edit/Undo do not recreate the Inspector and its datalist.
- Final exact desktop: 6/6 complete 50,000-member storage round trips. The two exact 30-action
  batches gave Edit p95 28.7/40.8 ms and Undo 37.0/33.3 ms (target 150 ms), compared with
  prior 1,972.9/1,122.1 ms. For 1,000 visible, pan p95 16.8/50.0 ms; frame performance is still
  mixed, not globally qualified. Exact mutation/undo exports and all three prototype analyses
  preserved engineering parity (12 equilibrium combinations). Native regression 1,067 tests + 13.

### STR-09 member-result and end-force recovery
- Independent exact earlier Chromium profile: 471 s result recovery at 5,000×30; 344 s member
  package and 108 s end-force portions. This draft preserves the calculation path and all evidence.
- Single active linear element results now use scoped reuse of native PyNite inputs only; original
  segmentation, releases, extrema, jumps and diagram choices remain. End actions batch independent
  linear displacement columns and superpose the same library condensed case loads, keeping all
  12 signed values per member/combination. Special or nonlinear elements use prior routes.
- Tests compare mathematical equivalence and full outputs, restore method hooks and transient load
  combinations, keep negative/zero factors and true splits, and preserve original default/stability
  settings. Run exact pinned Chromium large fixture and retain verdict separately from design coverage.
- Combined exact native 5,000×30 preserved all 30 equilibrium and 28 ULS modal outcomes.
  Native regression 1,083 + 13 subtests; exact packaged browser parity 12/12 equilibria.
- Exact uninstrumented Chromium moved beyond the former coarse stall, but at 449.21s its
  worker rejected invalid JSON before returning a usable result. A simple 480 MiB control
  passed alone, failed as one string under 1,100 MiB of resident test allocations, and passed
  as 120 verified 4 MiB reads. Product/browser gate remains open. No draft merge or release.

### STR-09 browser export handoff
- Keep the ordinary small-workbench result and download behavior unchanged. Large workbench results
  reuse the same native result envelope, serialize strict JSON into a temporary worker filesystem file
  in bounded subtrees, then verify each 4 MiB block against the producing Python digest. An immutable
  Blob carries all export bytes without constructing a giant JS string or giant parsed result object.
- The browser shows a compact equilibrium/stability/coverage receipt and the full export stays
  available on demand. An edited/cancelled revision does not retain a stale download. Workers serialize
  requests so a temporary file cannot be shared by overlapping solves. Integrity or length mismatch
  yields no result or export. No engineering function, solver setting, or mobile mode changes.
- Exact final 5,000×30 desktop replay returned at 468.712s, within the earlier 600s test
  window; exact full JSON downloaded (439,982,091 bytes, 105 verified blocks). No deployment.


## STR-06–10 corrective checkpoint (22 Dec 2026; local draft only)
Exact tested source commit c79a0c83caa227f62d0085acfa75b816ad295d07; private 154-file source manifest SHA-256 4aa5609178bb3f9bfa705cb50ac29263c79c644c973c52ee8d9f93abbf6dee34. Actual PR #2 head a9dfb473d8d0d8d0f82c351db6172161d382aab6 is the ancestor of the existing six local STR-01–05 commits; STR-06–10 candidate is the next local commit. PR #1 current head 060758781f2c531050dadebd30cccc2d293ecccb is its base; old PR1 receipt c90d2b5 is stale by one commit changing 20 files. No remote source changes or merge.
- STR-06: pinned portal FAIL 18.84 vs 15 mm, station move verified across three planes. Bentley Weaver 60/60 source signed values; Nelson drift max 2.57% (second order); 14/16 strict physical moment gate failures remain (no tolerance relaxation).
- STR-07: independent axial/torsional endpoint and signed transverse demand, explicit UI, 660 native/Chrome comparisons, 4/4 restraint balances. Ground lateral and RC combined interaction, warping/resistance remain unqualified.
- STR-08 foundations: six published JRC quantities, max error 0.2066%; 48 line balances; 12,992 native/desktop values. Edge/eccentric resistance and detailing unqualified. Connections: 27 dedicated tests, five published JRC/FHWA/SCI quantities max error 0.2154%, 644 desktop/native values across T2 and SCI controls. Explicit SCI bearing source input; synthetic 130 kN REVIEW, 150 kN FAIL governing web UR 1.066 vs bolt 0.866/fin 0.684, reversed NOT_EVALUATED. No invented bearing capacity.
- STR-09 prior exact 5,000×30 desktop run 304.343 s, 30/30 equilibrium, not rerun on this final source: no performance gain claimed. 50k stored model distinct.
- STR-10 final exact code: 1,174 native tests +13 subtests PASS. All three packaged industrial examples, initial and exported/reopened, 7,452 result numbers agree with native, 24/24 strict frame equilibrium, all six hashes match each original. T1 (36 members) FAIL, T2 (3) REVIEW, T3 (10) FAIL. Design status and missing data preserved, no defaulted connection resistance. Windows desktop only.
- Remaining: code-specific RC combined/edge/anchorage, full connection limit states, P-Delta physical residual; independent review and approved publication must be separate. This is an engineering prototype checkpoint, not AFC/release.

## STR-IR-01 corrective campaign (22 Dec 2026, owner-authorized draft)

Baseline: exact reviewed PR #3 head `1c485151e8b4af4e9cf6bc5e9349bfba0c528ec9`, tree `ad6fc9b16e28641dd4310428d419b0a31ac5eb86`. Independent Stage 2 return verified (22/22 evidence files), Stage 1A local seal independently hash-checked (75/75). Report verdict conditional GO for restricted screening only. This campaign preserves desktop-only static 3D SVG, existing solver defaults and the strict separate physical equilibrium gate. No merge, release or deployment authorized.

Work queue / closure evidence:
- [x] F01 clipped/eccentric punching lower-bound failure, component/overall coverage, manual connected bearing context.
- [x] F02 code-separated EC3/baseplate and EC2 foundation screening, SCI P364 aligned examples, no unlabeled BS fallback; explicit missing design inputs.
- [x] F03 load-independent structural mechanism detection; signed active-state effective tangent guard; stable/unstable and tension controls, retain existing equilibrium rejection.
- [x] F04 semantic catalogue hash vs raw-byte custody, verified section radii, consistent bearing schema and active code badge.
- [x] F05 exact-head packaged offline desktop runtime, three prototype initial and restored result parities, 5k×30 full result transport and 50k storage; engineering coverage remains scoped.

F01 connected part binding checkpoint: native tests `test_str_ir_bearing_context.py` and existing signed-group suite 33/33 pass. Four-bolt manual capacity 35 kN per direction, 130 kN synthetic load: UR 0.928571; edit load alone to 120 kN: 0.857143 (current). Changing only M1 attached section from UB254x146x31 to UB203x102x23 while demand remains on M2 withholds the stale bearing screen, retains independent bolt mechanics and balance, and requires explicit reconfirmation. Grade/rotation/legacy missing context controls reject stale capacity; known bolt-group FAIL remains FAIL even if bearing is unassessed. Seven desktop UI model states (apply/confirm, load edit, other member change, undo, redo, export/reimport and reconfirm) exported to native and replayed, with no page errors; bare-source editor replay intentionally did not claim WASM Solve. No auto-derived bearing capacity or hidden section default.

F01/F02: exact reviewer eccentric control UR 1.4242 now FAIL; below unity clipped remains NOT_EVALUATED. Full status semantics preserve known FAIL over incomplete scope; T2 component rollup NOT_EVALUATED and independent frame status reported. SCI P364 (2009) actual Ex19 source is 2635 kN, 600x600 plate (not the review scratch 2115/500 input); 14.1667 MPa bearing stress, c=78.9413 mm, t=31.6137 mm vs printed 14.2/79/31.6. Ex20 1380 kN, 185 kNm, z=298.8 mm, flange demands 70.8568/1309.1432 kN and c=85.4075 mm vs source 85.2. Explicit 250 kNm tension branch is unassessed; no guessed anchor force or Eurocode baseplate qualification. BS direct/public legacy helper rejects EC label; EC legacy footing provides NOT_EVALUATED with Workbench guidance; BS response controls unchanged byte for byte. EC member auto-sizing explicitly NOT_EVALUATED because existing optimizer is legacy BS-only; manual EC screening remains usable. Named concurrent ULS vectors required, envelope not screened. Manual bearing confirmation now binds the semantic section catalogue revision in addition to connected-member geometry/grade; stale version withholds only bearing and preserves independent bolt check.
F03: reviewer 3D spherical-pin portal FZ=0 and 0.01 kN both rejected for singular coupled stiffness. 3D BM2 actual weak-axis Euler 32.57784 kip versus major 306.76412 kip: unbraced 200/320 kip rejected, explicit planar 200 kip stable tangent and existing displacement reproduced, 320 kip (including axial-only) rejected; 20 kip unbraced and tension controls stable tangent. Strict displaced physical moment FAIL remains; no tolerance/default/drift tuning. Pure unused draft marker port retained in model but not active DOF; declared support/load ports and attached releases still checked including zero applied load.
F04: 30 UB/UC root radii verified with British Steel Sections Product Range 2024 (matched section dimensions and mass), UC203x203x46 S275 Class 2 -> 1 and UB254x146x37 Class 3 -> 2, no BS resistance changes. Unknown radius receives no radius credit. Exact raw catalogue hash separate from semantic CRLF/LF identity; all three prototype hashes invariant across line endings and material value changes alter identity. Ten actual desktop code-badge transitions; ULS/SLS soil bearing scope and error status explicit.
Post-review non-author focused recheck of c7fd04d: 53/53 passed. Two additional risks were reproduced (legacy envelope and same-name catalogue change), fixed and exercised by focused 58/58 integrated checks at executable checkpoint 518b70e. Independently reviewed remaining safety scope, not a fresh cold review or release. Intermediate Windows c7fd04d static artifact: six small example solves, 7452 scalar pairs max abs 2.462e-12, 24/24 strict frame equilibria; 12 desktop journeys and 50k ordered-member IDB restoration; final executable checkpoint replay remains pending. Source-only checkpoint is not Pages artifact or release.

Final verification (22 Dec, desktop only): native source `884801ac6311916f8a79f517bfc1503edb082122`, tree `5a10a7cac989dc98150fda58692f10644554d242`, 1,232 tests +13 subtests in 330.54 s with exact native lock. Native log SHA256 df0e4f5c9a4398a66bfe36f611f25de219fa19803384740bbf4c0d4d69aac0c6. The prior 80625ff full suite's single obsolete unreferenced marker assertion was reconciled in test-only 884801a; a declared zero-loaded isolated port remains rejected. Browser tested exact source 80625ff, 161/161 source hashes, no product core/data/web/scripts changes through 884801a or this doc commit. Static artifact manifest SHA 4ff248c49e4dd137e7f5b6fbd3a08883ecd02dc72c204ad26d2c5a31b8e2e21d, 91 static files.
- Six actual Windows Chrome 1440x900 solves across T1/T2/T3 initial/reopen: 7,452 paired native scalars, max absolute delta 2.462e-12, 24/24 strict frame equilibrium. FAIL / NOT_EVALUATED / FAIL. 12 actual desktop journeys and seven bearing states, no required HTTP/page errors; optimizer explicitly refuses EC recommendation and Apply stays disabled. 50,000 stored exact ordered member IDs: 0.779 s import, 1.346 s local save, 1.418 s reopen, 158 slice options; not a 50k solve.
- Exact 5,000 members x 30 combinations: native 144.047 s / WASM 269.156 s. Native/browser canonical input a1db272246e5fbdcb0af3cf246115136d01144d68b60b93a5ea0432e5f5a65ba. Browser export verified from disk 443,499,061 bytes, 106 blocks; SHA d8dac2558fc298cec7a1916e883a1c13c6c465319202ce12ad57c4e2604a5b0b, 5,000 exact member IDs, 834 reaction IDs, 1,800,000 end-action scalars, 700,000 stations; 30/30 equilibrium, 28 solved modes; alpha_cr 111.36869775224214 native / 111.3686977522419 browser, deflection 1.2482742832623268 / 1.2482742832623266 mm. Independent frame REVIEW vs overall NOT_EVALUATED (engineering design coverage absent). Result invalidated on edit; no required page errors. Single-machine timing not a universal SLA or optimization claim.
- Representative independent reviewer model replays: 30 signed Weaver results identical; 19 retained foundation/connection/sleeper/datum result sections: 16 exact, one <1e-12 mm roundoff, two intended punching status and root-radius classification changes. Nelson overlapping combinations unchanged, residual physical moment FAIL retained. BM1 450 original 3D fails tangent guard despite first-order factor >1, explicit XY retains 0.311786595 in and strict physical moment FAIL. No unstated bracing, no unrun wind vectors, no tolerance relaxation.
All five corrective batches verified for the bounded prototype and independent non-author follow-up (not new cold Stage 1). Neither source nor native/browser evidence establishes complete Eurocode/BS structural design qualification: full base tension, anchors, weld/prying, edge/biaxial concrete detailing, nonlinear/physical residual and unavailable wind inputs retained as exclusions. Keep PR #3 draft, unmerged; no Pages release approved.

## STR-IR-F06 durable-save truthfulness (22 Dec 2026; authorized follow-up)
Base e46873ccc01d43bf8cea534fa9ac7d1a9861cb58, exact validated draft PR #3. F05 actual 50,000-member full Chrome process restart survived with identical 62,516,707-byte canonical export (SHA b8b10fb4df2c86ab2f13528e94838370e095c49a1509ff8be00edab214984b2e). Separate disposable browser with IndexedDB unavailable previously falsely reported durable save and lost one record after restart. This task repairs save truthfulness, not solver performance, qualifications or release.
- Shared IndexedDB helper waits for transaction `complete`, rejects request errors/transaction abort/errors and preserves failed-save editable input; no false durable receipt. Connections close after transactions, blocked/open-denied path returns explicitly temporary snapshots. Committed previous record is neither overwritten by an aborted write nor deleted when discarding a same-key temporary overlay. UI receipts are non-enumerable so they do not modify canonical model/export/custom-section solver data. No database version/schema migration, no server, no backend or numerical source changes.
- Workbench, template and custom section save/load lists identify IndexedDB vs TEMPORARY, permit current JSON recovery/export on failure, report inaccessible durable records without claiming none exist, and handle deletion errors. Custom section JSON export/import populates editable form only; Add explicitly saves. No mobile.
- Node deterministic tests: 14/14 pass, three stores exercise commit vs early success, request error/quota, abort, unavailable/denied, prior committed state, temporary snapshot and recovery, blocked open. Hosted pytest invokes the Node test; actual Windows browser controls and 50k close/reopen without solving are next. Keep PR draft, no merge/deploy.
- Final F06 verification: exact Windows static source 4336b8b93299ce9f46d2a0969e4b5d2e7fd919b0, tree 2afea0b0656b6a1a9f00c06d0e6655567880292f, 163/163 source files verified, 91 packaged artefact hashes and 61 solver-bundle source/data files; build manifest SHA 89104ef59f5a64ece3c5fa816ec98fea2cbebb89699a6a5247965caee44c98b3. 19 actual desktop result rows, zero page exceptions. Three normal durable commits and reopens; three real request-success→transaction.abort and three controlled quota errors each retained old committed records byte-identically, retained editable values and valid recovery exports. IndexedDB absent and getter denied tested across all three stores: explicit TEMPORARY, no durable claim, recovery exports correct including custom section re-import, all temporary rows absent after browser process relaunch. 50,000-member persistent process restart restored in 2.694 s, exactly 62,516,707 bytes before/after, SHA b8b10fb4df2c86ab2f13528e94838370e095c49a1509ff8be00edab214984b2e and every ordered ID matched. No solver run. Root Node suite extended to 17/17 including aborted delete and failed read, earlier exact STR02B C5 memory fallback JS probe also passed. Test-only subsequent commits and documentation closure leave exact tested web/core/data/scripts bytes unchanged. No merge/deploy. Current remaining qualification boundaries of original corrective review unchanged.
