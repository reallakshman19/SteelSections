# STR-R9 — explicitly adjudicate interface load transfer

Root cause: the source's action_reference: interface and eccentricity
are an undeformed wrench-transport convention, not a material rotation law.
Pipe shoes and equipment saddles do not establish whether the resultant
rotates with the supporting section or is delivered as a fixed target
wrench. Neither is automatically physically qualified.

The review-only spatial hinge/pin methods and preflight now expose a global
hypothesis and optional per-load overrides. The legacy rotating-arm
hypothesis is retained, explicitly named not source-verified. A fixed global
wrench translates the original arm × force to a constant spatial couple
at the target; it does not double count the force. No source model or
production solver default changes; no design qualification or utilization.

Independent Cartesian per-load, per-case moment transport was compared
to the new API on two source-derived frames, eight combinations, three
subdivisions: 24 exact initial stability comparisons (plus legacy diagnostic
and independent transformed-model executions). A small actual finite
3D fixture compares both hypotheses against the independently transformed
target load, with signed reactions and displacement, and tests mixed IDs.

Actual original ULS fixed-hypothesis subdivision-1 solutions, frame-only:

| Case | Max mesh-node displacement (mm) | Equilibrium | Status |
|---|---:|---|---|
| T1 U1 | 62.20250 | PASS | REVIEW_ONLY |
| T1 U2 | 52.01318 | PASS | REVIEW_ONLY |
| T3 U1 | 3.90051 | PASS | REVIEW_ONLY |
| T3 U2 | 8.79270 | PASS | REVIEW_ONLY |

The same source models under the rotating-arm hypothesis had all four
ULS trials withheld in PR #96. No actual source load was altered or tuned.
These alternative results are not evidence that the fixed hypothesis is
correct for a real plant. Geometric source model, combinations, restraints
and loads remain unchanged. Foundations were explicitly excluded as in
PR #96. Further mesh/native and independent external comparisons are
recorded separately, with a hold if unsupported or discrepant.

T1 global Z aligned universal releases permit bounded OpenSees global-MPC
small-motion sensitivity only, not exact finite noncommuting pin kinematics.
T3 oblique universal pin cannot be mapped by that oracle and remains
NOT_EVALUATED; no rigidification or deleted brace to obtain a pass.
