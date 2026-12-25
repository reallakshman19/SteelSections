# Spatial finite-rotation EB qualification and unified status contract

## Scope and custody
This separately selectable review candidate follows draft PR #70 (base tree
`daad8b6d3f25028bf4fa7c577c6d6490c18eb605`). It does not change production
analysis, selected/default method, tolerances, engineering release status,
licensed STAAD support, or code qualification. No private owner model or
section catalogue is checked in. The public synthetic B5 fixture is distinct
from the privately retained original model.

## Spatial mechanics
The new **3D corotational Euler–Bernoulli** comparison uses the objective
chord/mean-director spatial frame with axial stretch, St Venant twist and
principal Euler–Bernoulli elastic bending. No shear areas are inferred.
Translations/rotations remain independent six-DOF nodal state variables (with
exponential rotational coordinates). A finite-rotation left Jacobian maps
the virtual rotations and actual spatial moments. Current end segment
principal axes, signed local and global end wrenches and exact model/options
hashes are exported. Section rotation and rotated-90 properties follow
the existing spatial axis convention. Five reviewed refinement choices
(1/2/4/8/16) remain bounded to 220 mesh nodes/elements, unlike the existing
shear-flexible method's 8 subdivision cap.

Global bilateral translational support springs act at the actual current
support node; spring displacement/stiffness/reaction witnesses are explicit.
A declared interface offset is a material arm rotated with the nodal triad.
A fixed global dead force at that arm contributes the actual current
lever moment, separately from an already transported target wrench. Its
consistent numerical load derivative and dead-force work enter equilibrium;
the independent six-component current-position physical audit includes the
actual rotated lever and spring forces. Mesh stations are inserted at all
explicit member load points and gravity is distributed to mesh nodes over
reference lengths on all members. This is a trapezoidal quadrature approximation
requiring mesh convergence; it is not a new code-generated wind/seismic profile.

The bounded elastic tangent is checked at every accepted increment. Failed
trial states are rolled back to the prior accepted stable state, with no
tolerance relaxation or crossing a detected critical point. The linearized
buckling value is an estimate, not design capacity. Unverified initial
stability diagnostics are held; all nonnegative initial axial force without
an offset-load tangent is an analytical no-positive-axial-buckling-witness
case. Explicit member-end releases, rotational and unilateral support
springs, rigid offset joint geometry, imported/coupled domains, follower
loads, plasticity, large relative rotations and strength/DAM remain held
or outside scope. General rigid-jointed spatial rack geometry is supported;
not all possible 3D frames are qualified.

## Frozen comparisons
Primary external references:
- [OpenSees Corotational transformation](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/geomTransf/Corotational.html)
- [OpenSees elastic beam-column element](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/elasticBeamColumn.html)
- [OpenSees zero-length spring element](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/zeroLength.html)

Analytical falsifiers: original public B5 tolerance (1% displacement and
0.5% moment), exact oblique axial stretch and pure twist, independently
solved theta=F r L/(G J) cos(theta) for an opposed dead-force pair at a
rotating eccentric arm (including exact 0.37 member station), finite
difference of dead-force work, axial bilateral spring, gravity refinement,
subcritical Euler estimate and supercritical/unsupported release refusal.
Four public independent OpenSees nonlinear meshes: B5 column (8/16),
oblique biaxial+compression/torsion (4/8, compression 0.25 weaker Euler),
18-node/26-member two-tier rack (2/4), 9-node/12-member equipment platform
with bilateral translation spring (2/4). D/W/E are declared concurrent
project actions, not code-generated coefficients. Compare same physical
mesh/reference stiffness, all original nodal translations/rotation vectors,
signed support and member-end global force/couple vectors. Frozen tolerances:
translation 1%, rotation 2% and 0.001 rad absolute, support force/couple
0.5%, end force/couple 1%, coarse/fine translation change 1%; unchanged
candidate independent deformed statics acceptance. Numeric limits are
defined before external execution; no parameter/tolerance calibration.

Local candidate-only initial comparisons: mesh translation change 0.3712%,
0.4544%, 0.5079%, 0.3417% respectively, all six physical equilibrium
components PASS in each mesh. Exact private original B5 native spatial
EB/16 tip X 29.051123 mm, base Mz 6.926738 kNm, physical equilibrium PASS.
Local OpenSees import is blocked by MPI initialization in the isolated
environment; a pinned fresh independent OpenSees runner is required in
hosted CI. A fresh actual offline browser replay exercises the selected
3D method, exact station/offset witnesses, equipment spring result, refusal,
and production status contract. Automated browser controls are not a
manual live-candidate session or licensed STAAD execution.

## Engineering status, prompted by owner review
`steel-sections/engineering-status/v1` is emitted in the raw Workbench
result, full JSON, and streamed preview. Deflection status PASS only when
a complete evaluated field is below its limit. Known observed exceedance
remains FAIL. Incomplete continuous P-Delta displacement coverage is
REVIEW below limit, not affirmative. Compatibility `defl_ok` is strictly
true for PASS, false for FAIL, and null otherwise: no nullable state is a
manufactured physical failure. The optional spatial EB comparison reports
nodal mesh demand but deliberately has no qualified service-limit verdict
(NOT_EVALUATED and null). Equilibrium aggregates named cases with actual
FAIL precedence; missing/unevaluated checks never become FAIL or PASS.
A released-member displaced-force-point check still has independently
evaluated force statics; the moment estimate is diagnostic irrespective
of whether it falls above or below tolerance. Only actual verified force
failure overrides incomplete moment status. Preserve moment diagnostic
numbers, explicitly label them; exclude them from maximum *evaluated*
moment residual (null when none). No changes to forces or tolerances.

The actual T3 industrial example now has four named combinations with
force PASS and moment NOT_EVALUATED; the four diagnostic moment
residuals exceed tolerance but cannot establish physical failure with
an unverified released displacement field. Frame NOT_EVALUATED,
deflection REVIEW, null boolean. B5's independently evaluated actual
moment residual remains FAIL. Known true failures in other assessed
checks are retained, not erased by incomplete coverage. Results explorer,
coverage summary, study and CSV, raw/streaming result, HTML report,
health and demand/UR presentation share the same status receipt. Named
ULS demand with imbalance or unevaluated equilibrium is diagnostic only;
a known numeric failure remains explicitly diagnostic FAIL. Existing
linear result values and complete Boolean checks remain unchanged. The
matched historical browser gate independently verifies the additive
receipt before matching pre-existing fields; no numeric fields removed.

## Offline cold-reload gate
The first isolated browser run timed out after the offline reload. Inspection
found ten actual imported browser modules absent from the service-worker
shell inventory (ACI/ASCE/member binding and section intake). Initial online
loads before service-worker claim can leave those modules out of Cache Storage.
The new cache version lists all web modules and warms exact built manifest
web/data/runtime/wheel assets plus the bundle in bounded batches with one
retry for transient misses. Browser qualification verifies every eligible
manifest URL in Cache Storage before the offline reload and captures failure
diagnostics if the offline engine does not initialize. No HTTP-cache-only
pass or weakened timeout/engineering tolerance.

## Release gates
Native regressions, independent actual external OpenSees run, exact
offline Workbench browser receipt and all triggered hosted workflows
must pass. Unsupported scope remains visibly held. No merge, deployment,
design qualification or promotion of default solver is authorized by
this work.
