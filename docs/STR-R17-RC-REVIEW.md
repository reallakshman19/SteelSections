# R17 — exact RC review witnesses and bounded wall out-of-plane shear

Separate opt-in R17. No default changes and no modification of existing foundation resistance, coupled seat, handover or solver settings. Source is the exact owner-supplied ACI 318M-19 metric PDF, SHA-256 `306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e`. Only mathematical implementation and references are recorded, not licensed source pages or text.

## Exact action witness, not max numeric ratio

A directional P-M interval can fail without a conventional numeric ratio. The old region summary retained failed/held IDs but the UI displayed only the maximum numeric sample. R17 keeps the existing numeric witness and **separate full first failed action witness and first held direction witness**, each with original Gauss ID, coordinates, signed concurrent native N/M/Q, directional Pu, M, branch status, interval, actual ratio/basis (or null), and outside-interval amount. Held axis remains visible even if another axis makes the sample FAIL; direction counts complement sample counts. No fabricated numeric ratio, independent extrema substitution, or status downgrade.

A loadable explicit synthetic native benchmark is exposed in Connections → Foundations → U-trench shell → Native RC review witness benchmark. It uses the actual worker PyNite Quad3D prescribed-kinematics recovery plus production section assessment/renderer, not a structural equilibrium solve. The same explicit non-symmetric R16 section is used. With nu=0 and known prescribed extension/curvature, native recovered membrane and bending are independently known from Et*strain and Et^3/12*curvature.

| Actual native patch / grouping | Exact native action and interval | Correct result |
|---|---|---|
| NUMERIC_REVIEW | Pu=1314.633476 kN/m, M=230.666640 kNm/m; interval [-271.927532, 288.333300] | REVIEW ratio 0.8 |
| NONNUMERIC_FAILURE | Pu=-1099.336637625 kN/m, M=0; interval [6.445496314, 6.775582209] kNm/m | FAIL, ratio null |
| HELD_TENSION_BOUNDARY | Pu=-1100.437075 kN/m, M=0, complete TC interval unavailable | HELD, ratio null |
| Mixed region | Above three actual native vectors | FAIL; max numeric 0.8, distinct failed and held witnesses |
| All-nonnumeric region | Actual failure patch only, both axes nonzero nonbracketing intervals | FAIL, max numeric null |
| Held-only region | Actual boundary patch only | HELD, max numeric null |

Benchmark export is a separate readonly diagnostic receipt, no current model/input change. It cannot be saved as structural shell inputs or treated as a loaded project result.

## Bounded ACI wall one-way concrete shear screen

Source physical PDF pages 172 (11.5.5.1 wall out-of-plane shear), 359 (19.2.4.3 normal-weight lambda), 393 (Table 21.2.1(b) phi), 403–407 (22.5 one-way shear, 22.5.1.2 cross-section guard, Table 22.5.5.1(c), 22.5.5.1.1–.3 caps and size factor, R22.5.5.1 longitudinal steel location), 423 (22.7 member torsion scope). 22.5.3.1 square-root concrete strength limit is respected by the explicit fc'=17–55 MPa material domain.

User explicitly declares **one** local wall strip direction x or y, no dedicated transverse shear reinforcement (Vs=0), nonseismic action scope, volume-change axial tension included or explicitly not applicable, and source. No base/slab shear assumption. Uses the exact same Gauss sample and its normal membrane force Nu=-N (compression positive), signed moment and signed transverse Q across the selected cut. No independent maxima. A nonzero moment and reviewed complete directional TC P-M interval are required to select physical tension face; if M sign ambiguous at numerical precision or directional P-M fails/holds, shear is held. Use its declared tension-face layer As and d=t-centroid depth from tension face, require d>2h/3 in this bounded section implementation; no assumed face or steel.

Metric one-way wall concrete strength for the declared nonprestressed/no-Av case, b=1000mm per metre, Ag=bt, lambda=1, rho_w=As/(bd); lambda_s=min(1,sqrt(2/(1+0.004d))). Compute stress 0.66 lambda_s lambda rho_w^(1/3) sqrt(fc') + Nu/(6Ag), with kN→N, upper axial term 0.05fc', floor zero and upper Vc stress 0.42 lambda sqrt(fc'). Vc=stress*b*d, phi=.75, Vs=0. Retain source-equation reference with capped actual axial force; **screen additionally withholds beneficial positive compression** because wall/member compression entitlement is not established. Actual axial tension retained. Report both reference and screened Vc. Dimension guard phi*(screen Vc+0.66 sqrt(fc') b d) also retained. Numeric shear ratio |native Q|/screen phiVc only if positive capacity. A nonzero Q at zero Vc is failed bounded screen, no infinity/placeholder ratio. Within capacity is REVIEW, never overall PASS.

**Interaction boundary:** local Qx and Qy are transverse actions on different in-plane cuts; ACI common cross-section orthogonal shear interaction 22.5.1.10–.11 is not mapped to them without a verified physical/common-section relationship. Mxy is plate twisting moment per length, not established as member factored torsion Tu under 22.7; do not apply beam torsion thresholds, allocate twist or invent Wood-Armer terms. Retain exact cross membrane Nxy, twist Mxy, other Q and all same-Gauss components. P-M-Q interaction, base slab/punching, member maximum compression, near-support critical section, openings, development, crack/long-term effects, minimum reinforcement, detailing and seismic scope remain NOT_EVALUATED. Solid shell only. Project action composition and seismic or volume-change tension declarations are explicit but not independently certified.

## Independent controls and actual shell

Six independent metric hand arithmetic controls (thin wall, thick size effect, compression/upper cap, tension reduction, zero floor, opposite face), exact signed wall hand shear, and native actual asymmetric trench:

| Control | Screen phiVc kN/m | Source-reference phiVc kN/m |
|---|---:|---:|
| fc35, d180, thin, Pu=0 | 102.935952 | 102.935952 |
| fc35, d420, size effect | 172.587969 | 172.587969 |
| fc55, Pu=10000 compression (cap) | 216.350468 | 981.163060 |
| fc35, d180, Pu=-500 | 57.935952 | 57.935952 |
| fc35, d180, Pu=-5000 | 0 | 0 |
| opposite face d190 | 88.090416 | 88.090416 |

Counterexamples: service action held, base scope held, zero-moment tension face held, failed/held P-M direction held; invalid Av/seismic/volume-change/source/strip basis refused; shallow steel held, actual excessive Q fails bounded Vc/diagonal checks. Native fixed wall triangular root Qy left -30 kN/m, right +20 kN/m match independent signed statics and selected-face shear resistance. Actual asymmetric shell 115 nodes, 88 quads, 352 Gauss samples; raw topology, mechanics, contact and P-M results exactly unchanged when shear toggled. Left 112 local wall reviews; max ratio 0.323286713, Qy -33.277826 kN/m, Nu compression +5.600410, reference phiVc 103.439989 vs conservative 102.935952 kN/m. Right 112 reviews, max 0.010465064. All 128 base samples held. No P-M-Q or overall shell PASS.

Actual desktop benchmark tests verify exact failure/held/numeric user-visible witness separation, all-nonnumeric and held-only cases, native receipt download/no model mutation, real full-shell shear review, exact layer/axis source and signed actions, stale guard and input-only save/undo. Native witness, full actual shell and concise record generated by `PYTHONPATH=. python tests/fixtures/r17_rc_review_reference.py --evidence <folder>`; compact record `docs/benchmarks/r17-rc-review-native-2026-12-25.json`. Dedicated hosted gate; no merge, deploy or default changes.
