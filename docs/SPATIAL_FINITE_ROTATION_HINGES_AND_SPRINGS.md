# Opt-in finite-rotation single-axis hinges and rotational support springs

## Scope / lineage
Draft development stacks on verified PR #73 (head
`8b01a04dad876a2ad0e2d50c045706c6a529d56a`, tree
`321ee8230399fcfe534b4fbe042fbe0e875ad1f4`). The new separately selectable
`corotational_eb_joints_3d` comparison keeps the existing rigid-joint,
shear-flexible, modal, and production/default solver methods intact. No
owner/private model is included; fixtures are synthetic public references.
No merge, deployment or design qualification is authorized by this work.

## Formulation and status
A local single-axis end release (MX, MY or MZ) is represented by one genuine
additional scalar rotational coordinate. In the reference global frame
let **a** be the member's declared unit local axis. The member-end director
rotation is Q_end = Q_joint Exp(a * alpha). This permits revolute relative
rotation without releasing joint translation or rotating the hinge in the
wrong fixed global direction. The exact virtual-work map includes the
left Jacobian of the joint and recovered member end rotational coordinates:
d theta_end = J_end^-1 (J_joint d theta_joint + Q_joint a d alpha).
Internal forces are obtained by the transpose of this map applied to the
corotated EB energy gradient. The consistent expanded-coordinate tangent
is differentiated about that state. There is no linear stiffness
condensation, penalty spring, or deletion of a physically loaded axis.
The recovered spatial end moment projected on the **current** hinge axis
must be zero within tolerance. The independent relative director and
virtual-work witnesses are also checked; a local chord-frame moment
component alone is not the finite-rotation release criterion.

At an entirely unloaded joint where every incident end shares an identical
reference hinge axis, a spin about that axis is only an orientation chart
gauge. It may be removed only with no rotational spring/direct joint
couple/rotating arm and either all three rotations free or the single
aligned free axis with other rotations explicitly restrained. All retained
translation and independent rotational coordinates go through the positive
stiffness gate. An artificial gauge reaction is prohibited and all full
unconstrained generalized residuals are checked; a true mechanism is
held. A real spring/stiffness path retains the physical joint rotation.

Bilateral support rotational springs (kNm/rad) use explicit quadratic
energy 1/2 theta^T K theta in the reference global rotation-vector chart.
The generalized conjugate moment is -K theta and the physical spatial
couple is J_l(theta)^-T (-K theta). These coincide for a single-axis
rotation but differ under mixed finite rotations. This is a bounded,
conservative rotation-vector spring law, not a generic hardware joint
law or independent Euler-angle spring assumption. Translational springs
remain global linear energies. Actual current-position equilibrium
includes physical spring couples and forces and rotating interface arms.
The initial geometric buckling witness includes hinge/constraint and
spring coordinates, not design resistance; an indefinite tangent is
rolled back or held, never stabilized artificially.

The mesh is bounded at 220 elements/nodes, subdivisions 1/2/4/8/16, and
keeps all declared interior load stations; reference-length dead gravity
is distributed over mesh nodes. The result exposes per-member station
translations and actual member-end rotational vectors, both global/local
signed end wrenches, current hinge axis + relative angle + projected
released moment, and spring energy/generalized/spatial reactions.
It finds the largest **mesh-node** displacement rather than only original
joint displacement (a fully propped beam can have zero original joint
translation but nonzero interior deflection). No continuous service-limit
or design evaluation is claimed; result status is REVIEW_ONLY; `engineering_status` reports
deflection NOT_EVALUATED and `defl_ok` null; physical equilibrium has its
own independently verified status.

Explicit HOLD scope: more than one rotational release at a member end,
translational release, legacy pinned presets, fully free multi-axis
releases, rotational directional/unilateral laws, follower loads,
released member-end offset/couple without explicit joint-port reference,
nonlinear material/joint resistance, rigid joint offsets, dynamics,
licensed STAAD nonlinear export and general large relative rotations.
No unreviewed defaults or substitutions. Single rigid support restraint
on a rotation-vector coordinate is the existing bounded global chart
convention.

## Acceptance gates and independent sources
Primary API documentation:
- [OpenSees Corotational transformation](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/geomTransf/Corotational.html)
- [OpenSees EqualDOF](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/mp_constraint/equalDOF.html)
- [OpenSees ZeroLength element](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/zeroLength.html)
- [OpenSees rigidLink small-rotation limitation](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/mp_constraint/rigidLink.html)

Analytical checks: standard propped and simply-supported centre-load
beam reactions, fixed-end moment, and midspan displacement; exact
torsion plus rotational spring at 0.2 rad; independent coincident
hinge/spring joint moment with 0.1 rad joint rotation but zero released
member torque; objective superposed rigid rotation, finite energy
derivative, symmetric tangent and independent physical virtual-work
spring couple; genuine hinged mechanism refusal and subcritical Euler
screen plus supercritical refusal; prior rigid-joint solver parity and an oblique unloaded free-tip hinge chart gauge parity,
unsupported-release/gauge and endpoint-offset refusals.

External reference solver: aligned planar propped beam, double hinge
beam, pure torsion+rotational spring, planar hinge+spring, and a synthetic
11-member released spatial braced rack with reviewed small load
magnitude. In the planar aligned and pure single-axis torsion cases,
coincident OpenSees nodes constrained by equalDOF on translations and
two retained rotations (plus zeroLength elastic spring where applicable)
have the same finite one-axis motion; the spatial rack is explicitly a
**small-motion consistency comparison**, not a finite objective spatial
hinge equivalence, because the external MPC constrains global rotational
coordinates. Independent reaction free-body sum from external global
element-end wrenches, subtracting applied loads at coincident support
clusters; raw external reaction API retained separately. Compare actual
original and member-mesh-station displacements/rotations, signed support
and member-end global force/couple, relative hinge angle and independent
candidate current-axis release/equilibrium. Frozen tolerances:
translation 1%, rotation 2% with 0.001 rad absolute cap, support force
and moment 0.5%, member end force and couple 1%, hinge angle absolute
0.0002 rad, mesh-refinement station translation 1%, rotation 2%;
absolute floors only for truly near-zero reference groups (1e-8
translation/rotation and 1e-7 action). Actual released-axis torque and
physical statics use unchanged numerical gates. No tolerance calibration.

Local candidate-only station mesh refinement passed all five cases: propped 0.0445%, double-hinge 0.1227%, pure torsion zero, combined hinge/spring 0.003408%, spatial released rack 0.05146%; all physical equilibrium and released-axis witnesses passed. The rack has 45 refined elements and a released-axis moment magnitude 5.07e-10 kNm. These are local candidate results, not the external solver result.

Actual offline browser replay opens the synthetic propped hinge, pure
rotational spring, and combined joint spring/hinge models via Workbench
controls; reports nonzero interior mesh translation, zero released-axis
moment, exact spring couple, raw nullable deflection compatibility field,
and explicit hold for unqualified multi-axis release and old rigid-only
route. Verifies every built asset in Cache Storage. This is automated
actual UI replay rather than a new human-controlled live candidate run.
Independent pinned external solver, native/JS, static bundle, existing
legacy browser and new offline browser CI must complete before review.
