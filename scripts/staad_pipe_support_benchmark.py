"""Replay the owner-provided Pipe Support decks through the STAAD import API.

Run from the repository root with python -m scripts.staad_pipe_support_benchmark.
The native binary reader is qualified against the companion text results and
linear combinations in this corpus before any binary results are used.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import re
import struct

from core.design_api import design_json
from core.staad_import import STRENGTH_ENVELOPE_TYPES, SourceError


INCH_M = 0.0254
KIP_KN = 4.4482216152605
RECORD = struct.Struct("<I6f")
DISPLACEMENT_SCALES = (INCH_M, INCH_M, INCH_M, 1.0, 1.0, 1.0)
REACTION_SCALES = (KIP_KN,) * 3 + (KIP_KN * INCH_M,) * 3
NUMBER = r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][-+]?[0-9]+)?"
DISPLACEMENTS = re.compile(r"MAXIMUM DISPLACEMENTS \(\s*CM\s*/RADIANS\)\s*\(LOADING\s+(\d+)\)")
REACTIONS = re.compile(r"TOTAL REACTION LOAD\(\s*KN\s+METE\s*\)\s*SUMMARY\s*\(LOADING\s+(\d+)\s*\)")
EXTREMUM = re.compile(r"^\s*(R?[XYZ])\s*=\s*(" + NUMBER + r")\s+(\d+)\s*$", re.M)
FORCE = re.compile(r"SUMMATION FORCE-([XYZ])\s*=\s*(" + NUMBER + r")")
MOMENT = re.compile(r"\bM([XYZ])\s*=\s*(" + NUMBER + r")")
STRENGTH_RESULT = re.compile(
    r"^[ \t]*(\d+)[ \t]+ST[ \t]+\S+[ \t]+\(EUROPEAN SECTIONS\)[ \t]*\n"
    r"[ \t]+(PASS|FAIL)[ \t]+(\S+)[ \t]+(" + NUMBER + r")[ \t]+(\d+)",
    re.M,
)
DISPLACEMENT_COMPONENTS = ("X", "Y", "Z", "RX", "RY", "RZ")
REACTION_COMPONENTS = ("FX", "FY", "FZ", "MX", "MY", "MZ")
DISPLACEMENT_ZERO = 1e-8  # m or rad
REACTION_ZERO = 1e-4  # kN or kNm
RELATIVE_LIMIT = 0.10
EC3_MEAN_MINIMUM = 0.05  # Native utilization floor used by the owner-provided audit.


def native_rows(companion, case_ids, node_ids, scales):
    path, data = companion
    expected_size = RECORD.size * len(case_ids) * len(node_ids)
    if len(data) != expected_size:
        raise ValueError(f"Unexpected native record count in {path.name}")
    rows = iter(RECORD.iter_unpack(data))
    result = {}
    for case in case_ids:
        block = {}
        for _ in node_ids:
            node, *components = next(rows)
            node = str(node)
            if node not in node_ids or node in block or not all(map(math.isfinite, components)):
                raise ValueError(f"Invalid native node or component in {path.name}, case {case}")
            block[node] = tuple(value * factor for value, factor in zip(components, scales))
        result[case] = block
    return result


def verify_combinations(result, combinations):
    for case, record in combinations.items():
        factors = record["factors"]
        for node, vector in result[case].items():
            for component, actual in enumerate(vector):
                terms = [factor * result[parent][node][component] for parent, factor in factors.items()]
                expected = math.fsum(terms)
                roundoff = 16 * 2**-23 * math.fsum(abs(term) for term in terms)
                if abs(actual - expected) > max(roundoff, 1e-10):
                    raise ValueError(f"Native result combination {case} disagrees at node {node}")


def reaction_resultant(nodes, reactions):
    terms = []
    for node, (fx, fy, fz, mx, my, mz) in reactions.items():
        x, y, z = nodes[node]["xyz_source_m"]
        terms.append((fx, fy, fz, mx + y*fz - z*fy, my + z*fx - x*fz, mz + x*fy - y*fx))
    return [math.fsum(values) for values in zip(*terms)]


def qualify_native(source, companions):
    if source["up_axis"] != "Y":
        raise ValueError("The Pipe Support native reference profile requires source Y-up coordinates")
    _, native_text = companions[".anl"]
    text = native_text.decode("cp1252", errors="replace")
    cases = {**source["load_cases"], **source["combinations"]}
    order = sorted(cases, key=lambda case: cases[case]["record_id"])
    displacement = native_rows(companions[".dsp"], order, source["nodes"], DISPLACEMENT_SCALES)
    reaction = native_rows(companions[".rea"], order, source["supports"], REACTION_SCALES)
    disp_headers = {m[1]: m for m in DISPLACEMENTS.finditer(text)}
    reaction_headers = {m[1]: m for m in REACTIONS.finditer(text)}
    if not disp_headers or disp_headers.keys() != reaction_headers.keys():
        raise ValueError("Missing matching STAAD displacement and reaction summaries")
    if not disp_headers.keys() <= source["load_cases"].keys():
        raise ValueError("Native summary case is absent from the source primaries")

    for case, header in disp_headers.items():
        extrema = EXTREMUM.findall(text[header.end():header.end()+1024])[:6]
        if tuple(component for component, _, _ in extrema) != DISPLACEMENT_COMPONENTS:
            raise ValueError(f"Incomplete printed displacement extrema for case {case}")
        for i, (_, printed, node) in enumerate(extrema):
            expected = float(printed) * (0.01 if i < 3 else 1.0)
            maximum = max(abs(values[i]) for values in displacement[case].values())
            actual = 0.0 if node == "0" else displacement[case][node][i]
            if not math.isclose(actual, expected, rel_tol=5e-6, abs_tol=1e-10) or not math.isclose(
                maximum, abs(expected), rel_tol=5e-6, abs_tol=1e-10
            ):
                raise ValueError(f"Native displacement disagrees with the text result in case {case}, node {node}")
        r_header = reaction_headers[case]
        if r_header.end() >= header.start():
            raise ValueError(f"Unexpected native reaction summary order in case {case}")
        r_text = text[r_header.end():header.start()]
        printed = {**{"F"+axis: float(v) for axis, v in FORCE.findall(r_text)},
                   **{"M"+axis: float(v) for axis, v in MOMENT.findall(r_text)}}
        if printed.keys() != set(REACTION_COMPONENTS):
            raise ValueError(f"Incomplete printed reaction resultant for case {case}")
        for key, actual in zip(REACTION_COMPONENTS, reaction_resultant(source["nodes"], reaction[case])):
            if not math.isclose(actual, printed[key], rel_tol=1e-7, abs_tol=0.011):
                raise ValueError(f"Native reaction disagrees with the text result in case {case}, {key}")

    combinations = source["combinations"]
    verify_combinations(displacement, combinations)
    verify_combinations(reaction, combinations)
    return {
        "status": "COMPANION_RESULTS_CHECKED",
        "text_primary_case_ids": list(disp_headers),
        "combination_case_ids": list(combinations),
        "primary_cases_without_text_summary": [case for case in source["load_cases"] if case not in disp_headers],
        "reference_checks": {
            "printed_displacement_extrema": 6 * len(disp_headers),
            "printed_reaction_resultants": 6 * len(reaction_headers),
            "linear_displacement_and_reaction_combinations": len(combinations),
        },
    }, displacement, reaction


def relative_error_report(pairs, zero_tolerance):
    relative = []
    near_zero_count = 0
    near_zero_failures = 0
    for actual, reference in pairs:
        error = abs(actual - reference)
        if abs(reference) <= zero_tolerance:
            near_zero_count += 1
            near_zero_failures += error > zero_tolerance
        else:
            relative.append(error / abs(reference))
    return {
        "mean_absolute_relative_error": math.fsum(relative) / len(relative) if relative else None,
        "maximum_absolute_relative_error": max(relative, default=None),
        "relative_count": len(relative),
        "near_zero_count": near_zero_count,
        "near_zero_failures": near_zero_failures,
        "absolute_tolerance_near_zero": zero_tolerance,
    }


def critical_displacements(path, cases, native, solved):
    keys = {
        (case, max(native[case], key=lambda node: abs(native[case][node][axis])), axis)
        for case in cases for axis in range(3)
    }
    watchpoints = {("7", "24", 1)} if "Steam MF" in path.name else set()
    keys.update(watchpoints)
    failures = []
    audit = []
    worst = None
    for case, node, axis in sorted(keys, key=lambda row: (int(row[0]), int(row[1]), row[2])):
        reference = native[case][node][axis]
        actual = solved[case]["nodes"][node]["displacements_m_rad"][axis]
        tolerance = DISPLACEMENT_ZERO if abs(reference) <= DISPLACEMENT_ZERO else abs(reference) * RELATIVE_LIMIT
        comparison = {
            "case_id": case, "node_id": node, "axis": DISPLACEMENT_COMPONENTS[axis],
            "native_m": reference, "steelsections_m": actual,
            "absolute_error_m": abs(actual - reference), "tolerance_m": tolerance,
        }
        if (case, node, axis) in watchpoints:
            audit.append(comparison)
        if worst is None or comparison["absolute_error_m"] / tolerance > worst["absolute_error_m"] / worst["tolerance_m"]:
            worst = comparison
        if comparison["absolute_error_m"] > tolerance:
            failures.append(comparison)
    return {"comparison_count": len(keys), "worst_comparison": worst, "audit_watchpoints": audit, "failures": failures}


def compare_ec3(source, result, anl, source_path):
    strength_cases = {str(case) for envelope in source["design"]["envelopes"].values()
                      if envelope["type"] in STRENGTH_ENVELOPE_TYPES for case in envelope["case_ids"]}
    references = {}
    native_failed = set()
    text = anl.decode("cp1252", errors="replace").replace("\r\n", "\n")
    for member, status, clause, ratio, case in STRENGTH_RESULT.findall(text):
        if case not in strength_cases:
            continue
        if status == "FAIL":
            native_failed.add(member)
        if member not in references or float(ratio) > references[member]["ratio"]:
            references[member] = {"status": status, "clause": clause, "ratio": float(ratio), "case_id": case}
    checks = result["members"]
    matched = references.keys() & checks.keys()
    measure = {member for member in matched if references[member]["ratio"] >= EC3_MEAN_MINIMUM}
    errors = {
        member: (checks[member]["utilization"] - references[member]["ratio"]) / references[member]["ratio"]
        for member in measure
    }
    mean = math.fsum(abs(error) for error in errors.values()) / len(errors) if errors else None
    critical = {max(references, key=lambda member: references[member]["ratio"])} if references else set()
    if "Steam MF" in source_path.name:
        critical.add("16")
    if "Rev02_input Rev03" in source_path.name:
        critical.add("43")
    critical_comparisons = []
    critical_failures = []
    for member in sorted(critical, key=int):
        if member not in matched:
            critical_failures.append({"member_id": member, "reason": "Missing matched source strength check"})
            continue
        comparison = {"member_id": member, "native": references[member], "steelsections": checks[member]}
        critical_comparisons.append(comparison)
        if checks[member]["utilization"] < (1-RELATIVE_LIMIT) * references[member]["ratio"]:
            critical_failures.append(comparison)
    low_utilization_errors = [abs(checks[key]["utilization"] - references[key]["ratio"]) for key in matched - measure]
    return {
        "mean_absolute_relative_error": mean, "mean_reference_count": len(measure),
        "mean_native_utilization_floor": EC3_MEAN_MINIMUM, "below_mean_floor_count": len(low_utilization_errors),
        "below_mean_floor_max_absolute_error": max(low_utilization_errors, default=None),
        "native_strength_check_count": len(references), "matched_strength_check_count": len(matched),
        "native_failed_count": len(native_failed),
        "false_pass_member_ids": sorted(
            (key for key in matched & native_failed if checks[key]["within_source_limit"]),
            key=int,
        ),
        "false_fail_member_ids": sorted(
            (key for key in matched - native_failed if not checks[key]["within_source_limit"]),
            key=int,
        ),
        "unmatched_member_ids": sorted(references.keys() - matched, key=int),
        "critical_comparisons": critical_comparisons, "critical_failures": critical_failures,
        "strength_review_holds": result["holds"],
        "largest_relative_errors": [
            {"member_id": member, "relative_error": errors[member],
             "native": references[member], "steelsections": checks[member]}
            for member in sorted(errors, key=lambda key: (-abs(errors[key]), int(key)))[:8]
        ],
    }


def steam_single_support_spot(source, mapped, anl, *, solve_template_frame=None):
    """Rebuild PS-34184 with the template's supported concurrent joint loads."""
    from core.analysis_settings import AnalysisSettings
    from core.eurocode_check import check_member_ec3
    from core.frame_solver import build_and_solve
    from core.frame_topology import PipeLoad, SupportInput
    from core.staad_european_sections import source_design_section

    solve_template_frame = solve_template_frame or build_and_solve
    post = mapped["mechanics"]["25"]
    section = source_design_section(post)
    positions = {node: source["nodes"][str(node)]["xyz_source_m"] for node in (33, 34, 35, 36)}
    height = positions[34][1] - positions[33][1]
    width = positions[36][0] - positions[35][0]

    def solve_template(case_id):
        joint_forces = {}
        excluded = Counter()
        gravity = 0.0
        for case, factor in mapped["result_combinations"][case_id]["action_factors"].items():
            for action in mapped["source_cases"][case]["actions"]:
                if action.get("basis") == "EXPLICIT_SOURCE_SELFWEIGHT" and action.get("member") == 25:
                    gravity += factor * abs(action["start_kn_m"][1]) / section.mass_kg_m * 1000
                elif action["kind"] == "JOINT" and action["node"] in (34, 35, 36):
                    values = joint_forces.setdefault(action["node"], [0.0] * 3)
                    for i, force in enumerate(action["force_kn"]):
                        values[i] += factor * force
                    if any(action["moment_knm"]):
                        excluded["joint moments"] += 1
                elif action.get("member") in (25, 26, 27):
                    excluded[action.get("basis", action["kind"])] += 1
        pipes = tuple(PipeLoad(str(node), (positions[node][0] - positions[35][0]) / width, -fy, fz, fx)
                      for node, (fx, fy, fz) in joint_forces.items())
        factors = {"D": 1, "T": 1, "W": 1}
        combinations = {kind: {f"{kind} LC{case_id}": factors} for kind in ("ULS", "SLS")}
        analysis = AnalysisSettings(
            elastic_modulus_mpa=post["material_si"]["E"] / 1000,
            poisson_ratio=post["material_si"]["POISSON"], gravity_m_s2=gravity,
            combinations_json=json.dumps(combinations),
        )
        template = SupportInput("T-Post", height, width, section.name, section.name, 0.0, 0.0, 0.0,
                                pipe_loads=pipes, analysis=analysis)
        return solve_template_frame(template, {section.name: section}), excluded

    strength, excluded = solve_template("210")
    service, service_excluded = solve_template("110")
    member = strength["members"]["Post_1"]
    legacy = check_member_ec3(section, member, grade="S275")
    text = anl.decode("cp1252", errors="replace").replace("\r\n", "\n")
    native = re.search(
        r"^[ \t]*25[ \t]+ST[ \t]+HE340B[^\n]*\n[ \t]+PASS[ \t]+\S+[ \t]+(" + NUMBER + r")[ \t]+210[ \t]*\n"
        r"[ \t]+(" + NUMBER + r")[ \t]+C[ \t]+(" + NUMBER + r")[ \t]+(" + NUMBER + r")",
        text, re.M,
    )
    native_service = re.search(
        r"^[ \t]*25[ \t]+ST[ \t]+HE340B[^\n]*\n[ \t]+PASS[ \t]+(" + NUMBER + r")[ \t]+"
        + NUMBER + r"[ \t]+" + NUMBER + r"[ \t]+110\b", text, re.M,
    )
    if not native or not native_service:
        raise ValueError("Missing native PS-34184 strength or deflection summary")
    return {
        "case_id": "210", "member_id": "25",
        "single_support": {"compression_kn": member["F_comp_kn"], "major_knm": member["Mx_knm"],
                           "minor_knm": member["My_knm"], "S275_legacy_utilization": legacy["Gov. UR"]},
        "native": {"compression_kn": float(native[2]), "major_knm": float(native[4]),
                   "minor_knm": float(native[3]), "utilization": float(native[1])},
        "excluded_source_actions_by_type": excluded,
        "service": {
            "case_id": "110", "single_support_peak_translation_mm": service["deflection_peak"]["max_mm"],
            "native_member_deflection_mm": float(native_service[1]) * 1000,
            "excluded_source_actions_by_type": service_excluded,
        },
    }


