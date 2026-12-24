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
