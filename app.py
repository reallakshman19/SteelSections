from core.member_orientation import attached_plate_rotation
from pathlib import Path
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core.bs_sections import BS_SECTIONS, filter_sections_by_type
from core.frame_solver import SUPPORT_TYPES, PipeLoad, SupportInput, build_and_solve
from core.analysis_settings import AnalysisSettings
from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs5950_welds import check_fillet_weld_bs5950, evaluate_joint_welds
from core.bs5950_baseplate import BOLT_AT_MM2, evaluate_baseplate_combos_bs5950
from core.bs8110_footing import (
    design_combined_goalpost_footing_bs8110,
    evaluate_pad_footing_combos_bs8110,
)
from core.auto_sizer import auto_size_support, estimate_support_steel_weight_kg
from core.batch_designer import run_batch_design
from core.report_generator import generate_html_report, generate_pdf_report

st.set_page_config(page_title="BS Oil & Gas Pipe Support Designer v5", layout="wide")
st.title("BS Oil & Gas Pipe Support & Foundation Designer (v5)")
st.caption(
    "PyNite 3D FEA · Concurrent Load Combos · Physical Buckling Lengths · Multi-Pipe & Pinned Knee Braces · BS 5950 Steel/Warping/Welds/Baseplates · BS 8110 Exact Partial Bearing"
)


@st.cache_data(show_spinner=False)
def cached_solve(inp: SupportInput) -> dict:
    return build_and_solve(inp)


if "pending_post_sec" in st.session_state:
    st.session_state["fam_filter"] = "All"
    st.session_state["post_sec"] = st.session_state.pop("pending_post_sec")
if "pending_beam_sec" in st.session_state:
    st.session_state["fam_filter"] = "All"
    st.session_state["beam_sec"] = st.session_state.pop("pending_beam_sec")

