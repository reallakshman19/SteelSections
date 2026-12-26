# Workbench R7 — engineering authoring and selection scalability

R7 continues the **unmerged** workbench PR #110. Comparison base:
`a865d14a0155562f821ca78ed24ecd7c99d04b04` (corrected R6).
No solver defaults, design-code implementation, repository examples or deployment
settings change in this batch.

## 1. Selection and render costs

The catalogue combiner caches only the latest replacement source arrays; a new
canonical snapshot or catalogue invalidates section choices. Native section
options and admitted glyph nodes are reused only while their corresponding
source inventories remain unchanged. Selection changes recompute exact identity,
hit/visibility state and overlays. Load, attach and joint contextual editors
refresh on access; floating open editors retain live synchronization.

Selection performance is measured with trusted browser actions, not synthetic
event dispatch. Three independent Chromium jobs each use the connected
102/300/1002-node rack engineering models, 24 samples per size. The receipt
retains every latency and verifies the exact changed member set, non-target
custody and undo; each size in each trial has a p95 target below 50 ms.
Separate engineering mutation/solver wall times are not mixed into the
selection latency distribution. The timing replay preserves exact canonical text
equality in the browser after each timed click (instead of repeatedly
transporting a 1.8–17.8 MB textarea over CDP during frame scheduling); canonical
JSON is still fully parsed at load, mutation and undo checkpoints. The original
failed receipts are retained. A fourth independent comparison job runs the same
instrumented harness on pinned R6; it is not a candidate acceptance gate.

## 2. Portable source schedules

The six existing adapters (physical stub, weld/bolt, foundation and sleeper
reinforcement, point and native line load) keep their original explicit Apply
path. Their source field maps are obtained from live controls; stable case-row
keys survive insertion/removal. A source draft may be saved locally, reviewed,
exported to a project-specific library and re-imported as a draft. Source TSV,
source SHA-256, canonical model SHA-256, revision (where known), exact target,
feature, project and timestamp accompany the record. A library SHA-256 covers
the complete record inventory. These are integrity checks, not provenance
authentication or engineering approval. Wrong projects, corrupted bytes and
ambiguous targets receive review messages; a different snapshot is marked
stale. Import neither applies engineering changes nor overwrites existing
target drafts unless explicitly reviewed and requested. Old R6 saved source
records remain readable.

## 3. Reviewed multi-target load schedule

Find **Member loads → Review multi-target load schedule**, or right-click a
member. The dialog accepts an explicit long-form TSV, reviews each exact
member/load identity and named load case, displays before/proposed values and
uses the original point and native force-per-length domain planners. An
accepted group is one canonical store edit, once only, with the original
environmental, pipe-import and line-load custody safeguards intact. No
automatic application, inferred zero, unit substitution or nearest-member
mapping; source-linked generated actions remain in their dedicated editors.

The input begins with two rows, followed by the exact seven-column heading:

```text
project	EXACT_PROJECT_ID
source	EXPLICIT_DOCUMENT_OR_SCHEDULE_REFERENCE
kind	operation	member_id	load_id	field	case	value
```

Meta fields carry a blank case. Point records require global axes, i/j station
reference, mm stations, and signed global kN/kN·m action fields. Native line
records require local/global axes, start/end mm from i and signed XYZ kN/m
vectors at both ends of each supplied case. The in-dialog schema includes exact
field names. Named edits retain omitted existing components/cases; use the
native editor for explicit removal, or the existing new-point bulk register
for efficient homogeneous point adds. The reviewed source TSV can be
downloaded separately. Paste a schedule as a draft, inspect the review, then
Apply; the schedule is not an independently verified design calculation.

The matched browser benchmark covers multi-member line loads, multiple
non-overlapping station intervals, and edited existing point loads plus line
loads on each T1/T2/T3 model. The R6 baseline uses its shortest existing direct
context-source route for native lines and named point edit; the bulk
new-point-only route cannot carry these jobs. Count navigation, fields/paste,
review, Apply, Solve and Download. Schedule preparation and separate
falsifiers are excluded equally. Compare engineering-input payload, canonical
solver hash, reactions, displacement results and equilibrium; revision counter
differences reflect three vs one explicit store edits.

## 4. Related records and compact matrices

Open **Review related engineering records** in entity inspector or the right-
click/keyboard equivalent menu. Links use exact canonical member ends, support
ownership, foundation/sleeper ownership, point and native line targets, and
recorded receipt IDs. Missing/ambiguous links are displayed as warnings rather
than inferred from geometry. Current / stale / unsolved / raw draft state is
derived from canonical revision and the actual bound result, never cached
numerical output. The review is read-only; navigating to an existing editor does
not apply any changes. Source-specific link destinations retain existing
load-target locks. Compact matrix uses the same 30 signed D/L/T/W/H force/
moment fields and units, wrapping them into three columns when the available
inspector is narrow.

## 5. Validation and handover

Use `.github/workflows/workbench-r7-replay.yml` together with existing
browser regression workflows. All served pages are static, built from the
pinned R6 base and candidate with the same runtime and wheel assets; no Pages
deployment. The R7 lanes keep independent raw timing, matched engineering
authoring, portable source and context screenshots/receipts. Report failures
including missing or stale evidence, not just successful subsets. PR stays
draft and unmerged until owner approval.
