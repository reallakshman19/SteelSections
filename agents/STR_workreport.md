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
