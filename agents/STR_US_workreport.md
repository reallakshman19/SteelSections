# STR US code campaign — initial rebase and bounded D2 prototype
Owner request 24 Dec 2026 12:01 Muscat: rebase SteelSections for AISC360/ASCE7/ACI318. Latest main verified e0cef022dad5121dc26cee51acf2c7bbd58a6463 (PR #29). No merge/deploy/default change. New project opt-in profile + explicit jurisdiction/combination source; unsupported code scopes remain NOT_EVALUATED. Preserve legacy code paths and drawings; legacy reserved AISC ID remains reserved. See docs/STR-US-CODE-REBASE-REV1.md. User request 12:11–12:13 Muscat for detailed UR overlay: see docs/STR-UR-OVERLAY-REV1.md, planning only.
- Native 11 focused tests passed (8 actual published D2 references: four AISC cases × two design methods, plus source inputs, known failure, actual 44/30 kN signed reactions, equilibrium and no UK/EC fallback); 1% source tolerance versus rounded published capacities. AISC D2 pure axial only; independent E/F/G/H/J and ACI 318 not implemented. Full suite in progress locally.
- Static site built from exact hash-pinned assets. Local Chromium wrapper points to missing binary; no local desktop success claimed. Added actual hosted desktop replay and existing regression; exact CI required.
- Source main unchanged and no sensitive reference files committed. Code basis 360-22/7-22/318-19 is coordinated reference edition, not jurisdiction adoption. 318-25 separate future profile. Full official AISC shape DB and licensed ASCE/ACI normative texts not received/authorized in current connected Drive. No paid source acquisition.

## US02A — Flexure source qualification, isolated benchmark only
AISC v16.0 official teaching examples F-8, F-10–11, F-14–15 verified against the publisher-indexed PDF (source page links recorded; direct local PDF transport returned HTML, original PDF byte custody not claimed). No licensed AISC shape database substituted. Compact doubly symmetric I-section F2 nominal strength using explicit dimensions/material, F1-1 Cb from normalized quarter moments, yielding, inelastic LTB and elastic LTB, F2 Lp/Lr and plastic cap; LRFD/ASD separate. Explicit geometry/compactness/brace confirmation. Beam shear, axial interaction, brace resistance, member/connection completeness, AISC Chapter C and ASCE/ACI not qualified. Source witnesses only; no automatic application to production member sections without approved source/identity/axis/brace binding.

| Official example | LRFD source / calculated kip-ft | ASD source / calculated kip-ft |
|---|---:|---:|
| F.1-1B | 379 / 378.7500 | 252 / 251.9960 |
| F.1-2B | 304 / 306.0749 | 202 / 203.6426 |
| F.1-3B | 288 / 287.4609 | 192 / 191.2581 |

Six controls within 0.814% of source rounded references; two unittest groups pass including explicit source regime, Cb, nominal strength, physical inputs, transition continuity, plastic cap and overload checks. Static worker UI loadable source cases with editable SI values, stale source comparison guard, explicit checkbox. Actual browser and full regression pending. US02B compression/shear/interaction remain open; catalogue blocked until authorized genuine source; no merge/deploy/default change.
