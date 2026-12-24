# STR CR-07 — source-qualified development, R01

Base: draft clause-registry candidate #54 (79ab08687bf5aa545c14fcd4f2486825f989445f).
Profile A is a development target (AISC 360-22 / ASCE 7-22 / ACI 318M-19 SI), not a legally adopted project basis. No legacy capacities, defaults, source tables, or solver results may change implicitly.

## Work queue and exit checks

| Work | Acceptance | State at first checkpoint |
|---|---|---|
| CR-07A | Custody and edition/printing proof; raw key PDFs, source examples, corrections; 35 manifest records matched | Done; private source custody |
| CR-07B | Source intake placeholders, formula status vs validation, all 27 unresolved mechanism mappings, exact runtime CSV import; source byte, missing field, case-sensitive schema and no model mutation tests | Working; native/Node tests passed, desktop CI pending |
| CR-07C | Review AISC member evaluators against 360-22 and both errata, isolate real applicable scope, wire exact station/case records only with verified inputs; independent source examples and boundary controls | Open |
| CR-07D | ACI 318M-19 SI individual anchor/concrete mechanisms with independent worked examples; missing print-specific SI errata must remain visible | Open; no generic capacity qualification |
| CR-07E | ASCE base standard, full official v16 workbook, complete independent examples/adoption | Source placeholders open |

Source files are not stored in this repository. The public source register contains references and hashes only. "BYTES_VERIFIED" is a custody outcome, never a passing capacity check. Other private source records may be provider hash matches, separately labelled. AISC D2-1/D2-2/D3-1 and H1-1a/H1-1b formula terms were checked against the owner-provided first printing. January 2025 and September 2026 corrections are separate; the H1-2 unit correction does not change the existing bounded H1-1a/b ratio arithmetic. Applicability, source-bound strengths, stability and combination completeness remain independent gates.

The source intake module is a read-only projection. 27 broad outstanding mechanism families have source/inputs/initial locators; these are engineering work placeholders, not assertions of applicability or a complete clause list. All are NOT_EVALUATED and NOT_RUN.

## Interim section reference

The owner-provided CSV and public upstream data at afacff69cc69fb098d8eee6a26b11022a81a5c50 have byte-identical SHA-256; the matching upstream license also checked. The runtime parser requires the exact SHA, exact case-sensitive 33-column schema and family counts for the 2,299 records. It never substitutes section fields or mutates a model. Blanks remain null: all 639 double-angle records omit J. Sx/Sy are elastic and Zx/Zy plastic; B and b are distinct. US customary values are converted to SI for display only; not official rounded SI table data. The catalogue does not establish material grade. The official A1085 subset is separate: the 640 overlapping labels differ in both design thickness and area, so neither dataset can silently overwrite the other.

## Validation

- Exact owner-provided AISC and ACI normative file and AISC January/September corrections, first-semester examples, A1085 subset: six raw digests independently replayed. 33 Drive source file provider SHA-256 values matched the supplied manifest; remaining two exact CSV/license verified locally and independently via public upstream.
- All US-focused and clause registry native tests: 60 passed plus 38 subtests.
- Actual third-party CSV Node replay: 2,299 unique labelled shapes, 13 source families, 639 null J, B/b and Sx/Zx differentiation, wrong byte length/hash rejection.
- Actual desktop integrated replay and existing hosted gates **pending** until candidate CI evidence is collected. No release, merge, deployment or solver default change.

## CR-07C shear source audit — root cause and correction

The G2.1(a) evaluator previously trusted a generic confirmation alone, without evaluating clear web slenderness. The source specification (360-22 pp. 16.1-75–76) permits that factor set only inside the applicable limit. The actual W24x55 is an explicitly excluded example at 50 ksi; this is not a hypothetical geometry. Nucor Skyline 2026 product manual PDF p.66 has the clear-web ratios 50.1 for the G.1B W24x62 and 54.6 for W24x55; the limit at 50 ksi and E=29,000 ksi is 53.94634.

- W24x62, G.1B: corrected G2.1(a) LRFD / ASD strengths 1359.9548 / 906.6365 kN, each 0.08824% below rounded published values. Geometry is independently source-qualified.
- W24x55: old branch would give 1243.9897 kN LRFD even though it is inapplicable. Applicable G2.1(b), Cv1=1, gives 1119.5907 kN (LRFD) and 744.9040 kN (ASD) against independent arithmetic. Old branch overstatement 11.111%.
- A true source-linked clear-web ratio is mandatory where gross-depth upper bound cannot establish the G2.1(a) limit. An optional conservative gross ratio does not manufacture fillet dimensions. For rolled I G2.1(b), explicit ratio above G2.1(a)'s limit and below the unstiffened Cv1=1 bound is required; exact kv=5.34 from the source. Outside these branches, nothing is certified. Geometry edits clear stale sources in the UI.
- The new loadable W24x55 example is explicitly source geometry + independent hand calculation (not a publisher worked example). G.1B remains published. Six E/G reference cases with 12 method controls; total catalogue 21 cases / 42 method controls. The actual member shear adapter is still unimplemented: these screens do not qualify full structural resistance.

