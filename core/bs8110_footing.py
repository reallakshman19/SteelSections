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
    """Compatibility tuple; explicit equilibrium details via solve_contact."""
    from core.contact_polygon import solve_contact
    c = solve_contact(P_kn, Mx_knm, Mz_knm, B_m, L_m)
    return c.q_max, c.q_min, c.area_pct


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
    ur_ped = N_comp_kn / N_cap_kn + M_res_knm / max(M_cap_knm, 1.0) + N_tens_kn / max(0.87 * fy_mpa * Asc_prov / 1000.0, 1.0)

    return {
        "Pedestal Size (mm)": f"{int(b_mm)}x{int(b_mm)} (H={int(pedestal_h_m*1000)} mm)",
        "Pedestal M_res (kN·m)": round(M_res_knm, 2),
        "Asc_req (mm²)": round(Asc_req, 0),
        "Starter Bars": bar_label,
        "Pedestal UR": round(ur_ped, 3),
        "Status": "REVIEW" if ur_ped <= 1.0 and Asc_prov <= 0.06 * Ac_mm2 else "FAIL",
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
    bar_x_mm: float | None = None,
    bar_z_mm: float | None = None,
    spacing_x_mm: float | None = None,
    spacing_z_mm: float | None = None,
) -> dict:
    """BS 8110-1:1997 isolated pad footing with exact partial bearing, Cl. 3.7.6.2 punching & dual-axis shear."""
    if not all(math.isfinite(v) and v>0 for v in (B_m,L_m,h_m,q_allow_kpa,fcu_mpa,fy_mpa,cover_mm,pedestal_m)) or pedestal_m>min(B_m,L_m):
        raise ValueError("Invalid footing/pedestal geometry or material")
    area = B_m * L_m
    W_pad = area * h_m * 24.0
    W_ped = (pedestal_m ** 2) * pedestal_h_m * 24.0
    W_soil = max(area - pedestal_m ** 2, 0.0) * overburden_m * soil_gamma_kn_m3
    U_buoy = _compute_buoyancy_kn(area, h_m, overburden_m, gwt_depth_m)
    W_dead_eff = W_pad + W_ped + W_soil - U_buoy

    lever_h = h_m + pedestal_h_m
    P_sls = float(sls_rxn["Fy_kn"]) + W_dead_eff
    Mx_sls = abs(sls_rxn["Mx_knm"] + sls_rxn["Fz_kn"] * lever_h)
    Mz_sls = abs(sls_rxn["Mz_knm"] - sls_rxn["Fx_kn"] * lever_h)
    H_sls = math.hypot(sls_rxn["Fx_kn"], sls_rxn["Fz_kn"])

    q_max, q_min, contact_pct = solve_rectangular_bearing(P_sls, Mx_sls, Mz_sls, B_m, L_m)

    P_sls_pos = max(P_sls, 0.0)
    fos_sliding = (P_sls_pos * mu_soil / H_sls) if H_sls > 1e-3 else 99.0
    fos_ot_x = (P_sls_pos * (L_m / 2.0) / Mx_sls) if Mx_sls > 1e-3 else 99.0
    fos_ot_z = (P_sls_pos * (B_m / 2.0) / Mz_sls) if Mz_sls > 1e-3 else 99.0
    fos_overturn = min(fos_ot_x, fos_ot_z)
    fos_buoyancy = ((W_pad + W_ped + W_soil) / U_buoy) if U_buoy > 1e-3 else 99.0

    layout=(bar_x_mm,bar_z_mm,spacing_x_mm,spacing_z_mm)
    explicit_layout=all(v is not None for v in layout)
    if any(v is not None for v in layout) and not explicit_layout:
        raise ValueError("Supply both bottom bar diameters and spacings")
    if explicit_layout and (not all(math.isfinite(v) and v>0 for v in layout) or min(spacing_x_mm-bar_x_mm,spacing_z_mm-bar_z_mm)<=0):
        raise ValueError("Invalid reinforcement layout")
    bx,bz=(bar_x_mm,bar_z_mm) if explicit_layout else (16.,16.)
    d1_mm = (h_m * 1000.0) - cover_mm - 0.5 * bx
    d2_mm = (h_m * 1000.0) - cover_mm - bx - 0.5 * bz
    if min(d1_mm,d2_mm)<=0: raise ValueError("Cover and reinforcement do not fit footing depth")
    d_avg_mm = 0.5 * (d1_mm + d2_mm)
    d1_m, d2_m, d_avg_m = d1_mm / 1000.0, d2_mm / 1000.0, d_avg_mm / 1000.0

    P_uls_net = float(uls_rxn["Fy_kn"]) + 1.4 * (W_pad + W_ped + W_soil - U_buoy)
    # Contact solver expects first moment along z; global +Mx = -z*Fy.
    Mx_uls = -(uls_rxn["Mx_knm"] + uls_rxn["Fz_kn"] * lever_h)
    Mz_uls = uls_rxn["Mz_knm"] - uls_rxn["Fx_kn"] * lever_h
    from core.contact_polygon import solve_contact
    uls_contact = solve_contact(P_uls_net, Mx_uls, Mz_uls, B_m, L_m)
    q_u_max = uls_contact.q_max
    uls_contact_ok = uls_contact.status == "EQUILIBRIUM"

    cant_x = max((B_m - pedestal_m) / 2.0, 0.05)
    cant_z = max((L_m - pedestal_m) / 2.0, 0.05)
    Mu_x = 0.5 * q_u_max * (cant_x ** 2)
    Mu_z = 0.5 * q_u_max * (cant_z ** 2)
    from core.footing_actions import footing_strip_demands,punching_demand
    strip=None
    if uls_contact_ok:
        strip=footing_strip_demands(uls_contact,B_m,L_m,pedestal_m,d1_m,d2_m)
        Mu_x=strip["x"]["moment_knm_m"]; Mu_z=strip["z"]["moment_knm_m"]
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

    As_prov_x=math.pi*bx**2/4*1000/spacing_x_mm if explicit_layout else As_x
    As_prov_z=math.pi*bz**2/4*1000/spacing_z_mm if explicit_layout else As_z
    vc_x = _vc_bs8110(min(As_prov_x,As_x), d1_mm, fcu_mpa)
    vc_z = _vc_bs8110(min(As_prov_z,As_z), d2_mm, fcu_mpa)
    v_beam_x = (q_u_max * max(cant_x - d1_m, 0.0) * 1000.0) / (1000.0 * d1_mm)
    v_beam_z = (q_u_max * max(cant_z - d2_m, 0.0) * 1000.0) / (1000.0 * d2_mm)
    if strip is not None:
        v_beam_x=strip["x"]["shear_kn_m"]/d1_mm;v_beam_z=strip["z"]["shear_kn_m"]/d2_mm
    if (v_beam_x / vc_x) >= (v_beam_z / vc_z):
        v_beam_mpa, vc_beam = v_beam_x, vc_x
    else:
        v_beam_mpa, vc_beam = v_beam_z, vc_z

    x_perim_m = pedestal_m + 3.0 * d_avg_m
    u_crit_m = 4.0 * x_perim_m
    a_crit = x_perim_m ** 2
    q_u_avg = P_uls_net / area
    V_t = max(P_uls_net - q_u_avg * min(a_crit, area), 0.0) if uls_contact.area_pct >= 100-1e-7 and x_perim_m <= min(B_m,L_m) else max(float(uls_rxn["Fy_kn"]),0.)

    punch=None
    if uls_contact_ok:
        punch=punching_demand(uls_contact,B_m,L_m,pedestal_m,1.5*d_avg_m)
        V_t=punch["outside_kn"]
        u_crit_m=punch["perimeter_m"]
    M_transfer = abs(uls_rxn["Mx_knm"]+uls_rxn["Fz_kn"]*pedestal_h_m) + abs(uls_rxn["Mz_knm"]-uls_rxn["Fx_kn"]*pedestal_h_m)
    if V_t > 1e-3:
        beta_punch = 1.0 + (1.5 * M_transfer) / (V_t * x_perim_m)
    else:
        beta_punch = 1.0
    V_eff_punch = V_t + 1.5*M_transfer/x_perim_m
    v_punch_mpa = (V_eff_punch * 1000.0) / ((u_crit_m * 1000.0) * d_avg_mm) if u_crit_m>0 else 0.
    vc_punch = _vc_bs8110(min(As_prov_x,As_prov_z,As_x,As_z), d_avg_mm, fcu_mpa)

    ped_res = design_pedestal_bs8110(uls_rxn, pedestal_m, pedestal_h_m, fcu_mpa, fy_mpa)

    bearing_ok = (P_sls > 0.0) and (q_max <= q_allow_kpa) and (contact_pct >= 75.0)
    stability_ok = (fos_sliding >= 1.5) and (fos_overturn >= 2.0) and (fos_buoyancy >= 1.2)
    beam_shear_ok = (v_beam_x <= vc_x) and (v_beam_z <= vc_z)
    face_perimeter = 4 * pedestal_m
    # Conservative gross column-face force; refine using concurrent contact pressure integration.
    v_face = (max(float(uls_rxn["Fy_kn"]),0)*1000 + 1.5*M_transfer*1000/pedestal_m) / (face_perimeter*1000*d_avg_mm)
    punch_shear_ok = v_punch_mpa <= vc_punch and v_face <= min(0.8*math.sqrt(fcu_mpa),5.0)
    flexure_ok = K_gov <= 0.156 and As_prov_x>=As_x*(1-1e-12) and As_prov_z>=As_z*(1-1e-12)
    ped_ok = ped_res["Status"] != "FAIL"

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
        "Bearing UR": q_max / q_allow_kpa,
        "FoS Sliding": min(fos_sliding, 99.0),
        "FoS Overturning": min(fos_overturn, 99.0),
        "FoS Buoyancy": round(min(fos_buoyancy, 99.0), 2),
        "Mu (kN·m/m)": round(Mu_gov, 2),
        "Bottom Mat Rebar": f"X T{bx:g} @ {spacing_x_mm:g}; Z T{bz:g} @ {spacing_z_mm:g}" if explicit_layout else recommend_rebar(As_design),
        "Required bottom mat recommendation":recommend_rebar(As_design),
        "Top Mat Rebar": top_mat_label,
        "Beam Shear v/vc": f"{v_beam_mpa:.2f} / {vc_beam:.2f} MPa",
        "Punch Shear v/vc": f"{v_punch_mpa:.2f} / {vc_punch:.2f} MPa (beta={beta_punch:.2f})",
        "Pedestal Bars": ped_res["Starter Bars"],
        "Status": "REVIEW" if all([bearing_ok, stability_ok, beam_shear_ok, punch_shear_ok, flexure_ok, ped_ok, uls_contact_ok]) else "FAIL",
        "Review warnings": "Verify top mat, pedestal N-M interaction, project groundwater ULS factor, torsional transfer and clipped perimeter method." + (" Actual bottom reinforcement not supplied; 16 mm assumption." if not explicit_layout else "") + (" 1.5d perimeter outside footing; face and one-way checks retained, perimeter requires review." if u_crit_m<=0 else ""),
        "Bottom reinforcement": {"explicit":explicit_layout,"d_x_mm":d1_mm,"d_z_mm":d2_mm,"As_req_x":As_x,"As_req_z":As_z,"As_prov_x":As_prov_x,"As_prov_z":As_prov_z},
        "Integrated strip demands":strip,"Punching pressure integration":punch,
        "ULS contact status": uls_contact.status, "ULS contact residual": uls_contact.residual,
        "Limit state screening UR": max(q_max/q_allow_kpa, 1.5/max(fos_sliding,1e-10), 2/max(fos_overturn,1e-10),1.2/max(fos_buoyancy,1e-10),K_gov/.156,As_x/As_prov_x,As_z/As_prov_z,v_beam_x/vc_x,v_beam_z/vc_z,v_punch_mpa/vc_punch,v_face/min(.8*math.sqrt(fcu_mpa),5.)),
        "pedestal_detail": ped_res,
        "calc_steps": calc_steps,
    }


