"""Build editable Workbench assemblies from qualified linear STAAD schedules."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import math

from core.analysis_settings import AnalysisSettings
from core.staad_european_sections import REFERENCE_PREFIX, author_pipe_section, european_authoring_catalogue
from core.staad_import import SourceError
from core.staad_import_actions import map_actions
from core.staad_import_design import _member_settings, _strength_cases
from core.workbench_schema import ProjectModel, validate_solve_ready
from core.workbench_validation import ACTIONS


def _primary_id(case):
    return "STAAD_P" + str(case)


def _result_id(case):
    return "STAAD_" + str(case)


def _source_design_schedule(source, mechanics):
    design = source["design"]
    assignments, lengths, grades = {}, {}, set()
    for group in design["parameter_sets"]:
        if group["code"] != "EN 1993-1-1:2005":
            raise SourceError("Editable assembly requires source EN 1993-1-1:2005 design")
        settings = defaultdict(dict)
        for parameter in group["parameters"]:
            for member in parameter["members"]:
                settings[str(member)][parameter["name"]] = parameter["value_si"]
        for check in group["checks"]:
            cases = _strength_cases(check["load_list"], design["envelopes"])
            if not cases:
                continue
            for key in map(str, check["members"]):
                if key in assignments or settings[key].get("TRACK") == 4:
                    raise SourceError(f"Member {key}: multiple or service-only STAAD strength assignments need review")
                grade, _, forces, options = _member_settings(mechanics[key], settings[key])
                grades.add(grade)
                lengths[key] = {k: forces[k] for k in ("Le_x_m", "Le_y_m", "L_ltb_m")}
                assignments[key] = {"cases": [_result_id(c) for c in cases],
                                    "limit": settings[key].get("RATIO", 1.0), "options": options}
    if len(grades) != 1 or assignments.keys() != mechanics.keys():
        raise SourceError("Editable assembly needs one source design grade and a strength assignment on every member")
    return grades.pop(), assignments, lengths


def _author_properties(mechanics, members, design_lengths):
    references = {row["name"]: row for row in european_authoring_catalogue()["sections"]}
    sections = {}
    for member in members:
        key = str(member["provenance"]["source_member_id"])
        row = mechanics[key]
        source = row["source_property"]
        reference = row.get("source_elastic_section_reference")
        if reference is not None:
            name = REFERENCE_PREFIX + reference["designation"]
            sec = references[name]
        elif source["kind"] == "PARAMETRIC_PIPE":
            sec = author_pipe_section("", source["outer_diameter_m"], source["inner_diameter_m"])
            name = sec["name"]
        else:
            raise SourceError(f"Member {key} needs an exact section with geometry and design moduli")
        reverse_axes = row["properties_si"]["IY"] > row["properties_si"]["IZ"]
        member.update(design_lengths[key], section=name, rotated_90=reverse_axes)
        if row.get("member_kind") == "TRUSS":
            member["pinned"] = True
            member["provenance"]["analysis_member_kind"] = "TRUSS"
        sections[name] = sec
    return list(sections.values())


def _load_schedule(mapped, nodes):
    point, line, temperature, cases, provenance = [], [], [], {}, {}
    for case_id, case in mapped["source_cases"].items():
        case_key = _primary_id(case_id)
        cases[case_key] = {"name": case["title"] or f"STAAD primary {case_id}", "category": "other",
                           "zero": not case["actions"]}
        for index, action in enumerate(case["actions"], 1):
            kind = action["kind"]
            ident = f"STAAD-{case_id}-{index}"
            provenance[ident] = {"record_id": action["source_record_id"], "case_id": case_id,
                                 "basis": action.get("basis", kind)}
            if kind == "JOINT":
                target = f'STAAD-N{action["node"]}'
                xyz, ratio, target_type = nodes[target], None, "port"
                values = action["force_kn"] + action["moment_knm"]
            else:
                target = f'STAAD-M{action["member"]}'
                member = mapped["mechanics"][str(action["member"])]
                length = member["length_m"]
                if kind == "THERMAL":
                    temperature.append({"id": ident, "member_id": target, "case_id": case_key,
                                        **{key: action[key] for key in ("alpha", "delta", "gradient_y", "gradient_z")}})
                    continue
                if kind == "LINE":
                    line.append({"id": ident, "member_id": target, "axes": "global",
                                 "start_ratio": action["start_m"] / length, "end_ratio": action["end_m"] / length,
                                 "actions_by_case": {case_key: {key: action[key] for key in ("start_kn_m", "end_kn_m")}}})
                    continue
                ratio = action["station_m"] / length
                start, end = (nodes[f"STAAD-N{node}"] for node in member["source_nodes"])
                xyz = [a + ratio * (b-a) for a, b in zip(start, end)]
                target_type = "member"
                values = action["vector"] + [0.0]*3 if kind == "CON" else [0.0]*3 + action["vector"]
            point.append({"id": ident, "label": f'STAAD record {action["source_record_id"]}', "target_type": target_type,
                          "target_id": target, "xyz_m": xyz, "station_ratio": ratio, "interface_kind": "shoe",
                          "action_reference": "target", "eccentricity_xyz_m": [0.0, 0.0, 0.0],
                          "actions_by_case": {case_key: dict(zip(ACTIONS, values))}})
    return point, line, temperature, cases, provenance


def rebuild_workbench(source):
    """Materialize a new canonical assembly, with source lineage and editable actions."""
    mapped = map_actions(source)
    if not mapped["source_elastic_ready"] or mapped["source_elastic_method"] != "LINEAR_3D_TIMOSHENKO":
        raise SourceError("Editable EC3 assembly requires a qualified linear Timoshenko source")
    graph = deepcopy(mapped["geometry"])
    mechanics = mapped["mechanics"]
    grade, profiles, lengths = _source_design_schedule(source, mechanics)
    material_bases = {(row["material_si"]["E"], row["material_si"].get("POISSON"), row["material_si"]["G"])
                      for row in mechanics.values()}
    if len(material_bases) != 1:
        raise SourceError("Editable assembly requires a common elastic modulus and Poisson ratio")
    elastic, poisson, shear = material_bases.pop()
    if poisson is None or not math.isclose(shear, elastic / (2 * (1 + poisson)), rel_tol=1e-12):
        raise SourceError("Editable assembly needs a matching source E, G and Poisson ratio")
    sections = _author_properties(mechanics, graph["members"], lengths)
    nodes = {port["id"]: port["xyz_m"] for port in graph["joint_ports"]}
    for support in graph["supports"]:
        support.pop("source_record_id")
        support.pop("source_node_id")
    point, line, temperature, cases, provenance = _load_schedule(mapped, nodes)
    strength = {case for profile in profiles.values() for case in profile["cases"]}
    combinations = {"ULS": {}, "SLS": {}}
    for case_id, row in {**mapped["source_cases"], **mapped["result_combinations"]}.items():
        name = _result_id(case_id)
        combinations["ULS" if name in strength else "SLS"][name] = {
            _primary_id(parent): factor for parent, factor in row["action_factors"].items()
        }
    model = {
        "schema": "steel-sections/workbench-v2", "project_id": "STAAD-Assembly-" + source["source_sha256"][:8],
        "units": "kN-m-deg", "axes": {"X": "transverse", "Y": "vertical", "Z": "longitudinal"},
        "code_basis": "EUROCODE_EN1993_EN1992", "grade": grade, "weld_leg_mm": 8,
        "analysis": AnalysisSettings(elastic_modulus_mpa=elastic/1000, poisson_ratio=poisson).to_dict(),
        "grid": {key: sorted({p[i] for p in nodes.values()}) for i, key in enumerate(
            ("x_stations_m", "y_elevations_m", "z_stations_m"))},
        **graph, "foundations": [], "sleepers": [], "array_defs": [], "array_instances": [],
        "interface_loads": point, "member_line_loads": line, "load_cases": cases,
        "load_combinations": combinations, "custom_sections": sections,
        "design_opts": {"staad_ec3_member_settings": {f"STAAD-M{key}": profile for key, profile in profiles.items()}},
        "metadata": {"include_self_weight": False, "analysis_method": "timoshenko",
                     "staad_rebuild": {
                         "source_sha256": source["source_sha256"],
                         "groups": source["groups"], "design": source["design"],
                         "source_materials": source["materials"], "source_wind_profiles": source["wind_profiles"],
                         "source_floor_applications": {case: row["oneway"] for case, row in source["load_cases"].items() if row.get("oneway")},
                         "analysis_stages": {"analysis": source["analysis"], "changes": source["changes"]},
                         "primary_titles": {case: row["title"] for case, row in mapped["source_cases"].items()},
                         "combination_titles": {case: row["title"] for case, row in mapped["result_combinations"].items()},
                         "action_provenance": provenance,
                     }},
    }
    if temperature:
        model["design_opts"]["timoshenko_temperature_loads"] = temperature
    validate_solve_ready(ProjectModel.from_dict(model))
    return model
