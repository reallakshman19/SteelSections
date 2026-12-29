"""Linear Timoshenko analysis and concurrent EC3 member screening for Workbench."""
from __future__ import annotations

from collections import defaultdict
import math
import time

import numpy as np

from core.analysis_settings import action_case_coverage, load_combinations
from core.material_stiffness_basis import stiffness_receipt
from core.published_supplement import is_elastic_reference
from core.signed_actions import reaction_envelope
from core.spatial_axes import member_axes
from core.staad_import_design import _local_primary_actions, _station_checks
from core.staad_import_shear import solve_spatial_actions
from core.workbench_actions import actions_at_target, authored_truss, distribute_steel_weight
from core.workbench_check_receipt import compact_case_check
from core.workbench_schema import compute_model_hashes


_EC3 = "EUROCODE_EN1993_EN1992"
_PINNED_I = [False, False, False, True, True, True]
_PINNED_J = [False, False, False, False, True, True]
_REACTIONS = ("Fx_kn", "Fy_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm")


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _shear_areas(section, embedded, reviewed):
    if reviewed is not None:
        if (not isinstance(reviewed, dict) or not isinstance(reviewed.get("source"), str)
                or not reviewed["source"].strip()):
            raise ValueError(f"{section.name}: enter a source for both effective shear areas")
        raw = (reviewed.get("major_mm2"), reviewed.get("minor_mm2"))
        values = tuple(value * 1e-6 if _positive(value) else None for value in raw)
        source = reviewed["source"]
    else:
        values = (embedded.get("shear_area_y_m2"), embedded.get("shear_area_z_m2"))
        source = embedded.get("source_line") or section.source
    if not all(_positive(value) and value <= section.A for value in values):
        raise ValueError(f"{section.name}: Timoshenko needs two positive elastic shear areas no greater than the gross area")
    return values[0], values[1], source


def _mechanics(model, nodes, sections):
    cfg = model.analysis
    elastic = cfg.elastic_modulus_mpa * 1000
    material = {"E": elastic, "G": elastic / (2 * (1 + cfg.poisson_ratio))}
    embedded = {raw["name"]: raw for raw in model.custom_sections}
    reviewed = model.design_opts.get("timoshenko_shear_areas", {})
    if not isinstance(reviewed, dict):
        raise ValueError("Timoshenko shear areas require a section-keyed register")
    mechanics = {}
    for member in model.members:
        sec = sections[member.section]
        truss = authored_truss(member)
        ay, az, source = (None, None, "Axial member") if truss else _shear_areas(
            sec, embedded.get(sec.name, {}), reviewed.get(sec.name),
        )
        iy, iz = sec.Iyy, sec.Ixx
        depth, width = sec.D, sec.B
        if member.rotated_90:
            iy, iz = iz, iy
            ay, az = az, ay
            depth, width = width, depth
        start, end = nodes[member.ni_port], nodes[member.nj_port]
        mechanics[member.id] = {
            "source_nodes": [member.ni_port, member.nj_port],
            "length_m": member.length_m,
            "axes_rows_canonical": member_axes(start, end, member.rotation_deg).tolist(),
            "material_si": material, "member_kind": "TRUSS" if truss else "FRAME",
            "properties_si": {"AX": sec.A, "IX": sec.J, "IY": iy, "IZ": iz, "AY": ay, "AZ": az,
                              "YD": depth, "ZD": width},
            "shear_area_basis": source, "section_name": member.section,
            "release_start": _PINNED_I if member.pinned and not truss else list(member.releases_i),
            "release_end": _PINNED_J if member.pinned and not truss else list(member.releases_j),
        }
    return mechanics


