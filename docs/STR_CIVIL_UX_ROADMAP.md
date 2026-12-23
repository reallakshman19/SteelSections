# Civil engineering desktop workbench revamp
Owner approved 23 December 2026. Baseline audited main 89f4da70. Draft-only branch; no merge/deploy, release, engineering-default change or implicit new capacity. Phases run in order; check prior gates before next edits. Canonical models, solver kernels, signed concurrent actions, sources and explicit NOT_EVALUATED remain authoritative. Desktop only.

| Phase | Deliverable | Gate |
|---|---|---|
| S01 | Stage routing, compact canvas and inspector, load table wrapping and first-view run | 21 panels accessible; same model; actual desktop checks, legacy authoring and CI |
| S02 | Graphical point/interface load application; signed cases and wide register | exact i/j station, source and datum; undo; no fake line loads |
| S03 | Reviewed PipeComponentData source import | verify exact source convention, axes, units, origin; six concurrent components, sign and moment transport exactly once; missing/zero distinction |
| S04 | Unified joint topology and analytical DOF context | explicit releases/local axes, no inferred physical capacity |
| S05 | Existing weld/bolt group and baseplate graphical detail | checked geometry, candidate review, governing concurrent demand and missing criteria |
| S06 | Health and governing result register | selection, status and named combo; stale checks; no inferred curves |
| S07 | Geometry arrays/templates/assemblies | exact explicit ports, physical span and load custody |
| S08 | Selected foundation/sleeper diagram and inputs | explicit boundary/coverage; existing bearing and code-check limits |
| S09 | Section catalogue, project, studies and reports | source/eligibility, revisions, physical vs FE quantities |
| S10 | Integrated desktop gates and independent human reviewer handover | exact hosted checks/artifacts; report real limitations; write separate specification only for unqualified new methods |

## S01 implementation boundary
Six workflow stages route the existing single inspector controls; all 21 tools remain reachable. No model/solver authority is moved into the UI. Normal view wraps core toolbars; compact desktop exposes explicit scroll arrows, keyboard-focusable strips and leading Solve. Load ID is a separate wrapping line. The Single Support existing primary Run is moved to the top of inspector. Do not infer actual native browser zoom acceptance from equivalent CSS viewport size.

Acceptance requires real browser replay of each route, current model unchanged, actual load row/compact layout tests, prior three authoring journeys, native tests and hosted checks. Actual native Chrome zoom and human operator review remain separate if not directly verified.

## S02 implementation boundary
The existing canvas point-pick now opens a six-signed-component draft with explicit i/j station and physical/reference datum. A dimensioned i/j rail changes the draft with a trusted drag or keyboard, while exact typed station remains authoritative. A named-case preview enumerates supplied versus blank components and the existing offset transport without modifying the model, and shows a distinct moment indicator rather than implying a force for moment-only actions. The existing canonical create/edit/duplicate/delete and single undo transaction are unchanged. The selected member register filters named cases without hiding other analytical targets or altering actions, offers widened inspection and links the case to the saved force/moment cues. Model refresh and Escape clear an obsolete/cancelled draft preview. Physical source import is separate S03.
