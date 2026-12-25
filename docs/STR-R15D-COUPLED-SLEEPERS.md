# R15D — coupled frame / sleeper vertical foundation FEA

## Method and qualification boundary
Opt-in review-only. The native first-order 3D frame is condensed at the exact
declared seat DY DOFs (Schur complement). Physical Euler–Bernoulli sleeper
strip bending is assembled at station-aligned meshes; all linked sleepers are
solved simultaneously under compression-only tributary Winkler springs.
Vertical bilateral seat compatibility is explicit; other restraints remain
independent load paths, not lateral soil analysis. Each named combination
solves a fresh contact state; no combination of prior nonlinear answers.
No artificial stabilizing soil spring. A singular open/touchdown tangent or
unconverged contact returns HOLD. Refined meshes compare 6 quantities at a 2%
threshold. Model and mesh budgets are transparent. Actual source E, effective
EI, unit weight, modulus, direct loads and physical seat intent are required.
The ordinary frame result and #104 one-way component path remain separate rigid
references. Coupled native local member end forces are recovered, but no coupled continuous member envelopes, soil bearing resistance, lateral or
torsional soil response, anchored seat capacity or concrete code resistance
claimed. Current UXML and signed handovers explicitly label the rigid-reference
basis and keep the coupled receipt separately; no silent downstream reuse.

## Frozen tests and implementation queue
- [x] Analytic two-seat oracle: seven statically determinate/indeterminate
  contact controls plus two no-unique-equilibrium refusals. Non-additive
  combination falsifier, mirrored opening and touchdown.
- [x] Native vertical FE with effective EI, explicit station-aligned
  mesh convergence, signed force/moment residual, frame equilibrium and
  compatibility, exact current source review. No physical source inference.
- [x] Actual OpenSees 3.7.1 ENT and elasticBeamColumn: seven independent
  spring controls, 2 portal combinations, 4 spatial rack sleeper/case
  comparisons (2 linked sleepers, 4 seats, gravity + lateral action).
  Max absolute seat force and local member end force differences 1.852e-7 kN / kNm; max displacement difference
  9.223e-10 m. These are model/test agreement, not project design accuracy.
- [x] Benchmarks icon loads both authorable synthetic models; distinct
  source/seat review, native WASM solve, signed pressure/settlement SVG,
  downloadable exact receipt, stale soil input and re-review. Desktop local
  Chromium, no page errors; rigid reference unchanged.
- [x] UXML and signed steel/civil CSV distinction; valid original values
  retained but tagged DIAGNOSTIC_ONLY_RIGID_REFERENCE_COUPLED_STUDY.
- [ ] Exact integrated hosted native/browser/external CI and evidence receipt.
- [ ] Owner approval before merge/preview deployment.
- [ ] Project-specific geotechnical inputs, physically verified bearing-only
  or tension-capable seat, lateral soil and coupled resistance qualification.

OpenSees source command semantics:
https://opensees.berkeley.edu/OpenSees/manuals/usermanual/169.htm
https://opensees.github.io/OpenSeesDocumentation/user/manual/model/elements/elasticBeamColumn.html
https://opensees.github.io/OpenSeesDocumentation/user/manual/model/mp_constraint/equalDOF.html

## Final qualification falsifiers
The frozen STR05 bundle test requires numeric static-cache version syntax. The
integrated draft used a descriptive suffix; restore v112-str112 and enforce
that same existing contract in the cheap static build. No test relaxed.
A global mesh norm can mask light-seat force reversal. For coarse (100,-0.5)
and fine (100,+0.5) kN the global difference is 1%, yet the light seat changes
from tension to compression. Added independent per-seat direction and relative
change checks with explicit 0.001 kN reporting deadband (not capacity). Sign
classification changes or >2% seat-local change outside deadband request
refinement; both values remain visible and any coarse or fine tension is
flagged. Actual native spatial rack and portal still converge.

## Cross-platform conditioning correction
A Linux hosted OpenSees replay intermittently refused the spatial rack while
the identical case passed Windows and WASM; the previous assembled nodal
beam stiffness has severe fine-mesh cancellation between rigid translation
and bending terms. Replace only the numerical coordinates with exact rigid
translation, initial slope and element-relative end displacement/slope
increments. The element bending energy becomes a direct 2x2 block per
interval. Soil and frame seat terms are transformed by the exact displacement
mapping; compression law and final rank/equilibrium tolerances are unchanged.
Verify inverse-transpose physical nodal residual and independent force/moment
balance. Native mathematical energy congruence, two rigid modes and actual
OpenSees portal/rack comparisons pass; local worst member end difference
9.984e-13 kN/kNm after conditioning (previous 1.852e-7). No artificial soil
stiffness. Static build preflight remains strict; its synthetic bundle case
now supplies its required numeric service worker identity, plus a negative
cache-name falsifier.
