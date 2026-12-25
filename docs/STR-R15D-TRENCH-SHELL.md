# R15D — independent U-trench shell/contact and RC flexure diagnostic

**Opt-in, separate from the steel-frame solver and previous analytical wall strip. No solver-default, project load, source or code entitlement changes.** Connections → Foundations → RC U-trench shell. Geometry/explicit signed wall pressures are shared with the old analytical input form; shell E multiplier, Poisson ratio, mesh, separately declared slab vertical pressure, boundary/restraint and soil source are explicit. The shell E multiplier applies membrane, bending and shear stiffness, unlike the previous EI-only strip multiplier; one is never silently copied into the other. Synthetic benchmarks explicitly load controlled inputs, not project properties.

## Mechanics and sign basis

- Native PyNite 3.3.0 Quad3D isoparametric membrane plus shear-flexible DKMQ bending implementation (the public API also describes MITC4). 4-node 6-DOF shell elements share **the exact same nodes** along both wall/base midsurface joints. Global X transverse, Y up, Z longitudinal. Base spans outer width including wall-half-thickness edge strips. Wall sheet from base midplane to top, including an unloaded half-base-thickness offset. Local x longitudinal Z, local y transverse X on slab / Y on walls, local normal +Y on slab and -X on walls.
- Explicit linear wall pressure integrates exactly into four consistent nodal forces: lower i,j = area (2pb+pt)/12, upper m,n = area (pb+2pt)/12. Positive inward is +X left, -X right. Uniform positive base downward is -Y. No automatic self-weight, pressure generation, water, surcharge, soil or load-factor inference.
- Fixed wall/base joint lines (all 6 DOFs) are explicit diagnostic boundaries, not soil qualification. Alternative: vertical compression-only Winkler nodal springs, each stiffness = declared k (kN/m³) × actual tributary slab plan area (m²). Native active-set spring iteration disables upward-displaced nodes. Two declared hard horizontal anchors constrain three in-plane rigid-body DOFs; reactions are retained, not friction/sliding capacity. Positive net downward pressure required, since no other gravity is generated. Independent signed total force and moment, spring force/settlement and unilateral complementarity are checked; any failure withholds the result. Contact area is lumped active tributary area, not a continuum contact polygon.
- 2x2 Gauss-point sections retain native signed moments, in-plane resultants (membrane stress × thickness), transverse shear and coordinates; no corner extrapolation. Native local moment/shear signs are preserved and independently checked near a wall-joint datum. Wall tip and base settlement are from actual nodal displacements; plotted section is an actual mid-longitudinal mesh slice with explicitly magnified deflection. No fabricated smooth contact pressure/UR heatmap.
- Bounded study: each division 2–16 and 640 quadrilateral elements max. Exact signed load basis, source declarations, mesh and element descriptions, reactions, nodal deformations, contact, balances, concurrent Gauss samples and regional screen are in the downloadable JSON. Optional SVG shows the actual slice and active/lifted discrete contact markers. No source/result adoption without explicit action. Saving metadata stores shell input snapshot only; no analytical strip or frame loads/geometry/results changed. Restore explicitly populates the shared geometry and shell inputs. Stale model or either input edit invalidates result, download and save; Undo restores previous model.

## Bounded reinforcement flexure screen

Explicit declared symmetric identical bars each face and both axes, cover, diameter, spacing, concrete/steel material, stress-block alpha/beta, phi and strain reference required. Conservative inner-layer depth d=t-cover-1.5dia; physical fit of both layers checked. Per metre As=1000/spacing × pi dia²/4; rectangular compression block a=As fy/(alpha fc ×1000); c=a/beta; verify tensile strain epsilon_cu(d-c)/c ≥ fy/Es; otherwise capacity held. Declared screen resistance phi As fy(d-a/2) in kNm/m. Strength-level loads only: individual-direction maximum absolute moment / capacity. Both faces symmetric, so sign does not change this limited resistance. A UR>1 fails this diagnostic; UR≤1 remains REVIEW, never a pass or release. Concurrency of membrane, twist, shear, crack/serviceability, minimum reinforcement, detailing, durability, project factor and code-clause qualification **NOT_EVALUATED**; no claimed ACI/EC2/BS approval. The synthetic benchmark declares phi and stress-block values, not a normative entitlement.

## Independent benchmark evidence

