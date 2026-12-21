from __future__ import annotations

import math
from core.bs_sections import BSSection
from core.bs5950_welds import check_fillet_weld_bs5950
from core.anchor_group import bolt_coordinates, bolt_shear_vectors, projected_area

BOLT_AT_MM2 = {
    "M16": 157.0,
    "M20": 245.0,
    "M24": 353.0,
    "M30": 561.0,
}

BOLT_STRENGTH_MPA = {
    "4.6": {"ps": 160.0, "pt": 240.0},
    "8.8": {"ps": 375.0, "pt": 560.0},
}


def _map_anchor_forces(
    uls_rxn: dict,
    anchor_orientation: str = "floor_post",
    rotate_post_90: bool = False,
    section_rotation_deg: float = 0.,
) -> dict:
    """Map global PyNite support reactions into local anchor-plate (compression, uplift, shear, major/minor M, torsion)."""
    fx = float(uls_rxn.get("Fx_kn", 0.0))
    fy = float(uls_rxn.get("Fy_kn", 0.0))
    fz = float(uls_rxn.get("Fz_kn", 0.0))
    mx = float(uls_rxn.get("Mx_knm", 0.0))
    my = float(uls_rxn.get("My_knm", 0.0))
    mz = float(uls_rxn.get("Mz_knm", 0.0))

    if anchor_orientation == "overhead_hanger":
        Fc_kn = max(-fy, 0.0)
        Ft_net_kn = max(fy, 0.0)
        V_major, V_minor = fx, fz
        M_major, M_minor = abs(mz), abs(mx)
        T_knm = abs(my)
        if rotate_post_90:
            V_major, V_minor = V_minor, V_major
            M_major, M_minor = M_minor, M_major
    elif anchor_orientation == "wall_bracket":
        Fc_kn = max(fx, 0.0)
        Ft_net_kn = max(-fx, 0.0)
        V_major, V_minor = fy, fz
        M_major, M_minor = abs(mz), abs(my)
        T_knm = abs(mx)
    elif anchor_orientation == "floor_post":
        Fc_kn = max(fy, 0.0)
        Ft_net_kn = max(-fy, 0.0)
        V_major, V_minor = fx, fz
        M_major, M_minor = abs(mz), abs(mx)
        T_knm = abs(my)
        if rotate_post_90:
            V_major, V_minor = V_minor, V_major
            M_major, M_minor = M_minor, M_major

    else:
        raise ValueError(f"Unknown anchor orientation: {anchor_orientation}")
    # Signed right-handed plane coordinates, reaction on structure:
    # floor (width=+Z,depth=+X,normal=+Y); overhead (+Z,-X,-Y);
    # wall (-Z,+Y,+X). Rotating the post rotates the in-plane basis.
    if anchor_orientation == "wall_bracket":
        signed_vx,signed_vy,signed_t=-fz,fy,mx
        signed_ma,signed_mb=-mz,my
    elif anchor_orientation == "overhead_hanger":
        signed_vx,signed_vy,signed_t=fz,-fx,-my
        signed_ma,signed_mb=mz,-mx
    else:
        signed_vx,signed_vy,signed_t=fz,fx,my
        signed_ma,signed_mb=mz,mx
    if rotate_post_90 and anchor_orientation != "wall_bracket":
        signed_vx,signed_vy=signed_vy,-signed_vx
        signed_ma,signed_mb=signed_mb,-signed_ma
    if section_rotation_deg:
        if rotate_post_90 and anchor_orientation!="wall_bracket":raise ValueError("Conflicting plate axes")
        angle=math.radians(section_rotation_deg)*(-1 if anchor_orientation=="overhead_hanger" else 1)
        c,s=math.cos(angle),math.sin(angle)
        signed_vx,signed_vy=c*signed_vx+s*signed_vy,-s*signed_vx+c*signed_vy
        signed_ma,signed_mb=c*signed_ma+s*signed_mb,-s*signed_ma+c*signed_mb
        V_major,V_minor=signed_vy,signed_vx
        M_major,M_minor=abs(signed_ma),abs(signed_mb)
    return {
        "normal_signed_kn": Fc_kn-Ft_net_kn,
        "first_x_knm": -signed_mb, "first_y_knm": signed_ma,
        "T_signed_knm": signed_t, "Vx_signed_kn":signed_vx,"Vy_signed_kn":signed_vy,
        "Fc_kn": Fc_kn,
        "Ft_net_kn": Ft_net_kn,
        "V_major_kn": V_major,
        "V_minor_kn": V_minor,
        "V_total_kn": math.hypot(V_major, V_minor),
        "M_major_knm": M_major,
        "M_minor_knm": M_minor,
        "T_knm": T_knm,
    }