with st.sidebar:
    st.header("1. Project & Geometry")
    project_name = st.text_input("Project Name", value="Oil & Gas Pipe Support Package")
    doc_no = st.text_input("Calc Doc No.", value="CAL-STR-PS-001 Rev.C")
    sup_tag = st.text_input("Support Tag / Line Ref", value="PS-101")
    sup_type = st.selectbox("Support Typology", SUPPORT_TYPES)
    H = st.number_input("Height H (m)", 0.4, 8.0, 2.5, 0.25)
    W = st.number_input("Width / Arm Length W (m)", 0.4, 6.0, 2.0, 0.2)
    rot_post = st.checkbox("Rotate Post Axis 90°", value=False)
    use_exact_m = st.checkbox("BS 5950 Exact m_LT / m_x / v Factors", value=True)

    use_brace = st.checkbox("Add 45° Pinned Knee Braces", value=False) if sup_type != "Cantilever" else False
    brace_off = st.number_input("Knee Brace Leg Offset (m)", 0.2, 1.0, 0.45, 0.05) if use_brace else 0.45
    ea_secs = list(filter_sections_by_type(BS_SECTIONS, ["EA", "SHS"]).keys())
    brace_sec = st.selectbox("Knee Brace Section", ea_secs, index=2) if use_brace else "EA 75x75x8"

    sec_families = ["All", "UC", "UB", "PFC", "SHS", "RHS", "CHS", "EA"]
    fam_filter = st.selectbox("Filter Section Catalog", sec_families, key="fam_filter")
    filtered_secs = list(
        (BS_SECTIONS if fam_filter == "All" else filter_sections_by_type(BS_SECTIONS, [fam_filter])).keys()
    )
    if st.session_state.get("post_sec") not in filtered_secs:
        st.session_state["post_sec"] = "UC 152x152x30" if "UC 152x152x30" in filtered_secs else filtered_secs[0]
    if st.session_state.get("beam_sec") not in filtered_secs:
        st.session_state["beam_sec"] = "UB 203x133x25" if "UB 203x133x25" in filtered_secs else filtered_secs[0]

    post_sec = st.selectbox("Post / Hanger Section", filtered_secs, key="post_sec")
    beam_sec = st.selectbox("Beam / Arm Section", filtered_secs, key="beam_sec")
    grade = st.selectbox("Steel Grade", ["S275", "S355"])
    weld_leg = st.selectbox("Fillet Weld Leg Size (mm)", [6.0, 8.0, 10.0, 12.0], index=1)

    st.header("2. 3D Pipe Loads (Unfactored)")
    load_mode = st.radio("Pipe Loading Mode", ["Single Pipe", "Multi-Pipe (2-4 Pipes)"])
    if load_mode == "Single Pipe":
        offset_r = st.slider("Pipe Load Position Ratio", 0.0, 1.0, 0.5, 0.05)
        tpost_ecc = st.checkbox("Eccentric T-Post Load (One Arm Only)", value=False) if sup_type == "T-Post" else False
        fy_v = st.number_input("Operating Vertical Fy (kN)", 0.0, 500.0, 35.0, 5.0)
        fy_h = st.number_input("Hydrotest Vertical Fy_H (kN)", 0.0, 600.0, 45.0, 5.0)
        fz_f = st.number_input("Longitudinal Friction Fz (kN)", -200.0, 200.0, 10.5, 1.0)
        fx_l = st.number_input("Lateral Guide / Wind Fx (kN)", -200.0, 200.0, 8.0, 1.0)
        fx_e = st.number_input("Seismic Horizontal Fx_E (kN)", -200.0, 200.0, 4.0, 1.0)
    else:
        offset_r, tpost_ecc = 0.5, False
        fy_v, fy_h, fz_f, fx_l, fx_e = 0.0, 0.0, 0.0, 0.0, 0.0
        st.caption("Edit multi-pipe positions & loads in the main panel below.")

    with st.expander("Analysis settings and load combination basis"):
        defaults = AnalysisSettings()
        hydro_basis = st.selectbox("Hydrotest vertical input basis", ["total", "incremental"],
            help="Total replaces operating load for the tested pipe; zero denotes untested pipe.")
        include_weight = st.checkbox("Include catalogue self weight", value=True)
        e_mpa = st.number_input("Steel E (MPa)", min_value=1.0, value=defaults.elastic_modulus_mpa)
        nu = st.number_input("Poisson ratio", min_value=-0.99, max_value=0.49, value=defaults.poisson_ratio)
        gravity = st.number_input("Gravity (m/s²)", min_value=0.01, value=defaults.gravity_m_s2)
        ez = st.number_input("Seismic Z / X coefficient", value=defaults.seismic_z_ratio)
        dc = st.number_input("Cantilever deflection L / limit", min_value=1.0, value=defaults.cantilever_deflection_ratio)
        dp = st.number_input("Portal deflection L / limit", min_value=1.0, value=defaults.portal_deflection_ratio)
        combos = st.text_area("Custom ULS/SLS combination JSON (blank = legacy combinations)",
            placeholder='{"ULS":{"ULS custom":{"D":1.2,"W":-1.2}},"SLS":{"SLS custom":{"D":1,"W":-1}}}')
        restraints = st.text_area("Project effective lengths in section axes (m; blank = screening assumptions)",
            placeholder='{"post":[3,4,4],"beam":[2,2,2]}')
        ltb_profiles=st.text_area("Physical beam span LTB endpoint profiles (JSON; blank = not run)", placeholder='{"Beam":{"start":{"lateral":"fixed","slope":"free","twist":"fixed","warping":"free"},"end":{"lateral":"fixed","slope":"free","twist":"fixed","warping":"free"}}}')
        rotations=st.text_area("Principal-axis rotations by role (degrees, JSON)",placeholder='{"beam":45}')
        joints=st.text_area("Portal beam-end connection modes (JSON)",placeholder='{"left":"major_pin","right":"biaxial_pin"}')
    analysis_cfg = AnalysisSettings(e_mpa, nu, gravity, ez, hydro_basis, dc, dp, combos, restraints, ltb_profiles,rotations,joints)

    st.header("3. BS 5950 Baseplate, Bolts & Lug")
    bp_B = st.number_input("Baseplate Width B (mm)", 200.0, 800.0, 350.0, 25.0)
    bp_L = st.number_input("Baseplate Length L (mm)", 200.0, 800.0, 350.0, 25.0)
    bp_t = st.number_input("Baseplate Thickness tp (mm)", 12.0, 50.0, 25.0, 2.0)
    bolt_dia = st.selectbox("Anchor Bolt Size", list(BOLT_AT_MM2.keys()), index=1)
    bolt_grade = st.selectbox("Bolt Grade", ["4.6", "8.8"], index=1)
    n_bolts = st.selectbox("Number of Anchor Bolts", [4, 6], index=0)
    hef_mm = st.number_input("Anchor Embedment hef (mm)", 40.0, 600.0, 300.0, 5.0)
    use_lug = st.checkbox("Include Welded Shear Lug", value=False) if sup_type in {"T-Post", "Goalpost", "L-Type"} else False
    lug_w = st.number_input("Shear Lug Width (mm)", 80.0, 300.0, 150.0, 10.0) if use_lug else 150.0
    lug_d = st.number_input("Shear Lug Depth (mm)", 60.0, 250.0, 100.0, 10.0) if use_lug else 100.0
    lug_t = st.number_input("Shear Lug Thickness (mm)", 12.0, 40.0, 25.0, 2.0) if use_lug else 25.0

    with st.expander("Optional project anchor stiffness and assessed resistances"):
        contact_k = st.number_input("Concrete contact stiffness (kN/m³)", min_value=1.0, value=None)
        bolt_k = st.number_input("Each anchor axial stiffness (kN/m)", min_value=1.0, value=None)
        eta_ref = st.text_input("Project anchor design assessment reference")
        eta_values = {k: st.number_input(label,min_value=0.001,value=None) for k,label in (
            ("individual_tension_kn","Individual tension Rd (kN)"),("individual_shear_kn","Individual shear Rd (kN)"),
            ("group_tension_kn","Group tension Rd (kN)"),("group_shear_kn","Group shear Rd (kN)"))}
        eta = {"reference":eta_ref,**eta_values} if eta_ref.strip() and all(v is not None for v in eta_values.values()) else None
        if (contact_k is None)!=(bolt_k is None):
            st.warning("Specify both stiffnesses; until then using the preliminary toe screen.")
            contact_k=bolt_k=None
        if (eta_ref.strip() or any(v is not None for v in eta_values.values())) and eta is None:
            st.warning("Incomplete project anchor resistance data; no project resistance credit.")
    with st.expander("Optional directional lug / HST3 and accessible weld details"):
        lug_axis=st.selectbox("Lug shear transfer axis in plate plane",["Not supplied","x","y"])
        lug_gap=st.number_input("Actual lug grout gap (mm)",min_value=0.,value=None)
        hst_condition=st.selectbox("HST3 ETA 98/0001 (2023), C20/25 only",["Not supplied","cracked","uncracked"])
        eta_gamma=st.number_input("Project concrete partial factor for ETA pullout",min_value=1.,value=None)
        path_json=st.text_area("Actual accessible base weld path JSON",placeholder='{"segments_mm":[[[-50,-50],[50,-50]],[[-50,50],[50,50]]],"reference_mm":[0,0]}')
        import json
        weld_path=None
        if path_json.strip():
            try:weld_path=json.loads(path_json)
            except ValueError:st.warning("Invalid weld path JSON; full perimeter preliminary screen retained")
        strip_ref_json=st.text_area("Optional elastic plate-strip reference JSON",placeholder='{"strip_width_mm":100,"cantilever_mm":60,"elastic_modulus_mpa":205000}')
        strip_ref=None
        if strip_ref_json.strip():
            try:strip_ref=json.loads(strip_ref_json)
            except ValueError:st.warning("Invalid plate reference JSON; no strip diagnostic.")
        extra_connection={}
        for key,label,hint in (("flexible_plate_2d","2D flexible plate / actual traction patch JSON",'{"elastic_modulus_mpa":205000,"poisson_ratio":0.3,"patch_B_mm":150,"patch_L_mm":150,"divisions":8}'),("flexible_plate_strip","Flexible unilateral plate strip JSON",'{"axis":"x","elastic_modulus_mpa":205000}'),("eta_group_detail","Actual ETA group geometry / assessed installation minima JSON",'{"member_thickness_mm":300,"minimum_member_thickness_mm":180,"minimum_edge_mm":80,"minimum_spacing_mm":80,"psi_re_N":1}')):
            val=st.text_area(label,placeholder=hint)
            if val.strip():
                try:extra_connection[key]=json.loads(val)
                except ValueError:st.warning("Invalid connection JSON: "+key)
        bp_extra={**extra_connection,"plate_flexibility_reference":strip_ref,"lug_transfer_axis":None if lug_axis=="Not supplied" else lug_axis,"lug_grout_gap_mm":lug_gap,
                  "eta_hst3_concrete":None if hst_condition=="Not supplied" else hst_condition,"eta_gamma_concrete":eta_gamma,
                  "actual_weld_path":weld_path}
    st.header("4. BS 8110 Foundation & GWT")
    footing_mode = (
        st.radio("Goalpost Footing Type", ["Isolated Pads", "Combined Strip"])
        if sup_type == "Goalpost"
        else "Isolated Pads"
    )
    B_pad = st.number_input("Pad / Strip Width B (m)", 0.6, 5.0, 1.8, 0.1)
    L_pad = st.number_input("Pad Length L / Strip Overhang (m)", 0.4, 5.0, 1.8 if footing_mode == "Isolated Pads" else 0.6, 0.1)
    h_pad = st.number_input("Footing Depth h (m)", 0.25, 1.2, 0.45, 0.05)
    ped_b = st.number_input("Pedestal Width (m)", 0.30, 0.90, 0.45, 0.05)
    ped_h = st.number_input("Pedestal Height (m)", 0.15, 1.50, 0.50, 0.05)
    overburden_m = st.number_input("Soil Overburden Depth (m)", 0.0, 1.50, 0.30, 0.1)
    has_gwt = st.checkbox("High Groundwater Table (Buoyancy)", value=False)
    gwt_depth = st.number_input("GWT Depth Below Grade (m)", 0.0, 3.0, 0.5, 0.1) if has_gwt else None
    q_allow = st.number_input("Allowable Soil Bearing (kPa)", 50.0, 400.0, 150.0, 10.0)
    fcu = st.selectbox("Concrete Grade fcu (MPa)", [25.0,30.0, 35.0, 40.0], index=2)
    bar_layout = {}
    with st.expander("Optional actual foundation reinforcement and ULS water factors"):
        bar_layout={k:st.number_input(label,min_value=1.0,value=None) for k,label in (
            ("bar_x_mm","X bar diameter (mm)"),("bar_z_mm","Z bar diameter (mm)"),
            ("spacing_x_mm","X bar spacing (mm)"),("spacing_z_mm","Z bar spacing (mm)"))}
        if not all(v is not None for v in bar_layout.values()):
            if any(v is not None for v in bar_layout.values()):
                st.warning("Incomplete bottom layout; using preliminary nominal-depth screen.")
            bar_layout={}
        top_layout={k:st.number_input(label,min_value=1.0,value=None) for k,label in (
            ("top_bar_x_mm","Top X bar diameter"),("top_bar_z_mm","Top Z bar diameter"),
            ("top_spacing_x_mm","Top X bar spacing"),("top_spacing_z_mm","Top Z bar spacing"))}
        if all(v is not None for v in top_layout.values()):bar_layout.update(top_layout)
        elif any(v is not None for v in top_layout.values()):st.warning("Partial top mat; no actual mat credit.")
        bar_layout["soil_gamma_sat_kn_m3"]=st.number_input("Saturated soil unit weight (kN/m³)",min_value=1.,value=None)
        gd=st.number_input("Project ULS dead factor",min_value=0.,value=None)
        gw=st.number_input("Project ULS water factor",min_value=0.,value=None)
        if (gd is None)!=(gw is None):st.warning("Both ULS factors required; legacy equal factors retained.")
        else:bar_layout.update(uls_dead_factor=gd,uls_water_factor=gw)
        starter_json=st.text_area("Actual pedestal starter layout JSON",placeholder='{"count":8,"diameter_mm":20,"cover_mm":40,"link_mm":10,"development":{"bar_type":"type2","links_qualified":true,"pedestal_available_mm":500,"footing_available_mm":400}}')
        if starter_json.strip():
            try:bar_layout["starter_layout"]=json.loads(starter_json)
            except ValueError:st.warning("Invalid starter layout JSON; recommendation only.")

