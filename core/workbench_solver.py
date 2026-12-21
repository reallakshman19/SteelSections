"""Canonical workbench solver; imported by the compatible template_converter API."""
from __future__ import annotations
import math
import time
from typing import Any
from core.bs_sections import BS_SECTIONS, BSSection
from core.workbench_schema import ProjectModel, validate_solve_ready
from core.analysis_settings import load_combinations
from core.frame_stability import elastic_stability
from core.ltb_solver import span_checks
from core.member_deflection import frame_peak_translation
from core.signed_actions import global_reaction, reaction_envelope, signed_station_actions
from core.workbench_actions import actions_at_target, member_station_m, gravity_uses_distributed, equilibrium_receipt

def solve_workbench_v2(model: ProjectModel, sections: dict[str, BSSection] | None = None) -> dict[str, Any]:
    """Compile a canonical workbench-v2 ProjectModel directly into global XYZ FEModel3D and solve."""
    from Pynite import FEModel3D

    t0=time.perf_counter()
    ready = validate_solve_ready(model)
    t1=time.perf_counter()
    sec_db = ready["sections"]
    if sections is not None and any(sections.get(name) != sec_db[name] for name in {m.section for m in model.members}):
        raise ValueError("External section database disagrees with canonical workbench; include custom sections in model")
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
            "joint_release_local_dofs": [i for i,flag in enumerate((*m.releases_i,*m.releases_j)) if flag],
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
        for lc in ld.actions_by_case:
            if ld.target_type == "sleeper":
                continue  # evaluated separately, never credited to frame equilibrium
            active_cases.add(lc)
            for comp, val in actions_at_target(ld,lc).items():
                if val == 0.0:
                    continue
                if ld.target_type == "port":
                    fe.add_node_load(ld.target_id, comp, float(val), case=lc)
                elif ld.target_type == "member":
                    m_obj = fe.members[ld.target_id]
                    x_loc = member_station_m(ld,m_obj.L())
                    fe.add_member_pt_load(ld.target_id, comp, float(val), x_loc, case=lc)

    include_sw = bool(model.metadata.get("include_self_weight", True))
    has_hydro = "H" in active_cases
    sw_cases = ("D", "H") if has_hydro else ("D",)
    if include_sw:
        for m_id, meta in member_meta.items():
            pm = fe.members[m_id]
            w_kn_m = sec_db[meta["section"]].mass_kg_m * cfg.gravity_m_s2 / 1000.0
            if gravity_uses_distributed(pm, meta["pinned"]):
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

    t2=time.perf_counter()
    unilateral=any(v is not None for sp in model.supports for v in sp.spring_directions.values())
    if unilateral:
        fe.analyze(log=False,check_stability=True,check_statics=False,sparse=True)
    else:
        fe.analyze_linear(log=False,check_stability=True,check_statics=False,sparse=True)

    t3=time.perf_counter()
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
        "support_restraints": {sp.port_id:{"fixed":sp.restraint_6dof,"springs":sp.spring_stiffness_6dof or {},"directions":sp.spring_directions} for sp in model.supports},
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

    t4=time.perf_counter()
    stability = elastic_stability(topo_compat, sec_db, E, G, member_results, uls_combos)
    t5=time.perf_counter()
    ltb = span_checks(topo_compat, member_results, sec_db, E, G, uls_combos, cfg.ltb_profiles_json)

    t6=time.perf_counter()
    from core.workbench_foundation import assess_support_components
    components=assess_support_components(model,reactions,uls_combos,sls_combos,sec_db)
    equilibrium=equilibrium_receipt(model,reactions,all_combos,sec_db)
    t7=time.perf_counter()
    translation_ratio=max_defl_mm / (1000.0 * max(defl_ref_m, 1e-6))
    warnings=list(ready["gaps"])
    if translation_ratio>float(model.metadata.get("large_translation_warning_ratio",0.05)): warnings.append("LARGE_TRANSLATION: first-order small-displacement analysis may be unreliable; second-order/nonlinear verification is required")
    if stability["status"]=="ERROR": warnings.append("INCOMPLETE_STABILITY: one or more stability cases not evaluated")
    if any(r["status"]=="FAIL" for r in equilibrium.values()): warnings.append("EQUILIBRIUM_FAILURE: result not suitable for engineering acceptance")
    return {
        "analysis_status":"FAIL" if stability["status"]=="FAIL" or components["status"]=="FAIL" or any(r["status"]=="FAIL" for r in equilibrium.values()) else "REVIEW",
        "analysis_warnings":warnings,
        "phase_timings_ms":{k:1000*(b-a) for k,a,b in (("validate",t0,t1),("compile",t1,t2),("solve",t2,t3),("results",t3,t4),("stability",t4,t5),("ltb",t5,t6),("components_and_equilibrium",t6,t7))},
        "equilibrium_by_combo":equilibrium,
        "component_design":components,
        "model_gaps":ready["gaps"],
        "analysis_method":"iterative unilateral supports" if unilateral else "linear elastic",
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
        "max_sls_translation_reference_ratio": translation_ratio,
        "defl_limit_mm": defl_limit_mm,
        "defl_ok": max_defl_mm <= defl_limit_mm,
    }
