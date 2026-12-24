# BV06–08: opt-in shear-flexible XY plane frame candidate

Status: **review only**, from PR64 independent B1 reconciliation. No legacy
method/default, member design, code basis, STAAD export or canonical model
schema is changed. No merge or deployment. The current legacy B1 result is
still 196.318550 mm and not qualified.

## Entry point and contract

3D Workbench → Analyze → Shear-flexible comparison. Select a **named,
explicit ULS/SLS combination** and a candidate method. The user supplies
per-section effective shear areas in mm² by principal bending plane and a
reviewed source. For source-bound AISC W major-plane members only, the
user may explicitly select the Bentley gross-web (d t_w) convention.
Mixed or minor-plane sections require the missing reviewed effective
area. The manual override panel is collapsed for all-W projects, expanded
for other sections. Options and results are snapshot-bound; an edited
model, raw JSON or comparison configuration invalidates the downloadable
result. The legacy result and solver selection are never replaced.

Transport: `design_json({"command":"workbench_shear_frame","workbench":...,
"options":...})` via the same pinned static worker. Separate receipt schema
`steel-sections/shear-frame-candidate/v1`, exact canonical model hash,
combination factors, source area/axes, signed joint displacements, support
reactions, member end-action basis, independent equilibrium and iterations.
No regular report, UR, connection demands or .std output are inferred from
this candidate. The existing STAAD export remains an explicitly configured
legacy linear snapshot.

Supported: explicit connected prismatic elastic members in one global XY
plane, principal orientations 0/90 degrees (minor and major section inertia
and effective shear area carried independently), joint point forces and
moments, actual member-station forces/couples, fixed/restrained DOFs and
bilateral in-plane springs. Optional gravity is taken from existing section
mass and concurrent D/H factors. Forces and already transported eccentric
couples are fixed global dead actions; not follower or moving offsets.

Refuse instead of silently dropping: out-of-plane actions, nonplanar
geometry, arbitrary principal-axis rotation, member-end releases or pinned
member idealizations, unilateral springs, coupled foundations/sleepers,
arrays or environmental/pipe-import receipts, missing/unverified effective
areas, unknown combinations, mechanism or unverified positive stiffness.
This is not qualified for 3D stability, torsion, warping, buckling/design
resistance or industrial/project use. Mesh limited to 800 nodes, 1/2/4/8/16
subdivisions per member; actual point stations are inserted exactly.

## Three deliberately separate methods

1. **Linear Timoshenko:** exact prismatic static elastic matrix using
   phi = 12 EI/(G Av L²). Consistent interpolation includes shear, axial,
   bending and rotation shape functions; global force and moment audit in
   original geometry. Effective section inertia follows the actual selected
   principal plane.
2. **Two-step reference:** exactly two updates to the force vector
   Ke u_(k+1) = F - Kg(u_k) u_k; mean axial force and Hermite transverse
   geometric terms, signed finite-step reference reactions. This is
   intentionally the reconciled Bentley-style comparator, not a nonlinear
   convergence claim. Member actions are explicitly labeled elastic-only
   before reference geometric correction. Spatial equilibrium is a
   diagnostic based on interpolated small-rotation displacement at load
   stations, not exact particular-solution recovery. FAIL remains visible.
3. **Corotational equilibrium candidate:** geometrically rotating chord,
   elastic axial deformation and Timoshenko basic end rotations as the
   element energy. Analytic material/geometric tangent from energy
   derivatives, fixed dead loads, 10 load increments with Newton line
   search; positive stiffness verified at every accepted solution step.
   Point loads/couples at actual stations are mesh nodes; self-weight is
   tributary nodal dead weight. The current-position force/moment balance
   is evaluated independently of the free residual, with separate signed
   tolerances and an explicit datum. Complete mesh witness contains
   original/current node coordinates, applied nodal forces/couples,
   reactions, for independent audit. Do not claim continuous-member
   results without a mesh convergence check. Refuse outside bounded
   rotation/stretch, instability, nonconvergence, or balance failure.

## B1 evidence and engineering boundary

Frozen PR63 inputs (44 joints, 70 members) and 12 actual source-bound W
profiles. The comparison uses the exact local reference model, with
original uniform gravity and superimposed loads represented by its four
Gauss point actions per member. Original STAAD table edition and licensed
run remain unverified. [B1 published result](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2025.0.0/Help/en/topics/Verification/07%20Nonlinear%20Analysis/v-stpst_Static_Nonlin_01.html).

| Candidate | Roof UX (mm) | Spatial balance |
|---|---:|---|
| Existing legacy solver | 196.318550 | FAIL |
| Linear shear-flexible | 205.595285 | PASS original geometry |
| 2-step reference (42 published values match to printed precision) | 219.798191 | FAIL deformed diagnostic (+1.937312 kNm) |
| Corotational, 1 subdivision + exact stations | 219.461245 | PASS |
| Corotational, 2 subdivisions + exact stations | 219.465477 | PASS (moment residual magnitude ~4e-9 kNm) |
| Corotational, 4 subdivisions + exact stations | 219.509919 | PASS |
| STAAD printed two-step | 219.798138 | comparison reference only |

2→4 mesh response changes ~0.0203% of roof UX, within the fixed 0.1%
mesh comparison gate. The converged model is deliberately not tuned to the
finite two-step result; they have different equilibrium and discretization
requirements. 4-subdivision roof UX differs by about -0.13% from the
printed finite-step result, **not** a like-for-like solver qualification.

Local native test groups include short/slender cantilevers, both principal
axes, inclined geometry, simply-supported uniform-load reactions and end
rotations, interior point load and couple, bilateral spring, no-shear
limit, exact shape endpoints, tangent finite difference, rigid motion,
mesh convergence and independent signed witness balance, stability/
unsupported-case refusals and unchanged regular solve transport. The
first single-beam 4→8 mesh test exceeded its fixed 0.01 mm criterion;
16 subdivisions were added and the 8→16 comparison satisfied the same
criterion, without relaxing the tolerance.

Actual local browser replay uses the built verified static worker offline
and the private B1 model plus a public synthetic cantilever fixture. It
checks explicit source selection, missing area refusal, analytical answer,
both finite reference and equilibrium comparison, result download,
stale options, canonical JSON and solver method unchanged. The hosted
browser replay uses only the synthetic fixture; private B1 is opt-in
local and not distributed. Public test fixtures carry no AISC source table.

## Reproduce

```sh
python -m pytest -q tests/test_workbench_shear_frame.py
B1_SHEAR_MODEL=/path/to/private/B1/b1-linear-model.json python -m pytest -q tests/test_workbench_shear_frame.py
python tests/replay_shear_frame_browser.py --site _site --evidence evidence/shear-frame
python tests/replay_shear_frame_browser.py --site _site --evidence evidence/local-private --b1 /path/to/private/B1/b1-linear-model.json
```

See PR64 for independent source citations. The next release gate is a
separately reviewed 3D/released-member formulation and external STAAD
reconciliation with separately approved design/report mapping, not a
default-method switch.
