from __future__ import annotations

import math
import numpy as np


def recommend_rebar(as_req_mm2_m: float) -> str:
    """Suggest practical BS 4449 high-yield T-bar size and spacing (mm^2/m)."""
    candidates = [
        (12, [200, 175, 150, 125, 100]),
        (16, [200, 175, 150, 125, 100]),
        (20, [200, 150, 125, 100]),
    ]
    for dia, spacings in candidates:
        area_bar = math.pi * (dia ** 2) / 4.0
        for sp in spacings:
            as_prov = area_bar * (1000.0 / sp)
            if as_prov >= as_req_mm2_m:
                return f"T{dia} @ {sp} c/c ({as_prov:.0f} mm²/m)"
    return "T25 @ 100 c/c (check depth)"


def _vc_bs8110(as_prov_mm2_m: float, d_mm: float, fcu_mpa: float) -> float:
    """BS 8110-1:1997 Table 3.8 design concrete shear stress vc (MPa)."""
    rho_pct = min(max((100.0 * as_prov_mm2_m) / (1000.0 * d_mm), 0.15), 3.0)
    return (
        0.79
        * (rho_pct ** (1.0 / 3.0))
        * (max(400.0 / d_mm, 1.0) ** 0.25)
        * ((min(fcu_mpa, 40.0) / 25.0) ** (1.0 / 3.0))
        / 1.25
    )


def _compute_buoyancy_kn(area_m2: float, h_m: float, overburden_m: float, gwt_depth_m: float | None) -> float:
    """Compute hydrostatic buoyancy uplift force (kN) when GWT lies above footing underside."""
    if gwt_depth_m is None:
        return 0.0
    founding_depth = overburden_m + h_m
    submerged_h = max(founding_depth - gwt_depth_m, 0.0)
    if submerged_h <= 0.0:
        return 0.0
    return area_m2 * submerged_h * 9.81


def solve_rectangular_bearing(
    P_kn: float,
    Mx_knm: float,
    Mz_knm: float,
    B_m: float,
    L_m: float,
) -> tuple[float, float, float]:
    """Exact no-tension bearing distribution on rectangular footing (width B along X, length L along Z)."""
    area = B_m * L_m
    if P_kn <= 1e-6:
        return 9999.0, 0.0, 0.0

    Mx = abs(Mx_knm)
    Mz = abs(Mz_knm)
    ex = Mz / P_kn
    ez = Mx / P_kn

    if ex >= 0.495 * B_m or ez >= 0.495 * L_m:
        return 9999.0, 0.0, 0.0

    Zx = (B_m * L_m ** 2) / 6.0
    Zz = (L_m * B_m ** 2) / 6.0
    q_max_el = (P_kn / area) + (Mx / Zx) + (Mz / Zz)
    q_min_el = (P_kn / area) - (Mx / Zx) - (Mz / Zz)

    if q_min_el >= -1e-9:
        return q_max_el, max(q_min_el, 0.0), 100.0

    if ex <= 1e-9:
        L_eff = 3.0 * (0.5 * L_m - ez)
        contact_pct = max(min(100.0 * (L_eff / L_m), 100.0), 0.0)
        q_max = (2.0 * P_kn) / (B_m * max(L_eff, 1e-4))
        return q_max, 0.0, contact_pct
    if ez <= 1e-9:
        B_eff = 3.0 * (0.5 * B_m - ex)
        contact_pct = max(min(100.0 * (B_eff / B_m), 100.0), 0.0)
        q_max = (2.0 * P_kn) / (L_m * max(B_eff, 1e-4))
        return q_max, 0.0, contact_pct

    n = 36
    xs = np.linspace(-0.5 * B_m + 0.5 * B_m / n, 0.5 * B_m - 0.5 * B_m / n, n)
    zs = np.linspace(-0.5 * L_m + 0.5 * L_m / n, 0.5 * L_m - 0.5 * L_m / n, n)
    X, Z = np.meshgrid(xs, zs)
    dA = area / (n * n)

    params = np.array([P_kn / area, Mz / (L_m * B_m ** 3 / 12.0), Mx / (B_m * L_m ** 3 / 12.0)], dtype=float)
    target = np.array([P_kn, Mz, Mx], dtype=float)

    for _ in range(40):
        q = params[0] + params[1] * X + params[2] * Z
        mask = q > 0.0
        if not np.any(mask):
            params[0] += P_kn / area
            continue
        qm = q[mask]
        Xm = X[mask]
        Zm = Z[mask]

        f = np.array([
            np.sum(qm) * dA - target[0],
            np.sum(qm * Xm) * dA - target[1],
            np.sum(qm * Zm) * dA - target[2],
        ])
        if np.linalg.norm(f) <= 1e-4 * max(P_kn, 1.0):
            break

        j00 = np.sum(mask) * dA
        j01 = np.sum(Xm) * dA
        j02 = np.sum(Zm) * dA
        j11 = np.sum(Xm * Xm) * dA
        j12 = np.sum(Xm * Zm) * dA
        j22 = np.sum(Zm * Zm) * dA
        J = np.array([
            [j00, j01, j02],
            [j01, j11, j12],
            [j02, j12, j22],
        ])
        try:
            delta = np.linalg.solve(J + 1e-9 * np.eye(3), -f)
        except np.linalg.LinAlgError:
            break
        params = params + 0.85 * delta

    q_final = np.maximum(0.0, params[0] + params[1] * X + params[2] * Z)
    q_corner = max(0.0, float(params[0] + params[1] * (0.5 * B_m) + params[2] * (0.5 * L_m)))
    contact_pct = 100.0 * float(np.mean(q_final > 1e-6))
    return max(q_corner, float(np.max(q_final))), 0.0, contact_pct


