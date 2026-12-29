from __future__ import annotations

import math
from core.bs_sections import BSSection


def get_py_mpa(grade: str, thickness_m: float) -> float:
    """BS 5950-1:2000 Table 9 design strength py (N/mm^2 = MPa)."""
    t_mm = thickness_m * 1000.0
    g = grade.upper()
    if g == "S275":
        if t_mm <= 16.0:
            return 275.0
        if t_mm <= 40.0:
            return 265.0
        return 255.0
    if g == "S355":
        if t_mm <= 16.0:
            return 355.0
        if t_mm <= 40.0:
            return 345.0
        return 335.0
    raise ValueError(f"Unsupported steel grade: {grade}")


def classify_section_bs5950(sec: BSSection, py_mpa: float, compression: bool = False) -> str:
    """BS 5950-1:2000 Table 11 cross-section classification (UC, UB, PFC, SHS, RHS, CHS, EA)."""
    eps = math.sqrt(275.0 / py_mpa)
    st = sec.section_type.upper()

    if st == "CHS":
        dt = sec.D / sec.t
        if dt <= 40.0 * (eps ** 2):
            return "Class 1 (Plastic)"
        if dt <= 50.0 * (eps ** 2):
            return "Class 2 (Compact)"
        if dt <= (80.0 if compression else 140.0) * (eps ** 2):
            return "Class 3 (Semi-compact)"
        return "Class 4 (Slender)"

    if st in {"UC", "UB"}:
        outstand_ratio = (sec.B / 2.0) / sec.T
        web_ratio = (sec.D - 2.0 * sec.T) / sec.t
        if outstand_ratio <= 9.0 * eps and web_ratio <= (40.0 if compression else 80.0) * eps:
            return "Class 1 (Plastic)"
        if outstand_ratio <= 10.0 * eps and web_ratio <= (40.0 if compression else 100.0) * eps:
            return "Class 2 (Compact)"
        if outstand_ratio <= 15.0 * eps and web_ratio <= (40.0 if compression else 120.0) * eps:
            return "Class 3 (Semi-compact)"
        return "Class 4 (Slender)"

    if st == "PFC":
        outstand_ratio = sec.B / sec.T
        web_ratio = (sec.D - 2.0 * sec.T) / sec.t
        if outstand_ratio <= 9.0 * eps and web_ratio <= (40.0 if compression else 80.0) * eps:
            return "Class 1 (Plastic)"
        if outstand_ratio <= 10.0 * eps and web_ratio <= (40.0 if compression else 100.0) * eps:
            return "Class 2 (Compact)"
        if outstand_ratio <= 15.0 * eps and web_ratio <= (40.0 if compression else 120.0) * eps:
            return "Class 3 (Semi-compact)"
        return "Class 4 (Slender)"

    if st in {"SHS", "RHS"}:
        flat_ratio = (max(sec.D, sec.B) - 3.0 * sec.t) / sec.t
        if flat_ratio <= 28.0 * eps:
            return "Class 1 (Plastic)"
        if flat_ratio <= 32.0 * eps:
            return "Class 2 (Compact)"
        if flat_ratio <= 40.0 * eps:
            return "Class 3 (Semi-compact)"
        return "Class 4 (Slender)"

    leg_ratio = sec.D / sec.T
    if leg_ratio <= 9.0 * eps:
        return "Class 1 (Plastic)"
    if leg_ratio <= 10.0 * eps:
        return "Class 2 (Compact)"
    if leg_ratio <= 15.0 * eps:
        return "Class 3 (Semi-compact)"
    return "Class 4 (Slender)"


