"""Eurocode 3 (EN 1993-1-1 / -1-8) and Eurocode 2 (EN 1992-1-1 / -4) engineering checks.

Isolated GCC greenfield code basis (PDO / ADNOC / QCS workflows). Never blends
BS 5950 partial factors or resistance formulas with Eurocode checks.
"""
from __future__ import annotations

from dataclasses import replace
import math
from core.bs_sections import BS_SECTIONS, BSSection
from core.bs5950_check import compute_torsional_stresses_mpa
from core.bs5950_welds import _weld_group_properties_mm
from core.engineering_db import MATERIALS_CATALOG
from core.open_section_warping import sectorial_properties


_EC_CFG = MATERIALS_CATALOG["bases"]["EUROCODE_EN1993_EN1992"]
_GAMMA_M0 = _EC_CFG["partial_factors"]["gamma_M0"]
_GAMMA_M1 = _EC_CFG["partial_factors"]["gamma_M1"]
_GAMMA_M2 = _EC_CFG["partial_factors"]["gamma_M2"]


def get_fy_fu_ec3(grade: str, thickness_m: float) -> tuple[float, float, float]:
    """Return (fy_mpa, fu_mpa, beta_w) per EN 10025-2 / EN 1993-1-1 Table 3.1."""
    g = grade.upper()
    if g not in _EC_CFG["steel_grades"]:
        raise ValueError(f"Unsupported Eurocode steel grade: {grade}")
    spec = _EC_CFG["steel_grades"][g]
    t_mm = thickness_m * 1000.0
    for step in spec["thickness_steps_mm"]:
        if t_mm <= step["max_t_mm"]:
            return float(step["fy_mpa"]), float(step["fu_mpa"]), float(spec["beta_w"])
    last = spec["thickness_steps_mm"][-1]
    return float(last["fy_mpa"]), float(last["fu_mpa"]), float(spec["beta_w"])


def classify_section_ec3(sec: BSSection, fy_mpa: float, compression: bool = False) -> str:
    """EN 1993-1-1 Table 5.2 cross-section classification (eps = sqrt(235 / fy))."""
    eps = math.sqrt(235.0 / fy_mpa)
    st = sec.section_type.upper()

    if st == "CHS":
        dt = sec.D / sec.t
        if dt <= 50.0 * eps * eps:
            return "Class 1"
        if dt <= 70.0 * eps * eps:
            return "Class 2"
        if dt <= 90.0 * eps * eps:
            return "Class 3"
        return "Class 4"

    if st in {"UC", "UB"}:
        # EN 1993-1-1 Table 5.2: widths of the flat flange outstand and
        # web between fillets. Unknown radius receives no radius credit.
        r = sec.root_radius_m if sec.root_radius_source and sec.root_radius_m is not None else 0.0
        c_f = (sec.B - sec.t - 2.0 * r) / (2.0 * sec.T)
        c_w = (sec.D - 2.0 * sec.T - 2.0 * r) / sec.t
        w_lim = (33.0, 38.0, 42.0) if compression else (72.0, 83.0, 124.0)
        if c_f <= 9.0 * eps and c_w <= w_lim[0] * eps:
            return "Class 1"
        if c_f <= 10.0 * eps and c_w <= w_lim[1] * eps:
            return "Class 2"
        if c_f <= 14.0 * eps and c_w <= w_lim[2] * eps:
            return "Class 3"
        return "Class 4"

    if st == "PFC":
        c_f = (sec.B - sec.t) / sec.T
        c_w = (sec.D - 2.0 * sec.T) / sec.t
        w_lim = (33.0, 38.0, 42.0) if compression else (72.0, 83.0, 124.0)
        if c_f <= 9.0 * eps and c_w <= w_lim[0] * eps:
            return "Class 1"
        if c_f <= 10.0 * eps and c_w <= w_lim[1] * eps:
            return "Class 2"
        if c_f <= 14.0 * eps and c_w <= w_lim[2] * eps:
            return "Class 3"
        return "Class 4"

    if st in {"SHS", "RHS"}:
        flat = (max(sec.D, sec.B) - 3.0 * sec.t) / sec.t
        if flat <= 33.0 * eps:
            return "Class 1"
        if flat <= 38.0 * eps:
            return "Class 2"
        if flat <= 42.0 * eps:
            return "Class 3"
        return "Class 4"

    # Equal angles (EA): Table 5.2 Sheet 3
    if sec.D / sec.T <= 15.0 * eps and (sec.D + sec.B) / (2.0 * sec.T) <= 11.5 * eps:
        return "Class 3"
    return "Class 4"