def design_pedestal_bs8110(
    uls_rxn: dict,
    pedestal_b_m: float = 0.45,
    pedestal_h_m: float = 0.50,
    fcu_mpa: float = 35.0,
    fy_mpa: float = 460.0,
    cover_mm: float = 40.0,
) -> dict:
    """BS 8110-1:1997 Cl. 3.8.4.3 short braced pedestal axial-moment capacity & starter bars."""
    b_mm = pedestal_b_m * 1000.0
    Ac_mm2 = b_mm * b_mm

    Fy_net = float(uls_rxn.get("Fy_kn", 0.0))
    W_ped_uls = 1.4 * (pedestal_b_m ** 2 * pedestal_h_m * 24.0)
    N_comp_kn = max(Fy_net + W_ped_uls, 0.0)
    N_tens_kn = max(-(Fy_net + 0.9 * (pedestal_b_m ** 2 * pedestal_h_m * 24.0)), 0.0)

    Mx_ped_knm = abs(uls_rxn["Mx_knm"]) + abs(uls_rxn["Fz_kn"]) * pedestal_h_m
    Mz_ped_knm = abs(uls_rxn["Mz_knm"]) + abs(uls_rxn["Fx_kn"]) * pedestal_h_m
    M_res_knm = math.hypot(Mx_ped_knm, Mz_ped_knm)

    Asc_min = 0.004 * Ac_mm2
    d_mm = max(b_mm - cover_mm - 18.0, 120.0)
    As_flex_one_face = (M_res_knm * 1e6) / (0.87 * fy_mpa * 0.8 * d_mm)
    As_tens_total = (N_tens_kn * 1000.0) / (0.87 * fy_mpa)
    Asc_req = max(Asc_min, 2.0 * As_flex_one_face + As_tens_total)

    bar_options = [
        (4, 16, 804.0), (4, 20, 1257.0),
        (8, 16, 1608.0), (8, 20, 2513.0), (12, 20, 3770.0),
    ]
    bar_label = "12-T20 (check pedestal size)"
    Asc_prov = 3770.0
    for n_b, dia, area_b in bar_options:
        if area_b >= Asc_req:
            bar_label = f"{n_b}-T{dia} ({area_b:.0f} mm²) + T10 @ 150 links"
            Asc_prov = area_b
            break

    N_cap_kn = (0.4 * fcu_mpa * Ac_mm2 + 0.75 * Asc_prov * fy_mpa) / 1000.0
    M_cap_knm = (0.87 * fy_mpa * (Asc_prov / 2.0) * 0.8 * d_mm) / 1e6
    ur_ped = max(N_comp_kn / N_cap_kn, M_res_knm / max(M_cap_knm, 1.0) + N_tens_kn / max(0.87 * fy_mpa * Asc_prov / 1000.0, 1.0))

    return {
        "Pedestal Size (mm)": f"{int(b_mm)}x{int(b_mm)} (H={int(pedestal_h_m*1000)} mm)",
        "Pedestal M_res (kN·m)": round(M_res_knm, 2),
        "Asc_req (mm²)": round(Asc_req, 0),
        "Starter Bars": bar_label,
        "Pedestal UR": round(ur_ped, 3),
        "Status": "PASS" if ur_ped <= 1.0 and Asc_prov <= 0.06 * Ac_mm2 else "FAIL",
    }