def class4_strength_reduction_factor(sec: BSSection, py_mpa: float, compression: bool = False) -> float:
    """BS 5950-1:2000 Cl. 3.6.2.2 conservative effective strength factor for Class 4 slender sections."""
    eps = math.sqrt(275.0 / py_mpa)
    st = sec.section_type.upper()
    if st == "CHS":
        limit = (80.0 if compression else 140.0) * (eps ** 2)
        actual = sec.D / sec.t
    elif st in {"UC", "UB"}:
        limit = 15.0 * eps
        actual = max((sec.B / 2.0) / sec.T, (sec.D - 2*sec.T)/sec.t * 15.0/(40.0 if compression else 120.0))
    elif st == "PFC":
        limit = 15.0 * eps
        actual = max(sec.B / sec.T, (sec.D - 2*sec.T)/sec.t * 15.0/(40.0 if compression else 120.0))
    elif st in {"SHS", "RHS"}:
        limit = 40.0 * eps
        actual = (max(sec.D, sec.B) - 3.0 * sec.t) / sec.t
    else:
        limit = 15.0 * eps
        actual = sec.D / sec.T
    if actual <= limit:
        return 1.0
    return min((limit / actual) ** 2, 1.0)


def _robertson_alpha(sec_type: str, axis: str) -> float:
    """BS 5950-1:2000 Table 24 Robertson constant a (curves a=2.0, b=3.5, c=5.5)."""
    st = sec_type.upper()
    if st in {"CHS", "SHS", "RHS"}:
        return 2.0
    if st == "UB":
        return 2.0 if axis == "x" else 3.5
    if st == "UC":
        return 3.5 if axis == "x" else 5.5
    return 5.5


def perry_robertson_pc(py_mpa: float, lam: float, alpha_a: float) -> float:
    """BS 5950-1:2000 Annex C.1 compressive strength pc (MPa)."""
    E = 205000.0
    lam_0 = 0.2 * math.pi * math.sqrt(E / py_mpa)
    if lam <= lam_0:
        return py_mpa
    pE = (math.pi ** 2 * E) / (lam ** 2)
    eta = alpha_a * (lam - lam_0) / 1000.0
    phi = (py_mpa + (eta + 1.0) * pE) / 2.0
    return (pE * py_mpa) / (phi + math.sqrt(max(phi ** 2 - pE * py_mpa, 1e-9)))


def slenderness_factor_v(lam_y: float, torsional_index_x: float) -> float:
    """BS 5950-1:2000 Annex B.2.5 slenderness factor v for equal-flange rolled sections."""
    if torsional_index_x <= 0.1:
        return 1.0
    ratio = lam_y / torsional_index_x
    return 1.0 / ((1.0 + 0.05 * (ratio ** 2)) ** 0.25)


def ltb_pb(py_mpa: float, lam_lt: float) -> float:
    """BS 5950-1:2000 Annex B.2.1 bending strength pb (MPa) for rolled sections."""
    E = 205000.0
    lam_l0 = 0.4 * math.sqrt((math.pi ** 2 * E) / py_mpa)
    if lam_lt <= lam_l0:
        return py_mpa
    pE = (math.pi ** 2 * E) / (lam_lt ** 2)
    eta_lt = 0.007 * (lam_lt - lam_l0)
    phi_lt = (py_mpa + (eta_lt + 1.0) * pE) / 2.0
    return (pE * py_mpa) / (phi_lt + math.sqrt(max(phi_lt ** 2 - pE * py_mpa, 1e-9)))


def compute_m_lt_table18(m2: float, m3: float, m4: float, m_max: float) -> float:
    """BS 5950-1:2000 Table 18 equivalent uniform moment factor m_LT (Cl. 4.3.6.6)."""
    if m_max <= 1e-6:
        return 1.0
    m_lt = 0.2 + (0.15 * abs(m2) + 0.50 * abs(m3) + 0.15 * abs(m4)) / m_max
    return max(min(m_lt, 1.0), 0.44)


def compute_m_x_table26(m_start: float, m_end: float) -> float:
    """BS 5950-1:2000 Table 26 equivalent uniform moment factor m_x for linear end-moment gradient."""
    m_big = max(abs(m_start), abs(m_end))
    if m_big <= 1e-6:
        return 1.0
    if abs(m_start) >= abs(m_end):
        beta = m_end / m_start
    else:
        beta = m_start / m_end
    beta = max(min(beta, 1.0), -1.0)
    m_x = 0.60 + (0.40 if beta >= 0 else 0.20) * beta
    return max(min(m_x, 1.0), 0.40)