pipe_loads_tuple: tuple[PipeLoad, ...] | None = None
if load_mode == "Multi-Pipe (2-4 Pipes)":
    st.subheader("Multi-Pipe Load Schedule (offset_ratio: 0.0 = Left End, 0.5 = Center, 1.0 = Right End)")
    default_pipes = pd.DataFrame([
        {"label": "Pipe_1", "offset_ratio": 0.25, "fy_vertical_kn": 25.0, "fy_hydrotest_kn": 32.0, "fz_friction_kn": 7.5, "fx_lateral_kn": 4.0, "fx_seismic_kn": 2.5},
        {"label": "Pipe_2", "offset_ratio": 0.75, "fy_vertical_kn": 30.0, "fy_hydrotest_kn": 40.0, "fz_friction_kn": 9.0, "fx_lateral_kn": 5.0, "fx_seismic_kn": 3.0},
    ])
    edited_pipes = st.data_editor(default_pipes, num_rows="dynamic", use_container_width=True)
    from core.input_rows import parse_pipe_rows
    try:
        parsed_pipes = parse_pipe_rows(edited_pipes.to_dict("records"))
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
    if not parsed_pipes:
        st.warning("Add at least one valid pipe row (offset_ratio and fy_vertical_kn) to run analysis.")
        st.stop()
    pipe_loads_tuple = tuple(parsed_pipes)
    fy_v = sum(p.fy_vertical_kn for p in parsed_pipes)
    fy_h = sum(p.fy_hydrotest_kn for p in parsed_pipes)
    fz_f = sum(p.fz_friction_kn for p in parsed_pipes)
    fx_l = sum(p.fx_lateral_kn for p in parsed_pipes)
    fx_e = sum(p.fx_seismic_kn for p in parsed_pipes)