def design_pad_footing_bs8110(
    sls_rxn: dict,
    uls_rxn: dict,
    B_m: float,
    L_m: float,
    h_m: float,
    q_allow_kpa: float,
    fcu_mpa: float = 35.0,
    fy_mpa: float = 460.0,
    cover_mm: float = 50.0,
    pedestal_m: float = 0.45,
    pedestal_h_m: float = 0.50,
    overburden_m: float = 0.30,
    soil_gamma_kn_m3: float = 18.0,
    mu_soil: float = 0.45,
    gwt_depth_m: float | None = None,
) -> dict:
    """BS 8110-1:1997 isolated pad footing with exact partial bearing, Cl. 3.7.6.2 punching & dual-axis shear."""
    area = B_m * L_m
    W_pad = area * h_m * 24.0
    W_ped = (pedestal_m ** 2) * pedestal_h_m * 24.0
    W_soil = max(area - pedestal_m ** 2, 0.0) * overburden_m * soil_gamma_kn_m3
    U_buoy = _compute_buoyancy_kn(area, h_m, overburden_m, gwt_depth_m)
    W_dead_eff = max(W_pad + W_ped + W_soil - U_buoy, 0.0)

    lever_h = h_m + pedestal_h_m
    P_sls = float(sls_rxn["Fy_kn"]) + W_dead_eff
    Mx_sls = abs(sls_rxn["Mx_knm"]) + abs(sls_rxn["Fz_kn"]) * lever_h
    Mz_sls = abs(sls_rxn["Mz_knm"]) + abs(sls_rxn["Fx_kn"]) * lever_h
    H_sls = math.hypot(sls_rxn["Fx_kn"], sls_rxn["Fz_kn"])

    q_max, q_min, contact_pct = solve_rectangular_bearing(P_sls, Mx_sls, Mz_sls, B_m, L_m)

    P_sls_pos = max(P_sls, 0.0)
    fos_sliding = (P_sls_pos * mu_soil / H_sls) if H_sls > 1e-3 else 99.0
    fos_ot_x = (P_sls_pos * (L_m / 2.0) / Mx_sls) if Mx_sls > 1e-3 else 99.0
    fos_ot_z = (P_sls_pos * (B_m / 2.0) / Mz_sls) if Mz_sls > 1e-3 else 99.0
    fos_overturn = min(fos_ot_x, fos_ot_z)
    fos_buoyancy = ((W_pad + W_ped + W_soil) / U_buoy) if U_buoy > 1e-3 else 99.0

    bar_dia_assumed = 16.0
    d1_mm = max((h_m * 1000.0) - cover_mm - 0.5 * bar_dia_assumed, 100.0)
    d2_mm = max((h_m * 1000.0) - cover_mm - 1.5 * bar_dia_assumed, 90.0)
    d_avg_mm = 0.5 * (d1_mm + d2_mm)
    d1_m, d2_m, d_avg_m = d1_mm / 1000.0, d2_mm / 1000.0, d_avg_mm / 1000.0

    P_uls_net = max(float(uls_rxn["Fy_kn"]) + 1.4 * (W_pad + W_ped + W_soil), 0.0)
    Mx_uls = abs(uls_rxn["Mx_knm"]) + abs(uls_rxn["Fz_kn"]) * lever_h
    Mz_uls = abs(uls_rxn["Mz_knm"]) + abs(uls_rxn["Fx_kn"]) * lever_h
    q_u_max, _, _ = solve_rectangular_bearing(max(P_uls_net, 1e-3), Mx_uls, Mz_uls, B_m, L_m)
    if q_u_max >= 9998.0:
        Zx = (B_m * L_m ** 2) / 6.0
        Zz = (L_m * B_m ** 2) / 6.0
        q_u_max = (P_uls_net / area) + (Mx_uls / Zx) + (Mz_uls / Zz)

    cant_x = max((B_m - pedestal_m) / 2.0, 0.05)
    cant_z = max((L_m - pedestal_m) / 2.0, 0.05)
    Mu_x = 0.5 * q_u_max * (cant_x ** 2)
    Mu_z = 0.5 * q_u_max * (cant_z ** 2)
    Mu_gov = max(Mu_x, Mu_z)
    As_min = 0.0013 * 1000.0 * (h_m * 1000.0)

    def flex_as_and_k(mu_val: float, d_val_mm: float) -> tuple[float, float]:
        K_val = (mu_val * 1e6) / (1000.0 * (d_val_mm ** 2) * fcu_mpa)
        z_rat = min(0.5 + math.sqrt(max(0.25 - K_val / 0.9, 1e-6)), 0.95)
        as_val = (mu_val * 1e6) / (0.87 * fy_mpa * z_rat * d_val_mm)
        return max(as_val, As_min), K_val

    As_x, K_x = flex_as_and_k(Mu_x, d1_mm)
    As_z, K_z = flex_as_and_k(Mu_z, d2_mm)
    As_design = max(As_x, As_z)
    K_gov = max(K_x, K_z)

    cant_max = max(cant_x, cant_z)
    w_top_uls = 1.4 * (h_m * 24.0 + overburden_m * soil_gamma_kn_m3)
    Mu_top = 0.5 * w_top_uls * (cant_max ** 2)
    As_top_req = (Mu_top * 1e6) / (0.87 * fy_mpa * 0.95 * d2_mm)
    As_top_design = max(As_top_req, As_min)
    top_mat_label = recommend_rebar(As_top_design) if contact_pct < 100.0 or h_m >= 0.40 else f"Nominal {recommend_rebar(As_min)}"

    vc_x = _vc_bs8110(As_x, d1_mm, fcu_mpa)
    vc_z = _vc_bs8110(As_z, d2_mm, fcu_mpa)
    v_beam_x = (q_u_max * max(cant_x - d1_m, 0.0) * 1000.0) / (1000.0 * d1_mm)
    v_beam_z = (q_u_max * max(cant_z - d2_m, 0.0) * 1000.0) / (1000.0 * d2_mm)
    if (v_beam_x / vc_x) >= (v_beam_z / vc_z):
        v_beam_mpa, vc_beam = v_beam_x, vc_x
    else:
        v_beam_mpa, vc_beam = v_beam_z, vc_z

    x_perim_m = pedestal_m + 3.0 * d_avg_m
    u_crit_m = 4.0 * x_perim_m
    a_crit = x_perim_m ** 2
    q_u_avg = P_uls_net / area
    V_t = max(P_uls_net - q_u_avg * min(a_crit, area), 0.0)

    M_transfer = abs(uls_rxn["Mx_knm"]) + abs(uls_rxn["Mz_knm"])
    if V_t > 1e-3:
        beta_punch = 1.0 + (1.5 * M_transfer) / (V_t * x_perim_m)
    else:
        beta_punch = 1.0
    V_eff_punch = V_t * beta_punch
    v_punch_mpa = (V_eff_punch * 1000.0) / ((u_crit_m * 1000.0) * d_avg_mm)
    vc_punch = _vc_bs8110(As_design, d_avg_mm, fcu_mpa)

    ped_res = design_pedestal_bs8110(uls_rxn, pedestal_m, pedestal_h_m, fcu_mpa, fy_mpa)

    bearing_ok = (P_sls > 0.0) and (q_max <= q_allow_kpa) and (contact_pct >= 75.0)
    stability_ok = (fos_sliding >= 1.5) and (fos_overturn >= 2.0) and (fos_buoyancy >= 1.2)
    beam_shear_ok = (v_beam_x <= vc_x) and (v_beam_z <= vc_z)
    punch_shear_ok = v_punch_mpa <= vc_punch
    flexure_ok = K_gov <= 0.156
    ped_ok = ped_res["Status"] == "PASS"

    gwt_txt = f"GWT={gwt_depth_m:.2f} m -> Buoyancy U={U_buoy:.1f} kN (FoS={min(fos_buoyancy, 99.0):.2f})" if gwt_depth_m is not None else "Dry (No GWT buoyancy)"

    calc_steps = [
        f"Dead Weights: Pad={W_pad:.1f} kN, Ped={W_ped:.1f} kN, Soil ({overburden_m:.2f} m)={W_soil:.1f} kN; {gwt_txt} -> P_sls={P_sls:.1f} kN",
        f"SLS Bearing ({sls_rxn.get('combo', 'SLS')}): q_max={q_max:.1f} kPa <= {q_allow_kpa:.0f} kPa; Exact Contact Area={contact_pct:.1f}% (Min 75%)",
        f"Stability: FoS Sliding={min(fos_sliding, 99.0):.2f} (>=1.50), FoS Overturning={min(fos_overturn, 99.0):.2f} (>=2.00)",
        f"BS 8110 Cl. 3.4.4.4 Bottom Flexure (d1={d1_mm:.0f}/d2={d2_mm:.0f} mm): Mu_x={Mu_x:.2f}, Mu_z={Mu_z:.2f} kN·m/m -> {recommend_rebar(As_design)}",
        f"Top Mat Rebar (Hogging / Shrinkage): Mu_top={Mu_top:.2f} kN·m/m -> {top_mat_label}",
        f"BS 8110 One-Way Shear (1.0d): v_x={v_beam_x:.2f}/{vc_x:.2f} MPa, v_z={v_beam_z:.2f}/{vc_z:.2f} MPa",
        f"BS 8110 Cl. 3.7.6.2 Punching (1.5d, beta={beta_punch:.2f}): V_eff={V_eff_punch:.1f} kN -> v={v_punch_mpa:.2f} <= vc={vc_punch:.2f} MPa",
        f"BS 8110 Cl. 3.8.4.3 Pedestal ({ped_res['Pedestal Size (mm)']}): {ped_res['Starter Bars']} (UR={ped_res['Pedestal UR']})",
    ]

    return {
        "Type": "Isolated Pad Footing + Pedestal",
        "Dimensions (m)": f"{B_m:.2f} x {L_m:.2f} x {h_m:.2f} (Overburden {overburden_m:.2f} m)",
        "Buoyancy Uplift (kN)": round(U_buoy, 1),
        "q_max (kPa)": round(q_max, 1),
        "q_min (kPa)": round(q_min, 1),
        "Contact Area (%)": round(contact_pct, 1),
        "Bearing UR": round(q_max / q_allow_kpa, 2),
        "FoS Sliding": round(min(fos_sliding, 99.0), 2),
        "FoS Overturning": round(min(fos_overturn, 99.0), 2),
        "FoS Buoyancy": round(min(fos_buoyancy, 99.0), 2),
        "Mu (kN·m/m)": round(Mu_gov, 2),
        "Bottom Mat Rebar": recommend_rebar(As_design),
        "Top Mat Rebar": top_mat_label,
        "Beam Shear v/vc": f"{v_beam_mpa:.2f} / {vc_beam:.2f} MPa",
        "Punch Shear v/vc": f"{v_punch_mpa:.2f} / {vc_punch:.2f} MPa (beta={beta_punch:.2f})",
        "Pedestal Bars": ped_res["Starter Bars"],
        "Status": "PASS" if all([bearing_ok, stability_ok, beam_shear_ok, punch_shear_ok, flexure_ok, ped_ok]) else "FAIL",
        "pedestal_detail": ped_res,
        "calc_steps": calc_steps,
    }


