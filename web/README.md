Static preview: serve the repository root with the pinned runtime and wheel files in sibling /runtime and /wheels directories (see runtime-manifest.json). Visit /web/. The Page client uses the same real Python core, no server-side Streamlit or mock. GitHub Pages publishes the verified static artifact after successful main builds; native PDF remains available in Streamlit, browser offers HTML/print and JSON. The initial editable values are the existing sample project and legacy settings, not project-approved values. Review status is not a design certificate.

### Explicit Eurocode baseplate compression screen

Eurocode selection never invokes BS 5950 or BS 8110 baseplate/footing
resistance. In legacy design, the optional Eurocode baseplate field group
writes the same object that is editable in Workbench canonical JSON under
`supports[].baseplate.ec3_compression`. Keep the existing plate dimensions
(`plate_B_mm`, `plate_L_mm`, `plate_t_mm`) explicit. Supply all of:

- `basis_reference`: applicable code edition, National Annex, materials
  and verified foundation bearing-spread source.
- `fck_mpa` (cylinder), `plate_fy_mpa` at actual thickness,
  `grout_fck_mpa`, `grout_thickness_mm`.
- `alpha_cc`, `gamma_c`, `gamma_m0`, `sqrt_ac1_ac0`: verified project
  factors, not auto-filled. Optional source-verified `column_perimeter_mm`
  enables the documented section-area/perimeter approximation for axial action.

Coverage is limited to centred unstiffened UB/UC floor bases in axial or
major-axis full compression. See [SCI P364, 2009, Examples 19–20, pp. 201–213](https://steelconstruction.info/upload/Wiki-Files/5/50/Sci_p364.pdf#page=209).
The concrete/plate compression result cannot qualify an entire connection:
column flange/web resistance, uplift/tension T-stubs, prying, anchors
(EN 1992-4), horizontal transfer, torsion and welds are unassessed. Missing
explicit inputs or out-of-scope cases are not a zero utilisation or a BS
fallback. Existing Workbench EC2 foundation screens remain bounded; the
legacy Eurocode template does not assess footing resistance.

### Batch footing dimensions
CSV `L_pad_m` is isolated pad length. A Goalpost Combined Strip row supplies its own positive `combined_overhang_m` on each end. Blank overhang retains frame calculations but marks the strip footing NOT_EVALUATED; never infer overhang from pad length. The interactive Single Support form retains its explicit, mode-labelled pad-length/overhang field.
