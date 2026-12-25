# B5-07 — integrate verified preview and independent benchmark stack

## Reviewed inputs
- Preview #91: 02c9a8306c49eecc206eb3388c868a19eea0708d (seven exact main-target hosted workflows).
- Independent benchmark #93: 92b5962d7d3cf3018645be998b9a41950672226f (nine exact hosted workflows).
- Common ancestor: #70 726b360f3cd3644ad12b89a9868ef80b3e9540cc.
- Owner-supplied B5-06 qualification pack SHA-256 28ffaae56ab06048cb23d25265d8a75b11984a8b45a44814a6ef323be36586e2: 92 top-level manifest entries verified, original six archive hashes and 136 nested manifest receipts checked (includes overlapping nested lists). 22 published numeric matches, 3 independent diagnostics and 1 expected physical failure retained. All 360 licensed STAAD comparison rows NOT_RUN. Owner/private original files are not committed.

## Root cause and adaptation
18 actual three-way file conflicts. #90 independently introduced a second metadata.uniform_member_loads input route for a specific full-span global-Y benchmark. #91 already has canonical member_line_loads (full/partial/trapezoid, signed local/global, split-aware and native PyNite/STAAD routes). Retain the single canonical record, migrate the public W18x50 source fixture without changing actual load vectors or source expectation; reject obsolete metadata input (including dual input) rather than apply two writers. Store source provenance separately, regenerate the migrated fixture binding and SHA; historical actual UI hashes/metric targets remain unchanged. No default change.

Preserve #91 A1 physical-span limits, exact BMD/SFD, mixed rack/line-load/connection and UXML contracts. Integrate #73/#78/#80 review-only finite-rotation methods, #81/#86/#90/#92 edition-isolated W-section diagnostics, and unified engineering status with a combined relative and absolute deflection receipt. Known failing physical checks remain failures; unverified moments stay diagnostic only. No licensed STAAD or complete code-compliance claim.

## User entry point
3D Workbench fixed analysis bar → Benchmarks icon. Single register, five public cases, dated historic receipts, separate current calculation/engineering status and published source. Download never changes current project; explicit Load confirmation opens the source fixture as current draft, no automatic solve/default selection. SHA verification precedes loading. Solve then inspect linked results and export STAAD. B5-01 legacy physical FAIL vs explicit EB comparison; B5-03 true steel/frame FAIL; B5-02/04/05 bounded REVIEW.

## Falsifiers
- All five actual source native replays and signed STAAD mappings; no external licensed STAAD comparison.
- B5-04 canonical load vectors exact D/L, one UNI GY per named primary lane, exact interval Cb. Guard dual legacy/canonical input, invalid vector/ID/case and optional comparison scope. B5-04 actual loaded UXMLZ export/reopen and native re-solve retains source load IDs, exact canonical hash and reactions; optional results remain historical on import.
- Actual browser replay must start from new icon, compare source downloads without mutation, confirm each load, solve, check heat-to-clause link, and compare native STAAD export. Existing A1–A6, UXML D01–D08, native and hosted tests must remain applicable.
- Current computational method remains selectable; no engineering release or solver-default change.
