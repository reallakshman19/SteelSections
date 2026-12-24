# Bentley benchmark elastic-reference candidate (BV00–BV04)

## Section source and rights

The existing 89 locked BS/EN records and nine published supplements are unchanged. Project-local import accepts exactly the pinned structural-shapes extract, commit
`afacff69cc69fb098d8eee6a26b11022a81a5c50`, SHA-256
`4748bc7fa63fddcd9d2460515e49ed0a91a9ae7c18dfb025cf8cf98870f1d3d2`.
The public extract's source notes identify AISC Shapes Database v16.0 (August 2023).
The application bundles **fingerprints only**, not the 2,299-row database or the 13 rows.
Independent upstream-workbook identity and redistribution rights have not been established.
A user may supply the pinned CSV locally; the project embeds 13 validated W profiles
and their source values. Numeric properties are converted directly from US customary
units. AISC Sx/Sy map to elastic Zxx/Zyy; AISC Zx/Zy map to plastic Sxx/Syy;
Ix/Iy/J and mass are preserved, Cw/rts/ho retained in source-bound records.
UB is solely a rendering/centreline carrier. No BS/AISC buckling parameters are filled;
no inferred grade, resistance or AISC code design. Existing AISC design hold remains.

Select Workbench > Model > Catalogue > Import AISC v16 W benchmark profiles.
Import is undoable and portable as project JSON. Source row fingerprint and SI
values are independently validated on solve/export. No automatic data refresh,
runtime Rust dependency, or runtime external CSV request.

## Benchmark B1: original 44 nodes, 70 members, 12 W profiles

Reference: [Bentley 2D Frame 2 Step P-Delta Displacement](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2025.0.0/Help/en/topics/Verification/07%20Nonlinear%20Analysis/v-stpst_Static_Nonlin_01.html).

Freeze SHA-256 `f137b3c0c424e206e6d4e63e461befcccd444dbe19e3f680152e15029f077b62` (private run artifact).
The original table edition is unspecified; v16 is a disclosed source substitute,
not presumed identical. E = 29,000 ksi, density 0.489024 kip/ft³; source density
times actual tabulated area produces explicit gravity actions. Four Gauss loads
per element reproduce the exact linear consistent nodal vector for source uniform
loads; the interior action diagrams are discrete. No alteration of solver defaults
or convergence/equilibrium tolerances. Out-of-plane DOFs restrained to match PLANE.

| Quantity | Published STAAD | SteelSections | Independent direct 2D stiffness |
|---|---:|---:|---:|
| First-order top UX | not printed | 184.963685 mm | 184.963685 mm |
| Second-order top UX | 219.798138 mm | 196.318550 mm | 196.303417 mm |
| P-Delta physical moment residual | not printed | 8.190801 kNm **FAIL** | different method |

First-order 10-storey displacements and 12 base force/moment components match the
independent model to < 1e-7 relative. The candidate's converged small-rotation
response matches the independently assembled consistent transverse geometric-
stiffness model within 0.00771% displacements and 0.00514% base actions.
It does **not** reproduce the published two-step SMALLDELTA target: top drift
is about 10.68% low, maximum individual published story discrepancy 11.79%,
maximum individual base reaction discrepancy 3.66%; stated acceptance 1%/0.5%.
The candidate's independent displaced-geometry moment residual is 8.1908 kNm
against 0.0106193 kNm tolerance despite algebraic convergence and force balance.
No qualification, pass label or solver/default change is inferred.
Exact STAAD section library edition, algorithm and licensed execution need separate
reconciliation. The independent mesh diagnostic is not the published model. Fixed 2/4/8
subdivisions per original member yielded 196.320991 / 196.321462 / 196.321485 mm,
while physical residual remained 8.160088 / 8.152021 / 8.149967 kNm with the
same 0.01061934 kNm tolerance. Refinement does not resolve this discrepancy.
An independent Hermite interpolation of saved node DOFs and signed source actions
recomputed displaced moment residual 8.193505 kNm (reported 8.190801 kNm).
This falsifies a reporting-only error and coarse mesh as sole explanations.
[Bentley analysis theory](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2026.0.1/Help/en/topics/Commands_TechRef/r-stpst_PDelta_Analysis_Options.html)
distinguishes iterative load-vector PDELTA SMALLDELTA from K+Kg; the latter
is the current SteelSections family. Exact original parity requires actual STAAD
table properties and like-for-like methods; do not tune displacement or tolerances.

