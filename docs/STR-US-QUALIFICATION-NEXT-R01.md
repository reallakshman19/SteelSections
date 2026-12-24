# CR08–CR10 — high-priority bounded US member design

Baseline: sealed draft PR #60 head d5b8f111287ed301b0e1bc5f89e8c86be8306340.
No deployment, merge, solver default or full-code qualification. Each phase must
have a source locator, exact native solve, adverse control, live desktop replay
and a receipt with a distinct evaluated/withheld status. Preserve original
failures and source discrepancies.

| Work ID | Objective | Acceptance |
|---|---|---|
| CR08A | Actual W F3-1 and F6-1 adapters | Four source cases (F.3B, F.5, H.3, H.4); exact signed/rotated native demand; reference capacities within 1%; incompatible source, torsion and stale binding withheld; actual clause/heat/label browser links |
| CR08B | E4 tee actual member | Establish actual tee family and centroidal principal-axis mapping, shear-center and warping provenance; E.7 published reference and rotated/mirrored/invalid controls. No UC/UB alias; only axial centroidal model if physically justified. If prerequisites missing, explicit held scope. |
| CR09 | Chapter C stability | Source-reviewed applicability and exact stiffness/imperfection/load method; identify member and frame second-order limitations; independent benchmark (including near-critical and defective inputs), no default change. Withhold design approval if actual required conditions are not represented. |
| CR10 | H1/H3 | Actual signed concurrent native interval maximum or proved conservative bound with declared resistance, both H1 branches incl axial sign/0.2 transition; show exact limits. H3 only where source/section/warping/shear interaction data support it; otherwise N/E. |

## CR08A method

AISC 360-22 B4.1b, F3 and F6; published AISC v16 Companion F.3B,
F.5, H.3 and H.4, source geometry from Nucor W records already in the app.
Source geometry is declared and matched to the actual model, not promoted
from an elastic reference. F3 limited to noncompact flanges and compact web,
explicit continuous both-flange restraint or continuous twist restraint, and
explicit end twist restraint. It is a project declaration, not a physical
bracing strength/stiffness verification. With LTB restrained, local compression
flange limit is F3-1. F6 only compact flange and minor-axis yielding under
F6-1, min(plastic, 1.6 elastic). Native torsion beyond numerical zero withholds
both. FEA signs and rotation unchanged; no use of global component extrema or
manual demands as actual solved demand. Combined loading and code stability
remain separate. Exact major-axis F2/F3 declarations cannot conflict.

E.7 remains a loadable formula diagnostic, not supported actual tee geometry.
The linked benchmark group explicitly tags cases by F3/F6 check ID.

## CR08B — WT member adapter

WT7x34 E.7 source example: 20 ft pinned ends; 20 kip dead and 60 kip live,
120 kip factored axial compression. Source x-x and y-y centroidal axes
retain the published order (Ix is smaller than Iy for this WT;
do not sort or label them as qualified major/minor buckling). The native
frame receives A, Ix, Iy, J and actual E/G; formula E4 explicitly uses
source Cw and signed shear-center y0 plus all three declared effective
lengths. The frame does not provide warping restraint or warping FEA.
A separate WT family is permitted in US workbench custom sections only,
with explicit source axis basis, warping and shear-center reference; legacy
template and UK/EC validation remains unchanged. No W alias. Actual
nonaxial or tensile action withholds E4; overload and signed/rotated
compression tested. Source-declared lengths and material are not an
installed structure or Chapter C approval.

The actual F.3B, F.5 and E.7 source model examples are now internet-independent
static assets in the 3D workbench Examples selector. Each is marked test
only and carries exact current model/source bindings. The user can edit
and solve; stale bindings visibly withhold their old ratio.

## CR09 — Chapter C actual source diagnostic and open physics issue

AISC 360-22 C2.2b (0.002 alpha times actual gravity level), C2.3 (80%
stiffness and tau_b) and v16 Companion C.1A pp. C-2–C-6. The source
example's 20-ft columns W12x65 and 30-ft W18x40 moment beam are retained.
A separately labelled leaning column/tie proxy represents the source
diagram's unspecified sections; gravity already includes self-weight.
The nominal UDL is represented by 80 midpoint point loads and 4 beam/column
segments. No input is silently applied to arbitrary user models. The
loaded source diagnostic uses explicit reduced E, exact active action IDs,
source reference, actual factor row and signed +X level load; the first
order case cannot be called Chapter C verified. No proof of all notional
directions, distribution to every arbitrary multi-level model, E7, full
stability or actual brace restraint. Nominal design resistance is deliberately
withheld on these reduced-stiffness diagnostic models (nominal E and
analysis E must not be confused).

