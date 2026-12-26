# STAAD import — SI-01 to SI-06

Owner-approved 26 Dec 2026. Base `14c806422684d22093bfd3d72ee8c3c7b5e9aea8` (#109), desktop-first/static browser. The separately owned R3 UI #110 remains unmerged and untouched; its command-registry integration is coordinated at SI-04. No solver default or licensed STAAD execution.

## Work queue

- [x] SI-01: lexical/source IR; per-command coverage, exact source digest, bounded lists and units; five independent existing Bentley export comparisons and 19 falsifiers. Actual earlier five browser-emitted B5 .std files also pass the independent test-only parser agreement for geometry/PRIS. Source reader does not claim native STAAD grammar coverage or solve readiness.
- [ ] SI-02: map explicit geometry, sections/materials, axes, supports, releases into editable structural workbench draft; separate source elastic-only property basis, no invented dimensions or grade. Exact source/target mapping and one-to-one custody. Verify with unit/axis/spring/unknown section controls.
- [ ] SI-03: load actions, station semantics, self-weight, separate repeat vs result combination; explicitly recognized linear analysis and code-review holds. Analytical / independent native reference comparisons.
- [ ] SI-04: dedicated visible responsive Import STAAD button, bounded local worker, staged source/geometry/issue preview, explicit apply/undo, stale-preview guard. Coordinate with R3 command registry, no horizontal scroll.
- [ ] SI-05: independently selected original input replays, model/field parity, signed equilibrium, native and desktop benchmark; 5,000-member × 30 input-case transport, not a claim that all 150k solved results pass.
- [ ] SI-06: integrated draft PR and loadable benchmark/validation receipts. Merge/deploy/default changes require specific owner approval.

## Reader contract

`core/staad_import.py` is not the independent test parser. It records every lexical statement (comment, mapped, retained, requires_mapping, invalid or unsupported), physical source-line range, source tokens, unit context, and typed normalized values. Original source-axis X/Y/Z coordinates and signed values are retained in kN and m; no Z-up mapping or engineering admission occurs until SI-02. `parse_status=PARSED` means supported syntax only; `solve_ready` is false. Unknown sections stay in evidence and are HOLD, not silently skipped. Supports explicit positive sparse IDs, semicolon records, ` -` continuation, bounded TO/BY/ALL and group selectors, unit changes, positive PRIS dimensions/properties, E/G/nu/density/BETA/REF provenance, fixed/pinned/FIXED BUT and rotational spring conversion from kNm/degree to kNm/rad. Joint and member action records retain local/global/projected direction tokens, exact station numbers and separate result-combination/repeat factors. Generated geometry, unsupported member/plate/shell/solid, nonlinear, dynamic, material definitions and external generators remain visible and unqualified. No graph or file overwrite on lexical failure.

## Acceptance evidence

- Local native parser suite: 24 passed (5 source deck comparisons and 19 falsifiers).
- Existing B5-01 through B5-05 actual browser-emitted STAAD inputs (prior R25 qualification) independently parsed: geometry, topology and four prismatic values exactly agree with the existing independent bounded parser; zero unsupported/invalid commands in those five. These are producer-generated references, not independent native STAAD results. Original private/native owner deck holdouts beyond these are NOT_RECEIVED. No actual licensed STAAD execution claimed.
- Existing authoritative sources: Bentley TR.0 command input, TR.5 SET, G.4.3 axes, TR.26.2 constants, TR.27.1 supports, TR.32.2 member loads, TR.32.11 Repeat Load. Reference/qualification IDs already in `docs/STR-STAAD-EXPORT-ST01.md`; official command syntax from those sources is the basis. Unsupported commands will be retained in the coverage receipt.

SI-02 checkpoint: source geometry and mechanical property mapper; 65 parser/mapping tests pass locally, including 36 right-handed axis cases, Z-up restraint/spring permutation, explicit REF ambiguity, JSON transport, source-elastic property suggestions (not automatic catalogue identity), and missing/duplicate assignment holds. Hosted SI-01 gate 51912451403 passed. Canonical project admission and source load mapping are still open; neither geometry nor material receipt constitutes design approval.

SI-03 checkpoint: actual signed primary, repeat, and result-combination action mapping and isolated 3D linear Euler-Bernoulli source elastic solve. 12 tests passed: all five B5 actual source-generated inputs compare every combo's reaction, nodal displacement and local end action with independent subset parser/same-engine reconstruction; Z-up tip and SELFWEIGHT hand calculations; zero-net trapezoid with nonzero moment; five refusal witnesses. Projected directions, stations outside span, missing density, omitted explicit shear basis, nonlinear commands are held; no licensed STAAD run or code resistance. Source solver never auto-applies a design grade or catalogue selection.