def _ec3_buckling_chi(lam_bar: float, alpha: float) -> float:
    """EN 1993-1-1 Cl. 6.3.1.2 reduction factor chi."""
    if lam_bar <= 0.2:
        return 1.0
    phi = 0.5 * (1.0 + alpha * (lam_bar - 0.2) + lam_bar * lam_bar)
    return min(1.0, 1.0 / (phi + math.sqrt(max(phi * phi - lam_bar * lam_bar, 1e-12))))


def _ec3_alpha(sec: BSSection, axis: str) -> float:
    """EN 1993-1-1 Table 6.2 buckling curves (a=0.21, b=0.34, c=0.49)."""
    st = sec.section_type.upper()
    if st in {"CHS", "SHS", "RHS"}:
        return 0.21
    if st in {"UB", "UC"}:
        ratio = sec.D / sec.B
        if ratio > 1.2:
            return 0.21 if axis == "x" else 0.34
        return 0.34 if axis == "x" else 0.49
    return 0.49


def _rhs_ltb_screen(sec: BSSection) -> tuple[float, str]:
    """Conservative screening policy, not a National Annex implementation.

    SCI P362 Table 6.6 (UK NA to EN 1993-1-1 §6.3.2.3) identifies
    hot-finished profiles by h/b: b through 2, c through 3.1, then d.
    This generic EN screening path retains c rather than taking b credit,
    and uses conservative d where geometry or hot-finished identity precludes c.
    The existing elastic Mcr and reduction method are not the UK NA method.
    """
    locked = BS_SECTIONS.get(sec.name)
    # u/x are explicitly nonapplicable to RHS; omission of their legacy
    # placeholders cannot change catalogue identity or resistance.
    hot_finished = (locked is not None and replace(locked, u=None, x=None) == replace(sec, u=None, x=None)
                    and bool(sec.source_line)
                    and sec.source.startswith("SCI P363 hot finished hollow properties EN 10210;"))
    if not hot_finished and sec.name.startswith("SUP-"):
        from core.published_supplement import registry
        # The immutable registry itself requires EN 10210 hot-finished for RHS.
        hot_finished = registry().get(sec.name) == sec
    if hot_finished and sec.D / sec.B <= 3.1:
        return 0.49, "RHS curve c screening only (verified hot-finished, h/b ≤ 3.1; no curve b credit)"
    return 0.76, "RHS curve d screening only (h/b > 3.1 or hot-finished provenance not established)"


