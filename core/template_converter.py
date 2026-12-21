"""Deterministic lossless conversion from parametric SupportInput templates to workbench-v2."""
from __future__ import annotations

from dataclasses import asdict
import math
from typing import Any

from core.analysis_settings import load_combinations
from core.bs_sections import BS_SECTIONS, BSSection
from core.frame_stability import elastic_stability
from core.frame_topology import SupportInput, build_frame_topology
from core.ltb_solver import span_checks
from core.member_deflection import frame_peak_translation
from core.signed_actions import global_reaction, reaction_envelope, signed_station_actions
from core.workbench_schema import (
    ArrayDef,
    ArrayInstance,
    FoundationSpec,
    GridSpec,
    InterfaceLoad,
    JointPort,
    PhysicalMember,
    ProjectModel,
    SupportAssembly,
    validate_solve_ready,
)


def _dof_releases_from_local_indices(indices: list[int] | None, pinned: bool) -> tuple[tuple[bool, ...], tuple[bool, ...]]:
    if pinned:
        return (False, False, False, True, True, True), (False, False, False, False, True, True)
    ri = [False] * 6
    rj = [False] * 6
    for idx in indices or ():
        if 0 <= idx < 6:
            ri[idx] = True
        elif 6 <= idx < 12:
            rj[idx - 6] = True
    return tuple(ri), tuple(rj)


