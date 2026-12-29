"""Linear source analysis for shear-flexible beams and axial STAAD members."""
from __future__ import annotations

import numpy as np

from core.staad_import import SourceError
from core.staad_import_actions import action_resultant
from core.workbench_shear_3d import DOFS, GAUSS, H, matrices, solve_prepared


def source_element(key, row, index, include_shear):
    properties = row["properties_si"]
    material = row["material_si"]
    length = row["length_m"]
    i, j = (index[str(node)] for node in row["source_nodes"])
    axes = np.asarray(row["axes_rows_canonical"])
    area = properties["AX"]
    modulus, shear_modulus = material["E"], material["G"]
    inertia_y, inertia_z = properties["IY"], properties["IZ"]
    axial_only = row.get("member_kind") == "TRUSS"
    releases = np.asarray(row["release_start"] + row["release_end"], dtype=bool)
    ay, az = (properties.get("AY"), properties.get("AZ")) if include_shear and not axial_only else (None, None)
    if axial_only:
        if releases[[0, 1, 2, 6, 7, 8]].any():
            raise ValueError(f"Axial truss {key}: translational end releases need review")
        # Legacy pinned-frame rotations already have no stiffness on this element.
        releases = np.zeros(12, dtype=bool)
        stiffness = np.zeros((12, 12))
        stiffness[np.ix_((0, 6), (0, 6))] = modulus * area / length * np.array([[1, -1], [-1, 1]])
    else:
        stiffness = matrices(length, modulus, shear_modulus, area, properties["IX"], inertia_y, inertia_z, ay, az)
    return {
        "id": key, "L": length, "E": modulus, "G": shear_modulus, "A": area,
        "Iy": inertia_y, "Iz": inertia_z, "Ay": ay, "Az": az, "axial_only": axial_only,
        "i": i, "j": j, "axes": axes, "T": np.kron(np.eye(4), axes), "k": stiffness,
        "idx": np.r_[np.arange(6*i, 6*i+6), np.arange(6*j, 6*j+6)],
        "rel": releases, "weight": 0.0,
    }


def member_actions(action, length):
    kind = action["kind"]
    if kind == "LINE":
        start, end = action["start_m"], action["end_m"]
        start_load = np.asarray(action["start_kn_m"])
        difference = np.asarray(action["end_kn_m"]) - start_load
        half = (end - start) / 2
        for point, weight in zip(*GAUSS):
            ratio = (point + 1) / 2
            yield (start + ratio * (end - start)) / length, np.r_[(start_load + ratio * difference) * half * weight, np.zeros(3)]
    elif kind == "CON":
        yield action["station_m"] / length, np.r_[action["vector"], np.zeros(3)]
    else:
        yield action["station_m"] / length, np.r_[np.zeros(3), action["vector"]]