def _primary_actions(model, mechanics, nodes, sections):
    from core.staad_import_actions import member_temperature_action

    actions = defaultdict(list)
    for load in model.interface_loads:
        for case in load.actions_by_case:
            vector = list(actions_at_target(load, case).values())
            case_actions = actions[case]
            if load.target_type == "port":
                case_actions.append(_joint(load.target_id, vector[:3], vector[3:]))
            else:
                station = load.station_ratio * mechanics[load.target_id]["length_m"]
                for kind, part in (("CON", vector[:3]), ("CMOM", vector[3:])):
                    if any(part):
                        case_actions.append({"kind": kind, "member": load.target_id, "station_m": station, "vector": part})
    for line in model.member_line_loads:
        element = mechanics[line.member_id]
        transform = np.asarray(element["axes_rows_canonical"]).T if line.axes == "local" else np.eye(3)
        for case, row in line.actions_by_case.items():
            actions[case].append({
                "kind": "LINE", "member": line.member_id,
                "start_m": line.start_ratio * element["length_m"], "end_m": line.end_ratio * element["length_m"],
                "start_kn_m": (transform @ row["start_kn_m"]).tolist(),
                "end_kn_m": (transform @ row["end_kn_m"]).tolist(),
            })
    for row in model.design_opts.get("timoshenko_temperature_loads", ()):
        member = row["member_id"]
        actions[row["case_id"]].append(member_temperature_action(
            member, mechanics[member], row["alpha"], row["delta"], row["gradient_y"], row["gradient_z"],
        ))
    if model.metadata.get("include_self_weight", True):
        for case in ("D", "H") if "H" in actions else ("D",):
            for member in model.members:
                length = member.length_m
                density = -sections[member.section].mass_kg_m * model.analysis.gravity_m_s2 / 1000
                i, j = member.ni_port, member.nj_port
                if not authored_truss(member) and distribute_steel_weight(nodes[i], nodes[j], member.pinned):
                    actions[case].append({"kind": "LINE", "member": member.id, "start_m": 0.0, "end_m": length,
                                          "start_kn_m": [0.0, density, 0.0], "end_kn_m": [0.0, density, 0.0]})
                else:
                    for port in (i, j):
                        actions[case].append(_joint(port, [0.0, length * density / 2, 0.0], [0.0] * 3))
    return actions


def _joint(port, force, moment):
    return {"kind": "JOINT", "node": port, "force_kn": force, "moment_knm": moment}


def _effective_lengths(member, element):
    length = element["length_m"]
    phys_span = member.provenance.get("physical_span_m", length)
    if not _positive(phys_span):
        raise ValueError(f"{member.id}: invalid physical span length")
    directions = member.restraint_directions
    y = directions.get("y", directions.get("major", True))
    z = directions.get("z", directions.get("minor", True))
    base = max(length, phys_span)
    return {
        "L_m": length, "E_mpa": element["material_si"]["E"] / 1000, "G_mpa": element["material_si"]["G"] / 1000,
        "Le_x_m": max(member.Le_x_m or base, 0 if y else base),
        "Le_y_m": max(member.Le_y_m or base, 0 if z else base),
        "L_ltb_m": max(member.L_ltb_m or base, 0 if directions.get("ltb", y and z) else base),
    }


def _source_profile(profile, uls):
    if not isinstance(profile, dict) or set(profile) != {"cases", "limit", "options"}:
        raise ValueError("Invalid STAAD EC3 member design settings")
    cases, limit, options = profile["cases"], profile["limit"], profile["options"]
    if (not isinstance(cases, (list, tuple)) or not cases or
            any(not isinstance(case, str) or case not in uls for case in cases) or not _positive(limit)):
        raise ValueError("STAAD EC3 settings require named ULS cases and a positive utilization limit")
    required = {"torsion", "c1", "cm_major", "cm_minor"}
    allowed = required | {"fy_mpa", "fu_mpa", "alpha", "beta", "beam"}
    if (not isinstance(options, dict) or not required <= options.keys() <= allowed or
            type(options["torsion"]) not in (int, float) or options["torsion"] not in (0, 1, 3) or
            type(options.get("beam", 3)) is not int or options.get("beam", 3) not in (1, 2, 3) or
            any(not _positive(value) for key, value in options.items() if key not in ("torsion", "beam"))):
        raise ValueError("Invalid STAAD EC3 strength factors or torsion option")
    return cases, limit, options