inp = SupportInput(
    support_type=sup_type,
    height_m=H,
    width_m=W,
    post_section=post_sec,
    beam_section=beam_sec,
    fy_vertical_kn=fy_v,
    fz_friction_kn=fz_f,
    fx_lateral_kn=fx_l,
    fy_hydrotest_kn=fy_h,
    fx_seismic_kn=fx_e,
    load_offset_ratio=offset_r,
    tpost_eccentric=tpost_ecc,
    rotate_post_90=rot_post,
    use_knee_brace=use_brace,
    brace_offset_m=brace_off,
    brace_section=brace_sec,
    pipe_loads=pipe_loads_tuple,
    include_self_weight=include_weight,
    analysis=analysis_cfg,
)
try:
    res = cached_solve(inp)
except (ValueError, KeyError) as exc:
    st.error(f"Analysis input could not be solved: {exc}")
    st.stop()
for warning in res["warnings"]:
    st.warning(warning)
with st.expander("Applied combinations and analysis settings"):
    st.json(res["combination_factors"])
    st.json(res["analysis_settings"])
    st.subheader("Elastic system stability (diagnostic)")
    st.json(res["elastic_stability"])
    st.json(res["coupled_member_ltb"])
steel_wt_kg = estimate_support_steel_weight_kg(inp)