def check_member_ec3(
    sec: BSSection,
    forces: dict,
    grade: str = "S275",
    use_exact_m_factors: bool = True,
    *, clause_trace: dict | None = None,
) -> dict:
    """Perform EN 1993-1-1 member resistance, buckling, LTB & torsion screening."""
    fy_nom, fu_nom, _ = get_fy_fu_ec3(grade, max(sec.t, sec.T))
    actual_E = float(forces.get("E_mpa", _EC_CFG["default_E_mpa"]))
    if not math.isfinite(actual_E) or actual_E <= 0:
        raise ValueError("Invalid elastic modulus")
    actual_G = float(forces.get("G_mpa", actual_E / (2.0 * (1.0 + _EC_CFG["poisson_ratio"]))))

    if not math.isfinite(actual_G) or actual_G <= 0:
        raise ValueError("Invalid shear modulus")

    f_comp = max(forces.get("F_comp_kn", 0.0), 0.0)
    f_tens = max(forces.get("F_tens_kn", 0.0), 0.0)
    sec_class = classify_section_ec3(sec, fy_nom, f_comp > 0)
    is_plastic = sec_class in {"Class 1", "Class 2"}
    is_slender = sec_class == "Class 4"

    # Conservative Class 4 effective-width screening factor
    eps = math.sqrt(235.0 / fy_nom)
    st = sec.section_type.upper()
    c4_factor = 1.0
    if is_slender:
        if st == "CHS":
            c4_factor = min((90.0 * eps * eps / max(sec.D / sec.t, 1e-9)) ** 2, 1.0)
        elif st in {"SHS", "RHS"}:
            c4_factor = min((42.0 * eps / max((max(sec.D, sec.B) - 3.0 * sec.t) / sec.t, 1e-9)) ** 2, 1.0)
        else:
            c4_factor = min((14.0 * eps / max((sec.B / (2.0 if st in {"UC", "UB"} else 1.0)) / sec.T, 1e-9)) ** 2, 1.0)

    fy_eff = fy_nom * c4_factor
    fy_kn_m2 = fy_eff * 1000.0
    if st == "EA":
        is_plastic = False

    if st == "CHS":
        av_y = (2.0 / math.pi) * sec.A
        av_z = av_y
    elif st in {"SHS", "RHS"}:
        av_y = sec.A * sec.D / (sec.D + sec.B)
        av_z = sec.A * sec.B / (sec.D + sec.B)
    elif st == "EA":
        av_y = sec.t * sec.D
        av_z = sec.T * sec.B
    elif st in {"UB", "UC"}:
        # EN 1993-1-1 §6.2.6(3); SCI P364 Example 4, §4.7.2.
        r = sec.root_radius_m if sec.root_radius_source and sec.root_radius_m is not None else 0.0
        h_w = sec.D - 2.0 * sec.T
        av_y = max(sec.A - 2.0 * sec.B * sec.T + (sec.t + 2.0 * r) * sec.T, h_w * sec.t)  # eta = 1.0 screening
        av_z = sec.A - sec.t * h_w
    else:  # parallel-flange channel; no sourced root radius available
        av_y = sec.A - 2.0 * sec.B * sec.T + sec.t * sec.T  # no radius credit
        av_z = sec.A - sec.t * (sec.D - 2.0 * sec.T)
    if min(av_y, av_z) <= 0:
        raise ValueError("Nonpositive shear area; verify section geometry")

    v_pl_y = av_y * (fy_nom * 1000.0 / math.sqrt(3.0)) / _GAMMA_M0
    v_pl_z = av_z * (fy_nom * 1000.0 / math.sqrt(3.0)) / _GAMMA_M0
    ur_shear_y = abs(forces["Vy_kn"]) / v_pl_y
    ur_shear_z = abs(forces["Vz_kn"]) / v_pl_z
    ur_shear = max(ur_shear_y, ur_shear_z)
    if clause_trace is not None:
        clause_trace.update({"Vy_kn":float(forces["Vy_kn"]),"Vz_kn":float(forces["Vz_kn"]),
                            "Av_y_m2":av_y,"Av_z_m2":av_z,"strength_mpa":fy_nom,
                            "resistance_y_kn":v_pl_y,"resistance_z_kn":v_pl_z,"ur_y":ur_shear_y,"ur_z":ur_shear_z,"ur":ur_shear})


    wy = sec.Sxx if is_plastic else sec.Zxx
    wz = sec.Syy if is_plastic else sec.Zyy
    mc_y_rd = (wy * fy_kn_m2) / _GAMMA_M0
    mc_z_rd = (wz * fy_kn_m2) / _GAMMA_M0

    if ur_shear_y > 0.5:
        rho_v = (2.0 * ur_shear_y - 1.0) ** 2
        mc_y_rd = max(mc_y_rd * (1.0 - rho_v * (sec.t * sec.D / sec.A)), 1e-9)
    if ur_shear_z > 0.5:
        rho_z = (2.0 * ur_shear_z - 1.0) ** 2
        mc_z_rd = max(mc_z_rd * (1.0 - rho_z), 1e-9)

    L_seg = max(forces.get("L_m", 1.0), 0.05)
    le_x = max(forces.get("Le_x_m", L_seg * forces.get("le_factor", 1.0)), 0.05)
    le_y = max(forces.get("Le_y_m", L_seg * forces.get("le_factor", 1.0)), 0.05)
    l_ltb = max(forces.get("L_ltb_m", le_y), 0.05)

    t_knm = abs(forces.get("T_knm", 0.0))
    tau_t_mpa, sigma_w_mpa, torsion_basis = compute_torsional_stresses_mpa(sec, t_knm, span_m=l_ltb)
    from core.open_section_warping import fixed_free_warping
    warping = fixed_free_warping(sec, t_knm, l_ltb, actual_E, actual_G)
    if warping is not None:
        sigma_w_mpa = warping["root_sigma_mpa"]
    tau_v_mpa = math.hypot((abs(forces["Vy_kn"]) * 1000.0) / (av_y * 1e6), (abs(forces["Vz_kn"]) * 1000.0) / (av_z * 1e6))
    tau_allow_mpa = (fy_nom / math.sqrt(3.0)) / _GAMMA_M0
    ur_torsion = (tau_t_mpa + tau_v_mpa) / tau_allow_mpa
    ur_warping = sigma_w_mpa / (fy_eff / _GAMMA_M0)

    lam_1 = math.pi * math.sqrt(actual_E / fy_eff)
    lam_bar_x = (le_x / sec.rxx) / lam_1
    lam_bar_y = (le_y / sec.ryy) / lam_1
    chi_x = _ec3_buckling_chi(lam_bar_x, _ec3_alpha(sec, "x"))
    chi_y = _ec3_buckling_chi(lam_bar_y, _ec3_alpha(sec, "y"))

    n_pl_rd = sec.A * fy_kn_m2 / _GAMMA_M0
    n_b_x_rd = chi_x * sec.A * fy_kn_m2 / _GAMMA_M1
    n_b_y_rd = chi_y * sec.A * fy_kn_m2 / _GAMMA_M1

    rhs_ltb_basis = None
    alpha_lt = None
    if st in {"CHS", "SHS"}:
        chi_lt = 1.0
        m_cr = float("inf")
        mb_rd = mc_y_rd
    else:
        sp = sectorial_properties(sec)
        cw = sp["Cw_m6"] if sp else 0.0
        e_kn = actual_E * 1000.0
        g_kn = actual_G * 1000.0
        # Conservative C1 = 1.0 (uniform moment) unless physical-span gradient verified.
        m_cr = (math.pi / l_ltb) * math.sqrt(e_kn * sec.Iyy * (g_kn * sec.J + (math.pi ** 2) * e_kn * cw / (l_ltb ** 2)))
        lam_lt = math.sqrt((wy * fy_kn_m2) / max(m_cr, 1e-12))
        if st == "RHS":
            alpha_lt, rhs_ltb_basis = _rhs_ltb_screen(sec)
        else:
            alpha_lt = 0.34 if st in {"UB", "UC"} and (sec.D / sec.B) <= 2.0 else 0.49 if st in {"UB", "UC"} else 0.76
        chi_lt = _ec3_buckling_chi(lam_lt, alpha_lt)
        mb_rd = min(chi_lt * wy * fy_kn_m2 / _GAMMA_M1, mc_y_rd)

    m_y_ed = abs(forces["Mx_knm"])  # Strong/major axis moment in existing force dict
    m_z_ed = abs(forces["My_knm"])  # Weak/minor axis moment in existing force dict

    ur_local = (max(f_comp, f_tens) / n_pl_rd) + (m_y_ed / mc_y_rd) + (m_z_ed / mc_z_rd) + ur_warping

    # EN 1993-1-1 Cl. 6.3.3 Equations (6.61) and (6.62) conservative C_m = 1.0 upper-bound screening
    ny_rat = f_comp / max(n_b_x_rd, 1e-12)
    nz_rat = f_comp / max(n_b_y_rd, 1e-12)
    k_yy = min(1.0 + 0.8 * min(lam_bar_x, 1.0) * ny_rat, 1.0 + 0.8 * ny_rat)
    k_yz = 0.6 * min(1.0 + 1.4 * min(lam_bar_y, 1.0) * nz_rat, 1.0 + 1.4 * nz_rat)
    k_zy = 0.8 * k_yy
    k_zz = min(1.0 + 1.4 * min(lam_bar_y, 1.0) * nz_rat, 1.0 + 1.4 * nz_rat)
    eq_661 = ny_rat + k_yy * (m_y_ed / mb_rd) + k_yz * (m_z_ed / mc_z_rd) + ur_warping
    eq_662 = nz_rat + k_zy * (m_y_ed / mb_rd) + k_zz * (m_z_ed / mc_z_rd) + ur_warping
    ur_buckling = max(eq_661, eq_662)

    gov_ur = max(ur_shear, ur_torsion, ur_local, ur_buckling)

    review = [sec.source + "; confirm EN 10210/10025 product certificate & actual restraint lengths"]
    if st in {"UB", "UC"}:
        if sec.root_radius_source and sec.root_radius_m is not None:
            review.append(f"EC3 Table 5.2 root radius {1000 * sec.root_radius_m:g} mm: {sec.root_radius_source}")
        else:
            review.append("EC3 Table 5.2 rolled root radius unknown; conservative no-radius-credit screening")
    review.append("Eurocode 3 Cl. 6.3.3 screening uses conservative C_m=1.0 upper bound; verify Method 1/2 gradient factors")
    if is_slender:
        review.append("Class 4 effective-area reduction requires full EN 1993-1-5 plate buckling check")
    if rhs_ltb_basis:
        review.append(rhs_ltb_basis)
    if st == "PFC":
        review.append("Channel web shear area uses no root-radius credit; verify actual root geometry")
    if st in {"EA", "PFC"}:
        review.append("Open asymmetric section shear-center/flexural-torsional buckling requires project verification")
    if t_knm > 1e-6:
        review.append("Torsion/warping interaction Cl. 6.2.7 requires project boundary verification")

    calc_steps = [
        f"EN 1993-1-1 Table 3.1/5.2 ({grade}, t={max(sec.t, sec.T)*1000:.1f} mm): fy={fy_nom:.1f} MPa, fu={fu_nom:.1f} MPa -> {sec_class}",
        f"Cl. 6.2.6 Shear: Vy={abs(forces['Vy_kn']):.1f}/{v_pl_y:.1f} kN, Vz={abs(forces['Vz_kn']):.1f}/{v_pl_z:.1f} kN -> UR={ur_shear:.3f}",
        f"Cl. 6.2.7 Torsion ({torsion_basis}): tau_t+v={tau_t_mpa+tau_v_mpa:.1f} <= {tau_allow_mpa:.1f} MPa (UR={ur_torsion:.3f}), sigma_w={sigma_w_mpa:.1f} MPa",
        f"Cl. 6.3.1 Buckling (E={actual_E:.0f} MPa): chi_x={chi_x:.3f} (Nb,x={n_b_x_rd:.1f} kN), chi_y={chi_y:.3f} (Nb,y={n_b_y_rd:.1f} kN)",
        f"Cl. 6.3.2 LTB (L_LT={l_ltb:.2f} m, C1=1.0): chi_LT={chi_lt:.3f} -> Mb,Rd={mb_rd:.1f} kN·m",
        f"Cl. 6.3.3 Interaction ({forces.get('combo', 'Envelope')}): Eq6.61={eq_661:.3f}, Eq6.62={eq_662:.3f}, Local={ur_local:.3f} -> Gov UR={gov_ur:.3f}",
    ]

    return {
        "Code Basis": "EUROCODE_EN1993_EN1992",
        "Review warnings": "; ".join(review),
        "Section": sec.name,
        "Class": sec_class,
        "Gov. Combo": forces.get("combo", forces.get("gov_combo", "ULS")),
        "fy (MPa)": round(fy_eff, 1),
        "Mx (kN·m)": round(m_y_ed, 2),
        "My (kN·m)": round(m_z_ed, 2),
        "T (kN·m)": round(t_knm, 2),
        "F_comp (kN)": round(f_comp, 2),
        "Shear UR": round(ur_shear, 3),
        "Torsion UR": round(ur_torsion, 3),
        "Local UR": round(ur_local, 3),
        "Buckling UR": round(ur_buckling, 3),
        "Gov. UR": gov_ur,
        "Av_y (m2)": av_y,
        "Av_z (m2)": av_z,
        "Vpl_y,Rd (kN)": v_pl_y,
        "LTB alpha": alpha_lt,
        "RHS LTB screening basis": rhs_ltb_basis,
        "Elastic Euler x (kN)": math.pi ** 2 * actual_E * 1000.0 * sec.Ixx / le_x ** 2,
        "Elastic Euler y (kN)": math.pi ** 2 * actual_E * 1000.0 * sec.Iyy / le_y ** 2,
        "FEA E (MPa)": actual_E,
        "Nominal resistance E (MPa)": _EC_CFG["default_E_mpa"],
        "Pc_x (kN)": n_b_x_rd,
        "Pc_y (kN)": n_b_y_rd,
        "Mcx (kNm)": mc_y_rd,
        "Mcy (kNm)": mc_z_rd,
        "Status": "FAIL" if gov_ur > 1.0 else "REVIEW",
        "calc_steps": calc_steps,
    }