def evaluate_pad_footing_combos_bs8110(
    reactions_by_node: dict,
    **kwargs,
) -> dict:
    """Evaluate all concurrent SLS and ULS combinations across all floor bases and return the governing footing result."""
    worst_sls = None
    worst_sls_score = -1.0
    worst_uls = None
    worst_uls_score = -1.0

    for sn, r_pack in reactions_by_node.items():
        sls_map = r_pack.get("SLS_combos") or {"SLS": r_pack["SLS"]}
        for cname, s_rxn in sls_map.items():
            trial = design_pad_footing_bs8110({**s_rxn, "combo": f"{sn}:{cname}"}, r_pack["ULS"], **kwargs)
            score = trial["Bearing UR"] + (10.0 if trial["Contact Area (%)"] < 75.0 else 0.0) + (5.0 if trial["FoS Overturning"] < 2.0 else 0.0)
            if score > worst_sls_score:
                worst_sls_score = score
                worst_sls = {**s_rxn, "combo": f"{sn}:{cname}"}

        uls_map = r_pack.get("ULS_combos") or {"ULS": r_pack["ULS"]}
        for cname, u_rxn in uls_map.items():
            score = max(u_rxn["Fy_kn"], 0.0) + 2.5 * (abs(u_rxn["Mx_knm"]) + abs(u_rxn["Mz_knm"])) + 3.0 * max(-u_rxn["Fy_kn"], 0.0)
            if score > worst_uls_score:
                worst_uls_score = score
                worst_uls = {**u_rxn, "combo": f"{sn}:{cname}"}

    return design_pad_footing_bs8110(worst_sls, worst_uls, **kwargs)


