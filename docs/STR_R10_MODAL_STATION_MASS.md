# STR-R10 — industrial modal mass seat and spectrum review

Actual source frame examples T1/T3 explicitly exclude foundation records,
not structural restraints, geometry or loads. No physical project mass or
hazard spectrum supplied. The test hypotheses are steel-only, and steel plus
the source D vertical force divided by the model's gravity at each actual
pipe shoe/equipment saddle station. D/g is a sensitivity, not a verified
equipment mass schedule. Live load is not automatically converted.

New optional station mass register uses exact physical member ID, station
ratio, mass kg, unique record ID and explicit source. Insert the actual
station into the member mesh without changing the canonical model and avoid
double counting steel/joint mass. Endpoint masses bind to existing joint;
multiple uniquely identified records are additive. Invalid or unknown
records refused. Result retains mass ledger and analysis-options hash.

Existing Timoshenko remains the default modal formulation, requiring
reviewed effective shear areas. New optional Euler–Bernoulli explicitly
omits shear deformation, allowing source frame review without inventing
shear areas, rotary inertia, prestress or missing mass. No solver default
or production design claim. New EB symmetric QR eigensolver preserved
the six-component modal equilibrium tolerance: original divide-and-conquer
driver on actual T1 D/g source spectrum yielded 1.106e-7 kNm residual vs
1e-7 tolerance; QR removes this numerical error without relaxing the gate.

## Actual source values at mesh 4 (60 modes)

| Case | Total kg | First Hz | X/Y/Z participating mass (%) |
|---|---:|---:|---|
| Rack steel only | 4268.385 | 2.645486 | 93.24 / 26.86 / 92.02 |
| Rack steel + D/g sensitivity | 22209.262 | 0.988936 | 98.65 / 90.05 / 98.50 |
| Equipment steel only | 1313.483 | 5.043714 | 98.42 / 91.94 / 100.00 |
| Equipment steel + D/g sensitivity | 11507.163 | 2.648283 | 99.75 / 98.98 / 100.00 |

12 eigenvalue comparisons (two frames, two mass hypotheses, three mesh
levels) with independent EB local block assembly, release Schur complement,
massless gauge elimination and generalized eigenproblem. Maximum frequency
relative discrepancy 2.682e-11; cumulative participation absolute discrepancy
2.78e-15. Mesh refinement itself is distinct from agreement between algorithms:
T3 steel-only first frequency at n=1 was 12.24 Hz vs 5.04 Hz at n=4; only n=2→4
is within ~0.6%. Do not claim all high modes mesh-converged.

Eight actual flat-spectrum analytical controls (not actual ASCE/Oman hazard):
SRSS/SRSS and CQC/100-30 for each of the four mesh-4 models. Independent modal
shape and mass participation computation, base shear and directional
peak checks; worst directional absolute component error 4.73e-12 m/rad.
Rack steel-only Y participation 26.86% explicitly HOLD; three other
hypotheses are REVIEW_ONLY, not code approval. Each mode retains six-component
stationary inertia/support equilibrium before unsigned combination.

Nine focused pytest controls passed. Exact hosted desktop and integrated
reference checks required before declaring UI ready. Actual mass schedule,
project spectrum and directional seismic basis still needed for physical
and code qualification.