steel_rows = []
for m_name, m_data in res["members"].items():
    chk = evaluate_member_combos_bs5950(BS_SECTIONS[m_data["section"]], m_data, grade, use_exact_m_factors=use_exact_m)
    steel_rows.append({"Member": m_name, **chk})

steel_display_df = pd.DataFrame([{k: v for k, v in r.items() if k not in {"calc_steps", "warping_flag"}} for r in steel_rows])
max_steel_ur = float(steel_display_df["Gov. UR"].max())

electrode = "E35" if grade == "S275" else "E42"
joint_weld_res = evaluate_joint_welds(res["members"],BS_SECTIONS,weld_leg,electrode)

anchor_sec = BS_SECTIONS[beam_sec if sup_type == "Cantilever" else post_sec]
ped_edge_mm = (ped_b * 1000.0 - max(bp_B,bp_L)) / 2.0 + 45.0
if ped_edge_mm <= 0:
    gov_node = "Invalid anchor geometry"
    bp_res = {"Status":"FAIL","Gov. UR":float("nan"),"Orientation":res["anchor_orientation"],
              "calc_steps":["Anchor centres outside specified pedestal; baseplate calculation not valid."]}
    st.warning(bp_res["calc_steps"][0])
else:
    try:
        gov_node, bp_res = evaluate_baseplate_combos_bs5950(
            res["reactions"],
            anchor_sec,
            plate_B_mm=bp_B,
            plate_L_mm=bp_L,
            plate_t_mm=bp_t,
            bolt_dia=bolt_dia,
            bolt_grade=bolt_grade,
            n_bolts=n_bolts,
            edge_dist_mm=45.0,
            fcu_mpa=fcu,
            plate_grade=grade,
            weld_leg_mm=weld_leg,
            embed_depth_mm=hef_mm,
            pedestal_edge_mm=ped_edge_mm,
            use_shear_lug=use_lug,
            lug_width_mm=lug_w,
            lug_depth_mm=lug_d,
            lug_thick_mm=lug_t,
            anchor_orientation=res["anchor_orientation"],
            rotate_post_90=rot_post, section_rotation_deg=attached_plate_rotation(inp), concrete_contact_k_kn_m3=contact_k, anchor_axial_k_kn_m=bolt_k, project_anchor_resistance=eta, **bp_extra,
        )
    except ValueError as ex:
        gov_node="Invalid connection input";bp_res={"Status":"FAIL","Gov. UR":float("nan"),"Orientation":res["anchor_orientation"],"calc_steps":[str(ex)]}
        st.warning(str(ex))

