# Audit A6 — mixed rack arrays, foundation custody and engineering replay

Root cause: the saved array UI previously rejected mixed longitudinal tie sections or pinned states before preview. The central builder also regenerated surviving ties from one section and pinned flag unless the exact tie ID had a whole-member instance override. An imported/legacy mixed tie could therefore be refused or overwritten instead of preserving its actual physical assumptions.

## Change
- Surviving exact tie ID + end/array provenance keeps all declared properties (section, roll, releases, effective/unrestrained lengths and metadata). Geometry follows actual bound ports. Unrelated deterministic ID collision is held explicitly.
- Existing mixed/custom ties no longer prevent rebuilding the same stations. Adding new ties requires an explicit section/end policy when the existing physical basis is mixed or custom. For a uniform source, compatible saved policy remains available; a brand-new array visibly uses beam section and legacy pinned tie convention unless changed. New tie policy never rewrites surviving ties.
- Preview distinguishes retained and new exact tie IDs and shows their signed DOF flag strings. Existing direct section/connection editing remains available. Loading the source settings first protects custody. Loaded/foundation-linked station removal is held with exact load and foundation IDs; users can review/export their model. No added capacity inference, no solver default changes.

## Actual qualification
T1 repository industrial rack, 12 existing ties with one deliberately varied section (UB 254x146x31), roll 15°, explicit rigid ends and effective lengths. Rebuilding same 4 stations leaves all existing tie rows byte-equivalent and original foundation/point-action rows exact; existing historical derived provenance adds source member length, no geometry change. Actual native solved signed member-end forces, reactions, displacements, steel checks and component/foundation checks match within existing 1e-8 tolerance. With an explicit UB 127x76x13 / rigid policy, new station 18m adds 10 members (4 longitudinal ties) and 2 supports; retains old 12 ties, all original foundation and load records. 12 named equilibrium checks across original, unchanged and extended rack passed. Existing loaded station deletion remains held, undo/redo exact.

11 targeted Node tests and one integrated actual native benchmark passed (native executes three real models). Hosted exact desktop replay includes mixed models, no assumption replacement, ambiguous addition hold, explicit new ties, foundation custody, undo/redo/reopen, source-bound result parity. Status pending exact CI, not a release qualification.

## Integrated gate
Audit blocks A1–A6 must pass exact final stacked tree, previous actual desktop matched journey parity, 102/300/1002-node overlay and actual page zoom, native/STAAD mapping/OpenSees gates. Preserve known physical equilibrium and applicability gaps. Licensed STAAD, full code compliance, independent release approval and production deployment are separate.