Open: source-qualified shape and stability bindings for broader member checks, concrete/anchor SI errata and independent examples, full ASCE main standard. No new solver default or normative capacity is inferred from the third-party catalogue.

## CR-07D — two independent ACI SI breakout diagnostics

Owner ACI 318M-19 SI first printing is retained; printing-specific SI errata remain missing. ICC-ES ESR-2691 (April 2025) public evaluation report decoded PDF bytes verified, SHA-256 f9bcd0f566a1ef153925d8edf60997fbc70d3939ca3bbb3db08123a61e3c9f55. The scoped two equal post-installed anchors, static concentric breakout, cracked normal-weight concrete controls are loadable in project settings. The tension subresult is 17.766872 kN (source rounded 17.77); shear 10.022651 kN (source rounded 10.02). Source figure 5 rounds the edge modifier; figure 7 has transposed projected-area labels and a steel capacity disagreement: neither is treated as a passing steel/pryout/control. Remote edge minimum is a declared scope witness, not a measured dimension. The diagnostic exposes intermediate projected areas, basic and factored strength, factors and exact source. Nonmatching scope is refused; no generic anchor resistance, overall capacity, seismic or full compliance. Separate source qualification and independent benchmark receipt download, no model mutation.

## CR-07E — ASCE base source received; basic load combinations

Owner-supplied ASCE 7-22 compressed copy (1,047 pages, all 32 chapter openings and actual Chapter 2 readable, commentary present) preserved byte-identically in the owner-only source folder. SHA-256 522d341d8ab21eb254c8af2d853910633233285eb3704933729e0aeefdc88eb0. This is not publisher-original byte identity (extra front wrapper and compression). Source receipt identifies the exact copy. Actual §2.3.1 printed p.7 / PDF p.69 reviewed; supplied supplements and consolidated errata separately reviewed for the limited basic clause. Supplement 2 modifies flood combinations; do not use base flood factors automatically.

The basic LRFD generator requires classification of every existing signed action into explicit concurrent patterns and alternatives, explicit absent basic/special scopes and project reference. It expands variable-action noncoincidence and preserves the 2022 snow factors and separate W/WT effects. It does not infer signs, hazards, omitted cases, reduced live factors or special combinations. Preview is isolated; user must explicitly apply generated ULS, preserving SLS, action inputs, engineering settings and solver defaults. The result receipt compares generated factors with the actual applied case matrix and displays STALE if altered. The actual native cantilever regression checks all generated reaction and moment combinations against signed independent statics. Published AISC D.1/D.2/D.3/D.6 load demands verify basic gravity factor controls.

Still open: source-qualified seismic/overstrength, flood (edition/supplement adoption), wind hazard/directional generator, thermal, earth-pressure, etc.; independently qualified project adoption, complete AISC v16 catalogue, ACI metric errata and additional actual controls. Never call the set full code compliance.

### 24 December 19:18 Muscat checkpoint

Initial CR-07B head 1468e0725f53f47cd726a871d85cabab2221f0ae: hosted native, static build (no deployment), and desktop workflows completed successfully. Exact desktop receipt: 17/17 real journeys, zero page errors, including actual CSV checksum and B/b distinction, no model mutation; nine cross-code industrial solves, 36 equilibrium checks. The subsequent G2 branch correction, ACI diagnostics and ASCE basic factors passed 89 focused native tests plus 40 subtests and 261 full Node tests (including the exact public CSV; actual native model solved during Node replay). Subsequent hosted evidence not yet verified.

## CR-07F — ordinary seismic factors and separate overstrength previews

CR-07C–E exact head c85b0feb0fab85a802551f596cc60ed2631ee801, tree eed93c66a71c4dba792502921cefcffc97e84703: all four hosted workflows passed. Actual desktop source/solver receipts: 17 clause journeys, zero browser errors; 9 industrial profile/model runs, 36 equilibrium checks and 6 exact mechanical pairs; W24x55 LRFD/ASD 1119.5907/744.9040 kN; ICC-ES tension/shear relative to printed values 0.01760%/0.02645%; five actual basic ULS reaction/moment pairs exactly matched independent statics.

The owner-supplied ASCE 7-22 pages 69–70 and 183–184 were checked directly. §2.3.6 combinations 6/7 use separate downward Ev and upward reversal, and signed horizontal effects. Raw QE times rho, already-factored Eh, raw QE times Omega0, already-factored Emh, and explicit capacity-limited Ecl are isolated. No hidden rho/Omega0 defaults or double multiplication. Vertical effect source is either explicit downstream action, standard SDS-based dead load effect, applicable Sav-based effect with explicit reference, or explicitly permitted SDC B zero option. The separate foundation-interface exception is not implemented. Only ordinary LRFD can be explicitly applied to ULS; overstrength and Ecl previews never replace all ordinary ULS. SLS remains unchanged, no wind/tornado simultaneous seismic factors, source references and stale matrix receipts remain explicit. §12.4.4 horizontal cantilever supplemental upward force in SDC D–F is a separate unresolved project obligation, not silently generated or passed.