def support_input_to_workbench_v2(
    inp: SupportInput,
    design_opts: dict[str, Any] | None = None,
    *,
    tag: str = "PS-101",
    custom_sections: list[dict[str, Any]] | None = None,
) -> ProjectModel:
    """Convert any of the 5 parametric support templates into a canonical global XYZ workbench-v2 ProjectModel."""
    topo = build_frame_topology(inp)
    opts = dict(design_opts or {})
    code_basis = str(opts.get("code_basis", "BS5950_BS8110_LEGACY"))
    grade = str(opts.get("grade", "S275"))
    weld_leg = float(opts.get("weld_leg_mm", 8.0))
    bp_opts = dict(opts.get("baseplate", {}))
    ft_opts = dict(opts.get("footing", {}))
    joint_styles = dict(opts.get("joint_styles") or {})

    nodes = topo["nodes"]
    xs = tuple(sorted({round(float(xyz[0]), 9) for xyz in nodes.values()}))
    ys = tuple(sorted({round(float(xyz[1]), 9) for xyz in nodes.values()}))
    zs = tuple(sorted({round(float(xyz[2]), 9) for xyz in nodes.values()}))

    joint_meta_by_node = {j["node"]: j for j in topo.get("joints", [])}
    ports: list[JointPort] = []
    for n_name, xyz in nodes.items():
        jm = joint_meta_by_node.get(n_name, {})
        kind = jm.get("connection_kind", "welded_moment")
        side_key = "left" if abs(xyz[0]) < 1e-9 else "right"
        if kind == "welded_moment":
            style = joint_styles.get(n_name) or joint_styles.get(side_key)
            if style == "bolted_endplate":
                kind = "bolted_endplate"
        ports.append(
            JointPort(
                id=n_name,
                xyz_m=(float(xyz[0]), float(xyz[1]), float(xyz[2])),
                connection_kind=kind,
                spec=str(jm.get("spec", "")),
                provenance={"template_node": n_name, "support_type": inp.support_type},
            )
        )

    members: list[PhysicalMember] = []
    for m_name, meta in topo["members"].items():
        ni = meta["ni"]
        nj = meta["nj"]
        xi, yi, zi = nodes[ni]
        xj, yj, zj = nodes[nj]
        ri, rj = _dof_releases_from_local_indices(meta.get("joint_release_local_dofs"), bool(meta.get("pinned", False)))
        members.append(
            PhysicalMember(
                id=m_name,
                ni_port=ni,
                nj_port=nj,
                xi_m=float(xi),
                yi_m=float(yi),
                zi_m=float(zi),
                xj_m=float(xj),
                yj_m=float(yj),
                zj_m=float(zj),
                section=meta["section"],
                role=meta["role"],
                rotation_deg=float(meta.get("section_rotation_deg", 0.0)),
                rotated_90=bool(meta.get("rotated_90", False)),
                physical_span_id=str(meta.get("physical_span_id", m_name)),
                Le_x_m=float(meta["Le_x_m"]),
                Le_y_m=float(meta["Le_y_m"]),
                L_ltb_m=float(meta["L_ltb_m"]),
                releases_i=ri,  # type: ignore[arg-type]
                releases_j=rj,  # type: ignore[arg-type]
                is_cantilever=bool(meta.get("is_cantilever", False)),
                pinned=bool(meta.get("pinned", False)),
                provenance={
                    "array_instance_id": "ARR-01",
                    "physical_span_m": float(meta.get("physical_span_m", math.dist((xi, yi, zi), (xj, yj, zj)))),
                    "restraint_basis": meta.get("restraint_basis", "unverified_screening_no_brace_credit"),
                    "joint_release_local_dofs": list(meta.get("joint_release_local_dofs", ())),
                    "le_factor": float(meta.get("le_factor", 1.0)),
                },
            )
        )

    foundations: list[FoundationSpec] = []
    ft_mode = str(ft_opts.get("mode", "Isolated Pads"))
    support_nodes = topo["support_nodes"]
    sup_to_fnd: dict[str, str] = {}

    if inp.support_type in {"T-Post", "Goalpost", "L-Type"}:
        if inp.support_type == "Goalpost" and ft_mode == "Combined Strip" and len(support_nodes) == 2:
            f_id = "FND-STRIP-1"
            s_ids = tuple(f"SUP-{sn}" for sn in support_nodes)
            for sn in support_nodes:
                sup_to_fnd[sn] = f_id
            foundations.append(
                FoundationSpec(
                    id=f_id,
                    foundation_type="n_column_combined",
                    support_ids=s_ids,
                    center_xz_m=(0.5 * inp.width_m, 0.0),
                    B_m=float(ft_opts.get("B_m", 1.8)),
                    L_m=float(inp.width_m + 2.0 * float(ft_opts.get("L_m", 0.9))),
                    h_m=float(ft_opts.get("h_m", 0.45)),
                    pedestal_m=float(ft_opts.get("pedestal_m", 0.45)),
                    pedestal_h_m=float(ft_opts.get("pedestal_h_m", 0.50)),
                    column_offsets_xz_m=tuple((float(nodes[sn][0] - 0.5 * inp.width_m), float(nodes[sn][2])) for sn in support_nodes),
                    overburden_m=float(ft_opts.get("overburden_m", 0.30)),
                    q_allow_kpa=float(ft_opts["q_allow_kpa"]) if ft_opts.get("q_allow_kpa") is not None else None,
                    soil_gamma_kn_m3=float(ft_opts.get("soil_gamma_kn_m3", 18.0)),
                    soil_gamma_sat_kn_m3=float(ft_opts["soil_gamma_sat_kn_m3"]) if ft_opts.get("soil_gamma_sat_kn_m3") is not None else None,
                    mu_soil=float(ft_opts["mu_soil"]) if ft_opts.get("mu_soil") is not None else None,
                    gwt_depth_m=float(ft_opts["gwt_depth_m"]) if ft_opts.get("gwt_depth_m") is not None else None,
                    fcu_mpa=float(ft_opts.get("fcu_mpa", 35.0)),
                    fy_mpa=float(ft_opts.get("fy_mpa", 460.0)),
                    cover_mm=float(ft_opts.get("cover_mm", 50.0)),
                    uls_dead_factor=float(ft_opts["uls_dead_factor"]) if ft_opts.get("uls_dead_factor") is not None else None,
                    uls_water_factor=float(ft_opts["uls_water_factor"]) if ft_opts.get("uls_water_factor") is not None else None,
                )
            )
        else:
            for idx, sn in enumerate(support_nodes, 1):
                f_id = f"FND-{idx}"
                sup_to_fnd[sn] = f_id
                foundations.append(
                    FoundationSpec(
                        id=f_id,
                        foundation_type="isolated",
                        support_ids=(f"SUP-{sn}",),
                        center_xz_m=(float(nodes[sn][0]), float(nodes[sn][2])),
                        B_m=float(ft_opts.get("B_m", 1.8)),
                        L_m=float(ft_opts.get("L_m", 1.8)),
                        h_m=float(ft_opts.get("h_m", 0.45)),
                        pedestal_m=float(ft_opts.get("pedestal_m", 0.45)),
                        pedestal_h_m=float(ft_opts.get("pedestal_h_m", 0.50)),
                        overburden_m=float(ft_opts.get("overburden_m", 0.30)),
                        q_allow_kpa=float(ft_opts["q_allow_kpa"]) if ft_opts.get("q_allow_kpa") is not None else None,
                        soil_gamma_kn_m3=float(ft_opts.get("soil_gamma_kn_m3", 18.0)),
                        soil_gamma_sat_kn_m3=float(ft_opts["soil_gamma_sat_kn_m3"]) if ft_opts.get("soil_gamma_sat_kn_m3") is not None else None,
                        mu_soil=float(ft_opts["mu_soil"]) if ft_opts.get("mu_soil") is not None else None,
                        gwt_depth_m=float(ft_opts["gwt_depth_m"]) if ft_opts.get("gwt_depth_m") is not None else None,
                        fcu_mpa=float(ft_opts.get("fcu_mpa", 35.0)),
                        fy_mpa=float(ft_opts.get("fy_mpa", 460.0)),
                        cover_mm=float(ft_opts.get("cover_mm", 50.0)),
                        uls_dead_factor=float(ft_opts["uls_dead_factor"]) if ft_opts.get("uls_dead_factor") is not None else None,
                        uls_water_factor=float(ft_opts["uls_water_factor"]) if ft_opts.get("uls_water_factor") is not None else None,
                    )
                )

    supports = tuple(
        SupportAssembly(
            id=f"SUP-{sn}",
            port_id=sn,
            xyz_m=(float(nodes[sn][0]), float(nodes[sn][1]), float(nodes[sn][2])),
            orientation=topo["anchor_orientation"],
            restraint_6dof=(True, True, True, True, True, True),
            baseplate=bp_opts,
            foundation_id=sup_to_fnd.get(sn),
        )
        for sn in support_nodes
    )

    cfg = inp.analysis
    has_hydro = any(pl.fy_hydrotest_kn != 0 for _, pl in topo["applied_loads"])
    has_seismic = any(pl.fx_seismic_kn != 0 for _, pl in topo["applied_loads"])
    uls_combos, sls_combos = load_combinations(cfg, has_hydro, has_seismic)

    interface_loads: list[InterfaceLoad] = []
    for idx, (ln, pl) in enumerate(topo["applied_loads"], 1):
        ey = float(pl.eccentricity_y_m)
        ez = float(pl.eccentricity_z_m)
        cases: dict[str, dict[str, float]] = {
            "D": {"FY": -float(pl.fy_vertical_kn), **({"MX": ez * float(pl.fy_vertical_kn)} if ez else {})},
            "T": {"FZ": float(pl.fz_friction_kn), **({"MX": ey * float(pl.fz_friction_kn)} if ey else {})},
            "W": {
                "FX": float(pl.fx_lateral_kn),
                **({"MY": ez * float(pl.fx_lateral_kn)} if ez else {}),
                **({"MZ": -ey * float(pl.fx_lateral_kn)} if ey else {}),
            },
        }
        if has_hydro:
            hydro = (
                pl.fy_vertical_kn + pl.fy_hydrotest_kn
                if cfg.hydrotest_basis == "incremental"
                else pl.fy_hydrotest_kn if pl.fy_hydrotest_kn != 0 else pl.fy_vertical_kn
            )
            cases["H"] = {"FY": -float(hydro), **({"MX": ez * float(hydro)} if ez else {})}
        if pl.fx_seismic_kn != 0:
            fz_seis = cfg.seismic_z_ratio * pl.fx_seismic_kn
            e_map: dict[str, float] = {"FX": float(pl.fx_seismic_kn), "FZ": float(fz_seis)}
            if ey:
                e_map["MX"] = ey * fz_seis
                e_map["MZ"] = -ey * float(pl.fx_seismic_kn)
            if ez:
                e_map["MY"] = ez * float(pl.fx_seismic_kn)
            cases["E"] = e_map
        interface_loads.append(
            InterfaceLoad(
                id=f"LOAD-{idx}-{pl.label}",
                label=pl.label,
                target_type="port",
                target_id=ln,
                xyz_m=(float(nodes[ln][0]), float(nodes[ln][1]), float(nodes[ln][2])),
                station_ratio=float(pl.offset_ratio),
                interface_kind="shoe",
                eccentricity_xyz_m=(0.0, ey, ez),
                actions_by_case=cases,
            )
        )

    arr_def = ArrayDef(
        id="ADEF-01",
        template_id=inp.support_type,
        plane="XY",
        parameters={
            "height_m": inp.height_m,
            "width_m": inp.width_m,
            "post_section": inp.post_section,
            "beam_section": inp.beam_section,
            "brace_section": inp.brace_section,
            "use_knee_brace": inp.use_knee_brace,
            "brace_offset_m": inp.brace_offset_m,
            "rotate_post_90": inp.rotate_post_90,
        },
    )
    arr_inst = ArrayInstance(id="ARR-01", array_def_id="ADEF-01", station_xyz_m=(0.0, 0.0, 0.0))

    return ProjectModel(
        project_id=tag,
        code_basis=code_basis,
        grade=grade,
        weld_leg_mm=weld_leg,
        analysis=cfg,
        grid=GridSpec(x_stations_m=xs, y_elevations_m=ys, z_stations_m=zs),
        array_defs=(arr_def,),
        array_instances=(arr_inst,),
        joint_ports=tuple(ports),
        members=tuple(members),
        supports=supports,
        foundations=tuple(foundations),
        sleepers=(),
        interface_loads=tuple(interface_loads),
        load_combinations={"ULS": uls_combos, "SLS": sls_combos},
        custom_sections=tuple(dict(c) for c in (custom_sections or ())),
        design_opts=opts,
        metadata={
            "support_type": inp.support_type,
            "include_self_weight": inp.include_self_weight,
            "defl_ref_m": float(topo["defl_ref_m"]),
            "anchor_orientation": topo["anchor_orientation"],
            "source_template_input": asdict(inp),
        },
        revision=1,
    )


