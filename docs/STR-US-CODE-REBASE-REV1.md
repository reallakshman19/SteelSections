# SteelSections US code rebase
Pinned current main `e0cef022dad5121dc26cee51acf2c7bbd58a6463` (merged cumulative civil workflow PR #29); older #23 remains part of baseline. Existing static desktop SVG and PyNite FE mechanics retained, not replaced. Workbench profile is opt-in with no default or public deployment change.

## MCDA
Criteria: engineering non-blending/correctness (40%), reuse of validated mechanics (25%), desktop UX continuity (20%), maintainability (15%); score 1–5.
- Distinct versioned code adapters + shared geometry/analysis/combination receipts: 5/5/5/5 = 5.00 (recommended).
- Parallel app fork: 4/3/2/2 = 3.05; duplicated fixes and divergence.
- Rename existing BS/EC equations: 1/4/4/1 = 2.50; invalid resistance and load equivalence.
- Rewrite full solver and UI: 3/1/1/3 = 2.10; needless recertification.
No existing code check is silently treated as AISC, ASCE or ACI.

## Edition selection and source custody
Development profile aligns with model-code 2024 IBC references (AISC 360-22, ASCE 7-22, ACI 318-19). Actual project jurisdiction/adoption and supplements must be declared. ACI 318-25 is published but distinct; no silent edition migration. LRFD first for combined steel/RC workbench; separate ASD diagnostic controls, no ASD combinations inferred. Existing BS/EC code paths untouched, prior reserved AISC360_ACI318_GULF stays reserved. Source links:
- https://www.aisc.org/aisc/publications/current-standards/ (360-22)
- https://www.asce.org/publications-and-news/codes-and-standards/asce-sei-7-22/ (7-22)
- https://www.concrete.org/store/productdetail.aspx?ItemID=318U19&Language=English&Units=US_and_METRIC (318-19)
- https://www.concrete.org/topicsinconcrete/318buildingcodeportal.aspx (318-25 distinct)
- https://shop.iccsafe.org/part-1-an-overview-of-the-structural-changes-to-the-2024-ibc-recording.html (referenced editions)
- https://codes-conv.iccsafe.org/content/CM2021P1 (2024 IBC references 318-19)
- https://www.aisc.org/aisc/publications/steel-construction-manual/shapes-database-v160/ (official source database; current page shows paid nonmember access, no authorized file identified)
- https://www.aisc.org/globalassets/aisc/university-programs/teaching-aids/first-semester-design-examples---v16.0.pdf (public design examples; limited numerical witness records D.1,D.2,D.3,D.6; no source PDF copied)

**Observed root cause:** legacy materials catalog and schema reserve AISC360_ACI318_GULF but the solver explicitly rejects it. Simply enabling that ID would also expose legacy BS default combinations and non-EC concrete/sleeper branches. New code ID uses separate profile guard, explicit project-reviewed ULS and SLS combinations and section/material basis, unsupported family NOT_EVALUATED. Current actual numerical calculations do not certify ASCE load completeness; the AISC D2 helper is bounded to tension yielding/net rupture with explicit reviewed net area and shear lag. No generic AISC shape or ASTM identity inferred from BS/EN properties.

## Work queue
US-00 source/baseline & decision; US-01 explicit edition + safe load transport + signed frame checks with no legacy resistance fallback; US-02 verified member checks, AISC DB; US-03 source-qualified ASCE load combinations and hazard/load classification; US-04 AISC J/baseplate plus ACI 318 Ch17 anchor failure modes (concrete/steel, edge and interaction); US-05 reinforced footing, pedestal, sleepers (ACI 318 flexure/shear/punching/details plus separated geotechnical basis); US-06 integrated UX and graphical overlay (see STR-UR-OVERLAY-REV1); US-07 independent review on actual reference and browser results. Unresolved standards text and source licensing must be filled by authorized copies; no payment or unofficial reproduction. No engineering acceptance solely because tests pass.

### Current bounded implementation
- Workbench `AISC360_ASCE7_ACI318` explicitly requires AISC 360-22 / ASCE 7-22 / ACI 318-19, project jurisdiction, reference, LRFD ULS and separate SLS rows, and all actual action cases mapped in each group; old automatic BS combinations cannot be used.
- Shared mechanics preserved; unqualified foundations, sleepers, baseplates and internal connection resistance held with no BS fallback. AISC D2/D3 opt-in only for pure tensile cases with explicit source and grade/physical-section binding (gross area agrees within source rounding with modelled geometry; known elastic proxy held). Combined cases do not receive fake capacity. Full project status NOT_EVALUATED unless known FAIL. 
- Loadable AISC D1,D2,D3,D6 sources with LRFD/ASD inputs and reported numerical comparison; current input altered clears source comparison. Numerical controls only, not product catalogue. Benchmark records include source and explicit units.
- Full US compliance still requires source-verified instructions, independent exact comparisons, and engineering review. Preserve US scope and legacy regression while growing the workbench incrementally.
