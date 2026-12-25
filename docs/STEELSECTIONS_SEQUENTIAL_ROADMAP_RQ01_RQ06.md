# Sequential engineering roadmap RQ01–RQ06 — review candidate

This is a stacked draft, not a merge, deployment, solver-default change or engineering release. All scope is SteelSections only. Do not use independently unqualified results for final design.

| Phase | Status / acceptance |
|---|---|
| RQ01 spatial linear qualification | PR #65 at c0e64ed551f864cba4e08a4c6796c6839dc19c71: 4 hosted workflows passed, 1570 native tests, 2 skipped and 19 subtests. PR #66 at d60652501fec280e61ac6bb09c362588fe9a343e: 4 hosted workflows passed, 1588 native tests, 3 skipped and 19 subtests. Both Node reports 297/298 with private source skip. Exact hosted/static manifests verified (165/167 entries); nine matched desktop journeys. PR66 includes actual offline warmed source receipt and independent OpenSees spatial released-element comparisons. |
| RQ02 STAAD interoperability | Correct rotational spring unit conversion and token ordering. Native and independent text parser tests; actual licensed STAAD run and .ANL reconciliation remain unverified / external input. |
| RQ03 spatial nonlinear | Optional rigid-jointed, fixed spatial load, elastic co-rotational Timoshenko comparison with independent current position equilibrium and a linearized buckling screen. Review-only; unsupported releases and springs refused within this method only. |
| RQ04 modal and response spectrum | Optional explicit nodal translational mass/steel lumped mass, reviewed direct spectra, SRSS/CQC and configurable directional SRSS/100-30; participation, modal frequencies, unsigned peaks and coverage checks. No code claims or signed concurrent design loads. |
| RQ05 industrial qualification | Three reproducible synthetic industrial-style spatial reference models, compared against OpenSees 3.7.1; no actual plant qualification. |
| RQ06 release readiness | Regression and exact-build verification; independent engineering review, code-specific qualification, licensed STAAD and owner release approval required before release. No merge or deploy. |

## RQ02 unit contract

Source rotational springs are kNm/rad, emitted STAAD rotational springs kNm/degree = source × π/180. Translational springs remain kN/m. Free flags precede spring tokens; mapping records both units and actual values. Independent parser converts back to physical units for comparison. Export remains configurable, not an added global blocker. Source: [Bentley TR.27.1](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2025.0.0/Help/en/topics/Commands_TechRef/r-stpst_Global_Support_Specification.html).

## RQ03 nonlinear formulation and evidence

Finite nodal SO(3) rotation vectors, objective chord/director element frame, local elastic axial/torsional and shear-flexural basic energy; consistent internal tangent, fixed spatial force and moment work, Newton iterations with rollback/adaptive halving. The original residual-only search stalled on a slender compression benchmark; conservative dead force energy descent and adaptive step retry corrected convergence without relaxing force/moment tolerances. Nonconservative generalized spatial moment work uses residual merit rather than assuming a scalar potential. Physical six-component equilibrium on displaced geometry and stability screen are separate checks. No postbuckling, yielding, released-member or spring nonlinear design claim. Initial linearized Euler factor 4.999813809 for 20% weak-axis Euler loading; independent OpenSees Euler–Bernoulli corotational 8-division reference and Timoshenko candidate differ in translation by 0.0342254% (not identical formulations). [OpenSees corotational transformation](https://opensees.github.io/OpenSeesDocumentation/user/manual/model/geomTransf/Corotational.html). Bounded sizes and mesh witness exposed; existing linear/XY solvers unchanged.

## RQ04 modal basis and uncertainty

Elastic stiffness, explicit isotropic translational mass, statically condensed massless DOFs, generalized symmetric eigenproblem, mass normalization, direction-specific effective mass and target. Period coverage and user-entered reviewed spectral accelerations in m/s² are mandatory; no implied hazard, code or scaling. SRSS or equal-damping CQC, independent directions with selected SRSS/100-30 combination; results are unsigned response peaks, never concurrent signed combinations. No missing-mass correction, rotary inertia, warping, pre-stressed modes, qualified direct design or code-specific response-spectrum rules. [OpenSees modal properties](https://opensees.github.io/OpenSeesDocumentation/user/manual/analysis/modalProperties.html), [OpenSees response spectrum](https://opensees.github.io/OpenSeesDocumentation/user/manual/analysis/responseSpectrumAnalysis.html), [Bentley modal combinations](https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v20/en/GUID-4A94E325-DCE2-484E-92CE-9BFDF66BEDE7.html).

## RQ05 independent reference results

All use signed six-axis loads including eccentric application. Independent reference is OpenSees 3.7.1, not STAAD. Frozen fixtures and reference generator are in tests; optional external reruns require OpenSeesPy. Native qualification includes test_roadmap_industrial.py.

| Synthetic model | Joints/members | max absolute nodal difference | max reaction/member-action difference | nonlinear physical equilibrium |
|---|---:|---:|---:|---|
| Two-tier pipe rack | 18/26 | 2.59e-15 | 8.24e-13 | PASS |
| Braced rack with MZ release | 8/11 | 4.56e-15 | 2.89e-12 | HOLD (released member) |
| Equipment platform | 9/12 | 3.23e-17 | 1.86e-13 | PASS |

All three linear six-axis equilibrium checks PASS. Platform six modal frequencies match OpenSees with maximum relative error 6.51e-14. X participation 99.994939%, Z 99.999791%; Y 56.425525% fails the 90% participation target and is explicitly held when requested. Spectrum remains review-only even when selected direction participation passes.

## Release gates

- [x] Prior exact spatial candidate CI and static manifests verified.
- [x] Focused 21 native tests passed, including spring conversion, stability, objectivity, small-load and XY limits, mode/mass/refusal and independent industrial references.
- [x] Independent local external benchmark replay, including nonlinear slender test and synthetic industrial models.
- [ ] Exact candidate hosted engineering, desktop, STAAD matrix and static workflow evidence to be verified from the PR's exact head. Passing tests does not authorize merge.
- [ ] Licensed STAAD.Pro .STD execution and independent signed .ANL comparison; corrected legacy spring file must be included.
- [ ] Independent named competent engineer review of model assumptions, code-specific bounds, physical/mathematical limitations and results. No code qualification inferred from scalar examples.
- [ ] Nonlinear releases/springs, general stability and nonlinear material behavior, additional modal mass formulations/correction, and industrial project-data signoff if required.
- [ ] Owner approval before merge / deployment / solver defaults / release. No scheduler required for sequential development.