has_footing = sup_type in {"T-Post", "Goalpost", "L-Type"}
footing_res = None
if has_footing:
    if sup_type == "Goalpost" and footing_mode == "Combined Strip":
        try:
            footing_res = design_combined_goalpost_footing_bs8110(
                res["reactions"]["N_B1"], res["reactions"]["N_B2"], W, B_pad, L_pad, h_pad, q_allow, fcu,
                pedestal_m=ped_b, pedestal_h_m=ped_h, overburden_m=overburden_m, gwt_depth_m=gwt_depth, **bar_layout,
            )
        except ValueError as ex:st.warning("Foundation input: "+str(ex))
    else:
        try:
            footing_res = evaluate_pad_footing_combos_bs8110(
                res["reactions"],
                B_m=B_pad, L_m=L_pad, h_m=h_pad, q_allow_kpa=q_allow, fcu_mpa=fcu,
                pedestal_m=ped_b, pedestal_h_m=ped_h, overburden_m=overburden_m, gwt_depth_m=gwt_depth, **bar_layout,
            )
        except ValueError as ex:
            st.warning("Foundation input: "+str(ex))

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Max Steel UR", f"{max_steel_ur:.3f}", "PASS" if max_steel_ur <= 1.0 else "FAIL")
c2.metric("Joint Weld UR", f"{joint_weld_res['Weld UR']:.3f}", joint_weld_res["Status"])
c3.metric("SLS Deflection", f"{res['max_defl_mm']:.2f} mm", f"Lim {res['defl_limit_mm']:.1f}")
c4.metric("Baseplate UR", f"{bp_res['Gov. UR']:.3f}", bp_res["Status"])
c5.metric("Steel Weight", f"{steel_wt_kg:.1f} kg")
if footing_res:
    c6.metric("Soil q_max", f"{footing_res.get('Worst SLS bearing (kPa)', footing_res['q_max (kPa)'])} kPa", f"{footing_res['Status']} ({footing_res['Contact Area (%)']}%)")
else:
    c6.metric("Foundation", "N/A", "Overhead/Wall")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "3D Model & BMD/SFD",
    "BS 5950 Steel, Welds & Auto-Sizer",
    "Baseplate, Lug & BS 8110 Footing",
    "Batch CSV Designer",
    "Calculation Sheet & QA Export",
])

with tab1:
    scale = st.slider("3D Deflection Magnification", 1, 200, 40)
    fig = go.Figure()
    node_coords = res["node_coords"]
    node_disp = res["node_disp_sls"]

    for gm in res["geom_members"]:
        m_name = gm["name"]
        ni_name, nj_name = gm["ni"], gm["nj"]
        xi, yi, zi = node_coords[ni_name]
        xj, yj, zj = node_coords[nj_name]
        dxi, dyi, dzi = node_disp[ni_name]
        dxj, dyj, dzj = node_disp[nj_name]
        color = "#0d9488" if gm["role"] == "brace" else "#1f77b4"

        fig.add_trace(go.Scatter3d(
            x=[xi, xj], y=[zi, zj], z=[yi, yj],
            mode="lines", line=dict(color=color, width=6 if gm["role"] == "brace" else 7),
            name=f"{m_name} ({gm['section']})",
        ))
        fig.add_trace(go.Scatter3d(
            x=[xi + dxi * scale, xj + dxj * scale],
            y=[zi + dzi * scale, zj + dzj * scale],
            z=[yi + dyi * scale, yj + dyj * scale],
            mode="lines", line=dict(color="#d62728", width=3.5, dash="dash"),
            showlegend=False,
        ))
    fig.add_trace(go.Scatter3d(
        x=[node_coords[n][0] for n in res["support_nodes"]],
        y=[node_coords[n][2] for n in res["support_nodes"]],
        z=[node_coords[n][1] for n in res["support_nodes"]],
        mode="markers+text", text=res["support_nodes"], textposition="bottom center",
        marker=dict(size=8, color="black", symbol="square"), name="Fixed Anchor",
    ))
    fig.add_trace(go.Scatter3d(
        x=[node_coords[n][0] for n in res["load_nodes"]],
        y=[node_coords[n][2] for n in res["load_nodes"]],
        z=[node_coords[n][1] for n in res["load_nodes"]],
        mode="markers+text", text=res["load_nodes"], textposition="top center",
        marker=dict(size=8, color="orange", symbol="diamond"), name="Pipe Load Point",
    ))
    fig.update_layout(
        height=440, margin=dict(l=0, r=0, t=10, b=0),
        scene=dict(xaxis_title="X Transverse (m)", yaxis_title="Z Pipe Axis (m)", zaxis_title="Y Elev (m)", aspectmode="data"),
    )
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Interactive Member Force Diagrams (Governing ULS)")
    sel_mem = st.selectbox("Select Member for BMD / SFD", list(res["diagrams"].keys()))
    diag = res["diagrams"][sel_mem]
    df_fig = make_subplots(rows=1, cols=2, subplot_titles=(f"Bending Moment ({diag['combo']})", f"Shear & Axial ({diag['combo']})"))
    df_fig.add_trace(go.Scatter(x=diag["x_m"], y=diag["Mz_knm"], mode="lines+markers", name="Major Moment (kN·m)", fill="tozeroy"), row=1, col=1)
    df_fig.add_trace(go.Scatter(x=diag["x_m"], y=diag["My_knm"], mode="lines", name="Minor Moment (kN·m)", line=dict(dash="dash")), row=1, col=1)
    df_fig.add_trace(go.Scatter(x=diag["x_m"], y=diag["Vy_kn"], mode="lines+markers", name="Major Shear (kN)", fill="tozeroy"), row=1, col=2)
    df_fig.add_trace(go.Scatter(x=diag["x_m"], y=diag["N_kn"], mode="lines", name="Axial N (kN)", line=dict(dash="dot")), row=1, col=2)
    df_fig.update_layout(height=320, margin=dict(l=20, r=20, t=35, b=20))
    st.plotly_chart(df_fig, use_container_width=True)

