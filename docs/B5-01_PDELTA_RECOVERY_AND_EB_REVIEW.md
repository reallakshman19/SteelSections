# B5-01: P-Delta displacement recovery and independent equilibrium

## Qualification reference and unchanged criteria

Bentley STAAD.Pro legacy verification example:
[reference](https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v19/en/GUID-4E631D44-D7D9-497E-85C5-ABFA4E11CF76.html).
The original model was entered and solved via the deployed Workbench UI: W8x18, 25 ft, 30 kip compression, 0.09 kip transverse force, E = 29,000 ksi, major-axis I = 61.9 in⁴. Numerical limits remain 1% on displacement and 0.5% on base bending moment against the published reference, plus the original independent signed physical equilibrium check. This is a legacy benchmark, not modern AISC direct-analysis qualification. The original model and all imported catalogue rows remain private. The regression independently constructs a synthetic public-reference column from the existing repository test template and published reference data. It estimates axial area from the published nominal mass and density; minor-axis and torsional properties are illustrative and not qualified.

## Root cause and correction

The main baseline at 491cd38375e17422268a497a33cb1485f4b95b77 solved a nodal X displacement of 28.923557990 mm under P-Delta. The reported member-end recovery was 36.17561185 mm, inconsistent with the same solved node. PyNite 3.3.0's default force-integrated segment recovery is linear; requesting its alternate P-Delta recovery returned 20.64762355 mm, also inconsistent. The new recovery uses the actual finite-element displacement and rotation DOFs and the reference-frame Hermite interpolation with a linear axial field. Endpoints are evaluated directly from the solved nodes; interior stationary points are from the discrete kinematic field. Released-member continuous fields are withheld: separately condensed elastic/geometric terms do not establish a verified physical released-end rotation. Interior load particular solutions are not qualified in this field; mesh review remains necessary, and the result explorer reports REVIEW rather than a continuous-deflection pass. Linear recovery is unchanged.

A second issue is independent physical moment equilibrium. The existing small-rotation P-Delta formulation uses an elastic geometric axial force of 133.472903701 kN in compression rather than the actual end resultant of 133.446648457 kN. Approximately 0.000759395 kNm comes from that difference acting on lateral translation and approximately 0.000600077 kNm from the shortened lateral-load lever. The total explains the observed 0.001359299875 kNm moment residual within 2e-7 kNm (algebraic convergence contribution). The unchanged physical tolerance is 3.050590384e-7 kNm. It is not legitimate to adjust reactions, relax the tolerance or label a small-rotation solution physically balanced when this independent check fails. This candidate deliberately retains FAIL for the production P-Delta method; it does not replace or change the default production solver.

For an explicit independent comparison, the existing objective XY corotational candidate now offers a pure Euler–Bernoulli path without a guessed shear area. Its equilibrium is evaluated in the deformed geometry. It is a bounded planar review method, not a production spatial solver, code check, STAAD export, or authorization to change defaults. Spatial corotational/modal subdivision options are limited to their actual implemented ceiling of 8; the XY comparison retains 16.

## Local numerical results

| Observable | Bentley | Original linear | Original P-Delta | Corrected legacy P-Delta | Explicit EB, 16 elements |
|---|---:|---:|---:|---:|---:|
| Tip X (mm) | 29.092652 | 11.461200 | 28.923558 | 28.923558 | 29.051123 |
| Base Mz (kNm magnitude) | 6.932749 | 3.050590 | 6.911101 | 6.911101 | 6.926738 |
| Independent physical equilibrium | required | PASS | FAIL | FAIL | PASS |
| Resultant displacement peak (mm) | — | — | 36.206640 | 28.962371 | — |

EB 4/8/16 elements: X 28.522672 / 28.943124 / 29.051123 mm, Mz 6.856220 / 6.912327 / 6.926738 kNm. At 16, displacement difference -0.14275%, moment -0.08670%, force residual 1.13e-10 kN and moment residual 8.88e-16 kNm. At 8 to 16, tip displacement changes 0.37176%. All three equilibrium checks pass; 4 elements does not meet the published numerical tolerances. No tolerance was adjusted. The independent synthetic public model separately reproduces the failure class: legacy X 28.923492 mm, Mz 6.911087 kNm, independent moment residual 0.0013489475 kNm (FAIL); explicit EB/16 X 29.051277 mm, Mz 6.926764 kNm, physical moment residual 2.66e-15 kNm (PASS).

The industrial T3 prototype previously compared a force-integrated linear global interior peak to a different P-Delta recovered peak. The corrected regression compares the same solved S2/T11 node: 2.084034307 mm linear versus 2.101244879 mm P-Delta. It also requires explicit released-member coverage and checks the peak norm and nodal bound. It does not assume unlike fields must share a monotonic ordering. The independent analytical cantilever P-Delta regression remains unchanged.

## Verification gates

Focused recovery, displacement, equilibrium and existing PyNite tests plus the full repository test suite are required. The actual rendered Workbench browser replay imports the independently constructed synthetic public benchmark, solves legacy P-Delta offline, opens the reported peak, verifies the retained FAIL and deflection REVIEW, selects explicit EB/16, downloads the result, compares reference values, checks the spatial subdivision ceiling and confirms the model and production method are unchanged. The historical live manual benchmark is not a manual run of this candidate. Browser replay is automated through actual application controls, not direct solver calls. Hosted receipts and exact candidate build must be checked before release; no merge or deployment is authorized by this report.