## B2: enclosed building, 18 joints/26 W14X873 members

Reference: [Bentley ASCE 7-22 wind generation](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2026.0.0/Help/en/topics/Verification/06%20Loading/v-stpst_ASCE_7-22_wind_load_generation_on_building.html).
Independently integrate the source pressure curve over nine tributary areas;
max difference against published hand reference 0.155%, all within printed
0.005 kip rounding. Exact frame with reviewed nodal FX loads gives base shear
23.176887 kN, overturning 71.209705 kNm, signed equilibrium PASS.
This is **reviewed facade load transfer**, not qualification of the existing
open-rack wind generator or a complete ASCE 7-22 MWFRS implementation.
Source enclosure description conflicts with its given internal coefficient;
the specified coefficient was used only to reproduce this case.

## B3: IBC 2018 / ASCE 7-16 equivalent static floor distribution

Reference: [Bentley IBC 2018 Static Seismic T 1.2](https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v2024/en/topics/Verification/06%20Loading/v-stpst_IBC2018_STATIC-SEISMIC-T12.html).
Independent arithmetic with the source's explicit 1.5 multiplier (no normative
authority implied): V = 388.55625 kN, k = 1.35.
Floor actions 48.839225 / 124.497107 / 215.219917 kN; torsion
19.340333 / 54.778727 / 100.507701 kNm. Calculations and source outputs meet
0.5% tolerance; source first-floor prose arithmetic 12.893 is inconsistent,
and its SM1 multiplication is also wrong. Optional Workbench reviewed floor-force
preview uses directly reviewed base shear, exponent, signed eccentricity and
physical floor weights. No code coefficient calculated, no automatic force
application, no diaphragm stiffness inferred. Actual concrete/rigid-diaphragm
frame analysis remains **unsupported**; no steel surrogate.

## Local browser evidence

Actual offline browser import (13 source rows, undo/redo and re-import) and
native solver agreed on B1 linear and P-Delta canonical input identities; max
absolute node drift 1.06e-14. Three downloaded STAAD input files (B1 linear,
B1 configured linear snapshot and B2 linear) matched native export bytes exactly.
B3's reviewed floor preview was exercised through Environmental Loads > Seismic
mass & actions with actual 3-floor values; signed forces matched and disclaimer
remained visible. Zero uncaught browser page errors. This is not licensed STAAD
or engineering acceptance.

## Reproduction

Install native locked requirements, supply the pinned CSV separately, and run:

```sh
PYTHONPATH=. AISC_BENCHMARK_CSV=/path/aisc-v16.csv pytest -q tests/test_aisc_benchmark_sections.py
AISC_BENCHMARK_CSV=/path/aisc-v16.csv node --test tests/test_aisc_benchmark_sections.mjs tests/test_environmental_floor_distribution.mjs
PYTHONPATH=. python tests/bentley_b1_reference.py --csv /path/aisc-v16.csv --out /private/evidence/B1
PYTHONPATH=. python tests/bentley_b2_b3_reference.py --csv /path/aisc-v16.csv --out /private/evidence
PYTHONPATH=. python tests/bentley_b1_mesh_diagnostic.py --csv /path/aisc-v16.csv --out /private/evidence/B1-mesh
python tests/bentley_b1_physical_moment_diagnostic.py --model /private/evidence/B1/b1-p_delta-model.json --result /private/evidence/B1/b1-p_delta-result.json --out /private/evidence/B1/b1-physical-moment-audit.json
# Build static site with existing pinned assets; require Playwright Chromium.
PYTHONPATH=. python tests/replay_aisc_benchmark_browser.py --site /path/site --csv /path/aisc-v16.csv --b1 /private/evidence/B1 --evidence /private/evidence/browser
```

No licensed STAAD execution; exported .std is an explicitly linear candidate
or linear snapshot, not second-order equivalence. Exact source CSV-dependent CI
replay is not bundled; core regression checks run without the source, and
local source-backed evidence is kept private.
