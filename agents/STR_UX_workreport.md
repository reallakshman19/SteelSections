# STR-UX desktop SVG-first corrective development

**Owner scope:** 22 Dec 2026, approval 17:17 Muscat. Desktop only; retain 3D SVG, no server, no solver defaults, no merge/deploy. Exact merged base `4dccecbf134876459b6f55ece59e1b54df9b1dc5` (163 previously reviewed files unchanged and six original workbook additions retained). Prior CI 51063359166: 1,233 tests and 13 subtests.

## Work queue
- [ ] P0-A: preserve signed operating/friction/lateral/hydro/seismic and per-target eccentricities; exact zero offset, eccentric T-post, preview parity and invalid geometry; explicit transactional edit.
- [ ] P0-B: explicit physical template identities; legacy wire IDs and stored canonical models non-destructively retained; JS/Python topology controls.
- [ ] P0-C: left-only model actions, middle camera pan, right context safety, dual-view selection/slice, no mutation on navigation.
- [ ] P0-D: actual desktop packaged baseline and corrected replay; signed native/control evidence; unchanged models untouched.
- [ ] P1-A: catalogue/IndexedDB initialization independent of solver, qualified options only, preserve stored values and visible reference/override; no automatic E/resistance change.
- [ ] P1-B: distinct single-support and array/3D active modes, one canvas and inspector; structured actual resistance/coverage tables, no legacy result leak into workbench; raw audit JSON optional.
- [ ] P2: focused contextual actions and entity inspector/graphical input; retain batched SVG performance and actual plate data, no fake design fields or inferred qualification.
- [ ] P3: integrated exact-head desktop and engineering replay, full native/hosted regression, source/evidence custody; separate merge and deployment approval.

## Independent audit reconciliation (baseline)
Source-level unmodified JavaScript preview and handler reproductions at base: 45 kN hydrotest and 4 kN seismic omitted on eccentric edit; explicit offset 0 becomes 0.5; symmetric T-Post eccentricity applied to both rows; eccentric T-Post 35 kN on right appears as two 17.5 kN loads; Goalpost brace 1.2 m is visually clamped to 1.125 m, while solver strict upper bound is 0.9 m. Same Cantilever/L-Type labels refer to different physical topologies; pointer events permit right/middle click actions. Review confirmed legacy catalog/IDB startup coupling, workbench saved list already independent, and plate Canvas already shows actual numerical samples. No reason for entire renderer/solver replacement.

## P0 host integration guard (in progress)
Model snapshot preserves blank/invalid numeric inputs instead of substituting zero, reports malformed/non-object settings/design and schedule rather than synthesizing defaults; graphical transaction cannot overwrite malformed JSON. Pending SVG weld edit is retained in host draft memory and must be applied/discarded before solve, optimization, transfer or opening another case. Stale preview receives no previous diagram and historical exports have explicit button labels. Existing canonical successful inputs, settings and numerical results unchanged. Dedicated browser and regression checks pending integration.