def compare_assembly_topology(source, model):
    def xyz(point):
        x, y, z = point
        return (x, y, z) if source["up_axis"] == "Y" else (x, z, -y)

    expected_nodes = {f"STAAD-N{key}": xyz(row["xyz_source_m"]) for key, row in source["nodes"].items()}
    actual_nodes = {row["id"]: tuple(row["xyz_m"]) for row in model["joint_ports"]}
    expected_members = {f"STAAD-M{key}": (f'STAAD-N{row["i"]}', f'STAAD-N{row["j"]}') for key, row in source["members"].items()}
    actual_members = {row["id"]: (row["ni_port"], row["nj_port"]) for row in model["members"]}
    permutation = (0, 1, 2, 3, 4, 5) if source["up_axis"] == "Y" else (0, 2, 1, 3, 5, 4)
    expected_supports = {f"STAAD-N{key}": [row["fixed"][i] for i in permutation] for key, row in source["supports"].items()}
    actual_supports = {row["port_id"]: row["restraint_6dof"] for row in model["supports"]}
    expected_releases = {(f'STAAD-M{row["member"]}', row["end"]): row["released"] for row in source["releases"]}
    actual_releases = {(row["id"], end): row[key] for row in model["members"]
                       for end, key in (("START", "releases_i"), ("END", "releases_j")) if any(row[key])}
    trusses = {row["id"] for row in model["members"] if row["provenance"].get("analysis_member_kind") == "TRUSS"}
    return {
        "joint_coordinates": expected_nodes == actual_nodes, "member_incidence": expected_members == actual_members,
        "support_restraints": expected_supports == actual_supports, "end_releases": expected_releases == actual_releases,
        "truss_ids": trusses == {f"STAAD-M{key}" for key in source["trusses"]},
    }