def solve_spatial_actions(nodes, support_rows, mechanics, primaries, combinations, *, include_shear, input_sha256, include_primaries=True):
    """Solve primary actions and signed linear combinations on one spatial graph."""
    ids = list(map(str, nodes))
    points = np.asarray(list(nodes.values()))
    node_vectors = dict(zip(nodes, points))
    index = {node: i for i, node in enumerate(ids)}
    fixed, supports = set(), {}
    spring = np.zeros(len(ids) * 6)
    for row in support_rows:
        name = str(row["source_node_id"])
        i = index[name]
        supports[name] = i
        fixed.update(6*i+j for j, restrained in enumerate(row["restraint_6dof"]) if restrained)
        for dof, stiffness in row["spring_stiffness_6dof"].items():
            spring[6*i+DOFS.index(dof)] = stiffness

    elements = {
        key: source_element(key, row, index, include_shear)
        for key, row in mechanics.items()
    }
    primary_actions = {}
    totals = {}
    for case_id, case in primaries.items():
        nodal = []
        member = []
        equivalent = {}
        total = np.zeros(6)
        for action in case["actions"]:
            total += action_resultant({"mechanics": mechanics}, action, node_vectors)
            if action["kind"] == "JOINT":
                nodal.append((index[str(action["node"])], np.asarray(action["force_kn"] + action["moment_knm"])))
            elif action["kind"] == "THERMAL":
                key = str(action["member"])
                element = elements[key]
                flexure = np.array([element["Iy"], element["Iz"]])
                curvature = np.array([action["curvature_y_per_m"], action["curvature_z_per_m"]])
                axial = element["A"] * action["axial_strain"]
                resultants = element["E"] * np.r_[axial, 0.0, 0.0, 0.0, flexure * curvature]
                local = equivalent.setdefault(key, np.zeros(12))
                local[:6] -= resultants
                local[6:] += resultants
            else:
                key = str(action["member"])
                member.extend((key, position, vector) for position, vector in member_actions(action, elements[key]["L"]))
        for key, position, vector in member:
            element = elements[key]
            if key not in equivalent:
                equivalent[key] = np.zeros(12)
            equivalent[key] += H(element, position).T @ (element["T"][:6, :6] @ vector)
        primary_actions[case_id] = nodal, member, equivalent
        totals[case_id] = total

    results = {}
    linear_context = {}
    cases = {**primaries, **combinations} if include_primaries else combinations
    for case_id, case in cases.items():
        factors = case["action_factors"]
        nodal = []
        case_elements = {key: {**element, "loads": [], "local_equivalent": np.zeros(12)} for key, element in elements.items()}
        applied = np.zeros(6)
        for base, factor in factors.items():
            if factor == 0:
                continue
            base_nodal, base_member, base_equivalent = primary_actions[base]
            nodal.extend((i, vector * factor) for i, vector in base_nodal)
            for key, position, vector in base_member:
                case_elements[key]["loads"].append((position, vector * factor))
            for key, vector in base_equivalent.items():
                case_elements[key]["local_equivalent"] += factor * vector
            applied += totals[base] * factor
        prepared = (None, ids, points, list(case_elements.values()), {}, nodal, fixed, spring, supports, factors)
        try:
            solved = solve_prepared(prepared, {"method": "linear_shear_3d"}, input_sha256=input_sha256,
                                    linear_context=linear_context)
        except ValueError as error:
            raise SourceError(f"Source case {case_id}: {error}") from error
        reactions = solved["support_reactions_kn_knm"]
        resultant = np.zeros(6)
        for node, vector in reactions.items():
            resultant[:3] += vector[:3]
            resultant[3:] += np.asarray(vector[3:]) + np.cross(points[index[node]], vector[:3])
        results[case_id] = {
            "kind": case["kind"],
            "nodes": {
                node: {"displacements_m_rad": vector, "reactions_kn_knm": reactions.get(node, [0.0] * 6)}
                for node, vector in solved["node_displacements_m_rad"].items()
            },
            "member_local_end_actions": {key: row["local_end_actions"] for key, row in solved["member_actions"].items()},
            "applied_kn_knm": applied.tolist(),
            "reaction_kn_knm": resultant.tolist(),
            "residual_kn_knm": (applied + resultant).tolist(),
            "equilibrium": solved["equilibrium"],
        }
    return results


def solve_source_spatial(draft):
    geometry = draft["geometry"]
    method = draft["source_elastic_method"]
    results = solve_spatial_actions(
        {row["provenance"]["source_node_id"]: row["xyz_m"] for row in geometry["joint_ports"]},
        geometry["supports"], draft["mechanics"], draft["source_cases"], draft["result_combinations"],
        include_shear=method == "LINEAR_3D_TIMOSHENKO", input_sha256=draft["source_sha256"],
    )
    return {
        "schema": "steel-sections/staad-source-elastic-result/v1",
        "source_sha256": draft["source_sha256"],
        "method": method, "results": results,
        "design_status": "NOT_EVALUATED", "external_validation": "STAAD_PRO_NOT_RUN",
    }
