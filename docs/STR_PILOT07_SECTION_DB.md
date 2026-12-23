# STR-PILOT-07 — first-use section data (desktop)

R02 is an immutable three-record supplement, not an overwrite of the 89 locked rows or six R01 rows. It is fetched from the repository automatically and independently byte-verified by the UI and solver; the source fallback and offline asset shell include the R02 file. Existing R01 SHA and model identities are preserved. Selecting a namespaced versioned row creates a model binding; no aliases, user JSON upload, custom section setup or automatic grade change. Old embedded custom definitions remain their own records and are not migrated silently.

| Record | Data authority | Analysis scope |
|---|---|---|
| EA 80x80x10 | ArcelorMittal Orange Book S355 nominal 80×80×10 geometry, area, mass, principal inertias and torsion; SCI AD340 Jan 2010 principal elastic moduli | Existing EA principal-axis screening; no installed connection or material certification |
| HEA 160 | ArcelorMittal Europe Sales Programme 2024-1 HE 160 A, dimensions and static properties pp60–61 | UC centreline carrier only, actual HEA elastic A/I/J/mass; not a UC identity or resistance equivalence |
| UPN 100 | Same programme UPN 100, pp100–101 | PFC centreline carrier only, actual UPN elastic A/I/J/mass; taper, shear-centre coupling and resistance not qualified |

Full property values, source units, headings, sources and limitations are recorded in `data/published_supplement_r02.json`. Radii of gyration are independently calculated from I/A with the source precision; no invented u/x or root-fillet values. AM/SCI entry uses principal elastic moduli 24.6/11.0 cm³ rather than prior derived 24.57196/10.99944; these do not change elastic stiffness. HEA and UPN are not legacy template code-design selections, and Workbench member/affected local connection and LTB checks are explicitly NOT_EVALUATED/NOT_RUN. Affected local stub/face shortcuts must instead use explicit centreline load authoring. Their frame analysis, signed reactions, equilibrium and displacements still calculate. No design solver defaults are changed. EA120x120x12 was unused in the eight relevant journeys and is not added.

## D/H disclosure
When member self-weight is enabled, it is calculated in D and exact H if active, including separate pasted D or H external actions. Custom case names (e.g. HYDROTEST) are not inferred as H. The existing card's preset and preview now describe exactly this basis, with no extra click or changed solver behavior.

## Acceptance
- Re-run same eight private source-derived visible desktop authoring journeys from a fresh browser, no section custom-data entry/import. 90 ordinary actions; 29 manual UI entries/pastes; 17 one-time preset controls. Previous 73 extra custom-catalogue controls (including one unused row) absent. 107 measured incl. preset setup vs target 124; external 60 load register rows remain prepared separately. No user project data in source.
- 110 independent global source-action/reaction balances, 690 signed reaction components and peak displacements exactly reproduce PR21/22 source-matched results. Existing eight case identities retained. Three public 2 m fixed-beam desktop controls use all three source records, explicit D and H actions, custom HYDROTEST; 18 equilibrium checks and 18 signed reactions agree with hand expected. Proxy steel resistance withheld rather than fabricated.
- Exact new source, browser test, all prior 89/R01 and code-specific tests, and Pages PR workflow must pass before merge. No mobile, deployment, or plant engineering qualification.
