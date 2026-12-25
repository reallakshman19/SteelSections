# STR-R11 — Engineering benchmark library

The existing Benchmark icon now exposes both Bentley references and industrial
references, with two immutable source-derived frame-only models and twelve
loadable review recipes. Source example and generated projection hashes are
checked; only civil foundation records and corresponding support links
are removed. All original loads, physical members, joints and supports remain.

Four stability recipes per model compare U1/U2 under the explicitly selected
material-arm or fixed global wrench hypothesis; two modal/spectrum recipes
per model compare steel-only or source D/g sensitivity with 60-mode EB CQC
and 100–30 analytical flat spectra.

An isolated recipe run evaluates the bundled model without changing the
current project/model/production default. Each comparison records exact
model SHA, expected values, actual result and checks. A matching historical
HOLD remains HOLD in the numerical receipt; it is not a project PASS.
Loading an editable frame is separately confirmed; downloading does not
mutate a model. No licensed STAAD execution or real plant/code qualification.

All 12 recipes executed through the native design API and matched recorded
historical quantities; the actual offline UI replay exercises the main icon,
both fixtures, twelve recipe receipts, nonmutating downloads and cancelled/
confirmed editable-model load. Browser qualification pending.
