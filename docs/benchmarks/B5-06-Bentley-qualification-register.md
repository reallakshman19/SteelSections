# Five Bentley source comparisons — B5-06

This register links five actual prior desktop benchmark journeys and public-source
models from the B5-01 through B5-05 qualification stack. It is a read-only
historical comparison, not a validation of the current project. The four
explicitly scoped AISC resistance checks link only their own source edition:
US.WCOMP (360-22), US.WCOMP16 (360-16), US.F2LTB16 (360-16), US.H1B16
(360-16). The W8×18 public synthetic elastic control is available independently
in Project Settings and is not mapped to a current resistance clause.

The bundled public models were generated from the existing repository public
test fixtures and explicit source bindings, not owner-supplied private project
models. Each model is checksummed; download does not change the current project.
Import into a separate Workbench model to solve, review and export. The five
model download checksums are verified by the native register test.

The source register distinguishes historical comparison matching, scoped
engineering status, whole-frame and whole-steel statuses, and licensed STAAD
execution. B5-01 preserves the production P-Delta physical FAIL and the
explicit planar EB/16 REVIEW_ONLY with equilibrium PASS. B5-03 preserves the
actual 840-kip torsional-strength FAIL and independent physical instability
FAIL. No failure can become a pass just because source values match.

B5-02 and B5-04 ASD capacity values are isolated resistance diagnostics; B5-05
has two actual independent load cases. None is proof of project adoption,
Chapter C qualification, actual brace strength, warping LTB, general 2016/2022
code qualification, or licensed STAAD execution.

The hosted browser test uses the actual read-only source catalogue, downloads
each exact model, opens and solves it using the normal UI, links the computed
result to its own source register or explicit EB comparison, and exports a
STAAD draft plus reconciliation mapping through the actual configured export
UI. All five export inputs are prismatic frame analysis candidates; B5-01 is
an explicit **linear snapshot**, not a nonlinear equivalent to the source
direct analysis. No external STAAD execution or .ANL import is claimed. The
original source and engineering assumptions remain available for vendor
reconciliation; no solver default changes, merge or deployment.
