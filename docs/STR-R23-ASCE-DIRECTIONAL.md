# R23 - ASCE 7-22 source-bound static project directional actions

## Authority and scope

Owner-supplied compressed ASCE/SEI 7-22 main-volume PDF, SHA-256
`522d341d8ab21eb254c8af2d853910633233285eb3704933729e0aeefdc88eb0`.
The private source is not redistributed; implementation and evidence use only
clause references, paraphrased method and synthetic independent inputs.

Locators (PDF page numbers, 1-based): p69-70, Sections 2.3.1 and 2.3.6;
p183-185, Sections 12.4 and 12.5; p188, Section 12.8.4.2.
This bounded branch covers source-confirmed strength-level static primary
effects and 100/30 directional alternatives plus reviewed accidental
torsion at individually declared rigid/nonflexible diaphragm elevations.
It does not calculate hazard, site coefficients, diaphragm TIR or Ax from a
solver, ground motion, dynamic response, or project applicability.
It requires signed X+/X-/Z+/Z- primary effects, explicit geometry and
source-confirmed per-level action port membership. Actual accidental load
paths are checked as either a two-port opposed collinear-direction force
couple with the required net yaw or a single declared nodal yaw moment.
No other physical load paths are inferred. Each alternate direction and
yaw sign is retained separately; no cancellation by envelope is permitted.

Ordinary seismic effects may populate the ULS register following explicit
confirmation. Overstrength preview is separate and cannot be applied as
the ordinary global resistance stage. Capacity-limited directional
superposition is held. Primary cases must be explicit source-classified
manual signed actions; generated environmental or pipe cases with
unqualified simultaneous directional interaction are held rather than
silently bypassed. Service rows must have an explicit project source:
the existing service factors are never manufactured or changed.
A source receipt binds geometry, stiffness, loads, service factors,
case metadata and selected profile; stale receipts cannot excuse missing
service coverage. The ACI static-only scope excludes orthogonal seismic
rows; other codes and legacy solver defaults are unchanged.

## User path

3D Workbench > benchmark icon > ASCE directional rack reference. The
US project source panel shows the editable, explicitly synthetic scenario.
Preview signed strength alternatives and accidental-wrench witnesses;
confirm and apply ordinary ULS, or preview only the overstrength stage.
Solve; use the Clause Explorer's exact named combination, source input
links and signed support reaction row. Changing any action or source-bound
basis invalidates the receipt. The editable JSON is advanced input rather
than an implicit source default for actual projects.

## Validation contract

Synthetic four-column 4 x 6 m rack, 3 m elevation, independently authored
D/F/L gravity and signed wind, X and Z primary loads, eight separate Mta
cases. Hand equilibrium independently predicts each six-component
support resultant with reference-point transport; no test expectation is
taken from the production evaluator. Ax=1.5625 and 5% perpendicular plan
dimensions imply four signed 4.6875 kNm X-direction and 2.5 kNm Z-direction
torsion alternatives. Ordinary source preview has 96 seismic alternatives
and 13 existing basic strength rows. The three explicit service rows are
retained unchanged. 112 actual native named load-case reaction controls
x six signed quantities. The test also checks source replay, absence of
double factors, preview-only overstrength, missing source and case signs,
improper pure-couple paths, stale cases and incompatible service metadata.
A separate no-torsion branch and single-nodal-torque branch are exercised.
43 focused native and regression tests passed locally. Actual desktop
replay verifies the existing user benchmark, named result trace and
action-change refusal, with 96 orthogonal native worker result controls.
CI records evidence only for the exact checkout.

This is neither blanket ASCE/ACI compliance nor independent validation
of a real project's geotechnical, hazard, diaphragm, or drift design.