with tab2:
    st.subheader("BS 5950-1:2000 Steel Member, Warping & Torsion Summary")
    st.dataframe(steel_display_df, use_container_width=True, hide_index=True)

    if any(r.get("warping_flag") for r in steel_rows):
        st.info("Open section(s) carrying torsion >= 0.5 kN·m include SCI P385 restrained warping normal stress in Local & Buckling URs. Switch to SHS/RHS/CHS for high-torsion supports.")

    st.subheader("Minimum-Weight Section Auto-Sizer")
    ac1, ac2, ac3 = st.columns(3)
    p_fams = ac1.multiselect("Allowed Post Families", ["UC", "SHS", "CHS", "UB"], default=["UC", "SHS", "CHS"])
    b_fams = ac2.multiselect("Allowed Beam Families", ["UB", "SHS", "RHS", "PFC", "UC"], default=["UB", "SHS", "RHS", "PFC"])
    target_ur = ac3.slider("Target Max Unity Ratio", 0.50, 0.95, 0.85, 0.05)

    if st.button("Run Minimum-Weight Auto-Sizer"):
        st.session_state["last_auto_opt"] = auto_size_support(inp, p_fams, b_fams, grade, target_ur, use_exact_m, weld_leg)
        st.session_state["last_auto_key"] = (inp, tuple(p_fams), tuple(b_fams), grade, target_ur, use_exact_m, weld_leg)

    opt = st.session_state.get("last_auto_opt") if st.session_state.get("last_auto_key") == (inp, tuple(p_fams), tuple(b_fams), grade, target_ur, use_exact_m, weld_leg) else None
    if opt:
        if opt.get("found"):
            st.success(
                f"Recommended: Post = **{opt['post_section']}**, Beam = **{opt['beam_section']}** | "
                f"Max UR = {opt['max_ur']} | Weld UR = {opt['weld_ur']} | Defl = {opt['max_defl_mm']} mm | "
                f"Weight = {opt['steel_weight_kg']} kg (Saves {opt['weight_savings_kg']} kg / {opt['weight_savings_pct']}%)"
            )
            if st.button("Apply Recommended Sections to Model"):
                st.session_state["pending_post_sec"] = opt["post_section"]
                st.session_state["pending_beam_sec"] = opt["beam_section"]
                st.rerun()
        else:
            st.error(opt.get("message", "No passing combination found."))

    st.subheader("BS 5950-1:2000 Section 6.8 Joint Fillet Weld Check")
    st.json({k: v for k, v in joint_weld_res.items() if k != "calc_steps"})

    with st.expander("View Clause-by-Clause Steel & Weld Calculations"):
        for sr in steel_rows:
            st.markdown(f"**{sr['Member']} — {sr['Section']}**")
            for step in sr["calc_steps"]:
                st.code(step, language="text")
        st.markdown("**Joint Fillet Weld**")
        for step in joint_weld_res["calc_steps"]:
            st.code(step, language="text")

with tab3:
    rxn_rows = [{"Node": k, **{rk: round(rv, 2) for rk, rv in v["ULS"].items()}} for k, v in res["reactions"].items()]
    st.subheader("Enveloped ULS support reactions (not concurrent)")
    st.dataframe(pd.DataFrame(rxn_rows), use_container_width=True, hide_index=True)
    with st.expander("Signed concurrent support reactions"):
        st.dataframe(pd.DataFrame([{"Node":n,"Class":kind,"Combination":c,**v}
            for n,p in res["reactions"].items() for kind in ("ULS","SLS")
            for c,v in p[kind+"_combos"].items()]),hide_index=True)
    with st.expander("Signed member cut actions in section axes (ULS)"):
        st.dataframe(pd.DataFrame([{"Member":n,"Combination":c,"Station (m)":a["x_m"],**a["section"]}
            for n,m in res["members"].items() for c,v in m["combo_forces"].items()
            for a in v["signed_station_actions"]]),hide_index=True)

    c_bp, c_ft = st.columns(2)
    with c_bp:
        st.subheader(f"Baseplate, Bolts & Lug ({gov_node} · {bp_res['Orientation']})")
        st.json({k: v for k, v in bp_res.items() if k not in {"calc_steps", "weld_detail"}})
        with st.expander("Baseplate Calculation Steps"):
            for step in bp_res["calc_steps"]:
                st.code(step, language="text")
    with c_ft:
        st.subheader("BS 8110-1:1997 Footing, GWT & Pedestal")
        if footing_res:
            st.json({k: v for k, v in footing_res.items() if k not in {"calc_steps", "pedestal_detail"}})
            with st.expander("Foundation & Pedestal Calculation Steps"):
                for step in footing_res["calc_steps"]:
                    st.code(step, language="text")
        else:
            st.info(f"{sup_type} transfers reactions directly to overhead/existing structure via anchors or welds.")

