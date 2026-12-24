# BV09–11: spatial shear-flexible candidate and separate STAAD reconciliation

Stacked on PR65 corrected offline cache base c0e64ed551f864cba4e08a4c6796c6839dc19c71 (initial candidate 6969ab9f82e7bc440310ea87d9c62d576d29c1cb).
**Review only.** Existing Workbench solve/default, original XY shear candidate,
legacy STAAD exporter, schema and design checks preserved. No merge/deploy.

## Available methods and scope

Workbench → Analyze → Shear-flexible comparison: select **3D linear
Timoshenko + releases** or **3D two-step reference + releases**. Existing
XY linear, finite-step and corotational options remain. Full 3D
finite-rotation/corotational equilibrium remains unqualified and is not
offered. Explicit named concurrent combination, positive effective major and
minor shear areas with source labels required; the explicit W-profile option
uses Bentley KB0028354 major d·tw and minor (2/3)·2·bf·tf from source-bound
AISC v16 geometry. For arbitrary beta angle, actual right-handed member axes
are computed and both inertias and shear areas are swapped when the canonical
rotated_90 property is set. No unreviewed catalogue area assumed.

3D prismatic elastic centroid beam uses axial EA, St Venant torsion GJ, and
both Timoshenko bending blocks. The matching static interpolation maps all
six global force/couple components at actual stations. All six global
translations/rotations and explicit bilateral springs are supported, plus
canonical full member-end releases applied **in local axes**. Static
condensation uses Kaa−Kar Krr⁻¹ Kra and corresponding condensed load vectors;
recover released end displacement from the exact local equilibrium equation.
Check each released action and signed global force/moment residual. Only
provably disconnected **unloaded rotational** coordinate subspaces, from
retained member-end axes and springs, may be assigned a zero reporting
gauge. Never discard free translations or arbitrary zero-load mechanisms.
A loaded gauge, singular or unverified positive stiffness, or unsupported
source/domain condition refuses. No inferred weak springs.

The spatial two-update reference uses mean axial force and both principal
Hermite geometric-stiffness blocks, recovering released coordinates before
updating the secondary RHS. Elastic and tangent stiffness gates are
separate. It is a finite small-rotation reference, **not** a converged
physical analysis. Deformed moment statics is a load-point interpolation
diagnostic; reported failure is preserved. No general spatial geometric
torsion, P-delta warping, large rotations, nonlinear materials, tension-only
contact, directional springs, foundations, sleepers, or design strength
qualification. Member-end releases are solved by the new 3D linear/reference
candidate, not retroactively enabled in the prior XY corotational solver.

## Independent engineering evidence

- 8 closed-form spatial cantilevers (horizontal, upward/downward vertical,
  inclined, arbitrary 37° rotation and both rotated section orientations;
  all six force/couple response terms and signed support resultants).
- Pinned beam biaxial interior force, exact released local actions,
  recovered hinge motion; single axial release with support spring; skew
  transverse/rotation release; loaded rotational gauge and translational
  mechanism refusals; interior concentrated couples; bilateral rotational
  spring coupled closed form; rigid-body and interpolation endpoint checks.
- Independent **actual OpenSees 3.7.1** elastic Timoshenko solver: 6-joint,
  6-member explicitly non-planar frame with arbitrary rotations, rotated
  principal-axis sections, a coincident node with exact five-DOF tie for
  local MZ end release, three fixed bases, six-component joint actions and
  exact interior spatial force/couple. OpenSees splits at the actual member
  load station, independently of the candidate interpolation. Independent
  oracle computed first; no fitting. Candidate vs OpenSees maximum absolute
  differences: joint DOFs 6.003e-15 m/rad, reactions 2.856e-12 kN/kNm,
  local member end actions 2.731e-12 kN/kNm. Released moment residual 5.56e-17.
  Signed six-resultant physical balance PASS. Frozen synthetic oracle used
  by normal CI; optional independent executable replay is local.
- Private B1 actual source: exact 44 joints/70 members, 12 source-bound W
  profiles with both explicit effective areas; 3D reference is constrained
  to the original plane and repeats 42 published displacement/action
  components to displayed precision. Roof UX 219.798191 mm vs 219.798138 mm;
  finite-step deformed physical balance FAIL (about 1.937312 kNm, not waived).
  Prior XY corotational equilibrium candidate remains independently available.
