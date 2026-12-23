# STR-BM-04 — Local support templates and documentary criteria

Scope: desktop 3D workbench. User-owned, local-only catalogue of complete editable workbench-v2 snapshots; template-specific source guidance is not solver capacity. No proprietary catalogue or drawing is part of this repository.

## Workflow
1. Open 3D Workbench > Support templates; import a catalogue JSON once. The grouped single dropdown reopens from browser-local storage. Loaded model is an undoable replacement; existing JSON editing and solver actions are unchanged.
2. Select a template. Source, analytical member count and boundary are shown before Load editable model.
3. Review the current model's reference criteria. Mapped references are visible without entering data. Optional actual values can be recorded in the table. Numerical/choice comparisons apply only to those declared inputs; they are neither approval nor automatically derived from any changed geometry.
4. Save declared details, solve independently, or edit with existing members/loads/settings. A violated documentary criterion does not block analysis. The local plate/weld/host checks remain separate. No restraint or capacity credit is added by a declared value.

## Data contract
`steel-sections/support-template-catalogue-v1` contains a templates array. Each entry has unique id, label, family, source, basis, complete workbench-v2 model, and criteria array. Criterion types: number (min/max inclusive, explicit unit), choice (options and allowed), or text (record only). Each has id, label, requirement, optional reference. Actual is stored separately under model.metadata.support_template_detail; empty means no actual declaration. Source metadata is display-only. It does not alter solver defaults or link actual declarations into the geometry.
The importer validates bounded catalogue size and structural envelope; the normal workbench runtime validates the model for solving. Import is an atomic local storage replacement; storage failure is reported as temporary. Direct catalogue inputs and any saved/exported model that embeds source notes should be kept in approved private storage.

## Queue
- [x] Generic catalogue validation, local import/persistence, grouped dropdown and model apply/undo.
- [x] Editable template-specific documented criteria, mapped reference and explicit outside-limit comparisons.
- [x] Unit contracts for invalid, duplicate, bounds, current model isolation, undo, blank vs zero.
- [x] Desktop replay: one T-form and one overhung portal, 20 equilibrium combinations; 1,862 signed and scalar results exactly match released desktop reference. Both catalogues (103 and 250 entries) parsed, selected model roundtrip and persistence verified. Out-of-limit declaration does not block solving; no page errors.
- [x] Automated independent blank-workbench usability audit: 3 actual journeys (24/32/65 operations) and 34 estimated types. Human trial remains not verified; parametric support setup card is follow-on scope.
- [ ] Draft PR checks, then owner decides merge/deploy independently.