def _screen_members(model, sections, mechanics, results, factors, uls, primaries, supports):
    profiles = model.design_opts.get("staad_ec3_member_settings", {})
    if not isinstance(profiles, dict):
        raise ValueError("STAAD EC3 settings require a member-keyed register")
    checks, carriers = {}, {}
    local = _local_primary_actions({"source_cases": primaries, "mechanics": mechanics})
    for member in model.members:
        key, sec = member.id, sections[member.section]
        element = mechanics[key]
        lengths = _effective_lengths(member, element)
        carriers[key] = {**lengths, "section": sec.name, "role": member.role, "ni": member.ni_port, "nj": member.nj_port}
        if is_elastic_reference(sec.name):
            checks[key] = {"Status": "NOT_EVALUATED", "Gov. UR": None, "reason": "Elastic reference section"}
            continue
        cases, limit, options = _source_profile(profiles[key], uls) if key in profiles else (uls, 1.0, None)
        best_by_case = {}
        for case, station, check, forces, options_at_station in _station_checks(
            key, element, sec, model.grade, lengths, cases, {"results": results}, factors, local, supports,
            source_options=options,
        ):
            prev = best_by_case.get(case)
            if prev is None or check["Gov. UR"] > prev[0]["Gov. UR"]:
                check.update({"Status": "FAIL" if check["Gov. UR"] > limit else "REVIEW",
                              "Station (m)": station, "Utilization limit": limit})
                if options_at_station:
                    check["STAAD design options"] = options_at_station
                best_by_case[case] = check, forces
        best, demands = max(best_by_case.values(), key=lambda row: row[0]["Gov. UR"])
        checks[key] = {**best, "concurrent_demands": demands,
                       "case_checks": {case: compact_case_check(pair[0]) for case, pair in best_by_case.items()}}
        carriers[key].update(demands, gov_combo=best["Gov. Combo"],
                             combo_forces={case: pair[1] for case, pair in best_by_case.items()})
    assessed = [row["Gov. UR"] for row in checks.values() if row["Gov. UR"] is not None]
    status = ("FAIL" if any(row["Status"] == "FAIL" for row in checks.values()) else
              "NOT_EVALUATED" if len(assessed) != len(checks) else "REVIEW")
    return carriers, {"status": status, "code_basis": _EC3, "grade": model.grade,
                      "max_ur": max(assessed, default=None), "members": checks}