- Real offline reload and browser replay (spatial fixture + private B1), source area
  refusal, result export, signed release and equilibrium values, stale
  export invalidation and no legacy input/method change. Browser/native
  actual .std byte identities for both models. Private source CSV/model
  not included in repo or hosted fixture.

## Separate STAAD comparator

[PRIS AX IX IY IZ AY AZ](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2026.0.1/Help/en/topics/Commands_TechRef/r-stpst_Prismatic_Property_Specification.html);
[Bentley W effective area convention](https://bentleysystems.service-now.com/community?id=kb_article&sysparm_article=KB0028354);
[explicit global REF point](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2026.0.1/Help/en/topics/Commands_TechRef/r-stpst_Specifying_Constants_for_Members_and_Elements.html);
[member release START/END](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2026.0.1/Help/en/topics/Commands_TechRef/r-stpst_Member_Release_Specification.html).

After a successful 3D candidate run, separate .std and reconciliation JSON
downloads become available. SET SHEAR is intentionally omitted because
[Bentley documents that it disables shear deformation](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2026.0.2/Help/en/topics/Commands_TechRef/r-stpst_Set_Command_Specification.html).
Each actual member has explicit AX, IX/J, IY, IZ, AY, AZ, REF point preserving
the actual local y direction (including vertical member orientations),
START/END release flags, and source axis/property mapping. One concurrent
already-factored primary case carries exact signed joint/station actions
and explicit weight; no inappropriate LOAD COMB of nonlinear displacements.
Linear analysis or PDELTA 2 ANALYSIS SMALLDELTA mirrors the selected comparison.
No code design commands. Includes PRINT MEMBER PROPERTIES, MEMBER INFORMATION,
MATERIAL PROPERTIES, SUPPORT REACTION, JOINT DISPLACEMENTS, MEMBER FORCES.

**Important independent correction found**: [Bentley TR.27.1](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2025.0.0/Help/en/topics/Commands_TechRef/r-stpst_Global_Support_Specification.html)
defines rotational support springs in moment **per degree**, and free
non-spring DOFs must precede springs in FIXED BUT. New separate comparator
converts canonical kNm/rad × π/180 and orders tokens accordingly. The
legacy exporter currently writes direct per-radian values and interleaves
free/spring tokens. That exporter has **not** been changed in this isolated
candidate; it needs its own scoped fix and regression (do not rely on
existing rotational spring STAAD export until reconciled).

Independent strict text parser was used on emitted actual spatial .std,
then rebuilt that parsed deck in real OpenSees 3.7.1. Comparison against the
independently constructed original model: joint DOF 1.620e-14, support reaction
7.443e-12, local member action 1.288e-11 max absolute. This verifies emitted
geometry, explicit REF axes, properties, released moment, signed forces/
couples for the controlled fixture. It is not STAAD.Pro executable import
or parser validation. Licensed STAAD remains a true open gate.

## Reproduce

Normal native regression: python -m pytest -q tests/test_workbench_shear_3d.py.
For private B1 use pinned CSV via AISC_BENCHMARK_CSV=/path/to/aisc-v16.csv.
Actual independent solver replay (not app dependency): install matching
openseespy==3.7.1.2 and openseespylinux==3.7.1.2 in separate validation
environment; run PYTHONPATH=. python tests/shear_3d_external_reference.py --out evidence/opensees.
Local single-process MPI hostname configuration may be needed in isolated
runner; reference executed with loopback host. No native solver dependency
bundled into static UI. Actual browser script:
python tests/replay_shear_3d_browser.py --site _site --evidence evidence/shear-3d;
private B1 additional --b1 /path/to/model.json.

**Owner licensed STAAD handoff**: run supplied spatial and B1 .std decks in
STAAD.Pro, export actual .ANL files with printed properties, node and
member IDs, displacements/reactions/forces. Compare exact SI basis and
output headers (metric printed property/displacement units may be cm);
check sign conventions of local end actions. No arbitrary tolerance or
adjustment to match output. Independent licensed execution, 3D converged
equilibrium, design acceptance and changing defaults all remain separate.