def design_combined_goalpost_footing_bs8110(
    rxn_left: dict,
    rxn_right: dict,
    leg_spacing_m: float,
    B_width_m: float,
    overhang_m: float,
    h_m: float,
    q_allow_kpa: float,
    fcu_mpa: float = 35.0,
    fy_mpa: float = 460.0,
    cover_mm: float = 50.0,
    pedestal_m: float = 0.45,
    pedestal_h_m: float = 0.50,
    overburden_m: float = 0.30,
    soil_gamma_kn_m3: float = 18.0,
    mu_soil: float = 0.45,
    gwt_depth_m: float | None = None,
) -> dict:
    """BS 8110-1:1997 combined strip footing with exact partial bearing, buoyancy & pedestals."""
    L_total = leg_spacing_m + 2.0 * overhang_m
    area = B_width_m * L_total
    W_pad = area * h_m * 24.0
    W_peds = 2.0 * (pedestal_m ** 2) * pedestal_h_m * 24.0
    W_soil = max(area - 2.0 * (pedestal_m ** 2), 0.0) * overburden_m * soil_gamma_kn_m3
    U_buoy = _compute_buoyancy_kn(area, h_m, overburden_m, gwt_depth_m)
    W_dead = max(W_pad + W_peds + W_soil - U_buoy, 0.0)
    lever_h = h_m + pedestal_h_m

    sls_l_map = rxn_left.get("SLS_combos") or {"SLS": rxn_left["SLS"]}
    sls_r_map = rxn_right.get("SLS_combos") or {"SLS": rxn_right["SLS"]}
    best_sls_state = None
    best_sls_score = -1.0

    for cname in sls_l_map:
        rl = sls_l_map[cname]
        rr = sls_r_map.get(cname, rxn_right["SLS"])
        P1, P2 = float(rl["Fy_kn"]), float(rr["Fy_kn"])
        P_sls = P1 + P2 + W_dead
        M_long_sls = abs((P2 - P1) * (leg_spacing_m / 2.0) + (rl["Mz_knm"] + rr["Mz_knm"]) + (rl["Fx_kn"] + rr["Fx_kn"]) * lever_h)
        M_trans_sls = abs((rl["Mx_knm"] + rr["Mx_knm"]) + (rl["Fz_kn"] + rr["Fz_kn"]) * lever_h)
        H_sls = math.hypot(rl["Fx_kn"] + rr["Fx_kn"], rl["Fz_kn"] + rr["Fz_kn"])
        q_max_c, q_min_c, contact_c = solve_rectangular_bearing(P_sls, M_trans_sls, M_long_sls, L_total, B_width_m)
        score = (q_max_c / q_allow_kpa) + (10.0 if contact_c < 75.0 else 0.0)
        if score > best_sls_score:
            best_sls_score = score
            best_sls_state = (P_sls, M_long_sls, M_trans_sls, H_sls, q_max_c, q_min_c, contact_c)

    P_sls, M_long_sls, M_trans_sls, H_sls, q_max, q_min, contact_pct = best_sls_state

    P_sls_pos = max(P_sls, 0.0)
    fos_sliding = (P_sls_pos * mu_soil / H_sls) if H_sls > 1e-3 else 99.0
    fos_overturn = min(
        (P_sls_pos * (L_total / 2.0) / M_long_sls) if M_long_sls > 1e-3 else 99.0,
        (P_sls_pos * (B_width_m / 2.0) / M_trans_sls) if M_trans_sls > 1e-3 else 99.0,
    )
    fos_buoyancy = ((W_pad + W_peds + W_soil) / U_buoy) if U_buoy > 1e-3 else 99.0

    uls_l_map = rxn_left.get("ULS_combos") or {"ULS": rxn_left["ULS"]}
    uls_r_map = rxn_right.get("ULS_combos") or {"ULS": rxn_right["ULS"]}
    P_uls_max = 0.0
    gov_leg_uls = rxn_left["ULS"]
    gov_leg_score = -1.0
    for cname in uls_l_map:
        ul = uls_l_map[cname]
        ur = uls_r_map.get(cname, rxn_right["ULS"])
        p_tot = max(float(ul["Fy_kn"]) + float(ur["Fy_kn"]) + 1.4 * (W_pad + W_peds + W_soil), 0.0)
        P_uls_max = max(P_uls_max, p_tot)
        for u_leg in (ul, ur):
            sc = abs(u_leg["Fy_kn"]) + 2.0 * (abs(u_leg["Mx_knm"]) + abs(u_leg["Mz_knm"]))
            if sc > gov_leg_score:
                gov_leg_score = sc
                gov_leg_uls = u_leg

    q_u = P_uls_max / area
    w_u = q_u * B_width_m
    M_mid_knm = max((w_u * leg_spacing_m ** 2) / 8.0 - 0.5 * w_u * overhang_m ** 2, 0.5 * w_u * overhang_m ** 2)
    Mu_knm_per_m = M_mid_knm / B_width_m

    d_mm = max((h_m * 1000.0) - cover_mm - 16.0, 100.0)
    K = (Mu_knm_per_m * 1e6) / (1000.0 * (d_mm ** 2) * fcu_mpa)
    z_mm = min(0.5 + math.sqrt(max(0.25 - K / 0.9, 1e-6)), 0.95) * d_mm
    As_req = (Mu_knm_per_m * 1e6) / (0.87 * fy_mpa * z_mm)
    As_min = 0.0013 * 1000.0 * (h_m * 1000.0)
    As_design = max(As_req, As_min)
    vc_mpa = _vc_bs8110(As_design, d_mm, fcu_mpa)

    V_max_kn = max(w_u * overhang_m, 0.5 * w_u * leg_spacing_m)
    v_beam_mpa = (V_max_kn * 1000.0) / ((B_width_m * 1000.0) * d_mm)

    ped_res = design_pedestal_bs8110(gov_leg_uls, pedestal_m, pedestal_h_m, fcu_mpa, fy_mpa)

    ok = (
        P_sls > 0.0
        and q_max <= q_allow_kpa
        and contact_pct >= 75.0
        and fos_sliding >= 1.5
        and fos_overturn >= 2.0
        and fos_buoyancy >= 1.2
        and K <= 0.156
        and v_beam_mpa <= vc_mpa
        and ped_res["Status"] == "PASS"
    )

    calc_steps = [
        f"Combined Strip ({B_width_m:.2f}x{L_total:.2f}x{h_m:.2f} m): Eff Dead={W_dead:.1f} kN (Buoyancy U={U_buoy:.1f} kN) -> P_sls={P_sls:.1f} kN",
        f"SLS Bearing: q_max={q_max:.1f} kPa <= {q_allow_kpa:.0f} kPa; Exact Contact={contact_pct:.1f}% (Min 75%)",
        f"Stability: FoS Sliding={min(fos_sliding, 99.0):.2f}, FoS Overturning={min(fos_overturn, 99.0):.2f}, FoS Buoyancy={min(fos_buoyancy, 99.0):.2f}",
        f"BS 8110 Flexure (Top & Bottom mats): Mu={Mu_knm_per_m:.2f} kN·m/m -> As={As_design:.0f} mm²/m ({recommend_rebar(As_design)})",
        f"BS 8110 Shear: v={v_beam_mpa:.2f} MPa <= vc={vc_mpa:.2f} MPa; Pedestal: {ped_res['Starter Bars']}",
    ]

    return {
        "Type": "Combined Strip Footing + Pedestals",
        "Dimensions (m)": f"{B_width_m:.2f} x {L_total:.2f} x {h_m:.2f}",
        "Buoyancy Uplift (kN)": round(U_buoy, 1),
        "q_max (kPa)": round(q_max, 1),
        "q_min (kPa)": round(q_min, 1),
        "Contact Area (%)": round(contact_pct, 1),
        "Bearing UR": round(q_max / q_allow_kpa, 2),
        "FoS Sliding": round(min(fos_sliding, 99.0), 2),
        "FoS Overturning": round(min(fos_overturn, 99.0), 2),
        "FoS Buoyancy": round(min(fos_buoyancy, 99.0), 2),
        "Mu (kN·m/m)": round(Mu_knm_per_m, 2),
        "Bottom Mat Rebar": recommend_rebar(As_design),
        "Top Mat Rebar": recommend_rebar(As_design),
        "Beam Shear v/vc": f"{v_beam_mpa:.2f} / {vc_mpa:.2f} MPa",
        "Pedestal Bars": ped_res["Starter Bars"],
        "Status": "PASS" if ok else "FAIL",
        "pedestal_detail": ped_res,
        "calc_steps": calc_steps,
    }