def evaluate_member_combos_ec3(
    sec: BSSection,
    member_data: dict,
    grade: str = "S275",
    use_exact_m_factors: bool = True,
    *, capture_case_checks: bool = False,
    clause_trace: dict | None = None,
) -> dict:
    """Evaluate every concurrent ULS combo per EN 1993-1-1 and return the governing check."""
    combo_map = member_data.get("combo_forces")
    if not combo_map:
        return check_member_ec3(sec, member_data, grade=grade, use_exact_m_factors=use_exact_m_factors)
    best_chk = None
    all_warnings = set()
    case_checks = {}
    if capture_case_checks:
        from core.workbench_check_receipt import compact_case_check
    for cname, c_forces in combo_map.items():
        merged = {**member_data, **c_forces, "combo": cname}
        chk = check_member_ec3(sec, merged, grade=grade, use_exact_m_factors=use_exact_m_factors, clause_trace=clause_trace.setdefault(cname,{}) if clause_trace is not None else None)
        if capture_case_checks:
            case_checks[cname] = compact_case_check(chk)
        if chk.get("Review warnings"):
            all_warnings.update(chk["Review warnings"].split("; "))
        if best_chk is None or chk["Gov. UR"] > best_chk["Gov. UR"]:
            best_chk = chk
    best_chk["Review warnings"] = "; ".join(sorted(all_warnings))
    if capture_case_checks:
        best_chk["case_checks"] = case_checks
    return best_chk


