# R16 foundation resistance — bounded adoption

## Method and limits
First-order vertical coupled FEA stays unchanged. Project bearing/settlement
and friction limits are an optional *resistance screen*, applied only to an
exact converged named case. The resistance basis SHA covers geometry,
stiffness, actions and load factors, coupled inputs and code profile;
canonical numeric serialization preserves identity across browser JSON.
Actual load/soil/geometry edits invalidate the review instead of silently
reusing old capacities. Actual signed concurrent seat tension is recovered
from the current coarse/fine meshes; use the greater tensile demand, hold
mesh-sensitive direction and keep the 1 N reporting deadband. Source limits,
load levels and connection/load path confirmation are explicit.

- Bearing: use maximum coarse/fine compressive nodal pressure, not average;
  gross allowable/factored limit or explicit net offset for removed
  overburden. The user must confirm gravity/groundwater/surcharge basis.
  No implied bearing capacity from Winkler k, no continuum pressure polygon.
- Settlement: maximum downward node mm for SLS versus a declared project
  criterion. Uplift stays separate and no soil settlement model beyond
  the reviewed Winkler response is implied.
- Sliding: concurrent vector magnitude sqrt(Fx²+Fz²), period/case-specific
  independently sourced ground-plane actions for sleepers; no reassignment
  of frame lateral restraints. Resistance = mu x minimum coarse/fine
  compression / FS (service) or phi x mu x minimum compression (strength).
  No passive, cohesion, torsion, local slip or unmodeled overturning credit.
  Trench comparison uses the actual shell resultant transported to the base
  centroid under user-declared reference-anchor replacement scope. Single
  shell mesh remains review-only; refine separately.
- Seat anchors: sources provide factored group tension resistance, or the
  explicitly qualified existing ESR2691 two-anchor FH II 12 S M8 concentric
  cracked-concrete diagnostic at actual centreline seat geometry. Correct
  fixed phi 0.65 and exact nonseismic provenance required (ASCE named case or
  explicit classifications). Concrete breakout and steel only; pullout,
  splitting, interaction and installed verification remain NOT_EVALUATED.
  A numerical exceedance is reported as FAIL in scoped overall result;
  otherwise REVIEW or incomplete, never whole project approval.

Owner ACI 318M-19 protected source checksum
306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e,
PDF page 196, printed page 194, clause 13.2.6.1: foundation proportioning is
subject to general building-code bearing, sliding and overturning provisions.
No universal soil strength is supplied by ACI. The existing pinned ICC-ES
ESR-2691 figure 5 source and source-specific steel row remain separately
bounded; SI errata availability is held. No copyrighted document distributed.

## Validation
1. Independent arithmetic: N = 90 kN, mu=.4, FS=1.5: 24 kN service
   friction cap for H=(18,24); UR 1.25. Gross 70 minus net offset 10
   kPa vs 50 -> UR 1.2. SLS settlement 4 mm vs 2 -> UR 2.0. Factored
   and service factors cannot mix, torsion and unreviewed transfer held.
2. Exact native two-seat portal with D downward 10 kN and opposite 7 kN
   uplift: actual grounded reaction =3 kN service, 4.05 kN strength.
   Both 64/128 mesh comparisons independently executed in OpenSees 3.7.1.
   Fine seat tension 0.268797/0.362876 kN; conservative strength coarse
   tension 0.363896 kN. Synthetic factored 0.2 kN group limit UR 1.819482
   FAIL. Gross 15.577222 kPa vs 12 service UR 1.298102 FAIL, 25 kPa
   strength UR .841170 REVIEW; downward service 15.577222 mm vs 15
   UR 1.038481 FAIL; friction UR .883883 service / .949765 strength REVIEW.
   These are intentionally artificial limits for falsifiers, not project
   allowable or anchor capacities.
3. Source-specific static product group geometry hand calculation, actual
   source-bound fixed phi, explicit unknown failure modes. Current actual
   resistance scope must never attribute another member's seat or unfactored
   forces to the anchor.
4. Actual desktop: benchmark library load, native WASM solve, known
   bearing and anchor FAIL, separate sliding REVIEW, explicit capacity
   change improves bearing numerical ratio without changing FEA, load edit
   produces stale resistance hold. Integer/float browser JSON identity
   mismatch was repaired with the shared canonical numeric normalizer;
   same physical values now bind exactly without weakening stale guard.
5. Native shell asymmetric control: applied horizontal 60 kN, compressive
   contact 119 kN, independent service friction 31.733333 kN at mu=.4/FS1.5
   -> UR 1.890756 FAIL. Actual shell input/mesh/pressure revision receipt
   must match exact source binding; explicit re-bind before assessing new
   inputs. Source values synthetic only; no project design qualification.

- [x] Native ground/anchor, actual uplift and stale hash checks
- [x] Actual OpenSees coarse/fine independent resistance comparisons
- [x] Actual desktop source binding and edit journeys
- [ ] Integrated trench panel, combined RC and exact hosted regression
- [ ] Owner review before merge or deployment
- [ ] Full site-specific geotechnical, local slip/friction/overturning,
  installed anchor and combined concrete code checks requiring independent
  project source and actual holdout evidence.

## Integrated additional witnesses
Actual converged ACI source diagnostic at uplift SC seat, actual sleeper
near edge 60 mm / remote transverse edge 150 mm with explicit centred
100 mm pair: coarse/fine max tension 0.363209 kN, concrete breakout
governing 13.512811 kN, UR 0.026879 REVIEW_INCOMPLETE. Pullout and combined
load remain held; tests reject seismic classification or forged phi.
Actual Chrome opens the distinct ACI source benchmark and exposes the held
pullout row. Service and strength trench source review benchmarks run
simultaneously with optional combined directional ACI P-M, actual load
revision invalidates only resistance, explicit rebind updates net sliding
demand 60 to 50 kN without changing steel-frame mechanics.

Reconfirmed existing rigid-pad simultaneous biaxial clipped contact against
a separately derived closed-form oracle (2 m square, 100 kN, two equal
29 kNm pressure first moments). Each axis separately suggests positive
minimum 3.25 kPa, simultaneous uncut affine minimum -18.5 kPa. Actual
compression-only analytic q=24 max(0,1+x+z) gives peak 72 kPa and contact
area 3.5 m²; mirror cases and full-contact control preserve signed balance.
This confirms existing rigid contact method only, not new pad coupling or
Meyerhof equivalent area as pressure. Explicit simultaneous 30/30 kN
sliding demand exceeds 40 kN resistance (UR 1.060660), no component-only pass.

## Integrated final local acceptance
Native integrated R16 foundation/Coupled R15D/combined and legacy shell/static
checks passed, including strict separate ACI metric 55 MPa branch in both
pure and combined section methods. Actual final coupled browser includes the
loadable ACI product anchor case; current shell bearing/sliding service and
strength plus ACI directional P-M, stale geometry/source rebind, original
pure ACI shell and analytic wall-strip browser journeys passed zero errors.
Local engine prewarm timeout in one concurrent browser was resolved by serial
replay of the same test without changing timeout or acceptance. Hosted exact
gates pending. New benchmark menu preserves the former fixed shell default.