def compute_torsional_stresses_mpa(
    sec: BSSection,
    torque_knm: float,
    span_m: float = 2.0,
    *,
    include_warping: bool = True,
) -> tuple[float, float, str]:
    """Compute St. Venant/Bredt-Batho shear stress tau_t (MPa) and SCI P385 warping normal stress sigma_w (MPa)."""
    T_nmm = abs(torque_knm) * 1e6
    if T_nmm < 1e-6:
        return 0.0, 0.0, "Zero torsion"
    st = sec.section_type.upper()
    if st == "CHS":
        # Closed circular annulus: exact elastic peak shear (outer radius).
        tau = T_nmm * sec.D * 500.0 / (sec.J * 1e12)
        return tau, 0.0, "Circular annulus elastic torsion: tau_max = T*r_outer/J"
    if st in {"SHS", "RHS"}:
        A_m = ((sec.D - sec.t) * 1000.0) * ((sec.B - sec.t) * 1000.0)
        tau = T_nmm / (2.0 * A_m * (sec.t * 1000.0))
        return tau, 0.0, "Bredt-Batho closed hollow: tau_t = T / (2*A_m*t)"

    t_max_mm = max(sec.T, sec.t) * 1000.0
    J_mm4 = max(sec.J * 1e12, 1e-3)
    tau = (T_nmm * t_max_mm) / J_mm4
    if not include_warping:
        return tau, 0.0, "Open-section St. Venant stress"

    from core.open_section_warping import fixed_free_warping
    reference=fixed_free_warping(sec,torque_knm,span_m,205000.,205000./2.6)
    sigma_w=reference["root_sigma_mpa"] if reference else 0.
    return tau,sigma_w,"Open section St. Venant + fixed-free uniform-torque Vlasov reference (not frame warping)"



def compute_torsional_shear_mpa(sec: BSSection, torque_knm: float) -> tuple[float, str]:
    """Backwards-compatible wrapper returning (tau_t_mpa, basis_description)."""
    tau, _, basis = compute_torsional_stresses_mpa(sec, torque_knm)
    return tau, basis


