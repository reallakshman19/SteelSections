# STR audit A3a — explicit material basis and joint resistance freshness

Parent: A2b native member line-load candidate. Draft; no solver defaults changed.

## Root cause and implementation
- Code/grade changes did not explain whether existing elastic stiffness remained in use. The setting retains actual E and shows the applicable repository/published nominal reference separately. Acceptance is an explicit user action, applied only on Apply. Project override and retained-existing values are distinct from reference acceptance.
- Source authority: BS legacy repository 205 GPa; Eurocode repository and SCI P185 nominal 210 GPa; US repository and published ANSI/AISC 360-16 nominal 200 GPa (earlier edition reference, NOT 360-22 clause qualification). Reference identity and SHA-256 are reported. No automatic substitution or claim of design compliance.
- Existing joint resistance declarations were reusable after changes to connected sections, grade/code, roll, port offset or direction. A central model transaction now marks affected declarations RECONFIRM REQUIRED; solver withholds old capacities, UI preserves inputs for explicit physical reconfirmation, undo restores original state. Pure translation does not alter orientation. Imported historical records without new provenance are not retroactively qualified.
- Scope excludes new capacity equations, changes to solver defaults and graph-wide copy/array ownership decisions.

## Validation
Actual native model: retained 205 GPa stiffness, explicit reference 210 GPa, displacement ratio 210/205, signed reaction invariance within 1e-8. Invalidated joint declaration is NOT_EVALUATED, not a zero or pass. 30 targeted native tests passed; 15 targeted Node tests passed. Hosted desktop replay and full engineering regressions pending for exact draft tree. Historical browser comparator validates added stiffness provenance before testing original mechanical result parity.

## Remaining
A3b: inspect graph/array operations for semantic custody and ownership; actual hosted exact replay. A4: viewport and inspector layout. A5/A6: report/evidence and integrated acceptance. No release readiness claim.

### A3b transaction follow-up
Found a split-end identity hole: the physical j-end moves to a new member ID, so the original ID-based freshness scan could miss it. Preserve exact external port and end identity and original group geometry, explicitly flag both affected physical definitions as needing reconfirmation. Array preview now derives warnings from complete incident connected context (not only the checked member), including support presence. Direct member/port deletion with actual attached loads or joint definitions is held with exact IDs and no history mutation; the user can remove/reassign those records first. This does not block model exports. No automatic copying of resistances to new members.

32 targeted Node tests pass, including actual rack preview/rebuild and controlled split. Added an actual hosted grade-change/undo replay on the independent existing two-member weld fixture; old group capacity is retained as input but NOT_EVALUATED until reconfirmed. Current exact hosted replay still pending.
