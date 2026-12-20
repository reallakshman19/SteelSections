from __future__ import annotations

from dataclasses import dataclass
import math
from core.bs_sections import BS_SECTIONS, BSSection

SUPPORT_TYPES = [
    "T-Post",
    "Cantilever",
    "Goalpost",
    "Inverted Goalpost",
    "L-Type",
]


def get_anchor_orientation(support_type: str) -> str:
    """Return physical anchor orientation for baseplate & bolt mapping."""
    if support_type == "Inverted Goalpost":
        return "overhead_hanger"
    if support_type == "Cantilever":
        return "wall_bracket"
    return "floor_post"


@dataclass(frozen=True)
class PipeLoad:
    """Single pipe point load acting along the horizontal support beam/arm."""
    label: str
    offset_ratio: float
    fy_vertical_kn: float
    fz_friction_kn: float = 0.0
    fx_lateral_kn: float = 0.0
    fy_hydrotest_kn: float = 0.0
    fx_seismic_kn: float = 0.0


@dataclass(frozen=True)
class SupportInput:
    support_type: str
    height_m: float
    width_m: float
    post_section: str
    beam_section: str
    fy_vertical_kn: float
    fz_friction_kn: float
    fx_lateral_kn: float
    fy_hydrotest_kn: float = 0.0
    fx_seismic_kn: float = 0.0
    load_offset_ratio: float = 0.5
    tpost_eccentric: bool = False
    rotate_post_90: bool = False
    use_knee_brace: bool = False
    brace_offset_m: float = 0.45
    brace_section: str = "EA 75x75x8"
    pipe_loads: tuple[PipeLoad, ...] | list[PipeLoad] | None = None
    include_self_weight: bool = True


