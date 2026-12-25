# R15 — general 3D batch section sizing
Separate stacked draft from #100. Desktop only. Existing solver defaults and public deployment unchanged.

## Interaction
Analyze → H/L study → 3D batch section sizing. Select members on canvas, use the selected IDs, or enter exact comma-delimited member IDs. The whole declared physical span is automatically included, never just a mesh/split segment. Enter target UR (starting value 0.75) and select one to three exact catalogue alternatives. Baseline plus alternatives runs sequentially through the existing full native Workbench solve with the same project settings and one shared busy/cancel contract. These are independent candidates, not fixed-load/capacity estimates.

Preview never changes the current editable model. The table shows target-vs-observed UR, project UR as reported, frame/steel/component/serviceability/equilibrium dispositions, known mass, and explicit warnings for missing evaluations. A within-target number does not override failed or incomplete project checks. Export JSON records original model and section-source inputs, every candidate model, native result input/hashes, exact signed residual vectors for each named combo, deflection and physical-span coverage, per-selected-member source/check and component statuses, method and load basis. Apply is a separate explicit choice, available only on a solved, non-baseline candidate with unchanged canonical model/revision/source data. Applies one canonical edit, retains regular Undo, requires a new current-model solve. The study preview result is never promoted to current results.

## Scope and custody
- 2–4 variants per study, at most 100 affected segments / 500 total members. This study-specific resource cap is not an analysis solver limit.
- Exact loaded source-qualified catalogue rows only, positive mass and stiffness properties; custom candidate rows are not enumerated. Published source binding uses the same existing member reassignment guard. Elastic-only AISC reference sections do not get numeric qualified resistance; native code profiles evaluate their own scope only.
- Exact geometry, applied point and line loads, factored combination register, release intent, material grade, analysis settings, array station identity, sleepers, foundation and support records preserved. Changed linked members receive explicit instance overrides instead of detachment. Physical connection checks whose section context changes are marked reconfirmation-required *before* candidate solves, not just upon applying. Existing equivalent-stub receipts hold dependent changes. Self-weight recalculates from actual candidate section, not a frozen load envelope.
- Global/component/deflection/equilibrium and actual-action transport coverage not all PASS → diagnostic or failed. Explicit project combination transport is not proof of normative code factors, all mandatory combinations, connection detailing, global stability, or fabrication approval. No automatic optimum, exhaustive search, code approval or solver change.
- Larger compressed native payload uses existing exact checksum-verified full-result recovery and 64 MiB bound. No invented reduced/fixed-force sizing results.

## Actual native verification
Two existing engineering examples, six PyNite candidate solves using the real JSON entry point: T1 two-tier rack BS5950 (two actual linked beams at station S2), T3 four-column equipment support EC3 (two cross beams). All 24 named combination balances PASS; largest force residual 6.87e-12 kN and moment residual 4.45e-11 kNm despite failed engineering checks.

| Fixture / section | Selected max UR | Whole-model reported UR | Known centreline kg | Deflection mm | Disposition |
|---|---:|---:|---:|---:|---|
| T1 baseline UB254×146×31 | 0.814034 | 0.814034 | 4268.385 | 37.7330 | FAIL |
| T1 UB254×146×37 | 0.615471 | 0.813680 | 4306.145 | 37.7329 | FAIL |
| T1 UB254×146×43 | 0.503080 | 0.813678 | 4344.545 | 37.7325 | FAIL |
| T3 baseline UB254×146×43 | 1.096078 | 1.096078 | 1313.483 | 3.9924 | FAIL |
| T3 UB254×146×37 | 1.449580 | 1.449580 | 1270.283 | 4.2596 | FAIL |
| T3 UB305×165×40 | 1.260891 | 1.260891 | 1294.043 | 3.7529 | FAIL |

T1 two upsizes meet the selected-member numeric target but do not pass overall deflection. T3 demonstrates that lower deflection alone is not evidence of resistance improvement. These are field-relevant repository examples, not independent source-qualified normative approvals. Full numeric summary and exact original native bytes SHA-256: `docs/benchmarks/r15-native-2026-12-25.json`. Reproduce using `node tests/fixtures/batch_sizing_native_cases.mjs <dir> plan`, run each candidate via `core.design_api.design_json(json.dumps({"command":"workbench_solve","workbench":m}))`, then `node tests/fixtures/batch_sizing_native_cases.mjs <dir> receipt`.

Focused native Node regression and existing H/L study controls; exact browser replay `tests/replay_batch_sizing_desktop.py` runs the same full native WASM cases through the actual Analyze UI, downloads evidence, verifies no unintended modification, apply/undo/stale gating, and screenshots. Cloud Chromium binary unavailable; local download received HTTP 403, so browser evidence must be obtained from the dedicated hosted workflow.