Independent source receipt: first-order drift ~0.17770 in vs 0.181 in
(1.823%); second-order drift ~0.28820 in vs 0.290 in (0.620%).
The strict actual displaced moment equilibrium FAILS (~0.00394 kN m vs
tolerance 0.001173 kN m) although algebraic tangent convergence passes.
Increasing column subdivisions 1/2/4/8 and beam subdivisions 2/4/8/16
does not close that residual. Mirroring the lateral load reverses the
dominant residual; increasing lateral magnitude increases it. The
notional-load vertical displacement lever contributes ~0.00252 kN m;
a smaller residual persists beyond it. This is evidence of a limitation
of the existing small-rotation geometric-stiffness model versus full
displaced dead-load equilibrium, not a proven complete root cause or
permission to relax the physical criterion. Source C1A required loads and
the bounded C2-1/C2-2 terms are visible, but whole Chapter C remains
NOT_EVALUATED and the failed physical equilibrium is retained.

## CR10A — continuous native H1 bound

The native PyNite 3.3.0 P-Delta beam segment moment is a rational function,
not a cubic interpolation. Use outward-rounded interval arithmetic for
the native axial and two moment functions on every covered one-sided
load interval. The closed form cancels common delta1 terms; actual native
cuts cross-check the interval. Adapt by splitting the governing leaf,
retain an upper bound across all leaves and actual concurrent lower
bound. Both axial signs and the H1 0.2 branch boundary are enclosed;
if the interval straddles unity, refine further (within bounded budget).
An invalid denominator, unsupported version, incomplete coverage,
or invalid input explicitly withholds enclosure. The old sampled result
remains; a new actually evaluated governing cut can prove failure.
No mathematical bound qualifies physical second-order accuracy, section
resistance or Chapter C. Physical equilibrium status carried separately.

Independent analytic witness: simply supported uniform load w and applied
end moment +0.2wL², actual maximum at 0.7L = 0.245wL². Deliberately
declared test resistance 0.2444wL²; former quarter max 0.24375wL²
(UR 0.99734) misses the interior failure. Actual native lower bound
1.002455 and upper 1.007380, and actual equilibrium passes. This is an
analytical test, not a published material capacity. Two actual nonzero-axial
biaxial P-Delta models with rotated section and load discontinuity compare
2,001 native cuts each against enclosure.

## CR10B — H3.1 isolated round HSS torsion

AISC 360-22 B4.2, H3-1/2a/2b and conservative source-note C. For the
project-declared A500 round HSS only, preserve distinct nominal wall
thickness and 0.93 design thickness (source precision allowance);
validate design area/inertias/J against circular annulus and separately
check the source nominal-wall mass. This resolves the previously inappropriate
mass-vs-design-area equality for legitimate nominal-weight A500 HSS; legacy
and other custom products retain their earlier gate, and no nominal weight
is reduced silently. Source geometry from owner-authorized CMCcomb interim
AISC v16-derived records (not the official complete database); material
product not qualified. Use actual unsplit physical member length and native
torsion envelope. Independent hand arithmetic and actual solver controls:
HSS6.625x0.280 20 ft yielding cap; HSS26x0.313 80 ft H3-2a and 120 ft H3-2b.
Explicit material and thickness source, actual signed reversal/overload,
stale/unphysical wall and combined demand refusal. H3.2 concurrent
combined interaction, rectangular HSS, non-HSS warping and physical
connections remain NOT_EVALUATED. No claim of published H3 worked example;
the loadable model is a source-geometry analytical witness.

### Named-case actual demand integrity

Preserve raw numerical screens and overloads, but an algebraically converged
case with failed physical equilibrium cannot supply an assessed UR. The
exported named-case diagnostic UR, exact clause trace and scoped heat
marker explicitly identify the failure; a balanced neighboring ULS is
independently evaluated, not rejected because of a different case. No
solver or equilibrium tolerance change. Actual paired model reproduces
unbalanced axial/biaxial case vs balanced axial-only case; test both below
and above unity raw diagnostic values.

