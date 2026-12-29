"""Lower authored Timoshenko mechanics to Rust and verify the returned elastic demands."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations as coordinate_combinations
import json
import math

import numpy as np

from core.spatial_axes import rust_member_beta
from core.staad_import_actions import action_resultant
from core.workbench_shear_3d import gauges


_DOFS = ("DX", "DY", "DZ", "RX", "RY", "RZ")
_BASIS = "Global"


def _frame_ir(nodes, support_rows, mechanics, gravity):
    joint_ids = {node: index for index, node in enumerate(nodes, 1)}
    segment_ids = {member: index for index, member in enumerate(mechanics, 1)}
    sections, materials, physical, segments = {}, {}, [], []
    for name, row in mechanics.items():
        sid = segment_ids[name]
        start, end = row["source_nodes"]
        i, j = joint_ids[start], joint_ids[end]
        props = row["properties_si"]
        prop_key = tuple(props[key] for key in ("AX", "AY", "AZ", "IX", "IY", "IZ", "YD", "ZD"))
        if prop_key not in sections:
            sections[prop_key] = {
                "id": len(sections) + 1, "designation": row.get("section_name", name),
                "catalog_provenance": row["shear_area_basis"], "eligibility": "ElasticReferenceOnly",
                "axis_swapped": False, "ax_m2": props["AX"], "ay_m2": props["AY"], "az_m2": props["AZ"],
                "ix_m4": props["IX"], "iy_m4": props["IY"], "iz_m4": props["IZ"],
                "depth_y_m": props["YD"], "width_z_m": props["ZD"], "root_radius_m": None,
            }
        e, g = (row["material_si"][key] for key in ("E", "G"))
        if (e, g) not in materials:
            materials[e, g] = {
                "id": len(materials) + 1, "name": "Workbench elastic material", "e_kpa": e,
                "g_kpa": g, "nu": e / (2 * g) - 1, "unit_weight_kn_m3": 0,
                "fy_kpa": None, "fu_kpa": None, "provenance": "Workbench analysis settings",
            }
        truss = row["member_kind"] == "TRUSS"
        physical.append({
            "id": sid, "role": "truss" if truss else "frame",
            "start_joint": i, "end_joint": j, "physical_span_m": row["length_m"],
            "segment_ids": [sid], "is_cantilever": False,
        })
        segments.append({
            "id": sid, "physical_member_id": sid, "span_fraction_start": 0, "span_fraction_end": 1,
            "node_i": i, "node_j": j, "material_id": materials[e, g]["id"],
            "section_id": sections[prop_key]["id"],
            "beta_rad": rust_member_beta(nodes[start], nodes[end], row["axes_rows_canonical"], name),
            "is_truss": truss, "releases": [*row["release_start"], *row["release_end"]],
        })

    supports = {}
    for row in support_rows:
        node = row["source_node_id"]
        support = supports.setdefault(node, {
            "joint_id": joint_ids[node], "fixed": [False] * 6,
            "prescribed_disp": [None] * 6, "springs": [None] * 6,
        })
        support["fixed"] = [a or b for a, b in zip(support["fixed"], row["restraint_6dof"])]
        for dof, stiffness in row["spring_stiffness_6dof"].items():
            support["springs"][_DOFS.index(dof)] = [stiffness, "Bilateral"] if stiffness else None

    model = {
        "schema": "ss-ir-v1", "formulation": "Timoshenko", "analysis_mode": "LinearStatic", "gravity_m_s2": gravity,
        "joints": [{"id": jid, "coords_m": nodes[node], "source_ref": node} for node, jid in joint_ids.items()],
        "ports": [], "materials": list(materials.values()), "sections": list(sections.values()),
        "physical_members": physical, "segments": segments, "supports": list(supports.values()),
    }
    return model, joint_ids, segment_ids, supports


def _condition_rotational_gauges(model, joints, supports, mechanics):
    """Pin an independent set of coordinates for each disconnected rotation subspace."""
    positions = {node: joint_id - 1 for node, joint_id in joints.items()}
    labels = list(joints)
    fixed = set()
    springs = np.zeros(6 * len(joints))
    for node, support in supports.items():
        offset = positions[node] * 6
        fixed.update(offset + d for d, state in enumerate(support["fixed"]) if state)
        for d, spring in enumerate(support["springs"]):
            if spring is not None:
                springs[offset + d] = spring[0]
    elements = []
    for row in mechanics.values():
        start, end = row["source_nodes"]
        elements.append({
            "i": positions[start], "j": positions[end], "axial_only": row["member_kind"] == "TRUSS",
            "axes": row["axes_rows_canonical"], "rel": [*row["release_start"], *row["release_end"]],
        })
    _, inactive = gauges(len(joints), fixed, springs, elements)
    by_node = defaultdict(list)
    for position, direction in inactive:
        by_node[labels[position]].append(direction)
    if not by_node:
        return supports, {}

    solver_supports = {node: {**row, "fixed": row["fixed"].copy()} for node, row in supports.items()}
    adjustment = {}
    for node, directions in by_node.items():
        basis = np.asarray(directions)
        support = solver_supports.setdefault(node, {
            "joint_id": joints[node], "fixed": [False] * 6,
            "prescribed_disp": [None] * 6, "springs": [None] * 6,
        })
        eligible = [axis for axis in range(3)
                    if not support["fixed"][3 + axis] and support["springs"][3 + axis] is None]
        # Each candidate row set determines these nullspace modes uniquely.
        # The largest minimum singular value avoids a poorly conditioned pin choice.
        axes = max(coordinate_combinations(eligible, len(directions)),
                   key=lambda choice: np.linalg.svd(basis[:, choice], compute_uv=False)[-1])
        pins = tuple(3 + axis for axis in axes)
        for d in pins:
            support["fixed"][d] = True
        adjustment[node] = basis, pins

    model["supports"] = list(solver_supports.values())
    return solver_supports, adjustment


def _member_action(action):
    kind = action["kind"]
    if kind == "LINE":
        return {"TrapezoidalForce": {
            "basis": _BASIS, "x_start_m": action["start_m"], "x_end_m": action["end_m"],
            "w_start_kn_m": action["start_kn_m"], "w_end_kn_m": action["end_kn_m"],
        }}
    if kind == "CON":
        return {"PointForce": {"basis": _BASIS, "x_m": action["station_m"], "force_kn": action["vector"]}}
    if kind == "CMOM":
        return {"PointCouple": {"basis": _BASIS, "x_m": action["station_m"], "couple_knm": action["vector"]}}
    raise ValueError(f"Workbench Rust does not support {kind} member actions. Select the Python solver.")


def _lower_primaries(joint_ids, segment_ids, primaries, mechanics, points, datum):
    cases, resultants = {}, {}
    for name, primary in primaries.items():
        joints, elements = defaultdict(lambda: np.zeros(6)), defaultdict(list)
        absolute, signed = np.zeros(6), np.zeros(6)
        for action in primary["actions"]:
            if action["kind"] == "JOINT":
                joints[joint_ids[action["node"]]] += action["force_kn"] + action["moment_knm"]
            else:
                elements[segment_ids[action["member"]]].append(_member_action(action))
            term = action_resultant({"mechanics": mechanics}, action, points)
            signed += term
            term[3:] -= np.cross(datum, term[:3])
            absolute += abs(term)
        cases[name] = {
            "id": name, "state": "Active", "selfweight_factor_y": None,
            "joint_wrenches": {key: value.tolist() for key, value in joints.items()},
            "port_wrenches": {}, "segment_actions": dict(elements),
        }
        resultants[name] = signed, absolute
    return cases, resultants


def _vectors(raw, keys, width, label):
    if not isinstance(raw, dict) or raw.keys() != keys:
        raise ValueError(f"Workbench Rust returned incomplete or unexpected {label}")
    for vector in raw.values():
        if (not isinstance(vector, list) or len(vector) != width
                or not all(type(x) in (int, float) and math.isfinite(x) for x in vector)):
            raise ValueError(f"Workbench Rust returned invalid {label}")
    return raw


def _adapt_case(name, raw, cases, points, datum, supports, solver_supports, adjustment, segment_ids, resultants):
    if not isinstance(raw, dict) or raw.get("case_id") != name:
        raise ValueError(f"Workbench Rust returned an invalid case {name!r}")
    label = f"for {name!r}"
    displacements = _vectors(raw.get("joint_displacements"), points.keys(), 6, f"joint displacements {label}")
    segment_names = {str(i): name for name, i in segment_ids.items()}
    ends = _vectors(raw.get("segment_end_forces_local"), segment_names.keys(), 12, f"member end actions {label}")
    fixed_ports, spring_ports = set(), set()
    factors = cases["action_factors"]
    if factors:
        for node, support in solver_supports.items():
            if any(support["fixed"]):
                fixed_ports.add(node)
            if any(spring is not None and not fixed for fixed, spring in zip(support["fixed"], support["springs"])):
                spring_ports.add(node)
    fixed = _vectors(raw.get("fixed_reactions"), fixed_ports, 6, f"fixed reactions {label}")
    springs = _vectors(raw.get("spring_reactions"), spring_ports, 6, f"spring reactions {label}")
    _vectors(raw.get("prescribed_reactions"), set(), 6, f"prescribed reactions {label}")

    for node, (basis, pins) in adjustment.items():
        # A reaction on a numerical pin would balance a load that the frame
        # cannot carry. Do not include these pins in physical equilibrium.
        if node in fixed:
            reactions = fixed[node]
            if any(abs(reactions[d]) > 1e-8 for d in pins):
                raise ValueError(f"Workbench Rust moment applied on disconnected rotational gauge at {node!r} {label}")
            for d in pins:
                reactions[d] = 0.0
        rotation = np.asarray(displacements[node][3:])
        displacements[node][3:] = (rotation - basis.T @ (basis @ rotation)).tolist()

    zero = np.zeros(6)
    reaction = {
        node: np.asarray(fixed.get(node, zero)) + springs.get(node, zero) for node in supports
    }
    applied, absolute = np.zeros(6), np.zeros(6)
    for primary, factor in factors.items():
        a, scale = resultants[primary]
        applied += factor * a
        absolute += abs(factor) * scale
    resultant = np.zeros(6)
    for node, r in reaction.items():
        term = np.r_[r[:3], r[3:] + np.cross(points[node], r[:3])]
        resultant += term
        term[3:] -= np.cross(datum, term[:3])
        absolute += abs(term)
    residual = applied + resultant
    about_datum = np.r_[residual[:3], residual[3:] - np.cross(datum, residual[:3])]
    if not (np.isfinite(residual).all() and np.isfinite(absolute).all()
            and np.all(abs(about_datum) <= np.maximum(1e-7, 1e-8 * absolute))):
        raise ValueError(f"Workbench Rust physical equilibrium failed for combination {name!r}")
    return {
        "kind": cases["kind"],
        "nodes": {node: {"displacements_m_rad": vector, "reactions_kn_knm": reaction.get(node, zero).tolist()}
                  for node, vector in displacements.items()},
        "member_local_end_actions": {segment_names[sid]: vector for sid, vector in ends.items()},
        "applied_kn_knm": applied.tolist(), "reaction_kn_knm": resultant.tolist(),
        "residual_kn_knm": residual.tolist(), "equilibrium": {"status": "PASS"},
    }


def solve_timoshenko_rust(nodes, support_rows, mechanics, primaries, combinations, *, gravity, rust_solve):
    """Return app-native result shapes without accepting Rust design decisions."""
    model, joints, segments, supports = _frame_ir(nodes, support_rows, mechanics, gravity)
    solver_supports, adjustment = _condition_rotational_gauges(model, joints, supports, mechanics)
    points = {node: np.asarray(coords, dtype=float) for node, coords in nodes.items()}
    datum = next(iter(points.values()))
    model["primary_loads"], resultants = _lower_primaries(joints, segments, primaries, mechanics, points, datum)
    model["load_combinations"] = {
        name: {"id": name, "group": "WORKBENCH", "factors": list(case["action_factors"].items())}
        for name, case in combinations.items()
    }
    encoded = rust_solve(json.dumps(model, separators=(",", ":"), allow_nan=False))
    bundle = json.loads(encoded)
    if (not isinstance(bundle, dict) or bundle.get("schema_version") != "ss-ir-v1"
            or bundle.get("engine") not in {"rust-native", "rust-wasm"}):
        raise ValueError("Workbench Rust returned an incompatible results bundle")
    solved = bundle.get("combinations")
    if not isinstance(solved, dict) or solved.keys() != combinations.keys():
        raise ValueError("Workbench Rust returned incomplete or unexpected load combinations")
    results = {
        name: _adapt_case(name, solved[name], case, points, datum, supports, solver_supports, adjustment, segments, resultants)
        for name, case in combinations.items()
    }
    return results, {"engine": bundle["engine"], "formulation": "Timoshenko", "analysis_mode": "LinearStatic",
                     "timings_ms": bundle.get("timings", {})}
