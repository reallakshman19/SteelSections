# STR-PREVIEW-UI-01: code profile and projected input-load annotation correction

Base: 491cd38375e17422268a497a33cb1485f4b95b77 (approved preview).
Owner reported two UI problems: legacy-only header after the integrated US preview, and visually overlapping load arrows/labels at projected clusters.

## Root causes
- Header copy was static legacy-only text, while the 3D project badge printed a raw profile key. Single Support remains legacy/Eurocode screening; 3D Workbench exposes the bounded AISC 360-22 / ASCE 7-22 / ACI 318-19 preview.
- The spatial renderer independently drew a fixed-length arrow per point load, and selecting a member forced each attached load label visible. The label placement only clamped text to the viewport; it did not reserve screen rectangles across neighboring arrows and labels. The screenshot does not establish a true continuous UDL or source grouping.

## Corrective contracts
- Explicit code titles and per-workspace active code context, no profile selection, grade, solver or resistance changes.
- Deterministic screen-space cue/label packing. Selected load first, selected-member cues next, then the overview; visible count and exact raw load markers remain. Force direction and input moment convention preserved; no aggregated vector, no inferred UDL, no model change. Switching case, camera, model and tool recomputes visibility.
- Independent interactive input label rectangles are respected; clipped/overlapping labels are suppressed rather than moved far from source. Exact load register / selected entity remains authoritative.
- Cached shell version increased without changing WASM source or defaults.

## Verification
- Unit: dense 40-point clustering, selected-load priority, zoom-space separation, label nonoverlap, density cap, immutability and profile scope.
- Desktop: source-shaped 40 exact point actions on one member, two signed cases; before/after model equality, count/selection, disjoint rendered label rectangles, case-off and actual profile badge. The fixture reproduces the reported geometric crowding, not the unprovided owner's exact model.
- Hosted browser and native regressions must pass before any merge/deploy. The preview remains scoped, not full code qualification.

## Visual-replay correction
Initial 29a30b5 CI passed 6/6, including reported 18/40 cue groups and 8 nonoverlapping labels, but the screenshot was independently rejected: thick arrow clusters at both ends were still painted. The earlier test counted the group visibility attribute. SVG children with explicit visible styles override an ancestor's inherited visibility; a hidden group could still paint its explicit child shafts and heads. The fix uses display:none for a suppressed group and removes it when visible, including off-case/offscreen markers. No canonical records are removed. Strengthened browser acceptance counts actual nonempty rendered arrowhead boxes, confirms every suppressed group's descendant has zero geometry, checks the selected recovered arrowhead, case changes, camera and case-off (zero painted heads), and retains all prior immutability/label tests.
