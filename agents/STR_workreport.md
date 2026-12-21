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
