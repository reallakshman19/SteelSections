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