def rebuild_authored_assembly(source, source_text, output_path=None):
    model = json.loads(design_json(json.dumps({
        "command": "workbench_staad_rebuild", "source_text": source_text, "source_sha256": source["source_sha256"],
    })))
    if output_path:
        output_path.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps(model, allow_nan=False, sort_keys=True)
        (output_path / ("assembly-" + source["source_sha256"][:8] + ".json")).write_text(serialized, encoding="utf-8")
    return model


def replay_authored_assembly(source, source_text, output_path=None):
    # Replay the portable document through the regular Solve button's command.
    model = rebuild_authored_assembly(source, source_text, output_path)
    reply = json.loads(design_json(json.dumps({"command": "workbench_solve", "workbench": model}, sort_keys=True)))
    return project_authored_assembly(source, model, reply)


def project_authored_assembly(source, model, reply):
    result = reply["result"]
    shape = {"nodes": len(model["joint_ports"]), "members": len(model["members"]), "supports": len(model["supports"]),
             "primary_cases": len(model["load_cases"]), "result_rows": len(result["node_displacements_all"]),
             "point_loads": len(model["interface_loads"]), "line_loads": len(model["member_line_loads"]),
             "axial_trusses": sum(row["provenance"].get("analysis_member_kind") == "TRUSS" for row in model["members"]),
             "released_members": sum(any(row["releases_i"] + row["releases_j"]) for row in model["members"]),
             "sections": sorted(row["name"] for row in model["custom_sections"]),
             "explicit_zero_cases": [case for case, row in model["load_cases"].items() if row["zero"]],
             "equilibrium_cases_passed": sum(row["status"] == "PASS" for row in result["equilibrium_by_combo"].values()),
             "canonical_sha256": reply["input_sha256"], "solver": reply["solver"]}
    shape["topology_checks"] = compare_assembly_topology(source, model)
    shape["schedule_matches_source"] = (
        all(shape["topology_checks"].values()) and shape["primary_cases"] == len(source["load_cases"])
        and shape["result_rows"] == len(source["load_cases"]) + len(source["combinations"])
        and shape["equilibrium_cases_passed"] == shape["result_rows"]
    )
    solved = {}
    for case, nodes in result["node_displacements_all"].items():
        vectors = {}
        for node, displacement in nodes.items():
            support = result["reactions"].get(node)
            if support is None:
                reaction = [0.0] * 6
            else:
                named = {**support["ULS_combos"], **support["SLS_combos"]}[case]
                reaction = [named[k] for k in ("Fx_kn", "Fy_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm")]
            vectors[node.removeprefix("STAAD-N")] = {"displacements_m_rad": displacement, "reactions_kn_knm": reaction}
        solved[case.removeprefix("STAAD_")] = {"nodes": vectors}
    members = {}
    holds = []
    for member, row in result["steel_design"]["members"].items():
        source_member = member.removeprefix("STAAD-M")
        if row.get("Gov. UR") is None:
            holds.append({"member": source_member, "reason": row.get("reason", "Utilization held")})
            continue
        members[source_member] = {"utilization": row["Gov. UR"], "case_id": row["Gov. Combo"].removeprefix("STAAD_"),
                                  "station_m": row["Station (m)"], "within_source_limit": row["Status"] != "FAIL",
                                  "limit": row["Utilization limit"], "clause": row.get("Governing clause")}
    return {"method": "LINEAR_3D_TIMOSHENKO", "results": solved, "assembly": shape,
            "ec3_design_review": {"members": members, "holds": holds}}