def build_frame_topology(inp: SupportInput) -> dict:
    """Pure-Python parametric topology builder with exact physical buckling lengths per member."""
    H = max(inp.height_m, 0.2)
    W = max(inp.width_m, 0.2)
    r = min(max(inp.load_offset_ratio, 0.1), 1.0)

    nodes: dict[str, tuple[float, float, float]] = {}
    members: dict[str, dict] = {}
    support_nodes: list[str] = []
    applied_loads: list[tuple[str, PipeLoad]] = []

    def get_or_add_node(x: float, y: float, z: float, preferred_name: str) -> str:
        for existing, (ex, ey, ez) in nodes.items():
            if abs(ex - x) < 1e-3 and abs(ey - y) < 1e-3 and abs(ez - z) < 1e-3:
                return existing
        name = preferred_name
        idx = 1
        while name in nodes:
            name = f"{preferred_name}_{idx}"
            idx += 1
        nodes[name] = (round(x, 5), round(y, 5), round(z, 5))
        return name

    if inp.pipe_loads:
        pipes = list(inp.pipe_loads)
    elif inp.support_type == "T-Post":
        if inp.tpost_eccentric:
            pipes = [
                PipeLoad("Pipe_R", 1.0, inp.fy_vertical_kn, inp.fz_friction_kn, inp.fx_lateral_kn, inp.fy_hydrotest_kn, inp.fx_seismic_kn)
            ]
        else:
            pipes = [
                PipeLoad("Pipe_L", 0.0, inp.fy_vertical_kn / 2.0, inp.fz_friction_kn / 2.0, inp.fx_lateral_kn / 2.0, inp.fy_hydrotest_kn / 2.0, inp.fx_seismic_kn / 2.0),
                PipeLoad("Pipe_R", 1.0, inp.fy_vertical_kn / 2.0, inp.fz_friction_kn / 2.0, inp.fx_lateral_kn / 2.0, inp.fy_hydrotest_kn / 2.0, inp.fx_seismic_kn / 2.0),
            ]
    else:
        pipes = [
            PipeLoad("Pipe_1", r, inp.fy_vertical_kn, inp.fz_friction_kn, inp.fx_lateral_kn, inp.fy_hydrotest_kn, inp.fx_seismic_kn)
        ]

    d_br = 0.0
    if inp.use_knee_brace and inp.support_type != "Cantilever":
        max_w = (W / 2.0) * 0.45 if inp.support_type == "T-Post" else W * 0.35
        d_br = max(min(inp.brace_offset_m, 0.40 * H, max_w), 0.15)

    def add_segmented_beam(x_points: list[float], y_beam: float, prefix: str, is_cant: bool, Le_inplane: float, Le_outofplane: float, L_ltb: float) -> None:
        uniq_x = []
        for xv in sorted(x_points):
            if not uniq_x or abs(xv - uniq_x[-1]) > 1e-3:
                uniq_x.append(xv)
        node_chain = [get_or_add_node(xv, y_beam, 0.0, f"N_{prefix}_{i}") for i, xv in enumerate(uniq_x)]
        for i in range(len(node_chain) - 1):
            m_name = f"{prefix}_{i+1}"
            members[m_name] = {
                "ni": node_chain[i],
                "nj": node_chain[i + 1],
                "role": "beam",
                "section": inp.beam_section,
                "le_factor": 1.0,
                "Le_x_m": Le_inplane,
                "Le_y_m": Le_outofplane,
                "L_ltb_m": L_ltb,
                "is_cantilever": is_cant,
                "rotated_90": False,
            }

    def add_segmented_post(x_post: float, y_points: list[float], prefix: str, role: str, Le_inplane: float, Le_outofplane: float, is_cant: bool) -> None:
        uniq_y = []
        for yv in sorted(y_points):
            if not uniq_y or abs(yv - uniq_y[-1]) > 1e-3:
                uniq_y.append(yv)
        node_chain = [get_or_add_node(x_post, yv, 0.0, f"N_{prefix}_{i}") for i, yv in enumerate(uniq_y)]
        le_x_sec = Le_outofplane if inp.rotate_post_90 else Le_inplane
        le_y_sec = Le_inplane if inp.rotate_post_90 else Le_outofplane
        for i in range(len(node_chain) - 1):
            m_name = f"{prefix}_{i+1}"
            members[m_name] = {
                "ni": node_chain[i],
                "nj": node_chain[i + 1],
                "role": role,
                "section": inp.post_section,
                "le_factor": 1.0,
                "Le_x_m": le_x_sec,
                "Le_y_m": le_y_sec,
                "L_ltb_m": le_y_sec,
                "is_cantilever": is_cant,
                "rotated_90": inp.rotate_post_90,
            }

    def make_brace(ni: str, nj: str) -> dict:
        x1, y1, z1 = nodes[ni]
        x2, y2, z2 = nodes[nj]
        L_br = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2)
        return {
            "ni": ni,
            "nj": nj,
            "role": "brace",
            "section": inp.brace_section,
            "le_factor": 1.0,
            "Le_x_m": 1.0 * L_br,
            "Le_y_m": 1.0 * L_br,
            "L_ltb_m": 1.0 * L_br,
            "is_cantilever": False,
            "rotated_90": False,
            "pinned": True,
        }

    defl_ref_m = W

    if inp.support_type == "T-Post":
        n_base = get_or_add_node(0.0, 0.0, 0.0, "N_BASE")
        get_or_add_node(0.0, H, 0.0, "N_TOP")
        get_or_add_node(-W / 2.0, H, 0.0, "N_L")
        get_or_add_node(W / 2.0, H, 0.0, "N_R")
        support_nodes = [n_base]
        defl_ref_m = max(H, W / 2.0)

        post_ys = [0.0, H]
        beam_xs = [-W / 2.0, 0.0, W / 2.0]
        if d_br > 0.0:
            post_ys.append(H - d_br)
            beam_xs.extend([-d_br, d_br])

        for p in pipes:
            px = -W / 2.0 + min(max(p.offset_ratio, 0.0), 1.0) * W
            beam_xs.append(px)
            pn = get_or_add_node(px, H, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))

        arm_span = max(W / 2.0 - d_br, 0.2)
        add_segmented_post(0.0, post_ys, "Post", "post", 2.0 * H, 2.0 * H, True)
        add_segmented_beam(beam_xs, H, "Arm", True, arm_span, W / 2.0, 1.0 * (W / 2.0))

        if d_br > 0.0:
            nb_p = get_or_add_node(0.0, H - d_br, 0.0, "N_BR_P")
            nb_l = get_or_add_node(-d_br, H, 0.0, "N_BR_L")
            nb_r = get_or_add_node(d_br, H, 0.0, "N_BR_R")
            members["Brace_L"] = make_brace(nb_p, nb_l)
            members["Brace_R"] = make_brace(nb_p, nb_r)

    elif inp.support_type == "Cantilever":
        n_wall = get_or_add_node(0.0, 0.0, 0.0, "N_WALL")
        get_or_add_node(W, 0.0, 0.0, "N_TIP")
        support_nodes = [n_wall]
        defl_ref_m = W
        beam_xs = [0.0, W]
        for p in pipes:
            px = min(max(p.offset_ratio, 0.05), 1.0) * W
            beam_xs.append(px)
            pn = get_or_add_node(px, 0.0, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))
        add_segmented_beam(beam_xs, 0.0, "Arm", True, 2.0 * W, 2.0 * W, 1.0 * W)

    elif inp.support_type == "Goalpost":
        n_b1 = get_or_add_node(0.0, 0.0, 0.0, "N_B1")
        n_b2 = get_or_add_node(W, 0.0, 0.0, "N_B2")
        get_or_add_node(0.0, H, 0.0, "N_T1")
        get_or_add_node(W, H, 0.0, "N_T2")
        support_nodes = [n_b1, n_b2]
        defl_ref_m = max(W, H)

        post_ys = [0.0, H]
        beam_xs = [0.0, W]
        if d_br > 0.0:
            post_ys.append(H - d_br)
            beam_xs.extend([d_br, W - d_br])

        for p in pipes:
            px = min(max(p.offset_ratio, 0.05), 0.95) * W
            beam_xs.append(px)
            pn = get_or_add_node(px, H, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))

        post_in = 1.2 * (H - d_br) if d_br > 0.0 else 1.2 * H
        post_out = 2.0 * H
        beam_in = max(W - 2.0 * d_br, 0.2)
        add_segmented_post(0.0, post_ys, "Post_L", "post", post_in, post_out, False)
        add_segmented_post(W, post_ys, "Post_R", "post", post_in, post_out, False)
        add_segmented_beam(beam_xs, H, "Beam", False, beam_in, W, W)

        if d_br > 0.0:
            members["Brace_L"] = make_brace(
                get_or_add_node(0.0, H - d_br, 0.0, "N_BRL_P"),
                get_or_add_node(d_br, H, 0.0, "N_BRL_B"),
            )
            members["Brace_R"] = make_brace(
                get_or_add_node(W, H - d_br, 0.0, "N_BRR_P"),
                get_or_add_node(W - d_br, H, 0.0, "N_BRR_B"),
            )

    elif inp.support_type == "Inverted Goalpost":
        n_h1 = get_or_add_node(0.0, H, 0.0, "N_H1")
        n_h2 = get_or_add_node(W, H, 0.0, "N_H2")
        get_or_add_node(0.0, 0.0, 0.0, "N_B1")
        get_or_add_node(W, 0.0, 0.0, "N_B2")
        support_nodes = [n_h1, n_h2]
        defl_ref_m = max(W, H)

        post_ys = [0.0, H]
        beam_xs = [0.0, W]
        if d_br > 0.0:
            post_ys.append(d_br)
            beam_xs.extend([d_br, W - d_br])

        for p in pipes:
            px = min(max(p.offset_ratio, 0.05), 0.95) * W
            beam_xs.append(px)
            pn = get_or_add_node(px, 0.0, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))

        post_in = 1.2 * (H - d_br) if d_br > 0.0 else 1.2 * H
        post_out = 2.0 * H
        beam_in = max(W - 2.0 * d_br, 0.2)
        add_segmented_post(0.0, post_ys, "Hanger_L", "hanger", post_in, post_out, False)
        add_segmented_post(W, post_ys, "Hanger_R", "hanger", post_in, post_out, False)
        add_segmented_beam(beam_xs, 0.0, "Beam", False, beam_in, W, W)

        if d_br > 0.0:
            members["Brace_L"] = make_brace(
                get_or_add_node(0.0, d_br, 0.0, "N_BRL_H"),
                get_or_add_node(d_br, 0.0, 0.0, "N_BRL_B"),
            )
            members["Brace_R"] = make_brace(
                get_or_add_node(W, d_br, 0.0, "N_BRR_H"),
                get_or_add_node(W - d_br, 0.0, 0.0, "N_BRR_B"),
            )

    elif inp.support_type == "L-Type":
        n_base = get_or_add_node(0.0, 0.0, 0.0, "N_BASE")
        get_or_add_node(0.0, H, 0.0, "N_TOP")
        get_or_add_node(W, H, 0.0, "N_TIP")
        support_nodes = [n_base]
        defl_ref_m = max(H, W)

        post_ys = [0.0, H]
        beam_xs = [0.0, W]
        if d_br > 0.0:
            post_ys.append(H - d_br)
            beam_xs.append(d_br)

        for p in pipes:
            px = min(max(p.offset_ratio, 0.05), 1.0) * W
            beam_xs.append(px)
            pn = get_or_add_node(px, H, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))

        arm_in = max(W - d_br, 0.2)
        add_segmented_post(0.0, post_ys, "Post", "post", 2.0 * H, 2.0 * H, True)
        add_segmented_beam(beam_xs, H, "Arm", True, arm_in, W, W)

        if d_br > 0.0:
            members["Brace_1"] = make_brace(
                get_or_add_node(0.0, H - d_br, 0.0, "N_BR_P"),
                get_or_add_node(d_br, H, 0.0, "N_BR_B"),
            )
    else:
        raise ValueError(f"Unsupported support typology: {inp.support_type}")

    return {
        "nodes": nodes,
        "members": members,
        "support_nodes": support_nodes,
        "applied_loads": applied_loads,
        "defl_ref_m": defl_ref_m,
        "anchor_orientation": get_anchor_orientation(inp.support_type),
    }


