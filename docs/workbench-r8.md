# Workbench R8 — reusable engineering operations and measured selection

R8 protects the exact preceding draft PR #110 commit
`e8d791e347f21ab7c96f6b50a26cacd260484582` (R7). There is no structural
solver/default change, Pages deployment or release in this workstream.

## 1. Selection and frame scheduling

The existing stable projection and glyph reuse retain exact selection identity
and camera/slice context. Ordinary multi-member selections share the same native
command strip: preserve its nodes and update the displayed count, selected
section and exact current callbacks instead of destroying everything each click.
Bay-specific and single-entity controls retain their existing contextual paths.
The member and interface-load indexes retain only their latest source array,
and their original ordering and ownership; an actual replacement invalidates
each index. Unchanged native select values, SVG attributes and triad orientation
are not rewritten. Existing solver actions and result freshness remain separate.

This removes specific avoidable DOM work; it does **not** establish that all
previous frame-tail timing arose from it. R7's corrected two-round result was
17/18 model/trial p95 values below 50 ms, with a 72.3 ms tail at 1002 nodes.
R8's untraced acceptance replay deliberately delegates to the exact R7
trusted-selection benchmark: 24 timed clicks on each of 102/300/1002-node
connected engineering racks in each independent candidate trial. Pinned R7
comparison uses the same asset versions and harness. Preserve all raw samples
and exact canonical model/undo checks. A separate optional diagnostic lane uses
Chromium tracing and its browser performance observers; traced clicks must
never be mixed into the untraced scored series. Do not attribute causation
solely to trace correlation, ignore a slow trial or adjust the 50 ms budget.

## 2. Reuse a reviewed multi-target load schedule

The existing Member loads → **Review multi-target load schedule** route remains
available for paste/review/apply. On a valid reviewed draft, expand
**Save reviewed schedule for reuse**, give it an exact schedule name and save.
It is stored in the current project's local browser storage as a *reviewed
draft*, not an applied or approved load history. The project toolbar exposes a
**Saved load schedule** selector only when named records are present for that
project. Selecting a specific name opens a new native before/proposed review
against the current canonical model; **Apply reviewed load schedule** remains
a separate explicit action. The existing R7 portable per-feature source library,
manual point/line editors and homogeneous bulk point register are unchanged.

The saved record carries project, exact name, source TSV and source hash,
revision and full canonical model hash, saved targets with original member and
existing-load witnesses, and record content hash. Hashes detect altered content;
they do not establish a document's authority or design fitness. A reused stale
record discloses its revision difference and current engineering target
comparison. Rebinding uses the explicitly supplied member and load IDs in the
remapping panel; no nearest geometry, station scaling, inferred case or
automatic mapping. All exact fields, load cases, signed actions, and units
continue through the original R7 native domain planners. Explicit same-name
replace/delete and stale preview validation prevent silent overwrite. A manual
textarea edit detaches the saved record, leaving a separate draft.

Track repeat-use effort separately from the one-time cost of naming and saving
a reviewed schedule. Compare actual R7 navigation, paste, review, Apply, Solve
and Download against the R8 explicit selector, review then Apply, Solve and
Download on the same T1/T2/T3 engineering work. Schedule source preparation
is excluded equally, and the one-time save should be retained as a separate
reported cost. Only a matched size of reuse workload supports a claim of
action savings.

## 3. Review grouped native engineering operations

Use **Review native engineering batch** within an existing Physical stub,
Joint connection, Foundation reinforcement or Sleeper panel. All four
buttons open the same read-only preview tool; the original individual
operations, explicit source draft adapters and current result warnings remain.

The JSON input lists the exact project, explicit source reference and
operations array. The in-dialog field schema records exact engineering units and
targets. It accepts the following *native operation families*, not new solver
calculations:

- Joint connection at an exact member i/j end, type/profile, face plane,
  actual offset/weld segments or bolt points (mm), resistance reference and
  supplied code-dependent resistance values; applicable plate/datum/bearing
  evidence and confirmation use the existing shared connection planner.
- Physical stub first-order equivalent load at an exact host and unique load
  ID, interior station (mm from i), explicitly declared face and force location,
  signed axes, sourced section, height and named signed kN/kN·m actions.
  The original physical-stub scope, self-weight exclusion and independent
  equivalent-force/moment requirements still apply; no FE stub stiffness,
  new mass or inferred geometry.
- Foundation reinforcement groups and sleeper reinforcement faces with exact
  ownership, explicit mm/count inputs, existing declared cover rules and
  specified retained/cleared fields. No reinforcement or capacity assessment is
  implied merely by editing the proposed layout.

Review the complete group, expand explicit before/proposed records, then
confirm actual targets, inputs and engineering source. One accepted group makes
one canonical store transaction; the existing guards for line loads, environmental
actions, pipe-source custody, and connection freshness apply. Only the precise
reviewed connection end with an unchanged context may clear a previously stale
connection flag. Unreviewed or changed-context records retain their warning.
A raw draft, changed source, changed model or conflicting target requires a
new review. Download the reviewed JSON source separately. The original
individual workflows remain available throughout.

## 4. Evidence

Run `.github/workflows/workbench-r8-replay.yml` and the existing R3–R7
compatibility workflows. Each candidate is built from the actual committed
source and pinned solver runtime/wheels; no Pages publication is required.
Use the raw and independently identified browser inputs, timing traces, solver
downloads and screenshots. Verify all original 357 controls, 28 existing
routes/popups, 20 examples, eight selection contexts, five desktop widths with
two profiles, native 100/150/200% zoom and offline reopening. A pass on a
previous head does not replace a current-head check. Archive failures as well
as passes; report unrun checks separately, including independent engineering
validation not commissioned by the owner.
