"""Native PyNite solver; compatibility API re-exports input/topology types."""
from __future__ import annotations

import math
from core.bs_sections import BS_SECTIONS, BSSection
from core.frame_topology import SUPPORT_TYPES, PipeLoad, SupportInput, get_anchor_orientation, build_frame_topology
from core.analysis_settings import load_combinations
from core.signed_actions import signed_station_actions, global_reaction, reaction_envelope

def _apply_explicit_self_weight(model, member_meta: dict[str, dict], sections: dict[str, BSSection], gravity: float) -> None:
    """Apply exact catalog self-weight in global -FY using BS 4-1 mass_kg_m."""
    for m_name, meta in member_meta.items():
        m = model.members[m_name]
        sec = sections[meta["section"]]
        w_kn_m = sec.mass_kg_m * gravity / 1000.0
        ni, nj = m.i_node, m.j_node
        from core.workbench_actions import gravity_uses_distributed
        if gravity_uses_distributed(m, bool(meta.get("pinned",False))):
            for lc in ("D", "H"):
                model.add_member_dist_load(m_name, "FY", -w_kn_m, -w_kn_m, case=lc)
        else:
            half_wt = 0.5 * w_kn_m * m.L()
            for lc in ("D", "H"):
                model.add_node_load(ni.name, "FY", -half_wt, case=lc)
                model.add_node_load(nj.name, "FY", -half_wt, case=lc)