def _apply_explicit_self_weight(model, member_meta: dict[str, dict], sections: dict[str, BSSection]) -> None:
    """Apply exact catalog self-weight in global -FY using BS 4-1 mass_kg_m."""
    for m_name, meta in member_meta.items():
        m = model.members[m_name]
        sec = sections[meta["section"]]
        w_kn_m = sec.mass_kg_m * 9.81 / 1000.0
        ni, nj = m.i_node, m.j_node
        is_horiz = abs(ni.Y - nj.Y) < 1e-6
        if is_horiz:
            for lc in ("D", "H"):
                model.add_member_dist_load(m_name, "FY", -w_kn_m, -w_kn_m, case=lc)
        else:
            half_wt = 0.5 * w_kn_m * m.L()
            for lc in ("D", "H"):
                model.add_node_load(ni.name, "FY", -half_wt, case=lc)
                model.add_node_load(nj.name, "FY", -half_wt, case=lc)


def build_and_solve(inp: SupportInput, sections: dict[str, BSSection] | None = None) -> dict:
    """Build parametric 3D frame in PyNite, solve linear static combos, and return cache-friendly results."""
    from Pynite import FEModel3D

    sec_db = sections or BS_SECTIONS
    topo = build_frame_topology(inp)
    model = FEModel3D()

    E = 205e6
    nu = 0.30
    G = E / (2.0 * (1.0 + nu))
    model.add_material("Steel", E=E, G=G, nu=nu, rho=77.0)

    p_sec = sec_db[inp.post_section]
    b_sec = sec_db[inp.beam_section]
    post_key = f"{inp.post_section}__post"
    beam_key = f"{inp.beam_section}__beam"
    brace_key = f"{inp.brace_section}__brace"

    if inp.rotate_post_90:
        model.add_section(post_key, A=p_sec.A, Iy=p_sec.Ixx, Iz=p_sec.Iyy, J=p_sec.J)
    else:
        model.add_section(post_key, A=p_sec.A, Iy=p_sec.Iyy, Iz=p_sec.Ixx, J=p_sec.J)
    model.add_section(beam_key, A=b_sec.A, Iy=b_sec.Iyy, Iz=b_sec.Ixx, J=b_sec.J)

    if inp.use_knee_brace and inp.brace_section in sec_db:
        br_sec = sec_db[inp.brace_section]
        model.add_section(brace_key, A=br_sec.A, Iy=br_sec.Iyy, Iz=br_sec.Ixx, J=br_sec.J)

    for n_name, (nx, ny, nz) in topo["nodes"].items():
        model.add_node(n_name, nx, ny, nz)

    member_meta = topo["members"]
    for m_name, meta in member_meta.items():
        if meta["role"] in {"post", "hanger"}:
            s_key = post_key
        elif meta["role"] == "brace":
            s_key = brace_key
        else:
            s_key = beam_key
        model.add_member(m_name, meta["ni"], meta["nj"], "Steel", s_key)
        if meta.get("pinned"):
            model.def_releases(m_name, Ryi=True, Rzi=True, Ryj=True, Rzj=True)

    for sn in topo["support_nodes"]:
        model.def_support(sn, True, True, True, True, True, True)

    has_hydro = False
    has_seismic = False
    load_nodes = []
    for ln, pl in topo["applied_loads"]:
        if ln not in load_nodes:
            load_nodes.append(ln)
        model.add_node_load(ln, "FY", -pl.fy_vertical_kn, case="D")
        model.add_node_load(ln, "FZ", pl.fz_friction_kn, case="T")
        model.add_node_load(ln, "FX", pl.fx_lateral_kn, case="W")
        if pl.fy_hydrotest_kn > 0.0:
            has_hydro = True
            model.add_node_load(ln, "FY", -pl.fy_hydrotest_kn, case="H")
        if pl.fx_seismic_kn > 0.0:
            has_seismic = True
            model.add_node_load(ln, "FX", pl.fx_seismic_kn, case="E")
            model.add_node_load(ln, "FZ", 0.3 * pl.fx_seismic_kn, case="E")

    if inp.include_self_weight:
        _apply_explicit_self_weight(model, member_meta, sec_db)

    uls_combos = {
        "ULS1: 1.4D + 1.2T": {"D": 1.4, "T": 1.2},
        "ULS2: 1.2D + 1.2T + 1.2W": {"D": 1.2, "T": 1.2, "W": 1.2},
        "ULS3: 1.0D + 1.4W": {"D": 1.0, "W": 1.4},
    }
    sls_combos = {
        "SLS1: 1.0D + 1.0T + 1.0W": {"D": 1.0, "T": 1.0, "W": 1.0},
    }
    if has_hydro:
        uls_combos["ULS4: 1.2H + 1.0W (Hydro)"] = {"H": 1.2, "W": 1.0}
        sls_combos["SLS2: 1.0H (Hydro)"] = {"H": 1.0}
    if has_seismic:
        uls_combos["ULS5: 1.2D + 1.0T + 1.0E (Seismic)"] = {"D": 1.2, "T": 1.0, "E": 1.0}
        sls_combos["SLS3: 1.0D + 0.7E"] = {"D": 1.0, "E": 0.7}

    for name, factors in {**uls_combos, **sls_combos}.items():
        model.add_load_combo(name, factors)

    model.analyze_linear(log=False)

    member_results: dict[str, dict] = {}
    diagrams: dict[str, dict] = {}

    for m_name, meta in member_meta.items():
        m = model.members[m_name]
        L_m = m.L()
        rot90 = bool(meta.get("rotated_90", False))
        maj_axis = "My" if rot90 else "Mz"

        combo_forces: dict[str, dict] = {}
        env = {
            "L_m": L_m,
            "Mx_knm": 0.0,
            "My_knm": 0.0,
            "Vy_kn": 0.0,
            "Vz_kn": 0.0,
            "F_comp_kn": 0.0,
            "F_tens_kn": 0.0,
            "T_knm": 0.0,
            "gov_combo": list(uls_combos.keys())[0],
            **meta,
        }
        gov_metric = -1.0

        for cname in uls_combos:
            m_z = max(abs(m.max_moment("Mz", cname)), abs(m.min_moment("Mz", cname)))
            m_y = max(abs(m.max_moment("My", cname)), abs(m.min_moment("My", cname)))
            v_y = max(abs(m.max_shear("Fy", cname)), abs(m.min_shear("Fy", cname)))
            v_z = max(abs(m.max_shear("Fz", cname)), abs(m.min_shear("Fz", cname)))

            mx_sec, my_sec = (m_y, m_z) if rot90 else (m_z, m_y)
            vy_sec, vz_sec = (v_z, v_y) if rot90 else (v_y, v_z)

            ax_max = m.max_axial(cname)
            ax_min = m.min_axial(cname)
            f_comp = max(0.0, ax_max)
            f_tens = max(0.0, -ax_min)
            torq = max(abs(m.max_torque(cname)), abs(m.min_torque(cname)))

            c_rec = {
                "Mx_knm": mx_sec,
                "My_knm": my_sec,
                "Vy_kn": vy_sec,
                "Vz_kn": vz_sec,
                "F_comp_kn": f_comp,
                "F_tens_kn": f_tens,
                "T_knm": torq,
                "m_start": m.moment(maj_axis, 0.0, cname),
                "m_q2": m.moment(maj_axis, 0.25 * L_m, cname),
                "m_q3": m.moment(maj_axis, 0.50 * L_m, cname),
                "m_q4": m.moment(maj_axis, 0.75 * L_m, cname),
                "m_end": m.moment(maj_axis, L_m, cname),
            }
            combo_forces[cname] = c_rec

            metric = mx_sec + 1.5 * my_sec + 0.1 * (f_comp + f_tens) + 2.0 * torq
            if metric > gov_metric:
                gov_metric = metric
                env["gov_combo"] = cname

            env["Mx_knm"] = max(env["Mx_knm"], mx_sec)
            env["My_knm"] = max(env["My_knm"], my_sec)
            env["Vy_kn"] = max(env["Vy_kn"], vy_sec)
            env["Vz_kn"] = max(env["Vz_kn"], vz_sec)
            env["F_comp_kn"] = max(env["F_comp_kn"], f_comp)
            env["F_tens_kn"] = max(env["F_tens_kn"], f_tens)
            env["T_knm"] = max(env["T_knm"], torq)

        gc = env["gov_combo"]
        env.update({
            "m_start": combo_forces[gc]["m_start"],
            "m_q2": combo_forces[gc]["m_q2"],
            "m_q3": combo_forces[gc]["m_q3"],
            "m_q4": combo_forces[gc]["m_q4"],
            "m_end": combo_forces[gc]["m_end"],
            "combo_forces": combo_forces,
        })
        member_results[m_name] = env

        xs = [L_m * i / 10.0 for i in range(11)]
        diagrams[m_name] = {
            "combo": gc,
            "x_m": xs,
            "Mz_knm": [m.moment(maj_axis, x, gc) for x in xs],
            "My_knm": [m.moment("Mz" if rot90 else "My", x, gc) for x in xs],
            "Vy_kn": [m.shear("Fz" if rot90 else "Fy", x, gc) for x in xs],
            "N_kn": [m.axial(x, gc) for x in xs],
        }

    sls_primary = "SLS1: 1.0D + 1.0T + 1.0W"
    reactions: dict[str, dict] = {}
    for sn in topo["support_nodes"]:
        node = model.nodes[sn]
        sls_map = {
            c: {
                "Fy_kn": node.RxnFY[c],
                "Fx_kn": node.RxnFX[c],
                "Fz_kn": node.RxnFZ[c],
                "Mx_knm": node.RxnMX[c],
                "My_knm": node.RxnMY[c],
                "Mz_knm": node.RxnMZ[c],
            }
            for c in sls_combos
        }
        uls_map = {
            c: {
                "Fy_kn": node.RxnFY[c],
                "Fx_kn": node.RxnFX[c],
                "Fz_kn": node.RxnFZ[c],
                "Mx_knm": node.RxnMX[c],
                "My_knm": node.RxnMY[c],
                "Mz_knm": node.RxnMZ[c],
            }
            for c in uls_combos
        }
        sls_env = {k: max((sls_map[c][k] for c in sls_combos), key=abs) for k in ("Fy_kn", "Fx_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm")}
        uls_env = {k: max((uls_map[c][k] for c in uls_combos), key=abs) for k in ("Fy_kn", "Fx_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm")}
        reactions[sn] = {"SLS": sls_env, "ULS": uls_env, "SLS_combos": sls_map, "ULS_combos": uls_map}

    max_defl_mm = 0.0
    for c in sls_combos:
        for n in model.nodes.values():
            d_tot = math.sqrt(n.DX[c] ** 2 + n.DY[c] ** 2 + n.DZ[c] ** 2) * 1000.0
            max_defl_mm = max(max_defl_mm, d_tot)

    defl_limit_mm = (topo["defl_ref_m"] * 1000.0) / (
        150.0 if inp.support_type in {"T-Post", "Cantilever", "L-Type"} else 200.0
    )

    node_coords = {n_name: (n.X, n.Y, n.Z) for n_name, n in model.nodes.items()}
    node_disp_sls = {
        n_name: (n.DX[sls_primary], n.DY[sls_primary], n.DZ[sls_primary])
        for n_name, n in model.nodes.items()
    }

    geom_members = [
        {
            "name": m_name,
            "ni": meta["ni"],
            "nj": meta["nj"],
            "xi": model.members[m_name].i_node.X,
            "yi": model.members[m_name].i_node.Y,
            "zi": model.members[m_name].i_node.Z,
            "xj": model.members[m_name].j_node.X,
            "yj": model.members[m_name].j_node.Y,
            "zj": model.members[m_name].j_node.Z,
            "section": meta["section"],
            "role": meta["role"],
        }
        for m_name, meta in member_meta.items()
    ]

    return {
        "anchor_orientation": topo["anchor_orientation"],
        "support_nodes": topo["support_nodes"],
        "load_nodes": load_nodes,
        "node_coords": node_coords,
        "node_disp_sls": node_disp_sls,
        "members": member_results,
        "diagrams": diagrams,
        "geom_members": geom_members,
        "reactions": reactions,
        "sls_combo": sls_primary,
        "uls_combos": list(uls_combos.keys()),
        "max_defl_mm": max_defl_mm,
        "defl_limit_mm": defl_limit_mm,
        "defl_ok": max_defl_mm <= defl_limit_mm,
    }
