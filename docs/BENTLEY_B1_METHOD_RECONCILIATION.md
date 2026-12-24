# B1 method reconciliation (diagnostic only)

**Disposition**: independently reproduced all 42 printed nonzero result components of the Bentley 10-storey plane-frame example. This reconciles the published numerical discrepancy, not the current app's engineering qualification. No production solver, project schema, UI, export, or defaults are changed. The app's previously observed B1 failure remains explicit.

## Independent sources and custody

- [Bentley 10-storey verification example](https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2025.0.0/Help/en/topics/Verification/07%20Nonlinear%20Analysis/v-stpst_Static_Nonlin_01.html): dimensions, 70 member assignments, concurrent gravity/lateral load, original command, printed outputs.
- [Bentley large/small delta theory](https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v21/en/GUID-26F82B63-0DA5-43E1-BC75-ED2B5F594B5C.html): fixed elastic matrix, prior iteration displacement, axial force and secondary load.
- [Bentley wide-flange shear area guidance KB0028354](https://bentleysystems.service-now.com/community?id=kb_article&sysparm_article=KB0028354): major-plane effective area = gross depth times web thickness. This is independent of the comparison, not a fitted correction; the KB describes wide-flange property calculations, not a proof of the original 2018 American table internals.
- [Bentley shear-deformation guidance KB0112641](https://bentleysystems.service-now.com/community?id=kb_article_view&sysparm_article=KB0112641): internal shear areas for table sections.
- Original PR63 candidate: `1ceccfc8027c255311475f6323abaef3b8bcddae`. Previously frozen reference SHA-256 `f137b3c0c424e206e6d4e63e461befcccd444dbe19e3f680152e15029f077b62`; previously pinned CSV SHA-256 `4748bc7fa63fddcd9d2460515e49ed0a91a9ae7c18dfb025cf8cf98870f1d3d2`. The original licensed table edition is not stated; AISC v16 extract is still a disclosed source approximation, with no redistribution of that table.

## Cause and falsifiers

Existing workbench uses the PyNite section interface containing A, Iy, Iz and J, without shear-flexibility areas. The prior independent Euler–Bernoulli model agreed with its first-order response. The present independent calculation instead forms the exact static Timoshenko bending stiffness for a prismatic member, using phi = 12 EI/(G Av L²), G = E/(2(1+nu)), and Av = d tw. It retains the original exact consistent uniform load vectors. Two secondary-load updates use the elastic matrix each time, i.e. Ke u_(k+1) = F - Kg(u_k) u_k, with tension-positive mean axial force and the standard Hermite transverse geometric matrix. No candidate solver is imported; no parameters or thresholds are fit. Cholesky verifies positive definite stiffness for solves. The deliberately distinct alternatives help falsify the earlier assumption that the nonlinear algorithm alone explains the discrepancy.

| Independent calculation | Top X, mm |
|---|---:|
| Bending only, linear | 184.963685 |
| Bending only, two secondary-load updates | 196.260169 |
| Bending + shear, clear web area, two updates | 222.190137 |
| Bending + shear, gross web area, linear | 205.595285 |
| Bending + shear, gross web area, large delta only, two updates | 219.188355 |
| Bending + shear, gross web area, both delta effects, two updates | **219.798191** |
| Same gross-area model, 30 secondary-load updates | 219.867354 |
| Printed STAAD | **219.798138** |

The matching case is within 0.000054 mm at the roof; all 10 X displacements and all 10 Y displacements/rotations match the final decimals printed by Bentley, as do the 12 base FX/FY/MZ components. Maximum X relative error 0.0000878%; maximum base-action relative error 0.005204%. The result identifies omitted elastic shear flexibility as the dominant cause; the fixed two-update algorithm accounts for the remaining finite-iteration distinction. The comparison is independently reproduced to printed precision, not a licensed executable test or a proof of every STAAD implementation detail.

## Independent physical equilibrium qualification remains open

The two-update comparator has about +1.937 kNm deformed global moment residual using the independently interpolated line-load lever arms; the fixed 30-update comparator still has about +7.655 kNm. These are diagnostic estimates of physical balance, not candidate solver gate results. The prior published app tolerance of 0.010619 kNm is **not** relaxed and the prior app remains FAIL. A finite-update small-rotation reference and a fully equilibrated nonlinear model are different acceptance targets. The matching answer cannot justify changing a default, applying an arbitrary stiffness correction, or broadly qualifying steel design. Licensed STAAD run with actual original table, print member properties, first order (with/without shear), two-step and KG is still not verified.

## Reproduce

Run from this repository with Python, NumPy/SciPy and the private exact frozen B1 JSON from the PR63 local evidence archive plus the pinned upstream CSV supplied locally. No source data is fetched at runtime.

```sh
OPENBLAS_NUM_THREADS=1 python tests/bentley_b1_method_reconciliation.py \
  --frozen /path/to/b1-frozen-reference.json \
  --csv /path/to/aisc-v16.csv \
  --out /path/to/b1-reconciliation.json
```

The script validates both SHA-256 identities, rechecks the original linear reference, original predeclared 1% displacement / 0.5% actions gates, and the 42 separately printed values to their displayed precision. Also asserts the two-update no-shear case fails the displacement criterion. JSON includes signed reactions, iteration histories, physical residuals and residual scope; it explicitly labels the production solver unchanged and not qualified.

## Next engineering phase (separate approval for any default change)

1. Introduce optional, explicitly sourced local-y/local-z effective areas, with axes and unit provenance; no assumed missing property and no alteration to legacy runs. Timoshenko stiffness should cover rotations, releases, springs, element orientation, loads, member force recovery, and export; qualify both shear-enabled and no-shear limits.
2. Provide a selectable reference two-update method separate from a converged equilibrium solver. Validate against short/deep and slender cantilevers, simply supported UDL beams, multi-span frames, rotated axes, release and stability cases. Report physical equilibrium separately. Do not treat published finite-step numbers as a physically converged result.
3. Full workbench native/browser/export regression gates, independently audited physical equilibrium, and actual licensed STAAD comparison before release. The current production solver remains unchanged until explicitly approved.
