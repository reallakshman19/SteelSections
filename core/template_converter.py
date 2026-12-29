"""Deterministic lossless conversion from parametric SupportInput templates to workbench-v2."""
from __future__ import annotations

from dataclasses import asdict
import math
from typing import Any

from core.analysis_settings import load_combinations
from core.bs_sections import BSSection
from core.published_supplement import bindings
from core.frame_topology import SupportInput, build_frame_topology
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

    array_def_id, array_instance_id = "ADEF-01", "ARR-01"
    array_ownership = {"array_def_id": array_def_id, "array_instance_id": array_instance_id}
    nodes = topo["nodes"]
    xs = tuple(sorted({round(float(xyz[0]), 9) for xyz in nodes.values()}))
    ys = tuple(sorted({round(float(xyz[1]), 9) for xyz in nodes.values()}))
    zs = tuple(sorted({round(float(xyz[2]), 9) for xyz in nodes.values()}))

    joint_meta_by_node = {j["node"]: j for j in topo.get("joints", [])}
    ports: list[JointPort] = []
    for n_name, xyz in nodes.items():
        jm = joint_meta_by_node.get(n_name, {})
        kind = jm.get("connection_kind", "welded_moment")
        provenance = {"template_node": n_name, "support_type": inp.support_type, **array_ownership}
        if kind == "bolted_pinned_cleat":
            # Keep connection detail separate from the canonical analytical intent.
            # The explicit local-DOF releases below still come from frame topology.
            restraint = jm.get("restraint")
            if restraint not in {"major_pin", "biaxial_pin"}:
                raise ValueError(f"Joint {n_name}: pinned cleat requires a supported portal release mode")
            provenance["template_connection_kind"] = kind
            kind = restraint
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
                provenance=provenance,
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
                    **array_ownership,
                    "template_member": m_name,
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
                    B_m=float(inp.width_m + 2.0 * float(ft_opts.get("L_m", 0.9))),
                    L_m=float(ft_opts.get("B_m", 1.8)),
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
                action_reference="target",
            )
        )

    # The parametric names are not the historical array-builder aliases:
    # its Cantilever generated a floor post, and its L-Type an overhead arm.
    template_id = {
        "T-Post": "floor_t_post", "Cantilever": "wall_cantilever", "Goalpost": "floor_goalpost",
        "Inverted Goalpost": "overhead_goalpost", "L-Type": "floor_l_frame",
    }[inp.support_type]
    arr_def = ArrayDef(
        id=array_def_id,
        template_id=template_id,
        plane="XY",
        parameters={
            "_source_kind": "parametric_snapshot",
            "_source_support_type": inp.support_type,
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
    arr_inst = ArrayInstance(id=array_instance_id, array_def_id=array_def_id, station_xyz_m=(0.0, 0.0, 0.0))

    published=bindings(m.section for m in members)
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
            **({"published_section_bindings":published} if published else {}),
        },
        revision=1,
    )


def solve_workbench_v2(
    model: ProjectModel, sections: dict[str, BSSection] | None = None, *, analysis_method: str | None = None, clause_trace_sink: dict | None = None, diagram_member_ids: list[str] | None = None, rust_solve=None, soil_solve=None
) -> dict[str, Any]:
    """Compatibility export; conversion/import alone does not load the solver."""
    from core.workbench_solver import solve_workbench_v2 as solve
    return solve(model, sections=sections, analysis_method=analysis_method,clause_trace_sink=clause_trace_sink,diagram_member_ids=diagram_member_ids,
                 **({"rust_solve": rust_solve} if rust_solve is not None else {}),
                 **({"soil_solve": soil_solve} if soil_solve is not None else {}))