def check_member_bs5950(
    sec: BSSection,
    forces: dict,
    grade: str = "S275",
    use_exact_m_factors: bool = True,
    *, clause_trace: dict | None = None,
) -> dict:
    """Perform BS 5950-1:2000 member check using physical buckling lengths and concurrent forces."""
    actual_E = float(forces.get("E_mpa", 205000.))
    actual_G = float(forces.get("G_mpa", actual_E / 2.6))
    if not math.isfinite(actual_E) or actual_E <= 0:
        raise ValueError("Invalid elastic modulus")
    if not math.isfinite(actual_G) or actual_G <= 0:
        raise ValueError("Invalid shear modulus")
    py_nom = get_py_mpa(grade, max(sec.t, sec.T))
    sec_class = classify_section_bs5950(sec, py_nom, forces.get("F_comp_kn", 0) > 0)
    is_plastic_compact = sec_class.startswith("Class 1") or sec_class.startswith("Class 2")
    is_slender = sec_class.startswith("Class 4")

    c4_factor = class4_strength_reduction_factor(sec, py_nom, forces.get("F_comp_kn", 0) > 0) if is_slender else 1.0
    py = py_nom * c4_factor
    py_kn_m2 = py * 1000.0
    st = sec.section_type.upper()
    if st == "EA":
        # SCI AD340 principal elastic moduli; no assumed plastic resistance.
        is_plastic_compact = False

    if st == "CHS":
        Av_y = 0.6 * sec.A
        Av_z = 0.6 * sec.A
    elif st in {"SHS", "RHS"}:
        Av_y = sec.A * sec.D / (sec.D + sec.B)
        Av_z = sec.A * sec.B / (sec.D + sec.B)
    elif st == "EA":
        Av_y = sec.t * sec.D
        Av_z = sec.T * sec.B
    else:
        Av_y = sec.t * sec.D
        Av_z = 2.0 * 0.9 * sec.B * sec.T

    Pv_y = 0.6 * (py_nom * 1000.0) * Av_y
    Pv_z = 0.6 * (py_nom * 1000.0) * Av_z
    ur_shear_y = abs(forces["Vy_kn"]) / Pv_y
    ur_shear_z = abs(forces["Vz_kn"]) / Pv_z
    ur_shear = max(ur_shear_y, ur_shear_z)
    if clause_trace is not None:
        clause_trace.update({"Vy_kn":float(forces["Vy_kn"]),"Vz_kn":float(forces["Vz_kn"]),
                            "Av_y_m2":Av_y,"Av_z_m2":Av_z,"strength_mpa":py_nom,
                            "resistance_y_kn":Pv_y,"resistance_z_kn":Pv_z,"ur_y":ur_shear_y,"ur_z":ur_shear_z,"ur":ur_shear})


    L_seg = max(forces.get("L_m", 1.0), 0.05)
    Le_x = max(forces.get("Le_x_m", L_seg * forces.get("le_factor", 1.0)), 0.05)
    Le_y = max(forces.get("Le_y_m", L_seg * forces.get("le_factor", 1.0)), 0.05)
    L_ltb = max(forces.get("L_ltb_m", Le_y), 0.05)

    T_knm = abs(forces.get("T_knm", 0.0))
    tau_t_mpa, sigma_w_mpa, torsion_basis = compute_torsional_stresses_mpa(sec, T_knm, span_m=L_ltb)
    from core.open_section_warping import fixed_free_warping
    warping=fixed_free_warping(sec,T_knm,L_ltb,actual_E,actual_G)
    if warping is not None: sigma_w_mpa=warping["root_sigma_mpa"]
    tau_v_mpa = math.hypot((abs(forces["Vy_kn"]) * 1000.0) / (Av_y * 1e6), (abs(forces["Vz_kn"]) * 1000.0) / (Av_z * 1e6))
    tau_allow_mpa = 0.6 * py_nom
    ur_torsion = (tau_t_mpa + tau_v_mpa) / tau_allow_mpa
    ur_warping_norm = sigma_w_mpa / py
    warping_flag = (st in {"UC", "UB", "PFC", "EA"}) and (T_knm >= 0.5)

    if is_plastic_compact:
        Mcx = min(py_kn_m2 * sec.Sxx, 1.2 * py_kn_m2 * sec.Zxx)
        Mcy = min(py_kn_m2 * sec.Syy, 1.2 * py_kn_m2 * sec.Zyy)
    else:
        Mcx = py_kn_m2 * sec.Zxx
        Mcy = py_kn_m2 * sec.Zyy

    high_shear_note = "Low shear (Fv <= 0.6 Pv): full Mcx applies"
    if ur_shear_y > 0.6:
        rho_v = (2.0 * ur_shear_y - 1.0) ** 2
        Sv_approx = (sec.t * (sec.D ** 2)) / 4.0
        Mcx = max(Mcx - py_kn_m2 * Sv_approx * rho_v, 1e-9)
        high_shear_note = f"High shear (Fv/Pv={ur_shear_y:.2f} > 0.6): reduced Mcx={Mcx:.1f} kN·m"

    if ur_shear_z > 0.6:
        rho_z = (2.0 * ur_shear_z - 1.0) ** 2
        # Screen using a bounded linear shear reserve; actual section-specific
        # interaction requires stress distribution/qualified shape properties.
        Mcy = max(Mcy * (1.0 - rho_z), 1e-9)
        high_shear_note += f"; minor-axis high shear screen Mcy={Mcy:.1f} kN·m"
    # Incomplete family-specific high shear/Class 4/warping rules remain explicitly provisional.
    lam_x = Le_x / sec.rxx
    lam_y = Le_y / sec.ryy
    pc_x = perry_robertson_pc(py, lam_x, _robertson_alpha(st, "x"))
    pc_y = perry_robertson_pc(py, lam_y, _robertson_alpha(st, "y"))
    pc = min(pc_x, pc_y)
    Pc_x = (pc_x * 1000.0) * sec.A
    Pc_y = (pc_y * 1000.0) * sec.A
    Pc = min(Pc_x, Pc_y)
    Pt = py_kn_m2 * sec.A

    v_factor = 1.0
    elastic_ltb_reference = None
    lam_lt_base = L_ltb / sec.ryy
    if st in {"CHS", "SHS"}:
        pb = py
        Mb = Mcx
    elif st in {"RHS","EA"}:
        # Unverified legacy u/x values are not section properties for these families.
        # Elastic uniform-moment simply supported, fork-ended reference (no warping credit).
        mcr = math.pi / L_ltb * math.sqrt(actual_E * 1000 * sec.Iyy * actual_G * 1000 * sec.J)
        elastic_ltb_reference = mcr
        # Map Mcr onto the nominal-E Annex B screening function below:
        # its pE = pi² E_nom / lambda² must equal Mcr / Zxx in MPa.
        lam_ref = math.sqrt(math.pi**2 * 205e6 * sec.Zxx / mcr)
        pb = ltb_pb(py,lam_ref)
        Mb = min(Mcx, mcr, pb*1000*sec.Zxx)
    else:
        v_factor = slenderness_factor_v(lam_lt_base, sec.x) if use_exact_m_factors else 1.0
        lam_lt = sec.u * v_factor * lam_lt_base
        pb = ltb_pb(py, lam_lt)
        modulus = sec.Sxx if is_plastic_compact else sec.Zxx
        Mb = min((pb * 1000.0) * modulus, Mcx)

    is_cant = bool(forces.get("is_cantilever", False))
    m_lt = 1.0
    m_x = 1.0
    # Conservative screening: no gradient benefit unless the actual restraint span is reconstructed.
    if use_exact_m_factors and not is_cant and forces.get("verified_restraint_span", False) and forces.get("moment_gradient_qualified", False):
        if "m_q2" in forces and "m_q3" in forces and "m_q4" in forces:
            m_lt = compute_m_lt_table18(forces["m_q2"], forces["m_q3"], forces["m_q4"], abs(forces["Mx_knm"]))
        if "m_start" in forces and "m_end" in forces:
            m_x = compute_m_x_table26(forces["m_start"], forces["m_end"])

    F_comp = max(forces.get("F_comp_kn", 0.0), 0.0)
    F_tens = max(forces.get("F_tens_kn", 0.0), 0.0)
    Mx = abs(forces["Mx_knm"])
    My = abs(forces["My_knm"])

    ur_local = (max(F_comp, F_tens) / Pt) + (Mx / Mcx) + (My / Mcy) + ur_warping_norm
    ur_buckling_ltb = (F_comp / Pc_y) + (m_lt * Mx / Mb) + (My / Mcy) + ur_warping_norm
    ur_buckling_inplane = (F_comp / Pc_x) + (m_x * Mx / Mcx) * (1 + 0.5 * F_comp / Pc_x) + (My / Mcy)
    # The below-limit equal-flange amplification is not defined at or
    # beyond either axial capacity. Keep the axis failure and the other
    # evaluated lower bounds; never substitute an artificial interaction UR.
    interaction = None
    interaction_axis_failure = False
    interaction_status = "NOT_APPLICABLE"
    if st in {"UC", "UB"}:
        fx, fy = F_comp / Pc_x, F_comp / Pc_y
        ur_buckling_ltb = max(ur_buckling_ltb, fy + m_lt * Mx / Mb + (My / Mcy) * (1 + fy) + ur_warping_norm)
        if Mx or My:
            interaction_axis_failure = max(fx, fy) >= 1.0
            if interaction_axis_failure:
                interaction_status = "NOT_EVALUATED_AXIAL_LIMIT"
            else:
                interaction_status = "EVALUATED"
                interaction = (Mx / Mcx * (1 + 0.5 * fx) / (1 - fx)
                               + My / Mcy * (1 + fy) / (1 - fy))
                ur_buckling_inplane = max(ur_buckling_inplane, interaction)
    ur_buckling = max(ur_buckling_ltb, ur_buckling_inplane)
    gov_ur = max(ur_shear, ur_torsion, ur_local, ur_buckling)

    c4_note = f" (Class 4 factor {c4_factor:.2f} -> pyr={py:.1f} MPa)" if is_slender else ""
    warp_note = f", sigma_w={sigma_w_mpa:.1f} MPa (UR={ur_warping_norm:.3f})" if sigma_w_mpa > 0.1 else ""

    calc_steps = [
        f"Table 9/11: Grade {grade}, T={sec.T*1000:.1f} mm -> py={py_nom:.1f} MPa{c4_note}; {sec_class}",
        f"Cl. 4.2.3 Shear: Vy={abs(forces['Vy_kn']):.1f}/{Pv_y:.1f} kN, Vz={abs(forces['Vz_kn']):.1f}/{Pv_z:.1f} kN -> Shear UR={ur_shear:.3f}",
        f"Torsion ({torsion_basis}): T={T_knm:.2f} kN·m -> tau_t={tau_t_mpa:.1f} + tau_v={tau_v_mpa:.1f} <= {tau_allow_mpa:.1f} MPa (UR={ur_torsion:.3f}){warp_note}",
        f"Cl. 4.2.5 Bending: {high_shear_note}; Mcx={Mcx:.1f} kN·m, Mcy={Mcy:.1f} kN·m",
        f"Annex C.1 Buckling: Le_x={Le_x:.2f} m (lam_x={lam_x:.1f}, pc_x={pc_x:.1f} MPa), Le_y={Le_y:.2f} m (lam_y={lam_y:.1f}, pc_y={pc_y:.1f} MPa) -> Pc={Pc:.1f} kN",
        f"Cl. 4.3.6 / Annex B LTB: L_ltb={L_ltb:.2f} m, v={v_factor:.3f}, m_LT={m_lt:.2f}, m_x={m_x:.2f}, pb={pb:.1f} MPa -> Mb={Mb:.1f} kN·m",
        f"Cl. 4.8.3 Interaction ({forces.get('combo', 'Envelope')}): Local UR={ur_local:.3f}, Buckling UR={ur_buckling:.3f} -> Governing UR={gov_ur:.3f}",
    ]

    review = [sec.source + "; confirm current supplied product dimensions"]
    if interaction_axis_failure:
        review.append("Axial capacity reached/exceeded; amplified interaction not evaluated. Governing UR is a lower bound from evaluated checks, not comparable to the amplified ratio below the axial limit")
        calc_steps.append(f"Axial ratios fx={fx:.6g}, fy={fy:.6g}: failure at the applicability limit; amplified interaction unavailable.")
    elif interaction is not None:
        calc_steps.append(f"Below-axis-limit amplified interaction UR={interaction:.6g}.")
    if not math.isclose(actual_E,205000.,rel_tol=1e-10):
        review.append("Configured FEA E differs from nominal 205000 MPa resistance basis; verify project resistance; Euler values use actual E")
    if st == "EA": review.append("Principal-axis FE orientation u/v aligned with model axes; actual leg orientation, eccentric connection and flexural-torsional buckling not qualified")
    if st == "PFC": review.append("Channel shear-center and minor section resistance not qualified")
    if is_slender or (st == "CHS" and F_comp > 0 and sec.D/sec.t > 80*275/py_nom): review.append("Effective Class 4 properties required")
    if forces.get("moment_gradient_qualified") is False:
        review.append("Physical-span gradient unqualified; m_LT=m_x=1")
        calc_steps.append("PS-01: physical-span moment gradient not qualified; m_LT=m_x=1.0 used.")
    if ur_shear > 0.6: review.append("Family-specific biaxial high shear resistance required")
    if warping_flag or (st in {"UC","UB","PFC","EA"} and T_knm > 1e-6): review.append("Warping boundary conditions not established")
    if st in {"UC","UB","PFC","EA","RHS"}: review.append("LTB effective restraint length and family method require verification")
    if st in {"EA","RHS"}: review.append("Elastic fork-ended torsional stability reference, not a verified Annex B family resistance")
    if F_comp > 0: review.append("Axial-stress-dependent classification and frame stability require verification")
    return {
        "Review warnings": "; ".join(review),
        "Section": sec.name,
        "Class": sec_class,
        "Gov. Combo": forces.get("combo", forces.get("gov_combo", "ULS")),
        "py (MPa)": round(py, 1),
        "Mx (kN·m)": round(Mx, 2),
        "My (kN·m)": round(My, 2),
        "T (kN·m)": round(T_knm, 2),
        "F_comp (kN)": round(F_comp, 2),
        "m_LT / v": f"{m_lt:.2f} / {v_factor:.2f}",
        "Shear UR": round(ur_shear, 3),
        "Torsion UR": round(ur_torsion, 3),
        "Local UR": round(ur_local, 3),
        "Buckling UR": round(ur_buckling, 3),
        "Gov. UR": gov_ur,
        "Gov. UR is lower bound": interaction_axis_failure,
        "Amplified interaction UR": interaction,
        "Amplified interaction status": interaction_status,
        "Elastic LTB reference (kNm)": elastic_ltb_reference,
        "Mb (kNm)": Mb,
        "Elastic Euler x (kN)": math.pi**2*actual_E*1000*sec.Ixx/Le_x**2,
        "Elastic Euler y (kN)": math.pi**2*actual_E*1000*sec.Iyy/Le_y**2,
        "FEA E (MPa)": actual_E, "FEA G (MPa)": actual_G, "Nominal resistance E (MPa)": 205000.,
        "Pc_x (kN)": Pc_x, "Pc_y (kN)": Pc_y, "Mcx (kNm)": Mcx, "Mcy (kNm)": Mcy, "Av_y (m2)": Av_y, "Av_z (m2)": Av_z,
        "Status": "FAIL" if interaction_axis_failure or gov_ur > 1.0 else ("REVIEW" if review else "PASS"),
        "warping_flag": warping_flag,
        "Warping reference":warping,
        "calc_steps": calc_steps,
    }