def score_native_solution(path, source, native, displacements, reactions, anl, solution, *, authored=False):
    solved = solution["results"]
    output = {}
    cases = native["text_primary_case_ids"] + native["combination_case_ids"]
    for name, refs, field, tolerance in (
        ("displacement", displacements, "displacements_m_rad", DISPLACEMENT_ZERO),
        ("reaction", reactions, "reactions_kn_knm", REACTION_ZERO),
    ):
        pairs = (pair for case in cases for node, expected in refs[case].items()
                 for pair in zip(solved[case]["nodes"][node][field], expected))
        output[name] = relative_error_report(pairs, tolerance)
    output["critical_displacement"] = critical_displacements(path, cases, displacements, solved)
    output["ec3"] = compare_ec3(source, solution["ec3_design_review"], anl, path)
    missed = [
        label for label, metric in (("reaction mean", output["reaction"]),
                                     ("displacement mean", output["displacement"]),
                                     ("EC3 mean", output["ec3"]))
        if metric["mean_absolute_relative_error"] is None or metric["mean_absolute_relative_error"] > RELATIVE_LIMIT
    ]
    if authored and not solution["assembly"]["schedule_matches_source"]:
        missed.append("editable assembly schedule")
    if output["critical_displacement"]["failures"]:
        missed.append("critical displacements")
    design = output["ec3"]
    if design["critical_failures"]:
        missed.append("critical EC3 utilization")
    if design["false_pass_member_ids"]:
        missed.append("zero false passes")
    if not design["native_strength_check_count"] or design["unmatched_member_ids"] or design["strength_review_holds"]:
        missed.append("EC3 strength coverage")
    output["benchmark_acceptance"] = {"passed": not missed, "unmet": missed}
    return output


