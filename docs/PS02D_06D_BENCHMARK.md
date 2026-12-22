# PS02D–PS06D development benchmark, 20 Dec 2026

Scope: screening calculations, not an AFC design or substitute for a licensed code design. All software defaults remain unchanged. User requires actual `main/Emperical` workbook validation before suggesting independent review.

## Development
* PS02D: coupled lateral-displacement/twist eigenproblem with independently specified start/end lateral, slope, twist and warping restraints; signed major moments and axial forces across each physical beam span. 16 fork mode cases, 4 independent polynomial Ritz cases, 5 load-height contrasts, 12 sectorial cases and 5 actual frame topologies. Only doubly symmetric UC/UB; no global warping/initial imperfection or BS resistance credit.
* PS03D: nonlinear one-way plate contact with unilateral compression and individually tension-only anchor springs. 12 combined force–moment equilibria, 1 prying comparison, 24 historical HST3 cone/splitting geometries, 4 shear-edge/pryout cases and 1 integrated installation falsifier. 15 mm plate under 40 kN uplift gives ~47.3 kN anchor tension and ~7.3 kN toe compression; 50 mm tends to 40 kN. Both rigid and flexible demands retained. True 2D plate action, general prying and assessed combined concrete interaction remain open.
* PS04D: RC section strain compatibility and straight starter-bar development, actual bar layout, grouped overlapping critical punching contour integration and signed water/dead factors. 20 development, 12 section, 10 grouped punching, 6 groundwater cases. Simplified conservative linear biaxial screen, not full arbitrary reinforcement or detailed anchorage qualification.
* PS05D: 10 native PyNite/independent stiffness deck comparisons (80 combinations; 672 reactions, 2928 translations/rotations, 5568 member end actions); max abs reaction/end 1.182e-9 kN/kNm. New normalized action comparator checks actual native export and seven deliberately corrupted exports (sign, omitted, extra, repeated, non-finite, wrong unit, wrong end). STAAD.Pro executable not available; zero licensed runs; do not label native export STAAD.
* PS06D: 702/702 final native pytest; pinned Pages local build and 19 actual Chromium journeys; 17 exports, 39348 numerical fields with 0 tolerance failures and 2 categorical differences (1e-7 relative/absolute). Five workbook models all checked signed browser reactions. Close-spaced strip produced five overlap states; 676.46 mm straight development requirement is correctly flagged against 350 mm footing length. Development replay only. Independent reviewer not dispatched. Public Pages deployment and merge not authorized.

## Owner workbook replay
All five original BIFF .xls blobs from repository main/Emperical copied and SHA-256 recorded. Workbook formula/cached data, read-only LibreOffice conversion, native results, reaction/force records and exact inputs in evidence archive. Workbook input loads unfactored and explicit gravity 1000/102 m/s²; S275 for illustrative current UR only, historical capacities not equivalent. 15/15 comparable workbook actions within 10% (worst 0.04565%); all 60 signed force/moment equilibrium components across operating/hydro agree within 2.55e-11 kN/kNm. See tests/empirical_replay.py (xlrd required for standalone run).

| Typology | Published worksheet action | Native action | Interpretation |
|---|---:|---:|---|
| Cantilever strong root moment kNm | 1.074020 | 1.073529 | Mass difference |
| Cantilever weak root moment kNm | 0.500000 | 0.500000 | Match |
| L-Type post major moment kNm | 10.428186 | 10.428186 | Match |
| L-Type post minor moment kNm | 10.000000 | 10.000000 | Match; 1.5 kNm omitted post torsion |
| T-Post post major moment kNm | 10.428186 | 10.400000 | Opposite arm self-weight |
| Goalpost beam major kNm | 5.090196 | 1.629496 | Simplified worksheet vs fixed rigid-joint frame |
| Inverted Goalpost beam major kNm | 5.090196 | 2.315044 | Distinct frame orientation, simplified legacy calculation |

Angle legacy Ixx=Iyy=178 cm⁴ vs principal catalog 280/73 cm⁴. Legacy diagonal-inertia diagnostic (not production property override) gives vertical 0.9642 vs 0.9473 mm and lateral 0.45675 vs 0.45675 mm; production principal-aligned 0.61275/1.11371 mm. Exact geometric leg orientation requires explicit angle section axes including coupling, weld and anchorage orientation. Legacy beam weight deflection approximation differs from uniform load integral. The L/T sheet uses inconsistent inertias vs catalog (e.g. UC203x46 4035/1539 vs 4570/1550 cm⁴); T legacy weight represents single arm. Goalpost and Trapeze sheets use simple beam load split plus additive post moments; R1/R2 denote operating/hydro left reaction, not left/right operating. Both reproduce exactly when evaluated using sheet assumptions. Legacy Q30 (L/T) references P27, and Q31 (portal/trapeze) references P28; duplicated case flags may conceal a failing alternate orientation. Worksheet URs cannot serve as a same-basis BS5950 acceptance oracle.

## Status and next work
Independent review remains deferred until workbook equivalence is resolved and quantified. Retain rigid and hinged models as explicit engineering options only if independently verified; no forced calibration to workbook errors. Next: (1) reproduce all remaining worksheet formula outputs and actual reference assumptions, (2) explicit principal orientation/axis transformations, (3) portal joint idealization and signed overhead anchors, (4) remaining connection/RC qualification and real browser replay, (5) actual STAAD cross-check and IR readiness recommendation. No licensed STAAD or independent review claimed.

Browser categorical differences: both are the same unconsequential tied T-Post unloaded-arm governing-combination label (and duplicate report text), not a changed physical UR; native Operating 0.0007730378591729216 and Hydro 0.0007730378591731165; difference 1.95e-16. Retained raw output; no engineering-tolerance relaxation or default change.