def evaluate_member_combos_bs5950(
    sec: BSSection,
    member_data: dict,
    grade: str = "S275",
    use_exact_m_factors: bool = True,
    *, capture_case_checks: bool = False,
    clause_trace: dict | None = None,
) -> dict:
    """Evaluate every concurrent ULS load combination and return the true governing BS 5950 check."""
    combo_map = member_data.get("combo_forces")
    if not combo_map:
        return check_member_bs5950(sec, member_data, grade=grade, use_exact_m_factors=use_exact_m_factors)

    best_chk = None
    all_warnings = set()
    case_checks = {}
    if capture_case_checks:
        from core.workbench_check_receipt import compact_case_check
    for cname, c_forces in combo_map.items():
        merged = {**member_data, **c_forces, "combo": cname}
        chk = check_member_bs5950(sec, merged, grade=grade, use_exact_m_factors=use_exact_m_factors, clause_trace=clause_trace.setdefault(cname,{}) if clause_trace is not None else None)
        if capture_case_checks:
            case_checks[cname] = compact_case_check(chk)
        if chk.get("Review warnings"): all_warnings.update(chk["Review warnings"].split("; "))
        if best_chk is None or (chk["Status"] == "FAIL", chk["Gov. UR"]) > (best_chk["Status"] == "FAIL", best_chk["Gov. UR"]):
            best_chk = chk
    best_chk["Review warnings"] = "; ".join(sorted(all_warnings))
    if all_warnings and best_chk["Status"] == "PASS": best_chk["Status"] = "REVIEW"
    if capture_case_checks:
        best_chk["case_checks"] = case_checks
    return best_chk