with tab4:
    st.subheader("Batch Multi-Support CSV Runner")
    st.caption("For Goalpost Combined Strip, supply combined_overhang_m. L_pad_m is isolated pad length; blank overhang leaves strip resistance unassessed without blocking frame results.")
    sample_path = Path(__file__).resolve().parent / "data" / "sample_batch_supports.csv"
    if sample_path.exists():
        st.download_button(
            "Download Sample Batch CSV Template",
            data=sample_path.read_text(encoding="utf-8"),
            file_name="sample_batch_supports.csv",
            mime="text/csv",
        )
    uploaded = st.file_uploader("Upload Pipe Support Schedule CSV", type=["csv"])
    if uploaded is not None:
        in_df = pd.read_csv(uploaded)
        st.dataframe(in_df, use_container_width=True, hide_index=True)
        if st.button("Run Batch 3D Design"):
            out_df = run_batch_design(in_df)
            st.dataframe(out_df, use_container_width=True, hide_index=True)
            st.download_button(
                "Download Batch Results CSV",
                data=out_df.to_csv(index=False),
                file_name="batch_pipe_support_results.csv",
                mime="text/csv",
            )

with tab5:
    st.subheader("Export Engineering Calculation Sheet & STAAD.Pro QA Matrix")
    project_meta = {
        "Project": project_name,
        "Document No.": doc_no,
        "Support Tag": sup_tag,
        "Typology": f"{sup_type}{' (Pinned Knee Braced)' if use_brace else ''}",
        "Geometry (H x W)": f"{H:.2f} m x {W:.2f} m ({load_mode})",
        "Post / Beam Sections": f"{post_sec} / {beam_sec} ({grade}, rot90={rot_post}) — Est. {steel_wt_kg:.1f} kg",
        "Total Operating Loads (Fy/Fz/Fx)": f"{fy_v:.1f} / {fz_f:.1f} / {fx_l:.1f} kN",
        "Total Hydrotest / Seismic": f"Fy_H={fy_h:.1f} kN | Fx_E={fx_e:.1f} kN",
        "Max SLS Deflection": f"{res['max_defl_mm']:.2f} mm (Limit {res['defl_limit_mm']:.1f} mm)",
    }
    html_rep = generate_html_report(
        project_meta, steel_rows, rxn_rows, joint_weld_res, bp_res, footing_res, res["geom_members"], res["diagrams"]
    )
    pdf_rep = generate_pdf_report(
        project_meta, steel_rows, rxn_rows, joint_weld_res, bp_res, footing_res, res["geom_members"], res["diagrams"]
    )
    d1, d2, d3 = st.columns(3)
    d1.download_button("Download HTML Calculation Sheet", data=html_rep, file_name=f"{sup_tag}_calc_sheet.html", mime="text/html")
    if pdf_rep:
        d2.download_button("Download PDF Calculation Sheet", data=pdf_rep, file_name=f"{sup_tag}_calc_sheet.pdf", mime="application/pdf")
    qa_path = Path(__file__).resolve().parent / "docs" / "STAAD_VERIFICATION_MATRIX.csv"
    if qa_path.exists():
        d3.download_button("Download 10-Case STAAD QA Matrix", data=qa_path.read_text(encoding="utf-8"), file_name="STAAD_VERIFICATION_MATRIX.csv", mime="text/csv")

with st.expander("Historical empirical worksheet reference — separate from BS design"):
    st.caption("Supply explicit historic loads, dimensions, section inertia and capacity data. This reference never changes PyNite or BS design decisions.")
    legacy_input=st.text_area("LegacyInput JSON",placeholder='{"support_type":"Cantilever", "span_m":1, ...}')
    if st.button("Evaluate historical reference"):
        try:
            import json
            from core.empirical_reference import from_dict,evaluate_legacy_reference
            legacy_result=evaluate_legacy_reference(from_dict(json.loads(legacy_input)))
            st.dataframe(legacy_result["checks"])
            st.json(legacy_result)
        except (TypeError,ValueError,KeyError) as ex:
            st.warning(str(ex))
