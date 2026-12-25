# Steel handover — bounded source-grounded draft

The Steel handover is separate from Civil handover. Preview computes a receipt from the canonical, current workbench model, the selected section source records and (when available) its exact bound native solver result. It does not solve, change the model, approve fabrication or perform new resistance calculations.

## Contents and identity

- Model: project/revision, code basis, axes, exact source digest; member and physical span IDs, model marks when explicitly supplied, otherwise a clearly identified analytical span ID; i/j workpoints, geometry, section/material provenance, source section kg/m, centreline estimated mass, release intent and local axes.
- MTO: analytical span-group count versus segment count, grouped section/grade known length and mass subtotal. Missing sections, unresolved topology, unverified custom data and duplicated marks remain explicit holds. Physical span grouping is not fabricated piece count; no inferred cut length, stock, coping, weld/bolt quantity or connection weight.
- Actions: exact named ULS/SLS native local nodal end vectors and separately sign-reversed member-on-node vectors, both clearly distinguished from concurrent native sampled cut vectors. Local cut and optional section-axis components are kept separately. These are not independent envelope maxima or interpolated continuous results. Named load combination, factors, method, input digest and equilibrium status accompany each vector. A failed or unavailable equilibrium status is diagnostic, not a qualified demand.
- Connections: declared interfaces/member-end geometry, releases/stiffness, member and support links, support baseplate input, physical check definitions and available explicit signed current member-on-connection face actions in their N/U/V basis. Resistance screen status is source-reported only; unqualified capacity remains held. No fabricated connection geometry is inferred.
- SHA-256 model and selected section source digests are bound on preview, with native result input SHA and native identity where available. Preview and every export re-check source identity. Stale/missing/large-unavailable solved payload yields an explicitly geometry-only receipt, not historical signed actions. Full analysis JSON remains a separate source of omitted continuous diagrams and other result fields.

## UI and outputs

Dedicated panel: preview status, coverage/known quantity summary, plan/elevation analytical centreline SVG and collapsible tabular member, takeoff, end, cut, connection and hold registers. Export the DRAFT JSON, member CSV, MTO CSV, signed action CSV, connection CSV or centreline SVG; no export claims drawing/fabrication/procurement release. CSV distinguishes the exact action basis and prevents spreadsheet formula execution on text cells. Connection geometry and handover releases remain source-bound.

The action output has a 150,000-row individual limit for each of the two native action tables (configurable for headless callers). Counts omitted due to budget are explicit; this is an output budget, not a solver limit. Oversize full-result envelopes use the existing guarded recovery path and geometry-only fallback. The preview tables display only initial bounded rows; export contains the bounded full receipt.

## Verification

- `node --test tests/test_uxml_steel_handover.mjs`: six focused controls, all passing. Tests cover exact signed/basis separation; model/section mass with held fabrication fields; stale, malformed and budget coverage; split span grouping/CSV injection; support versus terminal interface; exact internal face action frame/current binding versus reconfirmation.
- Native replay: existing `tests/fixtures/shear-frame-cantilever.json` through Python `design_api.design_json` workbench solver, then the actual result through `buildSteelHandover`. Two named cases C/S, both native force balance zero and moment residual 3.552714e-15 kN m. The source-bound receipt had four exact native end rows, five actual sampled cut rows and 26 kg known centreline mass for the supplied fixture section source. End rows preserved +10/-10 kN local shear and +20/approximately 0 kN m nodal moment. Fabrication and connection holds remained present. These numerical checks establish source transfer fidelity, not general design validation.
- Browser integration and final hosted gates are tracked separately by the integrating branch owner; this module does not assert they passed.