## CR11 — H3.2 combined round HSS source-declared capacity receipt

Use the AISC 360-22 H3.2 threshold at actual torsion/Tc = 0.2. Above it,
H3-6 combines *concurrent* signed actions by magnitudes and appropriate
axial sign, maximum directional shear ratio, and exact H3.1 available
torsional strength. At/below it, H1 interaction and separate shear/
torsion screens are retained. The non-torsion available strengths
are explicit project-declared axial, flexural and directional shear
values with source/Chapter C reference; they are NOT independently
qualified AISC resistance and not inferred from FEA. No claim of full
combined HSS design or current direct analysis qualification.

Generic point check consumes an actual six-vector; the existing pinned
PyNite P-Delta interval recovery now evaluates shear polynomials and
constant one-sided torsion in addition to actual axial and rational
moments. Both torque branches, sign reversal, actual axial/biaxial
shear, a point torque jump and dense independent native cuts tested.
Physical failure withholds an assessed ratio but retains diagnostic
overload. The future other-agent shear-flexible solver must deliver
an equivalent independently proved concurrent-demand/continuous-bound
receipt; do not run or recreate the old solver as a surrogate.

The high/low source-geometry analytical cases are directly loadable
from Examples. They deliberately use declared TEST capacities, not
a published full-code member. The user owns the solver acceptance
through the separate branch stack; keep code evaluation decoupled.

### CR12 — bounded Chapter J connection limits (development candidate)
- AISC 360-22 J2.2b/J2-1/J2-4/Table J2.4/5 and J2-2: two actual equal, concentric, longitudinal effective weld lines, explicit US-customary dimensions, separate weld metal and base shear rupture. Independent Manual V16 J.1 LRFD/ASD printed capacities 206/137 kip and 395/264 kip.
- J3.7/J3.8 J3-1/J3-2/J3-3a/b: single explicit centred 3/4-in Group 120 bearing-type bolt with threads included and one shear plane; independent V16 J.3 printed available combined tensile strengths 25.5/17.0 kip. Actual signed concurrent solver actions at the declared face (not independent maxima); physical and algebraic equilibrium gates.
- Two loadable static native force-transport examples, exact member-end clause receipts and heat selector. Standard source calculation and limits only; full welded/bolted connection, bearing/tearout, block shear, contact/prying, slip and local plate/fatigue/detailing remain NOT_EVALUATED.

### CR13 — independent ACI bearing / anchor interaction (development candidate)
- ACI 318M-19 22.8.3.1/Table 22.8.3.2 and Table 21.2.1: square full-contact concentric loading, explicit independent concrete prism, actual largest similar 1:2 frustum from host edges and depth, enhancement capped at 2.0, factored resistance 0.65. No steel plate, grout, eccentric contact, foundation or soil design.
- ACI 17.8.1–17.8.3: individually enforce both ratios <=1; exempt combined interaction only if either <=0.2, otherwise sum <=1.2. Project-declared governing factored strengths for the same exact anchor group and shear direction, explicit source and complete applicable limit-state review; no independent capacity inference.
- Hand-calculation witnesses (not published design examples), actual native named support forces, exact nonseismic provenance, primary scope refusals. Isolated result cannot qualify the overall baseplate or anchorage. The separate source-declared anchor breakout/product screens remain independent.

### CR14 — bounded ACI isolated foundation / sleeper development
- Square isolated pad: ACI 13.2.6/13.2.7, 22.3, Table 22.5.5.1(c), Table 22.6.5.2, explicit Grade420 and cylinder strength; conservative size effect retained. Actual named ULS/SLS frame reaction, separate gross soil pressure and net strip actions, pad/pedestal weights. Six exact clause receipts; no eccentric contact, settlement, sliding/overturning, detailing or whole-footing approval.
- Uncoupled horizontal RC sleeper on two simply supported end pedestals, actual downward interface actions and explicit factored beam weight, existing simple-span action recovery only. Grade420 actual bottom steel; no stirrups scope, minimum beam steel and 9.6.3.1 guard. No ground/Winkler, coupled or lateral/torsional behavior, service deflection, bearing or detailing qualification. Hand-check source and actual native test, no published example claim.