def evaluate_pad_footing_combos_bs8110(
    reactions_by_node: dict,
    **kwargs,
) -> dict:
    """Evaluate all concurrent SLS and ULS combinations across all floor bases and return the governing footing result."""
    trials = []
    for node, pack in reactions_by_node.items():
        for sc, sr in (pack.get("SLS_combos") or {"SLS":pack["SLS"]}).items():
            for uc, ur in (pack.get("ULS_combos") or {"ULS":pack["ULS"]}).items():
                trial = design_pad_footing_bs8110({**sr, "combo":f"{node}:{sc}"},{**ur,"combo":f"{node}:{uc}"},**kwargs)
                trials.append((node,sc,uc,trial))
    if not trials:
        raise ValueError("No footing load combinations")
    # Preserve a coherent selected limit-state calculation and publish the
    # separately governing SLS bearing; do not label one arbitrary tied SLS as maximum.
    node,sc,uc,best = max(trials,key=lambda t:(t[3]["Status"]=="FAIL", round(t[3]["Limit state screening UR"],10)))
    bn,bs,_,bearing=max(trials,key=lambda t:t[3]["Bearing UR"])
    return {**best,"Selected state":f"{node}:{sc}/{uc}","Worst SLS bearing (kPa)":bearing["q_max (kPa)"],
            "Bearing governing state":f"{bn}:{bs}","Failed states":[f"{n}:{s}/{u}" for n,s,u,r in trials if r["Status"]=="FAIL"]}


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
    W_dead = W_pad + W_peds + W_soil - U_buoy
    lever_h = h_m + pedestal_h_m

    sls_l_map = rxn_left.get("SLS_combos") or {"SLS": rxn_left["SLS"]}
    sls_r_map = rxn_right.get("SLS_combos") or {"SLS": rxn_right["SLS"]}
    best_sls_state = None
    best_sls_score = -1.0
    all_sls_ok = True

    for cname in sls_l_map:
        rl = sls_l_map[cname]
        rr = sls_r_map.get(cname, rxn_right["SLS"])
        P1, P2 = float(rl["Fy_kn"]), float(rr["Fy_kn"])
        P_sls = P1 + P2 + W_dead
        M_long_sls = abs((P2 - P1) * (leg_spacing_m / 2.0) + (rl["Mz_knm"] + rr["Mz_knm"]) - (rl["Fx_kn"] + rr["Fx_kn"]) * lever_h)
        M_trans_sls = abs((rl["Mx_knm"] + rr["Mx_knm"]) + (rl["Fz_kn"] + rr["Fz_kn"]) * lever_h)
        H_sls = math.hypot(rl["Fx_kn"] + rr["Fx_kn"], rl["Fz_kn"] + rr["Fz_kn"])
        q_max_c, q_min_c, contact_c = solve_rectangular_bearing(P_sls, M_trans_sls, M_long_sls, L_total, B_width_m)
        sliding = P_sls*mu_soil/H_sls if H_sls > 1e-3 else 99
        ot=min(P_sls*L_total/(2*M_long_sls) if M_long_sls>1e-3 else 99.,P_sls*B_width_m/(2*M_trans_sls) if M_trans_sls>1e-3 else 99.)
        case_ok=P_sls>0 and q_max_c<=q_allow_kpa and contact_c>=75 and sliding>=1.5 and ot>=2
        all_sls_ok &= case_ok
        score=max(q_max_c/q_allow_kpa,75/max(contact_c,1e-10),1.5/max(sliding,1e-10),2/max(ot,1e-10))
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
    from core.strip_actions import strip_actions
    if set(uls_l_map)!=set(uls_r_map) or set(sls_l_map)!=set(sls_r_map):
        raise ValueError("Left/right strip combination names differ")
    states=[]
    ped_states=[]
    for cname,ul in uls_l_map.items():
        ur=uls_r_map[cname]
        columns=[(float(r["Fy_kn"]),r["Mz_knm"]-r["Fx_kn"]*lever_h) for r in (ul,ur)]
        transverse=sum(r["Mx_knm"]+r["Fz_kn"]*lever_h for r in (ul,ur))
        st=strip_actions(L_total,B_width_m,leg_spacing_m,1.4*W_dead,columns,transverse)
        states.append({"combo":cname,**st})
        for r in (ul,ur):
            ped_states.append(design_pedestal_bs8110(r,pedestal_m,pedestal_h_m,fcu_mpa,fy_mpa))
    valid=[st for st in states if st["status"]=="EQUILIBRIUM"]
    uls_ok=len(valid)==len(states)
    Mu_knm_per_m=max((max(abs(st["positive_M_knm"]),abs(st["negative_M_knm"]))/B_width_m for st in valid),default=0.)
    V_max_kn=max((st["max_shear_kn"] for st in valid),default=0.)
    d_mm=h_m*1000-cover_mm-16.
    if d_mm<=0: raise ValueError("Cover and reinforcement do not fit strip")
    K = (Mu_knm_per_m * 1e6) / (1000.0 * (d_mm ** 2) * fcu_mpa)
    z_mm = min(0.5 + math.sqrt(max(0.25 - K / 0.9, 1e-6)), 0.95) * d_mm
    As_req = (Mu_knm_per_m * 1e6) / (0.87 * fy_mpa * z_mm)
    As_min = 0.0013 * 1000.0 * (h_m * 1000.0)
    As_design = max(As_req, As_min)
    vc_mpa = _vc_bs8110(As_design, d_mm, fcu_mpa)

    v_beam_mpa = (V_max_kn * 1000.0) / ((B_width_m * 1000.0) * d_mm)

    ped_res = max(ped_states,key=lambda v:(v["Status"]=="FAIL",v["Pedestal UR"]))

    ok = (
        uls_ok and all_sls_ok
        and P_sls > 0.0
        and q_max <= q_allow_kpa
        and contact_pct >= 75.0
        and fos_sliding >= 1.5
        and fos_overturn >= 2.0
        and fos_buoyancy >= 1.2
        and K <= 0.156
        and v_beam_mpa <= vc_mpa
        and ped_res["Status"] != "FAIL"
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
        "Bearing UR": q_max / q_allow_kpa,
        "FoS Sliding": min(fos_sliding, 99.0),
        "FoS Overturning": min(fos_overturn, 99.0),
        "FoS Buoyancy": round(min(fos_buoyancy, 99.0), 2),
        "Mu (kN·m/m)": round(Mu_knm_per_m, 2),
        "Bottom Mat Rebar": recommend_rebar(As_design),
        "Top Mat Rebar": recommend_rebar(As_design),
        "Beam Shear v/vc": f"{v_beam_mpa:.2f} / {vc_mpa:.2f} MPa",
        "Pedestal Bars": ped_res["Starter Bars"],
        "Status": "REVIEW" if ok else "FAIL",
        "Review warnings": "Signed longitudinal strip integration; verify equivalent distributed dead load, transverse bending, individual punching and actual bar layout.",
        "ULS longitudinal states": states,
        "pedestal_detail": ped_res,
        "calc_steps": calc_steps,
    }