Independent source factor witness: FEMA P-2192-V1 §4.5.1.2–1.6, printed pp.145–147 (publisher text inspected, original raw PDF not acquired): SDS 1.10, rho 1.0, eligible residential Lo 40 psf; vertical factor .22, D coefficients 1.42 and .68, reduced L .5. Source numerical coefficient control only, not complete published frame qualification. Actual native signed cantilever load witnesses compute vertical and horizontal reaction and moment for every generated basic and ordinary seismic combination; overstrength/Ecl and other vertical pathways have explicit diagnostic and guard controls. All required horizontal directional effects must be supplied from reviewed project sources; no hazard generation, no ASCE full code compliance.

The source-backed preview remains model-independent until the user chooses Apply; applied receipt compares exact factor matrix and active-case identity on subsequent solves. The factor matrix is visible as a compact source-clause table, not only JSON. Browser replay includes independent FEMA witness, arbitrary signed actual FE load controls, and no global application of overstrength.

CR-07F initial native verification: 106 focused native tests + 40 subtests, 261 full Node tests including actual CSV and native FE replay. Exact source and project-independent factor witness tested; actual desktop current head pending. Preserve previous head's completed four-gate evidence separately.

### CR-07F hosted replay correction

On exact head e10626be8b3fc9f6f324bd3693108d1a5ac6a9b8 the desktop job reached the final aggregate receipt write after all engineering assertions; the test writer raised TypeError because the new loop variable named `case` shadowed the existing H1 case dictionary. The original failed job log and original narrow artifact 17780767070 (SHA-256 7f5bb656ce75ce8f5db9c5048a73872c00d226cfa58858941ae2ea16116c3d75) are preserved privately. Independent inspection of the actual downloaded analysis: 11 ULS rows, 13/13 equilibrium incl SLS, exact ordinary-factor custody, maximum Fy hand deviation 1.78e-14 kN and Fz deviation zero. The compact matrix screenshot contains the actual worker factors. Rename only the loop index to avoid shadowing the receipt variable; no engineering code, numerical criterion, or browser acceptance assertion is changed. Re-run the full hosted gate before marking done.

### CR-07F final exact-head verification

24 Dec 19:48 Muscat: head 2409010209ab51af4813082894904cc7b3d704b5 (tree ba4d216b6502045e26c578deb58bd50bbaf27173), hosted desktop 51616814842, native 51616814873, overlay 51616814907, static build 51616814846 all completed successfully. Exact narrow desktop artifact 17781242896 SHA-256 9a71d279ff7e42c4daa775c3b4093613162270c2ee7ee65158db5c03e22e0b41: aggregate receipt now parses, zero page errors, all 11 ordinary/basic ULS signed statics, 13 equilibrium checks including service, maximum signed Fy hand difference 1.78e-14 kN. Stacked PR remains draft, no deployment, no default changes.

## CR-07H — wind/tornado source-declared pressure diagnostics

Independent numerical source: FEMA/NIST, Design Guide for New Tornado Load Requirements in ASCE 7-22, Jan 2023, printed pp.20–21,30, https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=935883, exact PDF SHA-256 35bbd22e30df2e7ce62e2e11e5e804e787aeb2d3811f689bc7385e3d88184684. Owner ASCE 7-22 copy equation 26.10-1 (both unit systems), §32.10.2 / 32.10-1, §29.4-3 directly checked; FEMA worked source verifies §29.4-2/3 and §32.16-3/4 pressure applications. No private code text redistributed.

Velocity q excludes directionality; tornado q excludes topographic Kzt. Combined rooftop GCr is directly declared (no multiplying a second gust factor). Kd/KdT is applied once to the pressure, and KvT only to vertical tornado uplift. Velocity, horizontal, uplift, wind and tornado are deliberately distinct. Seven printed numerical controls are loadable in the clause registry, each with original source page, independent arithmetic and exact input comparison. Optional declared projected area multiplies pressure into a magnitude; signed project direction/load transfer is NOT_EVALUATED. No industrial pipe-rack coefficient substitution; ASCE petrochemical-specific wind source, full project hazard/exposure and scope remain placeholders. No automatic loads or project mutation, and no simultaneous wind/tornado. Explicit SI/US basis change requires new speed/area entries, clears old results, and cannot retain the source comparison.

Validation: 7 published pressure quantities, independently reproduced within printed rounding (max 0.1245%); 128 focused native tests plus 40 subtests passed including clause registry, source numeric controls, scoped exclusions and SI force check. Desktop replay adds seven real worker runs, receipt downloads, stale invalidation, explicit area and SI witness, and no project model change. Hosted replay pending.
