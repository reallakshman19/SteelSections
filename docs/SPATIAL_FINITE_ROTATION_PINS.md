# Explicit spatial finite-rotation pins (review only)

## Scope and selection

Choose **3D corotational EB + biaxial / spherical pins** in Analyze →
Shear-flexible frame comparison, select a named combination and mesh
subdivision. This is a separate method from the original linear, P-Delta,
rigid EB and single-axis hinge methods. It omits shear deformation, is
elastic, has the same bounded rotation/strain and mesh limits, and is not a
design resistance, AISC direct-analysis method, or licensed STAAD equivalent.

* Explicit one-axis flags preserve the preceding revolute law.
* Two **bending** flags `MY/MZ`: the joint is an **ordered universal**
  idealization, not a deletion of two fixed-frame rotations.
  With reference local unit axes a = Y, b = Z,
  Q_end = Q_joint Exp(a α) Exp(b β). Its instantaneous free rotations
  are Q_joint a and Q_joint Exp(a α) b; both associated spatial
  end-moment projections are zero. The retained couple is perpendicular to
  both instantaneous axes. Reversing the order is a different finite law.
  The UI explicitly names the order; no claim every real cleat/gusset
  follows this idealization.
* Three rotational flags: the spherical end's director is independent of
  joint rotation, Q_end = Exp(A^T q), A the reference member axes. All
  three spatial end-couple components are zero; translations are shared.
  A sphere can rotate independently even while a spring carries a joint
  couple. Its absolute director coordinates are not “relative angles.”
* Existing `pinned:true` flag: preserve the existing effective spatial
  release mapping, spherical **i**, MY/MZ universal **j**, irrespective of
  stored end flags. Torsion is retained at j, not an artificial spring.
  It is a **released beam**, not a pure axial-only truss: intermediate
  transverse load and distributed gravity still create interior bending.
  For unloaded centerline-only legacy braces, an independent truss is a
  separate special-case reference.

## Equilibrium, stability and refusal

The exact differential uses the left Jacobian of exponential coordinates;
the two revolute derivatives differ at finite rotation. The expanded
internal virtual work and consistent numerical tangent include the
kinematic mapping. Each released axis has a signed spatial projection,
virtual-work residual, physical member director and independent rotation
closure receipt. Biaxial reference axes differ from instantaneous axes;
spherical results record the absolute coordinate basis and relative
rotation vector, not a fabricated scalar relative angle.

Only exact unloaded redundant joint orientation charts are removed.
An all-spherical unloaded joint can omit free, stiffnessless rotations.
One biaxial end at a wholly free unloaded joint (other ends spherical)
admits a locally complete retained-axis plus ordered two-angle Euler
chart. Common first revolute axes admit an exact common spin chart.
A direct joint moment or rotating interface arm on an eliminated chart
is refused, not ignored. Joint rotation values on chart-reduced nodes
are marked CHART_ONLY in raw JSON and UI; physical member-end directors
are separately available. Full original unconstrained coordinate
residual is still checked. A genuine member roll mechanism is not a
joint chart, e.g., a legacy pin-to-pin beam with no retained end torsional
reference. It is held by positive stiffness, not artificially restrained.
Double torsional releases remain rejected by pre-existing validation.
Mixed torsion/bending two-axis flags, translational releases, unresolved
partly constrained or multiple biaxial chart degeneracies, directional
springs and released-end offset/couple ambiguity remain held.

Independent deformed-geometry six-component statics uses physical
spring couples and forces, not relaxed tolerances. Initial axial
buckling is an elastic estimate only, not design capacity.
Continuous displacement/service checks are NOT_EVALUATED (nullable
defl_ok); largest mesh translation is not a continuous maximum.
No production default, design code, model schema or STAAD-export
promotion is implied.

## Frozen qualification

Analytical tests: signed reactions and midpoint deflections for
propped and simply supported dual-plane point load; ordered
noncommuting finite rotations and independent composition-based
virtual work; spherical spring isolation (0.2 rad and -6 kNm);
oblique free-end director parity; mechanism, unsupported and loaded
gauge refusals, actual JSON entry point. Small-motion analytical
deflection/reaction ±0.03% for the hand beams; no relaxed physical
equilibrium. Independent OpenSees runtime pinned as in PR78;
spherical translation MPC exact, aligned planar bending universal
exact, nonplanar biaxial global rotational MPC small-motion only.
A finite two-plane force-only tip is separately compared with an independent free-cantilever model; the arbitrary joint chart is not a physical rotation and only the actual beam director is compared.
Legacy spatial rack no brace loads/weight uses independent axial
corotTruss for three braces; candidate still uses released EB.
Compare signed reactions, signed member end actions, physical mesh
stations and rotations, with 1% translation/2% rotation (also 0.001
rad absolute), 0.5% support and 1% end action tolerances and existing
near-zero floors. Mesh changes <1% translation/2% rotation.
Reference trusses have no section rotations; do not invent comparison
rotations. Actual offline browser exercises selected method, both
pin types, legacy pin, spring, chart-not-physical status and refusal;
production methods and source model must remain unchanged.

Independent external comparisons and CI are evidence of this bounded
method only, not engineering qualification or licensed STAAD replay.
