# Local flange / plate strip screen

Optional local checks now include the same one-way rectangular elastic
cantilever strip bending primitive as the existing native plate strip
reference. Explicit effective width, lever, thickness and transverse force
are required to calculate stress. A user can select an exact catalogue-backed
shape role (web/wall t or flange T) or specify actual thickness; and select an
actual raw-case component on the support or specify signed transverse force.
The mapped thickness is re-evaluated for each exact section alternative.
Missing or ambiguous mappings stay unevaluated, never falling through to a
previous value. This does not infer the local action direction or accept FE
reactions, combined factors, load distribution, effective width, lever or an
allowable. Compare with a positive, expressly entered allowable and source
only. No source-specific or proprietary tables or limits are bundled.

The optional stored recipe snapshot binds actual mapping identities, not
copied numerical defaults. Study CSV carries inputs and calculated receipts.
No solver inputs, code settings, section resistances, connection stiffness,
or local contact/prying/fatigue/host qualification change.

Test coverage: synthetic mapped and manual strip controls, changed section
thickness and actual raw case forces, missing/ambiguous mappings, zero signed
force, invalid geometry. The static desktop study replays 18 actual candidate
solves; an alternate thinner flange crosses the illustrative explicit local
limit even while global frame result stays separate. Apply remains available
for review, and mapping survives export/reopen/undo. The native plate-strip
stress primitive is separately compared with owner-only original-source
fixtures; no original data is stored in this repository.
