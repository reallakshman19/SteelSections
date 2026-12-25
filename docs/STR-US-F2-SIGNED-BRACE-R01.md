# CR07N — signed compression-flange coverage, scoped AISC 360-22 F1/F2

Root cause: absolute segment moments and Cb are identical under load reversal,
but the compression flange changes. Previous declarations recorded only brace
coordinates and source reference. They remain bounded legacy calculations with
explicit BRACE_SIDE_NOT_EVALUATED, not evidence of effective restraints.

The source basis is AISC 360-22 F1(b), F1(c), F2.2 (Lb definition). For the
optional typed scope each station records project-declared section +y flange,
section −y flange, both flanges or twist restraint. Both span-end stations must
explicitly declare twist restraint in this deliberately conservative scope.
Signed native extrema and one-sided boundaries identify the compression side
over every interval; reverse curvature requires both-flange or twist coverage
at each bounding station. Missing or incompatible coverage does not establish
the declared unbraced length, so the scoped numerical resistance/UR is withheld.

Axis convention: PyNite's local Mz negative sagging under local −Y load compresses
local +y. Its local My negative sagging under local −Z load compresses local +z.
For the existing property swap section y'=-local z, so negative My compresses
section −y'. This is not a change to the existing signed action contract or a
global top/bottom rule. Exact native polynomial extrema preserve signs, including
one-sided point moment jumps. Numeric zero uses 1e−8 kN·m only for side detection.

Actual 35-ft W18x50 source geometry/control: 1.74 kip/ft down/up test-load
transport produces ±361.2407446 kN·m governing signed moment, same |M| and Cb.
Additional actual 4 m native point load ±800 kN at 0.8 m gives ±512 kN·m,
including rotated property swap. Actual point moment creates a reverse-curvature
interval; single-flange coverage refused, both/twist accepted. Physical brace
strength, stiffness, connections, warping and actual installed restraints remain
not independently verified. No solver or default change; no overall compliance.