Synthetic analytical control inputs: 2 m long, width 1.2 m clear, 2 m wall heights, 0.25 m walls, 0.30 m slab, E=30 GPa. Actual native receipts and compact witness: `docs/benchmarks/r15d-trench-native-2026-12-25.json`; generated independently with `PYTHONPATH=. python tests/fixtures/r15d_trench_native_reference.py --evidence <folder>`.

1. Fixed-junction shell, nu=0, left triangular 30→0 kPa, right 20→0. Independent Timoshenko unit virtual work with offset e=tB/2: integral from e to e+H of p(y)[y²(3L-y)/(6EI)+y/(5GA/6)]. Left hand 0.594944 mm; mesh 4/8/12 wall elements 0.616011/0.600261/0.597311 mm; fine 0.398% error. Right = two-thirds of left. At the lowest actual wall Gauss point y=0.031699 m: signed My left +23.549038 kNm/m / Vy -30 kN/m; right -15.699359 / +20, exact hand moments and signed shear. Shared nodes are verified at each joint.
2. Independent fixed-ended base slab strip, nu=0, clear midsurface span 1.45 m, q=60 kPa, zero wall pressure. Hand Timoshenko midspan qL⁴/(384EI)+qL²/(8κGA)=0.014437653 mm; actual shell 4/8/12 base elements matches to numerical roundoff. This is actual slab bending, not a wall strip extrapolation.
3. Uniform compression-only Winkler q=60 kPa, k=20,000 kN/m³, no wall load. Exact hand q/k=3.000 mm; all 35 tributary nodes active, recovered pressure 60.000 kPa and soil vertical resultant 204 kN.
4. Asymmetric left triangular 30→0 kPa, right zero, downward slab 35 kPa. Independent F_x=60 kN, vertical resultant 119 kN and soil restoring moment +49 kNm about origin. Actual shell exhibits uplift and nonuniform contact; 4/6/8/12 mesh refinement controls <5% changes of final tip, maximum nodal pressure and individual-flexure UR. Area-weighted discrete contact is not an independent continuum bearing prediction. Explicit RC witness As=1340.412866 mm²/m, d=186 mm, phiM=104.265910 kNm/m; positive yielding tensile strain. Individual flexure UR around 0.232 remains REVIEW; weak-rebar falsifier fails. Service-level and impossible layer inputs are held.
5. Existing independent analytical wall-strip tests are preserved. Native tests and actual desktop replay cover source refusal, coupled mesh, signs, uniform settlement, lift and unilateral contact, fixed slab hand, reinforcement source/basis, stale shared geometry, exact input-only save/undo, downloads and no frame mutation. Actual browser benchmark records use identical native solver entry and pinned runtime.

No steel-frame/trench interaction, lateral soil, geotechnical bearing resistance, construction stages, automatic load combinations, crack/nonlinear concrete, RC shell design code qualification or project approval claimed. Those require distinct scope and independently qualified source models.

## Edition-bound ACI section extension (integrated R15D)
The owner-provided ACI 318M-19 metric source was verified by SHA-256
`306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e`.
Normative source PDF pp 393–395 and 400–401 (printed pp 391–393 and
398–399) supports the exact numerical section basis. No source text is
distributed. Optional **ACI_318M_19_TC_SECTION** applies only to explicit
normal-weight concrete f'c 17–55 MPa and Grade 420 deformed bars with
Es=200000 MPa; code-derived stress block, alpha=0.85, extreme compression
strain 0.003 and phi=0.90 only if the actual tension strain reaches
fy/Es+0.003. This uses the stricter actual material yield strain (rather
than the permitted Grade 420 rounded option). User-declared factor override
does not enter this mode. It is a pure-flexure one-metre section capacity
comparison with compression steel conservatively omitted; not a wall/slab
code design or simultaneous axial/twist/shear check. Retains REVIEW even
when the numerical directional ratio is below one, with minimum steel,
detailing, durability, anchorage and project loads held.
Clause steps and source identity are shown in the UI and downloadable receipt.

Root-cause correction found during source replay: the previous generic
linear beta1 expression did not switch at exactly 55 MPa, returning 0.6571429
instead of the explicit ACI metric table 0.65. Shared ACI foundation/sleeper
helper now uses the actual 17–28, 28–55-open and >=55 branches; previous
normal-range published controls remain unchanged. Boundary cases at 17,
28, 35 and 55 MPa, transition-strain hold and forged factor refusal plus
actual shell benchmark and independent hand force couple are in
`tests/test_r15d_trench_shell.py`.
