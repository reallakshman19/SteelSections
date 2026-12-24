# CR07O — selected ACI static-only support action provenance

The source product scope does not cover actions including seismic effects
(ESR-2691 April 2025, §4.1.10 / ACI 318M-19 §17.10 separate pathway).
A linear elastic static solve can transport equivalent-static seismic actions.
The earlier literal E and generated-combo-name guards did not establish the
negative condition.

Actual native preflight: identical 8 kN edge shear, zero reaction moment and
same declared geometry; L versus named QE_X_NEG. Both previously returned
UR 0.7981920473371215 and equilibrium PASS despite different action scope.

The positive scope check now uses an exact regenerated current ASCE basic
or ordinary-seismic factor receipt. Only its basic nonseismic selected row can
enter this product scope; seismic rows, contradictory receipts and stale
matrices are withheld. For a manual/imported selected ULS with no retained
ASCE receipt, every nonzero factored action must have an explicit typed
nonseismic classification and source reference. Unknown/seismic or omitted
classification holds the scoped resistance/UR. A manual claim cannot
override a retained ASCE typed receipt. Zero factor actions outside the
selected case are not classified for this scope; full-model load coverage
still applies. Explicit user declarations are not independently certified
project adoption or site action qualification.

The action provenance, typed roles and actual factors are included in
the binding hash/replay and linked clause source/term trace, for both
breakout and source product limit states. Old bindings with missing
classification require re-declaration; their FEA reactions, modelling,
saving and exports remain available. No general anchorage, seismic,
load generation or solver default change.

Actual controls: named seismic denied while signed FEA equilibrium remains
valid; manual wind alias explicitly accepted with same UR, unrelated zero-
factor E excluded from selected scope; current generated basic wind and
ordinary-seismic generator's basic row accepted; generated seismic,
copied/stale matrix and contradictory manual override refused. Two actual
desktop journeys planned to replay refusal without blocking FEA and manual
nonseismic alias with source-term/heat linkage.