def solve_workbench_v2(model: ProjectModel, sections: dict[str, BSSection] | None = None) -> dict[str, Any]:
    """Compile a canonical workbench-v2 ProjectModel directly into global XYZ FEModel3D and solve."""
    from Pynite import FEModel3D

    ready = validate_solve_ready(model)
    sec_db = sections or ready["sections"]
    cfg = model.analysis
    E = cfg.elastic_modulus_mpa * 1000.0
    nu = cfg.poisson_ratio
    G = E / (2.0 * (1.0 + nu))

    fe = FEModel3D()
    fe.add_material("Steel", E=E, G=G, nu=nu, rho=77.0)

    added_sections: set[str] = set()
    for m in model.members:
        sec = sec_db[m.section]
        s_key = f"{m.section}__{'r90' if m.rotated_90 else 'std'}"
        if s_key not in added_sections:
            if m.rotated_90:
                fe.add_section(s_key, A=sec.A, Iy=sec.Ixx, Iz=sec.Iyy, J=sec.J)
            else:
                fe.add_section(s_key, A=sec.A, Iy=sec.Iyy, Iz=sec.Ixx, J=sec.J)
            added_sections.add(s_key)

    for p in model.joint_ports:
        fe.add_node(p.id, p.xyz_m[0], p.xyz_m[1], p.xyz_m[2])

    dof_names = ("DX", "DY", "DZ", "RX", "RY", "RZ")
    rel_names = ("Dxi", "Dyi", "Dzi", "Rxi", "Ryi", "Rzi", "Dxj", "Dyj", "Dzj", "Rxj", "Ryj", "Rzj")

    member_meta: dict[str, dict[str, Any]] = {}
    for m in model.members:
        s_key = f"{m.section}__{'r90' if m.rotated_90 else 'std'}"
        fe.add_member(m.id, m.ni_port, m.nj_port, "Steel", s_key, rotation=m.rotation_deg)
        if m.pinned:
            fe.def_releases(m.id, Rxi=True, Ryi=True, Rzi=True, Ryj=True, Rzj=True)
        elif any(m.releases_i) or any(m.releases_j):
            kw = {name: True for name, flag in zip(rel_names, (*m.releases_i, *m.releases_j)) if flag}
            if kw:
                fe.def_releases(m.id, **kw)
        member_meta[m.id] = {
            "ni": m.ni_port,
            "nj": m.nj_port,
            "role": m.role,
            "section": m.section,
            "le_factor": float(m.provenance.get("le_factor", 1.0)),
            "Le_x_m": float(m.Le_x_m if m.Le_x_m is not None else m.length_m),
            "Le_y_m": float(m.Le_y_m if m.Le_y_m is not None else m.length_m),
            "L_ltb_m": float(m.L_ltb_m if m.L_ltb_m is not None else m.length_m),
            "is_cantilever": m.is_cantilever,
            "rotated_90": m.rotated_90,
            "pinned": m.pinned,
            "section_rotation_deg": m.rotation_deg,
            "physical_span_id": m.physical_span_id or m.id,
            "physical_span_m": float(m.provenance.get("physical_span_m", m.length_m)),
            "restraint_basis": str(m.provenance.get("restraint_basis", "unverified_screening_no_brace_credit")),
            "joint_release_local_dofs": list(m.provenance.get("joint_release_local_dofs", ())),
        }

    support_nodes: list[str] = []
    for sp in model.supports:
        support_nodes.append(sp.port_id)
        fe.def_support(sp.port_id, *sp.restraint_6dof)
        if sp.spring_stiffness_6dof:
            for dof, kval in sp.spring_stiffness_6dof.items():
                if dof in dof_names:
                    fe.def_support_spring(sp.port_id, dof, float(kval), sp.spring_directions.get(dof))

    active_cases: set[str] = set()
    load_nodes: list[str] = []
    for ld in model.interface_loads:
        if ld.target_type == "port" and ld.target_id not in load_nodes:
            load_nodes.append(ld.target_id)
        for lc, comps in ld.actions_by_case.items():
            active_cases.add(lc)
            for comp, val in comps.items():
                if val == 0.0:
                    continue
                if ld.target_type == "port":
                    fe.add_node_load(ld.target_id, comp, float(val), case=lc)
                elif ld.target_type == "member":
                    m_obj = fe.members[ld.target_id]
                    x_loc = max(0.0, min(1.0, float(ld.station_ratio or 0.5))) * m_obj.L()
                    fe.add_member_pt_load(ld.target_id, comp, float(val), x_loc, case=lc)

    include_sw = bool(model.metadata.get("include_self_weight", True))
    has_hydro = "H" in active_cases
    sw_cases = ("D", "H") if has_hydro else ("D",)
    if include_sw:
        for m_id, meta in member_meta.items():
            pm = fe.members[m_id]
            w_kn_m = sec_db[meta["section"]].mass_kg_m * cfg.gravity_m_s2 / 1000.0
            if abs(pm.i_node.Y - pm.j_node.Y) < 1e-6:
                for lc in sw_cases:
                    fe.add_member_dist_load(m_id, "FY", -w_kn_m, -w_kn_m, case=lc)
            else:
                half_wt = 0.5 * w_kn_m * pm.L()
                for lc in sw_cases:
                    fe.add_node_load(pm.i_node.name, "FY", -half_wt, case=lc)
                    fe.add_node_load(pm.j_node.name, "FY", -half_wt, case=lc)

    if model.load_combinations and "ULS" in model.load_combinations and "SLS" in model.load_combinations:
        uls_combos = model.load_combinations["ULS"]
        sls_combos = model.load_combinations["SLS"]
    else:
        uls_combos, sls_combos = load_combinations(cfg, has_hydro, "E" in active_cases)

    all_combos = {**uls_combos, **sls_combos}
    for cname, factors in all_combos.items():
        fe.add_load_combo(cname, factors)

    fe.analyze_linear(log=False, check_stability=True, check_statics=False)

    member_results: dict[str, dict[str, Any]] = {}
    diagrams: dict[str, dict[str, Any]] = {}
    for m_name, meta in member_meta.items():
        m = fe.members[m_name]
        L_m = m.L()
        rot90 = bool(meta["rotated_90"])
        maj_axis = "My" if rot90 else "Mz"
        combo_forces: dict[str, dict[str, Any]] = {}
        env: dict[str, Any] = {
            "L_m": L_m,
            "Mx_knm": 0.0,
            "My_knm": 0.0,
            "Vy_kn": 0.0,
            "Vz_kn": 0.0,
            "F_comp_kn": 0.0,
            "F_tens_kn": 0.0,
            "T_knm": 0.0,
            "gov_combo": next(iter(uls_combos)),
            **meta,
            "E_mpa": E / 1000.0,
            "G_mpa": G / 1000.0,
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
            c_rec: dict[str, Any] = {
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
            c_rec["signed_station_actions"] = signed_station_actions(m, cname, rot90)
            sec = sec_db[meta["section"]]
            tor = [s["local"]["Mx_torsion_knm"] for s in c_rec["signed_station_actions"]]
            c_rec["st_venant_twist_increment_rad"] = float(L_m * (tor[0] + 2 * sum(tor[1:-1]) + tor[-1]) / 8 / (G * sec.J))
            combo_forces[cname] = c_rec
            metric = mx_sec + 1.5 * my_sec + 0.1 * (f_comp + f_tens) + 2.0 * torq
            if metric > gov_metric and not math.isclose(metric, gov_metric, rel_tol=1e-10, abs_tol=1e-9):
                gov_metric = metric
                env["gov_combo"] = cname
            for k, val in (("Mx_knm", mx_sec), ("My_knm", my_sec), ("Vy_kn", vy_sec), ("Vz_kn", vz_sec), ("F_comp_kn", f_comp), ("F_tens_kn", f_tens), ("T_knm", torq)):
                env[k] = max(env[k], val)
        gc = env["gov_combo"]
        env.update({
            "m_start": combo_forces[gc]["m_start"],
            "m_q2": combo_forces[gc]["m_q2"],
            "m_q3": combo_forces[gc]["m_q3"],
            "m_q4": combo_forces[gc]["m_q4"],
            "m_end": combo_forces[gc]["m_end"],
            "combo_forces": combo_forces,
            "envelope_is_concurrent": False,
            "gov_combo_basis": "legacy_display_metric_not_governing_utilization",
        })
        member_results[m_name] = env
        xs_d = [L_m * i / 10.0 for i in range(11)]
        diagrams[m_name] = {
            "combo": gc,
            "selection_basis": "legacy_display_metric_not_governing_utilization",
            "x_m": xs_d,
            "Mz_knm": [m.moment(maj_axis, x, gc) for x in xs_d],
            "My_knm": [(-1 if rot90 else 1) * m.moment("Mz" if rot90 else "My", x, gc) for x in xs_d],
            "Vy_kn": [(-1 if rot90 else 1) * m.shear("Fz" if rot90 else "Fy", x, gc) for x in xs_d],
            "N_kn": [m.axial(x, gc) for x in xs_d],
        }

    ends = {c: {name: [float(x) for x in fe.members[name].f(c).ravel()] for name in member_meta} for c in all_combos}
    displacements = {c: {name: [float(getattr(n, d)[c]) for d in dof_names] for name, n in fe.nodes.items()} for c in all_combos}
    sls_primary = next(iter(sls_combos))
    reactions: dict[str, dict[str, Any]] = {}
    for sn in support_nodes:
        node = fe.nodes[sn]
        sls_map = {c: global_reaction(node, c) for c in sls_combos}
        uls_map = {c: global_reaction(node, c) for c in uls_combos}
        reactions[sn] = {
            "SLS": reaction_envelope(sls_map),
            "ULS": reaction_envelope(uls_map),
            "SLS_combos": sls_map,
            "ULS_combos": uls_map,
            "envelope_is_concurrent": False,
            "action_basis": "support_on_structure",
        }

    deflection_peak = frame_peak_translation(fe, sls_combos)
    max_defl_mm = deflection_peak["max_mm"]
    max_rotation_rad = max(
        (math.hypot(n.RX[c], n.RY[c], n.RZ[c]) for c in sls_combos for n in fe.nodes.values()),
        default=0.0,
    )
    supp_type = str(model.metadata.get("support_type", "Custom"))
    defl_ref_m = float(model.metadata.get("defl_ref_m", max((m.length_m for m in model.members), default=1.0)))
    defl_limit_mm = (defl_ref_m * 1000.0) / (
        cfg.cantilever_deflection_ratio if supp_type in {"T-Post", "Cantilever", "L-Type"} else cfg.portal_deflection_ratio
    )

    node_coords = {p.id: p.xyz_m for p in model.joint_ports}
    node_disp_sls = {n_name: (n.DX[sls_primary], n.DY[sls_primary], n.DZ[sls_primary]) for n_name, n in fe.nodes.items()}
    topo_compat = {
        "nodes": node_coords,
        "members": member_meta,
        "support_nodes": support_nodes,
        "anchor_orientation": str(model.metadata.get("anchor_orientation", "floor_post")),
    }
    geom_members = [
        {
            "name": m_name,
            "ni": meta["ni"],
            "nj": meta["nj"],
            "xi": fe.members[m_name].i_node.X,
            "yi": fe.members[m_name].i_node.Y,
            "zi": fe.members[m_name].i_node.Z,
            "xj": fe.members[m_name].j_node.X,
            "yj": fe.members[m_name].j_node.Y,
            "zj": fe.members[m_name].j_node.Z,
            "section": meta["section"],
            "role": meta["role"],
        }
        for m_name, meta in member_meta.items()
    ]

    stability = elastic_stability(topo_compat, sec_db, E, G, member_results, uls_combos)
    ltb = span_checks(topo_compat, member_results, sec_db, E, G, uls_combos, cfg.ltb_profiles_json)

    return {
        "coupled_member_ltb": ltb,
        "elastic_stability": stability,
        "anchor_orientation": topo_compat["anchor_orientation"],
        "support_nodes": support_nodes,
        "load_nodes": load_nodes,
        "node_coords": node_coords,
        "node_disp_sls": node_disp_sls,
        "node_displacements_all": displacements,
        "member_local_end_actions": ends,
        "member_end_action_basis": "Local nodal member-end forces [Fx,Fy,Fz,Mx,My,Mz] i then j; member-on-node sign opposite; not cut actions.",
        "members": member_results,
        "diagrams": diagrams,
        "geom_members": geom_members,
        "reactions": reactions,
        "sls_combo": sls_primary,
        "action_contract_version": "WORKBENCH-V2",
        "combination_factors": {"ULS": uls_combos, "SLS": sls_combos},
        "analysis_settings": cfg.to_dict(),
        "uls_combos": list(uls_combos.keys()),
        "max_defl_mm": max_defl_mm,
        "deflection_peak": deflection_peak,
        "max_sls_rotation_rad": max_rotation_rad,
        "max_sls_translation_reference_ratio": max_defl_mm / (1000.0 * max(defl_ref_m, 1e-6)),
        "defl_limit_mm": defl_limit_mm,
        "defl_ok": max_defl_mm <= defl_limit_mm,
    }
