from __future__ import annotations

from dataclasses import dataclass
import math
from core.analysis_settings import AnalysisSettings, physical_span_metadata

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
    eccentricity_y_m: float = 0.0
    eccentricity_z_m: float = 0.0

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
    analysis: AnalysisSettings = AnalysisSettings()

def build_frame_topology(inp: SupportInput) -> dict:
    """Pure-Python parametric topology builder with exact physical buckling lengths per member."""
    H = inp.height_m
    W = inp.width_m
    r = inp.load_offset_ratio
    if not all(math.isfinite(v) for v in (inp.height_m, inp.width_m, r)) or inp.height_m <= 0 or inp.width_m <= 0 or not 0 <= r <= 1:
        raise ValueError("Invalid support dimensions or offset")

    nodes: dict[str, tuple[float, float, float]] = {}
    members: dict[str, dict] = {}
    support_nodes: list[str] = []
    applied_loads: list[tuple[str, PipeLoad]] = []

    def get_or_add_node(x: float, y: float, z: float, preferred_name: str) -> str:
        for existing, (ex, ey, ez) in nodes.items():
            if math.dist((ex, ey, ez), (x, y, z)) <= 1e-9:
                return existing
        name = preferred_name
        idx = 1
        while name in nodes:
            name = f"{preferred_name}_{idx}"
            idx += 1
        nodes[name] = (x, y, z)
        return name

    if inp.pipe_loads is not None:
        pipes = list(inp.pipe_loads)
        if not pipes: raise ValueError("Explicit multi-pipe schedule is empty")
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

    for pipe in pipes:
        if not all(
            math.isfinite(v)
            for v in (
                pipe.offset_ratio, pipe.fy_vertical_kn, pipe.fz_friction_kn,
                pipe.fx_lateral_kn, pipe.fy_hydrotest_kn, pipe.fx_seismic_kn,
                pipe.eccentricity_y_m, pipe.eccentricity_z_m,
            )
        ) or not 0 <= pipe.offset_ratio <= 1:
            raise ValueError(f"Non-finite or invalid pipe load: {pipe.label}")
    d_br = 0.0
    if inp.use_knee_brace and inp.support_type != "Cantilever":
        max_w = W / 2 if inp.support_type in {"T-Post", "Goalpost", "Inverted Goalpost"} else W
        d_br = inp.brace_offset_m
        if not math.isfinite(d_br) or not 0 < d_br < min(H, max_w):
            raise ValueError("Brace leg offset must be positive and fit inside post and beam/arm; no geometry clamp is applied.")

    def add_segmented_beam(x_points: list[float], y_beam: float, prefix: str, is_cant: bool, Le_inplane: float, Le_outofplane: float, L_ltb: float) -> None:
        uniq_x = []
        for xv in sorted(x_points):
            if not uniq_x or abs(xv - uniq_x[-1]) > 1e-9:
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
            if not uniq_y or abs(yv - uniq_y[-1]) > 1e-9:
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
            px = -W / 2.0 + p.offset_ratio * W
            beam_xs.append(px)
            pn = get_or_add_node(px, H, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))

        add_segmented_post(0.0, post_ys, "Post", "post", 2.0 * H, 2.0 * H, True)
        add_segmented_beam(beam_xs, H, "Arm", True, W, W, W)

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
            px = p.offset_ratio * W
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
            px = p.offset_ratio * W
            beam_xs.append(px)
            pn = get_or_add_node(px, H, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))

        post_in = 1.2 * H
        post_out = 2.0 * H
        beam_in = W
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
            px = p.offset_ratio * W
            beam_xs.append(px)
            pn = get_or_add_node(px, 0.0, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))

        post_in = 1.2 * H
        post_out = 2.0 * H
        beam_in = W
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
            px = p.offset_ratio * W
            beam_xs.append(px)
            pn = get_or_add_node(px, H, 0.0, f"N_{p.label.replace(' ', '_')}")
            applied_loads.append((pn, p))

        add_segmented_post(0.0, post_ys, "Post", "post", 2.0 * H, 2.0 * H, True)
        add_segmented_beam(beam_xs, H, "Arm", True, 2.0 * W, 2.0 * W, 2.0 * W)

        if d_br > 0.0:
            members["Brace_1"] = make_brace(
                get_or_add_node(0.0, H - d_br, 0.0, "N_BR_P"),
                get_or_add_node(d_br, H, 0.0, "N_BR_B"),
            )
    else:
        raise ValueError(f"Unsupported support typology: {inp.support_type}")

    from core.member_orientation import connection_metadata
    _, portal_joints = connection_metadata(inp, nodes, members)
    for m in members.values():
        if m.get("section_rotation_deg",0) % 180 != 0:
            le=max(m["Le_x_m"],m["Le_y_m"],m["L_ltb_m"]);m.update(Le_x_m=le,Le_y_m=le,L_ltb_m=le)
    physical_span_metadata(inp, nodes, members)

    joints_meta: list[dict] = []
    if inp.support_type in {"T-Post", "L-Type"}:
        nx, ny, _ = nodes["N_TOP"]
        joints_meta.append({"node": "N_TOP", "x": nx, "y": ny, "connection_kind": "welded_moment", "restraint": "rigid", "spec": "All-around CFW"})
    elif inp.support_type in {"Goalpost", "Inverted Goalpost"}:
        left_n = "N_T1" if inp.support_type == "Goalpost" else "N_B1"
        right_n = "N_T2" if inp.support_type == "Goalpost" else "N_B2"
        for side, jnode in (("left", left_n), ("right", right_n)):
            mode = portal_joints.get(side, "rigid")
            jx, jy, _ = nodes[jnode]
            if mode == "rigid":
                joints_meta.append({"node": jnode, "x": jx, "y": jy, "connection_kind": "welded_moment", "restraint": "rigid", "spec": "Rigid CFW"})
            else:
                joints_meta.append({"node": jnode, "x": jx, "y": jy, "connection_kind": "bolted_pinned_cleat", "restraint": mode, "spec": f"Pin ({mode})"})

    for m_name, meta in members.items():
        if meta["role"] == "brace":
            for end_key in ("ni", "nj"):
                bn = meta[end_key]
                bx, by, _ = nodes[bn]
                joints_meta.append({"node": bn, "x": bx, "y": by, "connection_kind": "pinned_gusset", "restraint": "pinned", "spec": f"{m_name} gusset"})

    return {
        "nodes": nodes,
        "members": members,
        "support_nodes": support_nodes,
        "applied_loads": applied_loads,
        "joints": joints_meta,
        "defl_ref_m": defl_ref_m,
        "anchor_orientation": get_anchor_orientation(inp.support_type),
    }

