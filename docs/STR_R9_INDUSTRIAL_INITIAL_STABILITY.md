# STR-R9 — Industrial source-example initial stability

Review-only workstream stacked on #95. Licensed STAAD comparison deferred by owner.
No production solver default, model geometry, or code resistance has changed.

## Root-cause finding

The standard linear-frame axial geometric screen and the opt-in finite-rotation
pin method do not have the same load tangent. An interface dead force applied
at a material arm rotates that arm. Expanding the work F·Exp(theta)a to second
order gives a symmetric applied rotational Hessian
H = (F aᵀ + a Fᵀ)/2 − (F·a) I. This contributes with negative sign to the
equilibrium tangent; for a positive vertical arm and downward force, the
transverse diagonal terms are positive in applied H and destabilizing.
The axial-only diagnostic retains the exact same initial wrench and omits only
this derivative. It is not another solved load model.

Two repository source examples were projected explicitly to frame-only by
removing foundation design records and their links. All ports, members, support
restraints, interface loads, metadata and combination factors were unchanged.
The solver refuses the original civil-domain models; these diagnostics must
not be described as coupled civil nonlinear or plant verification.

| Source | Combination | Full initial factor (4 subdivisions) | Axial-only sensitivity | Bounded preflight |
|---|---|---:|---:|---|
| T1 two-tier rack | U1 | 0.919330 | 4.638132 | HOLD |
| T1 | U2 | 1.072552 | 5.319372 | REVIEW |
| T1 | S1 | 1.287061 | 6.493385 | REVIEW |
| T1 | S2 | 2.105843 | 9.873787 | REVIEW |
| T3 equipment support | U1 | 0.442747 | 10.958375 | HOLD |
| T3 | U2 | 0.459161 | 53.659898 | HOLD |
| T3 | S1 | 0.619846 | 15.329873 | HOLD |
| T3 | S2 | 0.929808 | 102.990843 | HOLD |

24 actual eigenvalue evaluations (1/2/4 subdivisions); maximum eigen residual
1.36e-11. Independent analytic applied-tangent comparison over all 24
evaluations: maximum absolute Hessian error 5.89e-10 kNm. The full-factor
mesh sensitivity is <0.01%. The refined axial-only factor need not converge
at the same rate. All four original ULS nonlinear trials withheld results:
T1 U1 and T3 U1/U2 screened out; T1 U2 exhausted bounded adaptive step reduction
without equilibrium. Do not claim full nonlinear qualification or tune loads
to pass. These are initial diagnostic estimates, not design buckling limits.

## Replay

`PYTHONPATH=. python tests/industrial_source_preflight.py --output /tmp/industrial`
produces the two loadable frame-only JSON files and all 24 numerical receipts.
Load JSON into the workbench, select experimental comparison, select 3D EB
initial stability preflight, choose combination and subdivision, and download
the explicit non-solve receipt. No displacement, utilization, or design PASS
is produced. Re-run after changing inputs. Browser qualification is separate.

## Next qualification

Independent physical load-reference adjudication (rotating vs nonrotating
real-world interface), exact equilibrium and mesh checks, independent external
nonlinear reference for released spatial assemblies, then modal/spectrum.
