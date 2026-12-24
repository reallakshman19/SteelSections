# Initial CR-01–03 code-linked member prototype

Governing Rev 1 owner-only plan and Master Index CR-00–09 are separately retained.
Pinned predecessor draft #52 f050e80f29c58270d192ac477a4d65b9b87c3d87.
No merge, deployment, solver-default or resistance formula changes.

Additive canonical envelope `clause_registry` (schema steel-sections/clauses/1):
- Independent registered UK legacy, Eurocode and US development profiles; explicit outstanding member mechanism obligations, not normative coverage counts.
- Optional exact trace sink at source evaluation sites; actual D2 gross/net outputs and actual H1 case/station receipts. UK and EC shear trace uses original exact resistance and ratio values before display rounding. Existing numerical member result shape remains unchanged. Unsupported profile, missing method result and adoption mismatch are withheld.
- Stable semantic input identity and exact case/receipt identity. Direct declared net area attaches only to D2 rupture, not gross yield or unrelated H1. H1 uses its own capacity and actual signed station inputs. Legacy shear uses explicit derived shear-area/strength receipt and FEA envelope; upstream catalogue derivations are not yet qualified. All other clause families explicitly incomplete.
- Shared results register and calculation trace, input label buttons, reverse highlights, actual member selection, no independent UI arithmetic. Existing D2 binding values can be edited only with explicit confirmation and references; no automated source approval. Edits invalidate analysis and H1 basis. Streamed full results retain registry; compact summaries withhold full links.
- Test-only 90 kN compression and 160 kN tension on source fixture. Expected 135 kN D2 rupture, UR 1.185185..., H1 0.045 separate case. Existing formulas, factors and capacities unchanged; actual native/legacy receipts produced. Actual desktop replay added for bidirectional selection, related filter, editing/stale, and same contract across codes.

Local validation: 22 focused native tests + 8 subtests, 12 Node tests. Dedicated desktop evidence artifact added; all hosted gates pending. CR-00 still requires predecessor desktop closure, CR-01–03 are partial until full scope/gates (profile manifests, broader trace and keyboard/zoom tests). No source-qualified complete US/UK/EU compliance.
