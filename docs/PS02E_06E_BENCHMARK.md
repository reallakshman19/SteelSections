# PS-02E–06E — historical empirical and physical model reconciliation

20 December 2026. All five original BIFF workbooks came from the repository's
main/Emperical directory and are retained unchanged in the evidence archive.
The numeric reference fixture is a compact extraction with source SHA-256.
The reference evaluator is **not a BS 5950 design check**. Historical capacities,
diagonal angle-leg inertias, E=205 GPa, mass conversion 102 kg/kN, loading and
movement assumptions are independent explicit inputs; no catalogue or FEA default
is altered. Source's approximate deflections and inconsistent component end
conditions are reproduced only in this mode.

## Results

| Workbook | Numeric cells | Max relative error (%) | Independent PyNite component observables |
|---|---:|---:|---:|
| Cantilever | 24 | 1.465e-14 | 7 |
| L frame | 66 | 2.689e-14 | 9 |
| Tee post | 66 | 2.689e-14 | 9 |
| Goal post | 67 | 2.134e-14 | 11 |
| Trapeze | 67 | 2.134e-14 | 11 |

All 290 selected engineering numeric outputs agree with original cached and
LibreOffice recalculated values. A separate receipt accounts for all 491 main
sheet formula cells (including source intermediate cells and 83 status cells):
all original vs Calc values agree; the typed evaluator emits 373 cells in total.
The 47 native PyNite isolated component observations agree within 6.31e-14%.
No claim that the full physical frame matches the workbook's mutually
inconsistent component boundary conditions. For example the portal calculation
uses a simple-span reaction, a fixed-fixed end moment, a half-transverse-force
cantilever post moment, and a centred deflection even for an eccentric load.
The cantilever angle workbook ignores product inertia. L/T ignores torsion in
post capacity and uses a one-loaded-arm envelope. The historical formula flags
Q30/Q75 and Q86/Q89/Q92/Q95 on each L/T sheet, Q31 in each portal sheet, are corrected
in the new comparator; source original remains unmodified.

## Use

- Python and browser: put explicit typed workbook inputs (see
  tests/fixtures/empirical-five.json) in design.legacy_reference. The standalone
  design transport also accepts command=legacy_reference and legacy_input.
  Streamlit has a separate historical reference expander. Results have no
  influence on design acceptance.
- Analysis settings: section_rotation_json takes role -> signed rotation
  degrees about local +x. Actual principal inertia remains in PyNite; plate
  axes physically co-rotate. Legacy rotate_post_90 is not combined with explicit
  post/hanger rotation. Actual welded paths, shear centre/eccentricity and
  project restraint lengths require physical detail.
- Portal joint settings: portal_joint_json = {"left":"major_pin","right":"biaxial_pin"}.
  Rigid, major-pin (local Rz) and biaxial-pin (local Ry/Rz) are supported; torsion
  continuity retained. Defaults unchanged.
- Baseplate: flexible_plate_2d requires actual concrete/anchor stiffness plus
  E, Poisson ratio, traction patch width/length and divisions, no automatic
  stiffness or footprint. MITC4 elastic plate with unilateral soil concrete
  and anchors. Compare coarse/fine tensions and use envelope with prior rigid
  and strip screens. Local weld load transfer, nonlinear steel, mesh convergence
  and qualified concrete resistance are not established. ETA historical group
  linear tension + shear sum is a conservative screen, not an assessed product
  interaction resistance; actual product data required for qualification.
- Native/Chromium parity: 13 journeys, 19,510 numeric fields, 0 tolerance failures
  at 1e-7. Two tied T-Post combo/text differences, no numeric divergence.

## Reproduction

Install locked native dependencies; run pytest -v; run
tests/empirical_same_basis.py with actual originals and Calc outputs;
tests/empirical_component_replay.py with the typed replay JSON;
tests/ps05c_end_reference.py with an output directory. See evidence archive
for exact browser model exports, screen captures, signed 10-deck 80-combination
native reference, source hashes and failures retained. Licensed STAAD execution
0/10, explicitly not claimed. Independent engineering review recommended now,
not initiated; draft remains unmerged and Pages not deployed.