def solve_timoshenko_workbench(model, ready, *, rust_solve=None):
    t0 = time.perf_counter()
    if model.code_basis != _EC3:
        raise ValueError("Linear Timoshenko design requires the Eurocode project basis")
    if (model.sleepers or any(s.foundation_id or s.sleeper_id for s in model.supports)
            or any(v is not None for s in model.supports for v in s.spring_directions.values())):
        raise ValueError("Linear Timoshenko requires explicit nodal restraints or bilateral springs; coupled bases need a separate analysis")
    referenced = {port for m in model.members for port in (m.ni_port, m.nj_port)}
    referenced.update(s.port_id for s in model.supports)
    referenced.update(l.target_id for l in model.interface_loads if l.target_type == "port")
    nodes = {port.id: port.xyz_m for port in model.joint_ports if port.id in referenced}
    sections = ready["sections"]
    mechanics = _mechanics(model, nodes, sections)
    actions = _primary_actions(model, mechanics, nodes, sections)
    uls, sls = (model.load_combinations[group] for group in ("ULS", "SLS")) if model.load_combinations else (
        load_combinations(model.analysis, "H" in actions, "E" in actions)
    )
    named_factors = {**uls, **sls}
    primaries = {"BASE:" + case: {"actions": rows} for case, rows in actions.items()}
    factors = {case: {"BASE:" + name: factor for name, factor in row.items() if "BASE:" + name in primaries}
               for case, row in named_factors.items()}
    combos = {case: {"kind": "WORKBENCH_COMBINATION", "action_factors": row} for case, row in factors.items()}
    support_rows = [{
        "source_node_id": sp.port_id, "restraint_6dof": sp.restraint_6dof,
        "spring_stiffness_6dof": sp.spring_stiffness_6dof or {},
    } for sp in model.supports]
    t_prepared = time.perf_counter()
    rust_receipt = None
    if rust_solve is None:
        results = solve_spatial_actions(nodes, support_rows, mechanics, primaries, combos,
                                        include_shear=True, input_sha256=compute_model_hashes(model)["canonical_sha256"],
                                        include_primaries=False)
    else:
        from core.workbench_rust import solve_timoshenko_rust
        results, rust_receipt = solve_timoshenko_rust(
            nodes, support_rows, mechanics, primaries, combos,
            gravity=model.analysis.gravity_m_s2, rust_solve=rust_solve,
        )
    t_solved = time.perf_counter()
    supports = {sp.port_id: sp.restraint_6dof[:3] for sp in model.supports}
    members, steel = _screen_members(model, sections, mechanics, results, factors, uls, primaries, supports)
    reactions, equilibrium = {}, {}
    for port in supports:
        by_class = {}
        for group, names in (("ULS", uls), ("SLS", sls)):
            vectors = {case: dict(zip(_REACTIONS, results[case]["nodes"][port]["reactions_kn_knm"])) for case in names}
            by_class.update({group: reaction_envelope(vectors), group + "_combos": vectors})
        reactions[port] = {**by_class, "envelope_is_concurrent": False, "action_basis": "support_on_structure"}
    for name, case in results.items():
        force, moment = case["residual_kn_knm"][:3], case["residual_kn_knm"][3:]
        equilibrium[name] = {"status": case["equilibrium"]["status"], "force_residual_kn": force,
                             "moment_residual_knm": moment, "force_norm_kn": math.hypot(*force),
                             "moment_norm_knm": math.hypot(*moment), "equilibrium_basis": "undeformed spatial statics"}
    displacements = {case: {port: row["displacements_m_rad"] for port, row in result["nodes"].items()}
                     for case, result in results.items()}
    shear_areas = {mid: {"Ay_m2": row["properties_si"]["AY"], "Az_m2": row["properties_si"]["AZ"],
                        "basis": row["shear_area_basis"]} for mid, row in mechanics.items()}
    area_sets = {}
    for member in model.members:
        row = shear_areas[member.id]
        key = (member.section, row["Ay_m2"], row["Az_m2"], row["basis"])
        area_sets.setdefault(key, {"section": member.section, **row})
    sls_primary = next(iter(sls))
    finished = time.perf_counter()
    return {
        **({"rust_solver": rust_receipt} if rust_receipt is not None else {}),
        "phase_timings_ms": {
            "compile": (t_prepared - t0) * 1000, "solve": (t_solved - t_prepared) * 1000,
            "results": (finished - t_solved) * 1000, "total": (finished - t0) * 1000,
        },
        "analysis_method": "Linear Timoshenko", "analysis_status": "FAIL" if steel["status"] == "FAIL" else "REVIEW",
        "frame_analysis_status": "REVIEW", "steel_design": steel, "model_gaps": ready["gaps"],
        "load_case_coverage": action_case_coverage(model, uls, sls), "material_stiffness_basis": stiffness_receipt(model),
        "analysis_warnings": ["EC3 screens concurrent section actions at discrete stations.",
                              "SLS joint movements are reported for review against project limits."],
        "timoshenko_scope": {"member_screening": "Concurrent EC3 resistance at section cuts",
                             "registered_cases": len(model.load_cases),
                             "named_combinations": len(named_factors),
                             "area_sets": list(area_sets.values())[:24], "area_set_count": len(area_sets),
                             "source_ec3_member_count": len(model.design_opts.get("staad_ec3_member_settings", {}))},
        "section_shear_areas": shear_areas,
        "component_design": {"status": "NOT_EVALUATED", "scope_declared": False},
        "reactions": reactions, "support_nodes": list(supports), "equilibrium_by_combo": equilibrium,
        "combination_factors": {"ULS": uls, "SLS": sls}, "node_coords": nodes,
        "node_displacements_all": displacements, "sls_combo": sls_primary,
        "node_disp_sls": {port: vector[:3] for port, vector in displacements[sls_primary].items()},
        "member_local_end_actions": {case: row["member_local_end_actions"] for case, row in results.items()},
        "member_end_action_basis": "Local nodal forces on the member [Fx,Fy,Fz,Mx,My,Mz] at i then j.",
        "action_contract_version": "WORKBENCH-V2", "members": members,
    }