def check_fillet_weld_ec3(
    sec: BSSection,
    axial_kn: float,
    shear_y_kn: float,
    shear_z_kn: float,
    moment_x_knm: float,
    moment_y_knm: float,
    torque_knm: float = 0.0,
    leg_mm: float = 8.0,
    grade: str = "S275",
    joint_label: str = "All-Around Joint Weld",
) -> dict:
    """EN 1993-1-8 Cl. 4.5.3.3 simplified fillet weld resultant check."""
    _, fu_mpa, beta_w = get_fy_fu_ec3(grade, max(sec.t, sec.T))
    if not math.isfinite(leg_mm) or leg_mm <= 0:
        raise ValueError("Invalid weld leg")
    throat_mm = 0.7 * leg_mm
    f_vw_d = (fu_mpa / math.sqrt(3.0)) / (beta_w * _GAMMA_M2)
    Aw, Zwx, Zwy, Jw = _weld_group_properties_mm(sec, throat_mm)
    f_direct = (abs(axial_kn) * 1000.0) / Aw + (abs(moment_x_knm) * 1e6) / Zwx + (abs(moment_y_knm) * 1e6) / Zwy
    r_max_mm = sec.D * 500.0 if sec.section_type == "CHS" else math.hypot(sec.D * 500.0, sec.B * 500.0)
    if sec.section_type in {"PFC", "EA"}:
        from core.weld_geometry import line_properties, open_profile
        r_max_mm = line_properties(open_profile(sec), throat_mm)[4]
    f_shear = (math.hypot(shear_y_kn, shear_z_kn) * 1000.0) / Aw + (abs(torque_knm) * 1e6 * r_max_mm) / max(Jw, 1.0)
    f_res = math.hypot(f_direct, f_shear)
    ur = f_res / f_vw_d
    return {
        "Code Basis": "EUROCODE_EN1993_EN1992",
        "Joint": joint_label,
        "Weld Spec": f"{int(leg_mm)} mm CFW (EN 1993-1-8 {grade}, beta_w={beta_w})",
        "Throat a (mm)": round(throat_mm, 2),
        "f_normal (MPa)": round(f_direct, 1),
        "f_shear (MPa)": round(f_shear, 1),
        "f_res (MPa)": round(f_res, 1),
        "Allow f_vw,d (MPa)": round(f_vw_d, 1),
        "Weld UR": ur,
        "Status": "FAIL" if ur > 1.0 else "REVIEW",
        "calc_steps": [
            f"EN 1993-1-8 Cl. 4.5.3.3 ({joint_label}): fu={fu_mpa:.0f} MPa, beta_w={beta_w}, gamma_M2={_GAMMA_M2} -> f_vw,d={f_vw_d:.1f} MPa",
            f"Vector resultant f_res = {f_res:.1f} MPa <= {f_vw_d:.1f} MPa -> UR = {ur:.3f}",
        ],
    }


def evaluate_joint_welds_ec3(members: dict, sections: dict, leg_mm: float, grade: str) -> dict:
    """Screen every member end and concurrent ULS action under EN 1993-1-8."""
    results = []
    for name, meta in members.items():
        for combo, forces in meta["combo_forces"].items():
            for station in (forces["signed_station_actions"][0], forces["signed_station_actions"][-1]):
                v = station["section"]
                res = check_fillet_weld_ec3(
                    sections[meta["section"]],
                    v["N_compression_kn"],
                    v["Vy_kn"],
                    v["Vz_kn"],
                    v["M_major_knm"],
                    v["M_minor_knm"],
                    v["T_knm"],
                    leg_mm,
                    grade,
                    joint_label=f"{name} end {station['fraction']:.0f}",
                )
                res.update({"Member": name, "Combo": combo, "End": station["fraction"]})
                results.append(res)
    best = max(results, key=lambda v: v["Weld UR"])
    return {
        **best,
        "Status": "FAIL" if best["Weld UR"] > 1.0 else "REVIEW",
        "Review warnings": "EN 1993-1-8 full-perimeter end screen; verify actual weld access, directional components, and local joint stiffness.",
        "End checks": results,
    }