def build_and_solve(inp: SupportInput, sections: dict[str, BSSection] | None = None, *, rust_solve=None) -> dict:
    """Build the support frame and recover the standard linear analysis results."""
    from Pynite import FEModel3D

    sec_db = sections or BS_SECTIONS
    topo = build_frame_topology(inp)
    model = FEModel3D()

    cfg = inp.analysis
    cfg.validate()
    E = cfg.elastic_modulus_mpa * 1000.0
    nu = cfg.poisson_ratio
    G = E / (2.0 * (1.0 + nu))
    model.add_material("Steel", E=E, G=G, nu=nu, rho=77.0)

    p_sec = sec_db[inp.beam_section if inp.support_type == "Cantilever" else inp.post_section]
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

    from core.member_orientation import release_kwargs
    member_meta = topo["members"]
    for m_name, meta in member_meta.items():
        if meta["role"] in {"post", "hanger"}:
            s_key = post_key
        elif meta["role"] == "brace":
            s_key = brace_key
        else:
            s_key = beam_key
        model.add_member(m_name, meta["ni"], meta["nj"], "Steel", s_key, rotation=meta.get("section_rotation_deg",0.))
        if meta.get("pinned"):
            model.def_releases(m_name, Rxi=True, Ryi=True, Rzi=True, Ryj=True, Rzj=True)
        elif meta.get("joint_release_local_dofs"):
            model.def_releases(m_name,**release_kwargs(meta))

    for sn in topo["support_nodes"]:
        model.def_support(sn, True, True, True, True, True, True)

    has_hydro = any(pl.fy_hydrotest_kn != 0 for _, pl in topo["applied_loads"])
    has_seismic = any(pl.fx_seismic_kn != 0 for _, pl in topo["applied_loads"])
    load_nodes = []
    for ln, pl in topo["applied_loads"]:
        if ln not in load_nodes:
            load_nodes.append(ln)
        ey = pl.eccentricity_y_m
        ez = pl.eccentricity_z_m
        model.add_node_load(ln, "FY", -pl.fy_vertical_kn, case="D")
        if ez:
            model.add_node_load(ln, "MX", ez * pl.fy_vertical_kn, case="D")
        model.add_node_load(ln, "FZ", pl.fz_friction_kn, case="T")
        if ey:
            model.add_node_load(ln, "MX", ey * pl.fz_friction_kn, case="T")
        model.add_node_load(ln, "FX", pl.fx_lateral_kn, case="W")
        if ez:
            model.add_node_load(ln, "MY", ez * pl.fx_lateral_kn, case="W")
        if ey:
            model.add_node_load(ln, "MZ", -ey * pl.fx_lateral_kn, case="W")
        if has_hydro:
            # Zero hydro input denotes an untested pipe: operating load remains.
            hydro = (pl.fy_vertical_kn + pl.fy_hydrotest_kn if cfg.hydrotest_basis == "incremental"
                     else pl.fy_hydrotest_kn if pl.fy_hydrotest_kn != 0 else pl.fy_vertical_kn)
            model.add_node_load(ln, "FY", -hydro, case="H")
            if ez:
                model.add_node_load(ln, "MX", ez * hydro, case="H")
        if pl.fx_seismic_kn != 0:
            fz_seis = cfg.seismic_z_ratio * pl.fx_seismic_kn
            model.add_node_load(ln, "FX", pl.fx_seismic_kn, case="E")
            model.add_node_load(ln, "FZ", fz_seis, case="E")
            if ey:
                model.add_node_load(ln, "MX", ey * fz_seis, case="E")
                model.add_node_load(ln, "MZ", -ey * pl.fx_seismic_kn, case="E")
            if ez:
                model.add_node_load(ln, "MY", ez * pl.fx_seismic_kn, case="E")

    if inp.include_self_weight:
        _apply_explicit_self_weight(model, member_meta, sec_db, cfg.gravity_m_s2)

    uls_combos, sls_combos = load_combinations(cfg, has_hydro, has_seismic)

    for name, factors in {**uls_combos, **sls_combos}.items():
        model.add_load_combo(name, factors)

    rust_receipt = None
    if rust_solve is None:
        model.analyze_linear(log=False, check_stability=True, check_statics=False)
    else:
        from core.pynite_rust import solve_prepared_frame
        rust_receipt = solve_prepared_frame(model, rust_solve)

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
            "E_mpa":E/1000,"G_mpa":G/1000,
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
            c_rec["signed_station_actions"] = signed_station_actions(m, cname, rot90)
            sec=sec_db[meta["section"]]
            tor=[s["local"]["Mx_torsion_knm"] for s in c_rec["signed_station_actions"]]
            c_rec["st_venant_twist_increment_rad"]=float(L_m*(tor[0]+2*sum(tor[1:-1])+tor[-1])/8/(G*sec.J))
            combo_forces[cname] = c_rec

            metric = mx_sec + 1.5 * my_sec + 0.1 * (f_comp + f_tens) + 2.0 * torq
            # Stable display-only tie break: preserve first configured combination
            # when different BLAS backends differ by roundoff. No UR selection here.
            if metric > gov_metric and not math.isclose(metric, gov_metric, rel_tol=1e-10, abs_tol=1e-9):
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
        env["envelope_is_concurrent"] = False
        env["gov_combo_basis"] = "legacy_display_metric_not_governing_utilization"
        member_results[m_name] = env

        xs = [L_m * i / 10.0 for i in range(11)]
        diagrams[m_name] = {
            "combo": gc,
            "selection_basis": "legacy_display_metric_not_governing_utilization",
            "x_m": xs,
            "Mz_knm": [m.moment(maj_axis, x, gc) for x in xs],
            "My_knm": [(-1 if rot90 else 1) * m.moment("Mz" if rot90 else "My", x, gc) for x in xs],
            "Vy_kn": [(-1 if rot90 else 1) * m.shear("Fz" if rot90 else "Fy", x, gc) for x in xs],
            "N_kn": [m.axial(x, gc) for x in xs],
        }

    all_combos={**uls_combos,**sls_combos}
    ends={c:{name:[float(x) for x in model.members[name].f(c).ravel()] for name in member_meta} for c in all_combos}
    displacements={c:{name:[float(getattr(n,d)[c]) for d in ("DX","DY","DZ","RX","RY","RZ")]
        for name,n in model.nodes.items()} for c in all_combos}
    sls_primary = next(iter(sls_combos))
    reactions: dict[str, dict] = {}
    for sn in topo["support_nodes"]:
        node = model.nodes[sn]
        sls_map = {c: global_reaction(node, c) for c in sls_combos}
        uls_map = {c: global_reaction(node, c) for c in uls_combos}
        reactions[sn] = {"SLS": reaction_envelope(sls_map), "ULS": reaction_envelope(uls_map),
                         "SLS_combos": sls_map, "ULS_combos": uls_map,
                         "envelope_is_concurrent": False,
                         "action_basis": "support_on_structure"}

    from core.member_deflection import frame_peak_translation
    deflection_peak = frame_peak_translation(model, sls_combos)
    max_defl_mm = deflection_peak["max_mm"]
    max_rotation_rad = 0.0
    for c in sls_combos:
        for n in model.nodes.values():
            max_rotation_rad = max(max_rotation_rad, math.hypot(n.RX[c], n.RY[c], n.RZ[c]))

    defl_limit_mm = (topo["defl_ref_m"] * 1000.0) / (
        cfg.cantilever_deflection_ratio if inp.support_type in {"T-Post", "Cantilever", "L-Type"} else cfg.portal_deflection_ratio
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

    svg_scene = {
        "support_type": inp.support_type,
        "members": [
            {
                **gm,
                "D_m": sec_db[gm["section"]].D,
                "B_m": sec_db[gm["section"]].B,
                "rotated_90": bool(member_meta[gm["name"]].get("rotated_90", False)),
                "pinned": bool(member_meta[gm["name"]].get("pinned", False)),
            }
            for gm in geom_members
        ],
        "joints": topo.get("joints", []),
        "supports": [
            {
                "node": sn,
                "x": node_coords[sn][0],
                "y": node_coords[sn][1],
                "z": node_coords[sn][2],
                "orientation": topo["anchor_orientation"],
            }
            for sn in topo["support_nodes"]
        ],
        "pipe_loads": [
            {
                "label": pl.label,
                "x": node_coords[ln][0],
                "y": node_coords[ln][1],
                "z": node_coords[ln][2],
                "fy_vertical_kn": pl.fy_vertical_kn,
                "fz_friction_kn": pl.fz_friction_kn,
                "fx_lateral_kn": pl.fx_lateral_kn,
                "eccentricity_y_m": pl.eccentricity_y_m,
                "eccentricity_z_m": pl.eccentricity_z_m,
            }
            for ln, pl in topo["applied_loads"]
        ],
        "deflection_peak": deflection_peak,
    }

    from core.frame_stability import elastic_stability
    stability=elastic_stability(topo,sec_db,E,G,member_results,uls_combos)
    stability_warnings = []
    if stability.get("message"):
        stability_warnings.append(stability["message"])
    elif stability["status"] == "FAIL" and stability["alpha_cr"] is not None:
        stability_warnings.append(f"Elastic axial-geometric stability factor {stability['alpha_cr']:.3g} <= 1: first-order frame is unstable at design load.")
    elif not stability["coverage_complete"]:
        stability_warnings.append("Elastic stability not verified for all combinations; see individual results.")
    from core.ltb_solver import span_checks
    ltb=span_checks(topo,member_results,sec_db,E,G,uls_combos,cfg.ltb_profiles_json)
    return {
        **({"rust_solver": rust_receipt} if rust_receipt is not None else {}),
        "coupled_member_ltb":ltb,
        "elastic_stability":stability,
        "anchor_orientation": topo["anchor_orientation"],
        "support_nodes": topo["support_nodes"],
        "load_nodes": load_nodes,
        "node_coords": node_coords,
        "node_disp_sls": node_disp_sls,
        "node_displacements_all":displacements,
        "member_local_end_actions":ends,
        "member_end_action_basis":"Local nodal member-end forces [Fx,Fy,Fz,Mx,My,Mz] i then j; member-on-node sign opposite; not cut actions.",
        "members": member_results,
        "diagrams": diagrams,
        "geom_members": geom_members,
        "svg_scene": svg_scene,
        "reactions": reactions,
        "sls_combo": sls_primary,
        "action_contract_version": "PS01-1",
        "combination_factors": {"ULS": uls_combos, "SLS": sls_combos},
        "analysis_settings": cfg.to_dict(),
        "warnings": (["Explicit member rotations: cut local forces are in rotated principal axes. Verify actual eccentric connection geometry and restraint lengths."] if cfg.section_rotation_json else []) + (["Portal joint releases are explicit beam principal-axis rotational idealizations; verify actual connection moment transfer."] if cfg.portal_joint_json else []) + stability_warnings + ["Effective lengths are screening assumptions, not a verified system-buckling or LTB analysis. "
                     "No knee-brace lateral restraint credit is assumed unless explicit project lengths are supplied.",
                     "Component envelopes are not concurrent actions. Use signed station and named combination records.",
                     "Hydrotest input basis: " + cfg.hydrotest_basis + "; zero hydro input retains operating load of untested pipes."]
                     + (["Configured deflection limit exceeded; inspect linear-kinematic validity and torsional flexibility. These are first-order actions, not a large-rotation equilibrium solution."] if max_defl_mm>defl_limit_mm else []),
        "uls_combos": list(uls_combos.keys()),
        "max_defl_mm": max_defl_mm,
        "deflection_peak": deflection_peak,
        "max_sls_rotation_rad": max_rotation_rad,
        "max_sls_translation_reference_ratio": max_defl_mm/(1000*topo["defl_ref_m"]),
        "defl_limit_mm": defl_limit_mm,
        "defl_ok": max_defl_mm <= defl_limit_mm,
    }