def _weld_strength_mpa(code_basis: str, grade: str, thickness_m: float, electrode: str) -> float:
    """Return design weld strength (f_vw,d for Eurocode 3 or pw for BS 5950)."""
    if code_basis == "EUROCODE_EN1993_EN1992":
        from core.eurocode_check import get_fy_fu_ec3
        _, fu_mpa, beta_w = get_fy_fu_ec3(grade, thickness_m)
        return (fu_mpa / math.sqrt(3.0)) / (beta_w * 1.25)
    from core.bs5950_welds import WELD_PW_MPA
    return WELD_PW_MPA[electrode]


def design_baseplate_bs5950(
    uls_rxn: dict,
    sec: BSSection,
    plate_B_mm: float = 350.0,
    plate_L_mm: float = 350.0,
    plate_t_mm: float = 25.0,
    bolt_dia: str = "M20",
    bolt_grade: str = "8.8",
    n_bolts: int = 4,
    edge_dist_mm: float = 45.0,
    fcu_mpa: float = 35.0,
    plate_grade: str = "S275",
    weld_leg_mm: float = 8.0,
    embed_depth_mm: float = 300.0,
    pedestal_edge_mm: float = 100.0,
    use_shear_lug: bool = False,
    lug_width_mm: float = 150.0,
    lug_depth_mm: float = 100.0,
    lug_thick_mm: float = 20.0,
    anchor_orientation: str = "floor_post",
    rotate_post_90: bool = False,
    concrete_contact_k_kn_m3: float | None = None,
    anchor_axial_k_kn_m: float | None = None,
    project_anchor_resistance: dict | None = None,
    lug_transfer_axis: str | None = None,
    lug_grout_gap_mm: float | None = None,
    eta_hst3_concrete: str | None = None,
    eta_gamma_concrete: float | None = None,
    actual_weld_path: dict | None = None,
    plate_flexibility_reference: dict | None = None,
    flexible_plate_strip: dict | None = None,
    eta_group_detail: dict | None = None,
    section_rotation_deg: float = 0.,
    flexible_plate_2d: dict | None = None,
    washer_d_mm: float | None = None,
    code_basis: str = "BS5950_BS8110_LEGACY",
) -> dict:
    """BS 5950-1:2000 Cl. 4.13.2 (or Eurocode 3/2) baseplate, anchor bolts, cone/pry-out, shear lug & base weld."""
    if code_basis == "EUROCODE_EN1993_EN1992":
        from core.eurocode_check import get_fy_fu_ec3
        pyp, _, _ = get_fy_fu_ec3(plate_grade, plate_t_mm / 1000.0)
    else:
        from core.bs5950_check import get_py_mpa
        pyp = get_py_mpa(plate_grade, plate_t_mm/1000.0)

    if min(plate_B_mm, plate_L_mm, plate_t_mm, edge_dist_mm, fcu_mpa, embed_depth_mm, pedestal_edge_mm) <= 0:
        raise ValueError("Nonpositive plate/anchor dimensions")
    af = _map_anchor_forces(uls_rxn, anchor_orientation=anchor_orientation, rotate_post_90=rotate_post_90,section_rotation_deg=section_rotation_deg)
    Fc_kn = af["Fc_kn"]
    Ft_net_kn = af["Ft_net_kn"]
    V_kn = af["V_total_kn"]
    M_maj = af["M_major_knm"]
    M_min = af["M_minor_knm"]
    T_knm = af["T_knm"]

    f_bear_allow = 0.6 * fcu_mpa
    A_plate = plate_B_mm * plate_L_mm
    Z_maj_mm3 = (plate_B_mm * plate_L_mm ** 2) / 6.0
    Z_min_mm3 = (plate_L_mm * plate_B_mm ** 2) / 6.0

    w_elastic_max = (Fc_kn * 1000.0) / A_plate + (M_maj * 1e6) / Z_maj_mm3 + (M_min * 1e6) / Z_min_mm3
    w_elastic_min = (Fc_kn * 1000.0) / A_plate - (M_maj * 1e6) / Z_maj_mm3 - (M_min * 1e6) / Z_min_mm3

    M_res_knm = math.hypot(M_maj, M_min)
    bearing_mode = "Elastic Full Contact"
    if Ft_net_kn > 1e-3 and M_res_knm < 1e-3:
        w_bear = 0.0
        bearing_mode = "Pure Direct Tension (No Bearing)"
    elif w_elastic_min < 0.0 and Fc_kn > 1e-3:
        e_mm = (M_res_knm * 1e6) / (Fc_kn * 1000.0)
        if e_mm < 0.45 * plate_L_mm:
            y_comp_mm = max(3.0 * (plate_L_mm / 2.0 - e_mm), 0.2 * plate_L_mm)
            w_bear = max(w_elastic_max, (2.0 * Fc_kn * 1000.0) / (plate_B_mm * y_comp_mm))
            bearing_mode = f"Cracked Contact (y={y_comp_mm:.0f} mm)"
        else:
            y_toe = 0.25 * plate_L_mm
            lever_m = max(plate_L_mm - edge_dist_mm - y_toe / 2.0, 100.0) / 1000.0
            C_toe_kn = Fc_kn + M_res_knm / lever_m
            w_bear = (C_toe_kn * 1000.0) / (plate_B_mm * y_toe)
            bearing_mode = "High-Moment Toe Compression"
    elif Ft_net_kn > 1e-3 and M_res_knm >= 1e-3:
        y_toe = 0.25 * plate_L_mm
        lever_m = max(plate_L_mm - edge_dist_mm - y_toe / 2.0, 100.0) / 1000.0
        C_toe_kn = max(M_res_knm / lever_m - 0.5 * Ft_net_kn, 0.0)
        w_bear = (C_toe_kn * 1000.0) / (plate_B_mm * y_toe)
        bearing_mode = "Uplift + Bending Toe Compression"
    else:
        w_bear = w_elastic_max

    ur_bearing = w_bear / f_bear_allow

    D_mm = sec.D * 1000.0
    B_mm = sec.B * 1000.0
    c_maj = max((plate_L_mm - 0.8 * D_mm) / 2.0, 15.0)
    c_min = max((plate_B_mm - 0.8 * B_mm) / 2.0, 15.0)
    c_gov = max(c_maj, c_min)
    tp_bear_mm = c_gov * math.sqrt(max(3.0 * w_bear, 1e-6) / pyp)

    # No assumed two-directional shear transfer: only a documented lug face
    # transfers its normal component. Otherwise bolts retain both components.
    vx,vy=af["Vx_signed_kn"],af["Vy_signed_kn"]
    lug_active=use_shear_lug and anchor_orientation=="floor_post" and lug_transfer_axis in {"x","y"} and lug_grout_gap_mm is not None
    if lug_transfer_axis not in (None,"x","y"):raise ValueError("Lug transfer axis must be x or y")
    if lug_active and (not math.isfinite(lug_grout_gap_mm) or not 0<=lug_grout_gap_mm<lug_depth_mm or min(lug_width_mm,lug_thick_mm)<=0):
        raise ValueError("Lug dimensions and actual grout gap invalid")
    lug_force=abs(vx if lug_transfer_axis=="x" else vy) if lug_active else 0.
    if lug_active:
        if lug_transfer_axis=="x":vx=0.
        else:vy=0.
    residual_shear=math.hypot(vx,vy)
    ur_lug = 0.0
    lug_note = "Not used (bolts carry full shear)"
    if lug_active:
        grout_gap_mm = lug_grout_gap_mm
        eff_depth_mm = lug_depth_mm - grout_gap_mm
        f_lug_bear = (lug_force * 1000.0) / (lug_width_mm * eff_depth_mm)
        ur_lug_bear = f_lug_bear / f_bear_allow
        M_lug_nmm = (lug_force * 1000.0) * (grout_gap_mm + 0.5 * eff_depth_mm)
        Z_lug_mm3 = (lug_width_mm * (lug_thick_mm ** 2)) / 6.0
        M_cap_lug_nmm = 1.2 * pyp * Z_lug_mm3
        f_lug_bend = M_lug_nmm / Z_lug_mm3
        ur_lug_bend = M_lug_nmm / M_cap_lug_nmm
        # Two full-length fillets, one each side; bending couple through
        # lug thickness (no weld throat lever-arm credit).
        a=.7*weld_leg_mm
        pw = _weld_strength_mpa(code_basis, plate_grade, lug_thick_mm / 1000.0, "E35" if plate_grade.upper() == "S275" else "E42")
        lug_weld_ur=math.hypot(M_lug_nmm/(a*lug_width_mm*lug_thick_mm),lug_force*1000/(2*a*lug_width_mm))/pw
        ur_lug = max(ur_lug_bear, ur_lug_bend,lug_weld_ur)
        lug_note = f"{int(lug_width_mm)}x{int(lug_depth_mm)}x{int(lug_thick_mm)} mm lug: bear={f_lug_bear:.1f} MPa, bend={round(f_lug_bend,8):.1f} MPa (UR={ur_lug:.3f})"

    At = BOLT_AT_MM2[bolt_dia]
    ps = BOLT_STRENGTH_MPA[bolt_grade]["ps"]
    pt = BOLT_STRENGTH_MPA[bolt_grade]["pt"]

    Ps_kn = (ps * At) / 1000.0
    Pt_kn = (0.8 * pt * At) / 1000.0

    pitch_L_mm = plate_L_mm - 2.0 * edge_dist_mm
    pitch_B_mm = plate_B_mm - 2.0 * edge_dist_mm
    if min(pitch_L_mm, pitch_B_mm) <= 0 or min(plate_t_mm, edge_dist_mm, fcu_mpa, embed_depth_mm, pedestal_edge_mm) <= 0 or n_bolts not in (4, 6):
        raise ValueError("Invalid anchor/plate dimensions")
    pitch_L_m = pitch_L_mm / 1000.0
    pitch_B_m = pitch_B_mm / 1000.0
    n_tens_row = max(n_bolts // 2, 2)

    Ft_bolt_kn = (
        (Ft_net_kn / n_bolts)
        + (M_maj / (0.85 * pitch_L_m * n_tens_row))
        + (M_min / (0.85 * pitch_B_m * n_tens_row))
    )
    coords = bolt_coordinates(pitch_B_m,pitch_L_m,n_bolts)
    compatible = None
    if (concrete_contact_k_kn_m3 is None) != (anchor_axial_k_kn_m is None):
        raise ValueError("Supply both project contact and anchor stiffnesses or leave both unset")
    if concrete_contact_k_kn_m3 is not None:
        from core.plate_contact import compatible_plate
        compatible = compatible_plate(plate_B_mm/1000,plate_L_mm/1000,coords,
            af["normal_signed_kn"],af["first_x_knm"],af["first_y_knm"],
            concrete_contact_k_kn_m3,anchor_axial_k_kn_m)
        Ft_bolt_kn = max(compatible["tensions_kn"])
        w_bear = compatible["peak_pressure_kpa"]/1000
        ur_bearing = w_bear/f_bear_allow
        bearing_mode = "Rigid fixture tension/compression compatibility"
        tp_bear_mm = c_gov * math.sqrt(max(3.0*w_bear,1e-6)/pyp)
    flexible=None
    if flexible_plate_strip is not None:
        if compatible is None:raise ValueError("Flexible strip needs project concrete and anchor stiffnesses")
        from core.flexible_plate import plate_contact_screen
        flexible=plate_contact_screen(flexible_plate_strip,plate_B_mm/1000,plate_L_mm/1000,plate_t_mm/1000,coords,af,concrete_contact_k_kn_m3,anchor_axial_k_kn_m,pyp)
        Ft_bolt_kn=max(Ft_bolt_kn,max(flexible["tensions_kn"]))
        w_bear=max(w_bear,flexible["peak_pressure_kpa"]/1000)
        ur_bearing=w_bear/f_bear_allow
        tp_bear_mm=c_gov*math.sqrt(max(3*w_bear,1e-6)/pyp)
    flexible2d=None
    if flexible_plate_2d is not None:
        if compatible is None:raise ValueError("2D plate needs project concrete and anchor stiffnesses")
        from core.plate2d import plate2d_screen
        from core.engineering_db import washer_diameter_m
        spec2d = dict(flexible_plate_2d)
        if "washer_d_mm" not in spec2d:
            w_m, _ = washer_diameter_m(bolt_dia, washer_d_mm)
            spec2d["washer_d_mm"] = w_m * 1000.0
        flexible2d=plate2d_screen(spec2d,plate_B_mm/1000,plate_L_mm/1000,plate_t_mm/1000,coords,af,concrete_contact_k_kn_m3,anchor_axial_k_kn_m,pyp)
        Ft_bolt_kn=max(Ft_bolt_kn,max(flexible2d["tensions_kn"]),max(flexible2d["coarse_screen"]["tensions_kn"]))
        w_bear=max(w_bear,flexible2d["peak_pressure_kpa"]/1000,flexible2d["coarse_screen"]["peak_pressure_kpa"]/1000)
        ur_bearing=w_bear/f_bear_allow
        tp_bear_mm=c_gov*math.sqrt(max(3*w_bear,1e-6)/pyp)
    flex_alternatives=[a for a in (flexible,flexible2d,flexible2d["coarse_screen"] if flexible2d else None) if a is not None]
    m_bolt_mm = max(c_gov - edge_dist_mm, 25.0)
    b_eff_plate_mm = min(2.0 * m_bolt_mm + 40.0, plate_B_mm / n_tens_row)
    M_plate_tens_nmm = (Ft_bolt_kn * 1000.0) * m_bolt_mm
    tp_tens_mm = math.sqrt((4.0 * M_plate_tens_nmm) / max(pyp * b_eff_plate_mm, 1.0))

    tp_req_mm = max(tp_bear_mm, tp_tens_mm, 12.0)
    ur_plate = tp_req_mm / plate_t_mm

    torsional = bolt_shear_vectors(coords,0.,0.,af["T_signed_knm"])
    Fs_torsion_kn = max(math.hypot(v["Vx_kn"],v["Vy_kn"]) for v in torsional)
    vectors = bolt_shear_vectors(coords,vx,vy,af["T_signed_knm"])
    # Existing envelope has unsigned moments; use vector resultant plus safe
    # triangle bound until signed orientation and anchor transfer are qualified.
    Fs_bolt_kn = max(max(math.hypot(v["Vx_kn"],v["Vy_kn"]) for v in vectors),
                     Fs_torsion_kn+residual_shear/n_bolts)

    ur_bolt_tens = Ft_bolt_kn / Pt_kn
    ur_bolt_shear = Fs_bolt_kn / Ps_kn
    ur_bolt_comb = (ur_bolt_shear + ur_bolt_tens) / 1.4
    if compatible is not None:
        for v,t in zip(vectors,compatible["tensions_kn"]):
            v["Ft_kn"] = t
        ur_bolt_comb=max((math.hypot(v["Vx_kn"],v["Vy_kn"])/Ps_kn+max([v["Ft_kn"]]+[a["tensions_kn"][i] for a in flex_alternatives])/Pt_kn)/1.4 for i,v in enumerate(vectors))

    fck_cyl = 0.8 * fcu_mpa
    s_cr_n = 3.0 * embed_depth_mm
    c_cr_n = 1.5 * embed_depth_mm
    N_rd_c0_kn = (7.2 * math.sqrt(fck_cyl) * (embed_depth_mm ** 1.5)) / (1.5 * 1000.0)

    eff_c = min(pedestal_edge_mm, c_cr_n)
    ac_n0 = s_cr_n ** 2
    if Ft_net_kn > 1e-3 and M_res_knm < 1e-3:
        w_cone = min(pitch_B_mm, s_cr_n) + 2.0 * eff_c
        l_cone = min(pitch_L_mm, s_cr_n) + 2.0 * eff_c
        T_group_kn = Ft_net_kn
    else:
        w_cone = min(pitch_B_mm, s_cr_n) + 2.0 * eff_c
        l_cone = eff_c + c_cr_n
        T_group_kn = max(Ft_net_kn, Ft_bolt_kn * n_tens_row)
        # Bound both the full axial group and the assumed tension row.
        if Ft_net_kn > 0:
            w_cone = min(w_cone, min(pitch_B_mm, s_cr_n) + 2.0 * eff_c)
            l_cone = min(l_cone, min(pitch_L_mm, s_cr_n) + 2.0 * eff_c)

    if compatible is not None:
        T_group_kn = sum(compatible["tensions_kn"])
        active=[(x*1000,y*1000) for (x,y),t in zip(coords,compatible["tensions_kn"]) if t>1e-8]
        cx,cy=pitch_B_mm/2+pedestal_edge_mm,pitch_L_mm/2+pedestal_edge_mm
        active_area=projected_area(active,c_cr_n,(-cx,cx,-cy,cy))
        area_ratio=active_area/ac_n0
    else:
        area_ratio = min((w_cone * l_cone) / max(ac_n0, 1.0), float(n_bolts))
    psi_s_n = min(0.7 + 0.3 * (pedestal_edge_mm / max(c_cr_n, 1.0)), 1.0)
    from core.anchor_group import tension_eccentricity
    eccentric=tension_eccentricity([(x*1000,y*1000) for x,y in coords],compatible["tensions_kn"],s_cr_n) if compatible is not None else None
    N_rd_cone_kn = area_ratio * psi_s_n * N_rd_c0_kn * (eccentric["psi_ec_N"] if eccentric else 1.)
    ur_cone = T_group_kn / max(N_rd_cone_kn, 1e-12)

    # Evaluate each compatible demand distribution with its OWN contact and
    # projected area; do not apply rigid active-anchor resistance to flexible demands.
    if compatible is not None:
        for alt in flex_alternatives:
            tt=alt["tensions_kn"]
            pp=[(x*1000,y*1000) for x,y in coords]
            aa=[p for p,t in zip(pp,tt) if t>1e-8]
            area=projected_area(aa,c_cr_n,(-cx,cx,-cy,cy))/ac_n0
            ecc=tension_eccentricity(pp,tt,s_cr_n)
            rd=area*psi_s_n*N_rd_c0_kn*ecc["psi_ec_N"]
            alt["cone_screen_ur"]=sum(tt)/max(rd,1e-12)
            ur_cone=max(ur_cone,alt["cone_screen_ur"])
            T_group_kn=max(T_group_kn,sum(tt))
    k8 = 2.0 if embed_depth_mm >= 60.0 else 1.0
    points_mm = [(x*1000,y*1000) for x,y in coords]
    cx,cy=pitch_B_mm/2+pedestal_edge_mm,pitch_L_mm/2+pedestal_edge_mm
    full_area=projected_area(points_mm,c_cr_n,(-cx,cx,-cy,cy))
    V_rd_pryout_kn = k8 * full_area / ac_n0 * psi_s_n * N_rd_c0_kn
    V_bolt_group_kn = n_bolts * Fs_torsion_kn + residual_shear
    ur_pryout = V_bolt_group_kn / max(V_rd_pryout_kn, 1e-12)

    project_checks = {}
    if project_anchor_resistance is not None:
        # These are project-specific DESIGN resistances, not raw ETA
        # characteristic values. No unverified edge or group reduction assumed.
        required=("reference","individual_tension_kn","individual_shear_kn","group_tension_kn","group_shear_kn")
        if any(k not in project_anchor_resistance for k in required) or not isinstance(project_anchor_resistance["reference"],str) or not project_anchor_resistance["reference"].strip():
            raise ValueError("Project anchor design resistance requires reference and four resistances")
        pc=project_anchor_resistance
        if any(not isinstance(pc[k],(float,int)) or not math.isfinite(float(pc[k])) or float(pc[k])<=0 for k in required[1:]):
            raise ValueError("Project anchor design resistances must be positive")
        project_checks={"reference":pc["reference"],"individual_tension_ur":Ft_bolt_kn/float(pc["individual_tension_kn"]),
            "individual_shear_ur":Fs_bolt_kn/float(pc["individual_shear_kn"]),
            "group_tension_ur":T_group_kn/float(pc["group_tension_kn"]),
            "group_shear_ur":V_bolt_group_kn/float(pc["group_shear_kn"])}
        project_checks["linear_interaction_screen"]=max(project_checks["individual_tension_ur"]+project_checks["individual_shear_ur"],
            project_checks["group_tension_ur"]+project_checks["group_shear_ur"])
    eta_ref=None
    if (eta_hst3_concrete is None)!=(eta_gamma_concrete is None):raise ValueError("Supply both HST3 concrete condition and partial factor")
    if eta_hst3_concrete is not None:
        from core.eta_reference import hst3_reference
        eta_ref=hst3_reference(bolt_dia,embed_depth_mm,fcu_mpa,eta_hst3_concrete,eta_gamma_concrete,Ft_bolt_kn,Fs_bolt_kn)
    eta_group=None
    if eta_group_detail is not None:
        if eta_ref is None or compatible is None:raise ValueError("ETA group screen needs historical HST3 and compatible project contact")
        from core.eta_group import group_reference,shear_reference
        eta_group=group_reference(bolt_dia,embed_depth_mm,eta_hst3_concrete,eta_gamma_concrete,points_mm,compatible["tensions_kn"],(-cx,cx,-cy,cy),eta_group_detail)
        eta_group["shear_reference"]=shear_reference(bolt_dia,embed_depth_mm,eta_hst3_concrete,eta_gamma_concrete,points_mm,vectors,(-cx,cx,-cy,cy),eta_group_detail)
        eta_group["governing_screen"]=max(eta_group["governing_screen"],eta_group["shear_reference"]["governing_screen"])
        for key,alt in (("flexible_alternative",flexible),("flexible_2d_alternative",flexible2d),("flexible_2d_coarse",flexible2d["coarse_screen"] if flexible2d else None)):
            if alt is None:continue
            alternative=group_reference(bolt_dia,embed_depth_mm,eta_hst3_concrete,eta_gamma_concrete,points_mm,alt["tensions_kn"],(-cx,cx,-cy,cy),eta_group_detail)
            eta_group[key]=alternative
            eta_group["governing_screen"]=max(eta_group["governing_screen"],alternative["governing_screen"])
        # Conservative linear same-combination envelope; not a product-specific code interaction equation.
        shear=eta_group["shear_reference"]["governing_screen"]
        tension=max([eta_group["governing"]["cone_ur"],eta_group["governing"]["splitting_screen_ur"]] if eta_group["governing"] else [0.])
        tension=max([tension]+[eta_group[k]["governing_screen"] for k in ("flexible_alternative","flexible_2d_alternative","flexible_2d_coarse") if k in eta_group])
        eta_group["linear_concrete_interaction_screen"]=tension+shear
        eta_group["governing_screen"]=max(eta_group["governing_screen"],tension+shear)
    electrode = "E35" if plate_grade.upper() == "S275" else "E42"
    if code_basis == "EUROCODE_EN1993_EN1992":
        from core.eurocode_check import check_fillet_weld_ec3
        weld_res = check_fillet_weld_ec3(
            sec=sec,
            axial_kn=max(Fc_kn, Ft_net_kn),
            shear_y_kn=af["V_major_kn"],
            shear_z_kn=af["V_minor_kn"],
            moment_x_knm=M_maj,
            moment_y_knm=M_min,
            torque_knm=T_knm,
            leg_mm=weld_leg_mm,
            grade=plate_grade,
            joint_label="Member-to-Baseplate Weld",
        )
    else:
        weld_res = check_fillet_weld_bs5950(
            sec=sec,
            axial_kn=max(Fc_kn, Ft_net_kn),
            shear_y_kn=af["V_major_kn"],
            shear_z_kn=af["V_minor_kn"],
            moment_x_knm=M_maj,
            moment_y_knm=M_min,
            torque_knm=T_knm,
            leg_mm=weld_leg_mm,
            electrode=electrode,
            joint_label="Member-to-Baseplate Weld",
        )

    path_check=None
    if actual_weld_path is not None:
        from core.weld_path import evaluate_weld_path
        path_pw = _weld_strength_mpa(code_basis, plate_grade, max(sec.t, sec.T), electrode)
        path_check=evaluate_weld_path(actual_weld_path,.7*weld_leg_mm,path_pw,
            af["normal_signed_kn"],af["Vx_signed_kn"],af["Vy_signed_kn"],
            af["first_y_knm"],-af["first_x_knm"],af["T_signed_knm"])
    flexibility=None
    if plate_flexibility_reference is not None:
        from core.plate_strip_reference import plate_strip_reference
        flexibility=plate_strip_reference(plate_flexibility_reference,plate_t_mm,pyp,Ft_bolt_kn,anchor_axial_k_kn_m)
    gov_ur = max(
        ur_bearing, ur_plate, ur_bolt_tens, ur_bolt_shear, ur_bolt_comb, max((a["bending_ur"] for a in flex_alternatives),default=0), eta_group["governing_screen"] if eta_group else 0,
        ur_cone, ur_pryout, ur_lug, weld_res["Weld UR"], flexibility["elastic_bending_ur"] if flexibility else 0, path_check["Weld UR"] if path_check else 0, project_checks.get("linear_interaction_screen",0), eta_ref["governing_screen"] if eta_ref else 0,
    )

    calc_steps = [
        f"Orientation={anchor_orientation} (rot90={rotate_post_90}): Fc={Fc_kn:.1f} kN, Ft={Ft_net_kn:.1f} kN, V={V_kn:.1f} kN, M_maj={M_maj:.2f}, M_min={M_min:.2f}, T={T_knm:.2f} kN·m",
        f"Cl. 4.13.2.2 Bearing ({bearing_mode}): w={w_bear:.2f} MPa <= 0.6*fcu={f_bear_allow:.2f} MPa (UR={ur_bearing:.3f})",
        f"Cl. 4.13.2.2 Plate Thickness: tp_bear={tp_bear_mm:.1f} mm, tp_tens={tp_tens_mm:.1f} mm -> tp_req={tp_req_mm:.1f} mm vs {plate_t_mm:.0f} mm (UR={ur_plate:.3f})",
        f"Shear Lug: {lug_note}",
        f"Cl. 6.3.4.4 Anchor Bolts ({n_bolts}x {bolt_dia} Gr.{bolt_grade}): Ft={Ft_bolt_kn:.1f}/{Pt_kn:.1f} kN, Fs={Fs_bolt_kn:.1f}/{Ps_kn:.1f} kN -> Comb UR={ur_bolt_comb:.3f}",
        f"BS 8539 Cone/Pry-Out (hef={embed_depth_mm:.0f} mm, AcN/AcN0={area_ratio:.2f}, psi_s={psi_s_n:.2f}): Cone UR={ur_cone:.3f}, Pry-Out UR={ur_pryout:.3f}",
        f"Baseplate Weld ({weld_res['Weld Spec']}): f_res={weld_res['f_res (MPa)']} MPa <= {weld_res.get('Allow f_vw,d (MPa)', weld_res.get('Allow pw (MPa)'))} MPa (UR={weld_res['Weld UR']:.3f})",
    ]

    geometry_ok = plate_B_mm >= B_mm and plate_L_mm >= D_mm and pedestal_edge_mm > 0 and (eta_group is None or eta_group["installation_minima_met"])
    return {
        "Review warnings": "Preliminary only: verify actual bolt coordinates/ETA, cracked concrete, edge/pullout/splitting and interaction, plate flexibility/prying and lug transfer." + (" Project stiffnesses not supplied; legacy toe screen." if compatible is None else " Rigid fixture hypothesis; verify plate flexibility.") + (" Lug face/gap not supplied; no lug shear credit." if use_shear_lug and not lug_active else "") + (" 2D plate mesh refinement REVIEW; no convergence credit." if flexible2d and flexible2d["mesh_refinement"]["status"]=="REVIEW" else ""),
        "Compatible contact":compatible, "Project resistance screen":project_checks,
        "Flexible plate contact screen":flexible, "2D flexible plate contact screen":flexible2d, "ETA group reference":eta_group,"Plate flexibility reference":flexibility,"Actual weld path screen":path_check, "ETA individual reference":eta_ref,"Cone tension eccentricity":eccentric,
        "Lug transfer (screen)":{"axis":lug_transfer_axis if lug_active else None,"lug_force_kn":lug_force,"residual_bolt_Vx_kn":vx,"residual_bolt_Vy_kn":vy},
        "Orientation": anchor_orientation,
        "Gov. Combo": uls_rxn.get("combo", "ULS"),
        "Plate Size (mm)": f"{int(plate_B_mm)}x{int(plate_L_mm)}x{int(plate_t_mm)}",
        "Bolts": f"{n_bolts}x {bolt_dia} Gr.{bolt_grade} (hef={int(embed_depth_mm)} mm)",
        "Shear Lug": lug_note if (use_shear_lug and anchor_orientation == "floor_post") else "None",
        "Bearing Mode": bearing_mode,
        "Bearing w (MPa)": round(w_bear, 2),
        "Allow 0.6fcu (MPa)": round(f_bear_allow, 2),
        "tp_req (mm)": round(tp_req_mm, 1),
        "Ft_bolt (kN)": round(Ft_bolt_kn, 2),
        "Fs_bolt (kN)": round(Fs_bolt_kn, 2),
        "Bolt Comb UR": round(ur_bolt_comb, 3),
        "Cone Breakout UR": round(ur_cone, 3),
        "Pry-Out UR": round(ur_pryout, 3),
        "Shear Lug UR": round(ur_lug, 3),
        "Base Weld UR": weld_res["Weld UR"],
        "Gov. UR": gov_ur,
        "Bolt shear vectors (screen)": vectors, "Projected full cone area (mm2)": full_area,
        "Status": "FAIL" if gov_ur > 1.0 or not geometry_ok else "REVIEW",
        "weld_detail": weld_res,
        "calc_steps": calc_steps,
        "code_basis": code_basis,
    }


def evaluate_baseplate_combos_bs5950(
    reactions_by_node: dict,
    sec: BSSection,
    **kwargs,
) -> tuple[str, dict]:
    """Evaluate every support node across every concurrent ULS combo and return (gov_node, gov_result)."""
    best_node = None
    best_res = None
    for sn, r_pack in reactions_by_node.items():
        uls_map = r_pack.get("ULS_combos")
        if uls_map:
            for cname, rxn in uls_map.items():
                res = design_baseplate_bs5950({**rxn, "combo": cname}, sec, **kwargs)
                if best_res is None or (res["Status"] == "FAIL",res["Gov. UR"]) > (best_res["Status"] == "FAIL",best_res["Gov. UR"]):
                    best_node, best_res = sn, res
        else:
            res = design_baseplate_bs5950(r_pack["ULS"], sec, **kwargs)
            if best_res is None or (res["Status"] == "FAIL",res["Gov. UR"]) > (best_res["Status"] == "FAIL",best_res["Gov. UR"]):
                best_node, best_res = sn, res
    return best_node, best_res
