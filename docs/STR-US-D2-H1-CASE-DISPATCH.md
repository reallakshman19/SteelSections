# US D2/H1 cross-combination dispatch correction

Pinned predecessor: 46910962006e1d6939da4d821cb250f6a4f7fe36 (#50).
Method: existing native second-order 3D beam FEA for actions; bounded D2/D3 code-formula review and H1 project-declared sampled review. Neither check represents complete AISC compliance.

## Defect and falsifier
The dispatcher returned early whenever an H1 dictionary existed for a member. This discarded D2 results for all combinations, including a disjoint pure-tension case if H1 covered only compression. Empty or stale H1 records also suppressed valid D2 checks.

Loadable fixture: `tests/fixtures/us-d2-h1-case-dispatch.json`. The 2 m axial cantilever has independent ULS-C -90 kN and ULS-T +160 kN actions. Test-only capacities are deliberately declared, not a verified US product. Gross area 3200 mm²; net area 400 mm², U=1, Fu=450 MPa give 0.75 × 450 × 400/1000 = 135 kN. H1 compression strength 1000 kN, H1-1b 90/(2×1000)=0.045. Pure D2 tension 160/135 = 1.185185... FAIL.

Actual PyNite 3.3.0 P-Delta execution: predecessor dispatcher replayed against identical solved actions gave REVIEW, UR 0.04499999915; corrected dispatcher FAIL, UR 1.18518511471. Signed fixed-node reactions +90 and -160 kN; all ULS and service balances pass. Existing code-qualification boundary remains.

## Correction
- Evaluate each applicable method independently by exact combination. Preserve both complete method receipts; no additive utilization or substituted resistance.
- Retain all demonstrated failures. Report maximum observed scoped ratio, not a complete envelope. Missing/invalid/stale bindings do not suppress valid independent results.
- Where both methods evaluate a pure-tension case, flag different tensile strengths or outcomes. Do not mistake the legitimate H1-1b half-ratio for a conflict.
- Named heat-map family uses its actual field, source and lower-bound metadata. Same-case conflicts surface as warnings; known failures are still visible.
- No normative clause expansion, factor change, code edition change, solver default, merge or deploy.

## Validation
Two actual native tests verify both failure directions, empty/stale records, both method receipts, same-case conflict and legitimate H1-1b ratio differences. Existing desktop replay imports the fixture and binds H1 through the actual UI, solves, checks signed reactions and D2 heat map, and saves the result and screenshot. Exact hosted results pending.
