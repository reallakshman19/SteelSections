# OV07 — source-bound component overlays

Canvas Overlays → Connections · results opens the first available component family. Five mutually exclusive modes share the existing Results Explorer state:
- Baseplate: reported governing screen or named ULS case; missing refined UR is not silently substituted.
- Foundation: family status and exact named SLS allowable bearing (not structural foundation qualification).
- Sleeper: reported family status, individual reported RC flexure/shear/sliding/steel summary ratios and named SLS bearing. A missing strength result is not zero. Source-level family status is retained even if a reported scalar exists.
- Joint member-end status: configured end or exact named ULS status/isolated UR, not pooled overall joint resistance.
- Joint signed face actions: six returned signed local components, named ULS only; preserve face axes/offset and member/end/port. Glyphs at the canonical port, not fabricated geometry at the offset face. Two ends sharing a port have distinct source identities; face actions are not a concurrent envelope.

Visible/selected/critical labels direct to read-only exact source and from there to the existing component input geometry/assessment. No changes to model or solver data, no inferred code approval. Red, review and not-evaluated styling remains independent of numeric reported ratios; selected metric and source unit/case are explicit. Component-family results are not one comparable resistance heatmap. All stale source links are removed immediately when the result no longer matches the model/revision.

Acceptance: actual offline Chromium solves industrial rack T1, sleeper corridor T2 and controlled joint S04. Replay verifies baseplate governing/named case against exact returned source; foundation SLS bearing vs separately reported overall status; missing and numeric sleeper terms; exact opposite-sign Fu at M1/j and M2/i, all six components, named U/R case and member-end navigation, source focus/reverse highlight, unchanged canonical model, stale source removal. Hosted regression gates remain unchanged.