def replay_model(path, root, compare, *, authored=False, output_path=None):
    source_bytes = path.read_bytes()
    source_text = source_bytes.decode("utf-8")
    output = {"source_path": path.relative_to(root).as_posix(),
              "source_file_sha256": hashlib.sha256(source_bytes).hexdigest()}
    try:
        preview = json.loads(design_json(json.dumps({
            "command": "workbench_staad_import_preview", "source_text": source_text,
            "basis": {"code_basis": "EUROCODE_EN1993_EN1992", "grade": "S275"},
        })))
    except SourceError as error:
        return {**output, "import_status": "SOURCE_ERROR", "reason": str(error)}
    source, mapped = preview["source"], preview["mapped"]
    output.update({
        "import_status": source["parse_status"],
        "source_elastic_ready": mapped["source_elastic_ready"],
        "node_count": len(source["nodes"]),
        "member_count": len(source["members"]),
        "primary_case_count": len(source["load_cases"]),
        "result_combination_count": len(source["combinations"]),
        "holds": Counter(item["reason"] for item in mapped["holds"]),
    })
    siblings = {p.suffix.lower(): p for p in path.parent.iterdir() if p.stem == path.stem and p.is_file()}
    if ".anl" not in siblings:
        return {**output, "native": {"status": "INPUT_ONLY"}}
    try:
        companions = {ext: (siblings[ext], siblings[ext].read_bytes()) for ext in (".anl", ".dsp", ".rea")}
        native, displacements, reactions = qualify_native(source, companions)
        output["native"] = {
            **native,
            "file_sha256": {ext: hashlib.sha256(data).hexdigest() for ext, (_, data) in companions.items()},
        }
    except (KeyError, OSError, ValueError) as error:
        return {**output, "native": {"status": "REFERENCE_HOLD", "reason": str(error)}}

    if compare:
        if not mapped["source_elastic_ready"]:
            return {**output, "source_solve_status": "IMPORT_HOLD"}
        try:
            if authored:
                solution = replay_authored_assembly(source, source_text, output_path)
                output["assembly"] = solution["assembly"]
            else:
                solution = json.loads(design_json(json.dumps({
                    "command": "workbench_staad_import_solve", "source_text": source_text,
                    "source_sha256": source["source_sha256"], "review_ec3": True,
                })))
        except (SourceError, ValueError) as error:
            return {**output, "source_solve_status": "SOLVE_HOLD", "solve_reason": str(error)}
        output.update({"source_solve_status": "SOLVED", "source_elastic_method": solution["method"]})
        output.update(score_native_solution(path, source, native, displacements, reactions,
                                            companions[".anl"][1], solution, authored=authored))
        if "Steam MF" in path.name and "25" in mapped["mechanics"] and "210" in mapped["result_combinations"]:
            try:
                output["single_support_spot"] = steam_single_support_spot(source, mapped, companions[".anl"][1])
            except (KeyError, ValueError) as error:
                output["single_support_spot"] = {"status": "SPOT_CHECK_HOLD", "reason": str(error)}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--compare", action="store_true", help="Solve models that pass source import qualification")
    parser.add_argument("--rebuild", action="store_true", help="Benchmark the editable RMS and Cooler Workbench assemblies")
    parser.add_argument("--assembly-output-dir", type=Path, help="Save rebuilt Workbench JSON for local UI replay")
    args = parser.parse_args()
    decks = sorted(path for path in args.directory.rglob("*") if path.is_file() and path.suffix.lower() == ".std")
    if not decks:
        parser.error("directory contains no STAAD .std decks")
    if args.rebuild:
        decks = [path for path in decks if path.stem in {
            "PS_Habur RMS_Rev02_input Rev03", "PS_Habur Cooler Support_Rev03",
        }]
        if len(decks) != 2:
            parser.error("RMS and Cooler benchmark decks are both required")
    report = {
        "dependencies": {name: version(name) for name in ("PyniteFEA", "numpy", "scipy")},
        "models": [replay_model(path, args.directory, args.compare or args.rebuild,
                                authored=args.rebuild, output_path=args.assembly_output_dir) for path in decks],
    }
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
