# STR independent Stage 2 corrective development

Base: main `0a4f5970f55b2e9570ef201c7a09f86914733589` (PR #10). Scope: desktop static workbench and existing native runtime, controlled screening; no mobile, no AFC/design qualification, no solver-default changes. This document is the implementation reconciliation, not an independent review or release authorization.

| Claim | Correction and engineering basis | Evidence / remaining limit |
|---|---|---|
| CL-01 | Git pins exact published R01 bytes to LF; validation remains byte-hash strict. | LF SHA-256 7a3a97fa… vs CRLF 1a0463f0… reproduced; actual Git autocrlf checkout test and dedicated Windows CI byte job. No data modification. |
| CL-02 | Force and moment equilibrium of both signed footing strip cuts: applied pressure-first-moment couple adds to left cut rather than subtracting. Check free-edge closure for each combo before using demands. | Independent pad 300 kN, moment 60 kNm: right face −27.4536→+32.5464 kNm/m; free edge −60→0. T3 F_SKID_S top X 15.978→33.758 kNm/m. T1/T3 native strip residuals ≤7.11e−14 kN and ≤1.71e−13 kNm. |
| CL-03 | New overhead arrays use the canonical orientation. Historical serialized aliases are preserved, normalized only at compatible component-check dispatch. Historical XZ anchorage/footing orientation remains explicitly unassessed. | Both native and JS array builders, old records and legacy orientation controls. No invented vertical geometry. |
| CL-04 | Converted template retains signed actions, original port/member/support identities and explicit source topology. Actual source station movement uses ownership; generic array rebuild cannot silently duplicate or replace imported segmentation, and directs user to a new array ID. | Five source conversions and five historical forms, Python/JS move/undo/reopen parity. Source-binding custody remains explicit. |
| CL-05 | Missing or nonbilateral lateral restraint does not create qualified sleeper lateral demand. Hypothetical two-pin references retained separately; invalid action keys fail closed at direct sleeper entry. | T2 U2 former steel UR 0.864 from unverified 6.75 kNm is no longer evaluated; supported vertical and qualified explicit cases remain. |
| CL-06 | Direct contract invokes shared explicit port-intent check. Converter optional solver dependency isolated from pure topology conversion. | Bad port/zero-length direct contract and actual converter controls, existing full solve validation retained. |
| CL-07 | Use actual E/G in bounded RHS/EA elastic LTB reference; report below-limit amplified interaction as such and explicit axial failure/lower bound at the applicability limit. EC3 rolled I/H shear uses actual sourced root radius; no unsupported channel root credit. RHS curve scope remains explicit and bounded, not a claim of UK NA implementation. | SCI P364 Example 4 4763.2 mm²; E/G variation; BS axial failure decisions, 95 existing/published records both code bases. |
| CL-08 | Named-field validation (no automatic fills), explicit EA principal-property omissions, independent combined-strip overhang column, mode validation, batch frame retained for absent overhang, neutral code-basis report headings, examples and CSV precached. | Real Git checkout simulated with autocrlf, mixed schedule missing/explicit/nonpositive overhang results, existing catalogue identity and parser tests. Static cache of examples is not a universal offline/server-off solve guarantee. |

## Test requirements
- Full locked native Linux regression and independent Windows exact-catalogue file SHA verification.
- Actual desktop browser (1440×900): current catalogue 95; direct member assignment; 10 fresh/historical template conversion/movement journeys; shipped T1/T2/T3 actual Pyodide solve, signed residual checks and withheld unverified sleeper lateral screen; export and saved model custody.
- CI must finish on exact candidate head. Actual outcomes may be FAIL or NOT_EVALUATED; no test should assert approval.
- Existing external STAAD original reports remain unavailable; no new claim of STAAD agreement or plant qualification.

No cold-formed expansion, optimizer pool expansion, solver default changes, deployment without owner approval, or architecture replacement. Corrected model results must be recalculated; old stored result exports are not retroactively revised.
