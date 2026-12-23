# STR-PT03/04: Parametric support studies and contextual local geometry checks

The static desktop Workbench uses the already hash-bound repository generic shape
catalogue, the existing repository section catalogue and the existing analysis
worker. No external upload, server-side data dependency or solver default
change is needed. Create a quick shape from the blank canvas with actual
dimensions, section roles, idealized host restraint and optional actual loads;
then choose **Create & study H/L** or the H/L study inspector. Generic shapes are
not company support drawings or evidence of qualified capacity.

## H/L and alternative sections

- Current shape recipe preserves exact repository catalogue hash, role-section
  identity, direction, XYZ origin, restraint idealization and member/port/
  support IDs. Study the current dimensions or comma-separated alternatives.
  A clearly labelled ±10% H/L convenience option fills explicit comparison
  values. One role may be varied with exact catalogue alternatives in a study.
- Each row is a full, independent Workbench solve, bounded to 24 rows. Member
  loads must explicitly keep distance from i, from j, or span proportion; a
  port load follows its identified port. The original quick-card datum is
  recorded. Shortened spans with out-of-range loads are held, never clamped.
- Output separates frame, steel, component status, maximum member UR,
  displacement and limit, equilibrium and actual member steel mass. Mass
  excludes connection hardware and additional allowances. Sort and CSV export
  are comparative outputs, never automatic selection or code approval.
- The candidate is not the current model until explicitly applied as one
  undoable transaction. An untouched baseline can be solved but not re-applied.
  An edited model invalidates application; cancelled rows remain not run. A
  generated recipe that drifts or acquires unsupported ownership/attachments
  cannot be silently regenerated. Existing model loads outside the recipe are
  retained. Full current-model engineering results require an explicit solve
  after applying a row.

## Contextual criteria

Shape-defined H/L/O actual inputs are mapped into the optional dimensional
criterion (an explicitly entered minimum or maximum with its source).
Independent local geometry checks calculate clearance and circular-hole
rectangular free-edge ligament using declared actual geometry. Plate thickness
and weld throat/length can be recorded, but their resistance is **not
evaluated** by these checks. Existing independent weld/bolt and foundation
assessments remain separately available. Missing or local unevaluated
criteria do not block frame analysis. Saved criteria are optional recipe
metadata; they do not modify resistance or solver defaults. The study
reevaluates dimension limits on each candidate and records inputs/source in
the CSV. No limit is inferred from a historical source or a similarly-named
section.

Confidential source-specific limits and original workbook/drawing data are
not bundled or published here. Historical ASD comparisons and source-specific
plate/weld/stiffener resistance need their own equivalent source-qualified
references and correctly defined physical inputs; a geometry result is not
a stress, code compliance, plant qualification or construction approval.

## Reproducible checks

- Node contract tests: recipe, study row enumeration, source-aware section
  changes, exact station preservation, detached/linked/held cases, staleness,
  optional source criteria and geometric boundaries.
- Native fixture: 6 shapes × 3 H × 3 L = 54 real signed-load frames,
  independent force and moment sums across 108 combinations.
- Desktop static browser: 18 actual solve rows with two section selections,
  72 solver equilibrium combinations; explicit dimension criterion
  changes status; actual selected candidate retains 250 mm station; exact
  undo/redo/reopen; short-span hold, cancellation and stale-result protection.
