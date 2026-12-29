"""Bridge a prepared Workbench frame to the Rust structural solver."""
from __future__ import annotations

import json
import math
from time import perf_counter
from typing import Callable

import numpy as np

from core.spatial_axes import rust_member_beta

DOFS = ("DX", "DY", "DZ", "RX", "RY", "RZ")
WRENCH = ("FX", "FY", "FZ", "MX", "MY", "MZ")


def _coordinates(node):
    return [float(node.X), float(node.Y), float(node.Z)]


def _support(node, p_delta):
    fixed = [bool(getattr(node, f"support_{dof}")) for dof in DOFS]
    if any(getattr(node, f"Enforced{dof}") is not None for dof in DOFS):
        raise ValueError(f"Rust frame does not support prescribed movement at {node.name}")
    springs = []
    for dof, constrained in zip(DOFS, fixed):
        stiffness, direction, active = getattr(node, f"spring_{dof}")
        if stiffness is None:
            springs.append(None)
            continue
        if constrained or not math.isfinite(stiffness) or stiffness <= 0:
            raise ValueError(f"Rust frame requires positive springs on free DOFs at {node.name}")
        if direction is None and active is True:
            kind = "Bilateral"
        elif p_delta and direction == "-":
            kind = {"CompressionOnly": {"compression_sign": -1.0}}
        elif p_delta and direction == "+":
            kind = {"TensionOnly": {"tension_sign": 1.0}}
        elif direction in ("-", "+"):
            raise ValueError(f"Rust frame does not support unilateral springs at {node.name}")
        else:
            raise ValueError(f"Rust frame does not support this spring state at {node.name}")
        springs.append([float(stiffness), kind])
    if any(fixed) or any(springs):
        return {"joint_id": node.ID + 1, "fixed": fixed, "springs": springs, "prescribed_disp": [None] * 6}
    return None


def _component_vector(axis, value):
    result = [0.0, 0.0, 0.0]
    result["XYZ".index(axis)] = float(value)
    return result


def _member_actions(member):
    for direction, value, station, case in member.PtLoads:
        key = direction.upper()
        if key not in WRENCH:
            raise ValueError(f"Rust frame does not support point action {direction} at {member.name}")
        basis = "Global" if direction.isupper() else "Local"
        vector = _component_vector(key[1], value)
        if key.startswith("F"):
            yield case, {"PointForce": {"basis": basis, "force_kn": vector, "x_m": float(station)}}
        else:
            yield case, {"PointCouple": {"basis": basis, "couple_knm": vector, "x_m": float(station)}}
    for direction, w0, w1, x0, x1, case, _self_weight in member.DistLoads:
        if x0 == x1:
            continue  # PyNite can create a zero-measure interval at a subdivision boundary.
        key = direction.upper()
        if key not in WRENCH[:3]:
            raise ValueError(f"Rust frame does not support distributed action {direction} at {member.name}")
        yield case, {"TrapezoidalForce": {
            "basis": "Global" if direction.isupper() else "Local",
            "w_start_kn_m": _component_vector(key[1], w0),
            "w_end_kn_m": _component_vector(key[1], w1),
            "x_start_m": float(x0), "x_end_m": float(x1),
        }}


def _lower_frame(model, p_delta_max_iter=None):
    p_delta = p_delta_max_iter is not None
    materials = {
        name: {"id": index, "name": name, "e_kpa": float(mat.E), "g_kpa": float(mat.G), "nu": float(mat.nu),
               "unit_weight_kn_m3": float(mat.rho), "provenance": "application-material"}
        for index, (name, mat) in enumerate(model.materials.items(), 1)
    }
    sections = {
        name: {"id": index, "designation": name, "catalog_provenance": "application-elastic-section",
               "eligibility": "ElasticReferenceOnly", "axis_swapped": False,
               "ax_m2": float(sec.A), "ix_m4": float(sec.J), "iy_m4": float(sec.Iy), "iz_m4": float(sec.Iz),
               "depth_y_m": 0.0, "width_z_m": 0.0}
        for index, (name, sec) in enumerate(model.sections.items(), 1)
    }
    joints = [{"id": node.ID + 1, "coords_m": _coordinates(node), "source_ref": node.name}
              for node in model.nodes.values()]
    supports = [item for node in model.nodes.values() if (item := _support(node, p_delta)) is not None]

    primary = {}
    case_prefix = "primary:"
    while any(name.startswith(case_prefix) for name in model.load_combos):
        case_prefix = "_" + case_prefix

    def load_case(name):
        key = case_prefix + name
        if key not in primary:
            primary[key] = {"id": key, "state": "Active", "joint_wrenches": {}, "port_wrenches": {}, "segment_actions": {}}
        return primary[key]

    for node in model.nodes.values():
        for direction, value, case in node.NodeLoads:
            values = load_case(case)["joint_wrenches"].setdefault(str(node.ID + 1), [0.0] * 6)
            values[WRENCH.index(direction)] += float(value)

    segments, members = [], []
    for index, member in enumerate(model.members.values(), 1):
        if member.tension_only or member.comp_only:
            raise ValueError(f"Rust frame does not support one-sided member behavior at {member.name}")
        length = float(member.L())
        if not length > 0 or not member.sub_members:
            raise ValueError(f"Rust frame could not prepare member {member.name}")
        station = 0.0
        ids = []
        for sub in member.sub_members.values():
            start = station / length
            station += float(sub.L())
            segment_id = sub.ID + 1
            ids.append(segment_id)
            segments.append({
                "id": segment_id, "physical_member_id": index,
                "span_fraction_start": start, "span_fraction_end": min(station / length, 1.0),
                "node_i": sub.i_node.ID + 1, "node_j": sub.j_node.ID + 1,
                "material_id": materials[sub.material.name]["id"], "section_id": sections[sub.section.name]["id"],
                "beta_rad": rust_member_beta(_coordinates(sub.i_node), _coordinates(sub.j_node), sub.T()[:3, :3], sub.name),
                "is_truss": False, "releases": [bool(value) for value in sub.Releases],
            })
            for case, action in _member_actions(sub):
                load_case(case)["segment_actions"].setdefault(str(segment_id), []).append(action)
        members.append({
            "id": index, "role": "frame", "start_joint": member.i_node.ID + 1, "end_joint": member.j_node.ID + 1,
            "physical_span_m": length, "segment_ids": ids, "is_cantilever": False,
        })

    combinations = {}
    for name, combo in model.load_combos.items():
        factors = [(load_case(case)["id"], float(factor)) for case, factor in combo.factors.items()]
        if not factors:
            factors = [(load_case("__application_zero__")["id"], 0.0)]
        combinations[name] = {"id": name, "group": "application", "factors": factors}

    return {
        "schema": "ss-ir-v1",
        "analysis_mode": "PDeltaSmallRotation" if p_delta else "LinearStatic",
        **({"workbench_p_delta_max_iter": p_delta_max_iter} if p_delta else {}),
        "formulation": "EulerBernoulli",
        "gravity_m_s2": 9.80665, "joints": joints, "ports": [], "materials": list(materials.values()),
        "sections": list(sections.values()), "physical_members": members, "segments": segments,
        "supports": supports, "primary_loads": primary, "load_combinations": combinations,
    }


def _vector(value, count, label):
    if (not isinstance(value, list) or len(value) != count
            or any(type(x) not in (float, int) or not math.isfinite(x) for x in value)):
        raise ValueError(f"Malformed Rust frame vector for {label}")
    return value


def _rows(case, field, names, count):
    rows = case.get(field)
    if not isinstance(rows, dict) or rows.keys() != names:
        raise ValueError(f"Incomplete Rust frame {field} for {case.get('case_id')}")
    for name, values in rows.items():
        _vector(values, count, name)
    return rows


def _spring_state(supports, node_names, displacements):
    active_nodes = set()
    directional_count = 0
    for support in supports:
        name = node_names[support["joint_id"]]
        for dof, spring in enumerate(support["springs"]):
            if spring is None:
                continue
            _, kind = spring
            if kind == "Bilateral":
                active_nodes.add(name)
                continue
            direction = kind.get("CompressionOnly") or kind["TensionOnly"]
            sign = next(iter(direction.values()))
            if sign * displacements[name][dof] >= -1e-12:
                active_nodes.add(name)
                directional_count += 1
    return active_nodes, directional_count


def _p_delta_receipt(receipt, name, limit, active_count, n_free, displacements):
    if not isinstance(receipt, dict):
        raise ValueError(f"Missing Rust P-Delta convergence receipt for {name}")
    certificate = receipt.get("tangent_certificate")
    if certificate == "NoFreeDegreesOfFreedom" and n_free == 0:
        tangent_status = "NO_FREE_DOFS"
        tangent_valid = not active_count and all(not any(row) for row in displacements.values())
    else:
        positive = certificate.get("PositiveDefinite") if isinstance(certificate, dict) else None
        if not isinstance(positive, dict):
            raise ValueError(f"Rust P-Delta did not certify the final tangent for {name}")
        smallest, largest = _vector([positive.get("min_pivot"), positive.get("max_pivot")], 2, name)
        tangent_valid = n_free > 0 and 0 < smallest <= largest
        tangent_status = "VERIFIED_POSITIVE"
    residual_f, residual_m, tolerance_f, tolerance_m = _vector(
        [receipt.get(k) for k in (
            "free_force_max_kn", "free_moment_max_knm", "force_tolerance_kn", "moment_tolerance_knm",
        )], 4, name,
    )
    iterations = receipt.get("iterations")
    if (receipt.get("status") != "Converged" or not tangent_valid
            or type(iterations) is not int or not 1 <= iterations <= limit
            or receipt.get("iteration_limit") != limit
            or not 0 <= residual_f <= tolerance_f or tolerance_f <= 0
            or not 0 <= residual_m <= tolerance_m or tolerance_m <= 0
            or receipt.get("active_directional_springs") != active_count):
        raise ValueError(f"Invalid Rust P-Delta convergence receipt for {name}")
    return {**receipt, "status": "CONVERGED", "tangent_stiffness_status": tangent_status}


def _restore_frame(model, payload, bundle):
    if bundle.get("engine") not in {"rust-native", "rust-wasm"} or bundle.get("schema_version") != "ss-ir-v1":
        raise ValueError("Unrecognized Rust frame result envelope")
    if any(row.get("severity") == "Error" for row in bundle["diagnostics"]):
        raise ValueError("Rust frame reported a blocking analysis error")
    p_delta = payload["analysis_mode"] == "PDeltaSmallRotation"
    cases = bundle["combinations"]
    if cases.keys() != model.load_combos.keys():
        raise ValueError("Rust frame did not return every named combination")
    names = model.nodes.keys()
    segments = {str(seg["id"]) for seg in payload["segments"]}
    support_rows = {node.ID + 1: node.name for node in model.nodes.values()}
    fixed = {support_rows[spec["joint_id"]] for spec in payload["supports"] if any(spec["fixed"])}
    convergence = {}
    rust_convergence = bundle.get("p_delta_convergence_by_combo")
    if p_delta and (not isinstance(rust_convergence, dict) or rust_convergence.keys() != cases.keys()):
        raise ValueError("Rust frame did not certify every named P-Delta combination")
    max_force_error = max_moment_error = 0.0

    for name, case in cases.items():
        if case.get("case_id") != name:
            raise ValueError(f"Rust frame returned an incorrect case identifier for {name}")
        displacements = _rows(case, "joint_displacements", names, 6)
        ends = _rows(case, "segment_end_forces_local", segments, 12)
        fixed_reactions = _rows(case, "fixed_reactions", fixed, 6)
        sprung, active_count = _spring_state(payload["supports"], support_rows, displacements)
        spring_reactions = _rows(case, "spring_reactions", sprung, 6)
        if p_delta:
            convergence[name] = _p_delta_receipt(
                rust_convergence[name], name, payload["workbench_p_delta_max_iter"], active_count,
                bundle["timings"]["n_free_dofs"], displacements,
            )
        _rows(case, "prescribed_reactions", set(), 6)
        force_error = max(map(abs, _vector(case["force_balance_err_kn"], 3, f"{name} force balance")))
        moment_error = max(map(abs, _vector(case["moment_balance_err_knm"], 3, f"{name} moment balance")))
        force_scale = max((abs(row[i]) for row in ends.values() for i in (0, 1, 2, 6, 7, 8)), default=0)
        moment_scale = max((abs(row[i]) for row in ends.values() for i in (3, 4, 5, 9, 10, 11)), default=0)
        # Rust's second-order moment diagnostic uses equivalent nodal loads.
        # The Workbench separately evaluates physical loads on displaced geometry.
        if not p_delta and (force_error > 1e-6 + 1e-8 * force_scale or moment_error > 1e-6 + 1e-8 * moment_scale):
            raise ValueError(f"Rust frame equilibrium failed for {name}")
        max_force_error = max(max_force_error, force_error)
        max_moment_error = max(max_moment_error, moment_error)

        vector = np.zeros((6 * len(model.nodes), 1))
        for node_name, node in model.nodes.items():
            displacement = displacements[node_name]
            vector[6*node.ID:6*node.ID+6, 0] = displacement
            for dof, value in zip(DOFS, displacement):
                getattr(node, dof)[name] = value
            r_fixed = fixed_reactions.get(node_name, [0.0] * 6)
            r_spring = spring_reactions.get(node_name, [0.0] * 6)
            for dof, a, b in zip(WRENCH, r_fixed, r_spring):
                getattr(node, f"Rxn{dof}")[name] = a + b
        model._D[name] = vector
    model.solution = "P-Delta" if p_delta else "Linear"
    if p_delta:
        for member in model.members.values():
            submembers = list(member.sub_members.values())
            for sub in submembers:
                segment_id = str(sub.ID + 1)
                end_actions = {name: np.array(case["segment_end_forces_local"][segment_id]).reshape(12, 1)
                               for name, case in cases.items()}

                def from_rust(combo_name="Combo 1", *, table=end_actions):
                    # Native diagrams start with each segment's final end actions.
                    return table[combo_name].copy()

                sub.f = from_rust

            def member_from_rust(combo_name="Combo 1", *, first=submembers[0], last=submembers[-1]):
                first_end = first.f(combo_name)
                if first is last:
                    return first_end
                # The first and last segments share the physical member axes.
                return np.vstack((first_end[:6], last.f(combo_name)[6:]))

            # The signed physical-member table calls PhysMember.f directly.
            member.f = member_from_rust
    return max_force_error, max_moment_error, convergence


def solve_prepared_frame(model, rust_solve: Callable[[str], str], *, p_delta_max_iter: int | None = None) -> dict:
    """Solve the assembled frame in Rust and supply existing PyNite recovery."""
    from Pynite import Analysis

    if any((model.springs, model.quads, model.plates, model.meshes, model.shear_walls, model.mats)):
        raise ValueError("Rust frame supports beam-column members and nodal support springs")
    # The packaged application pins PyNite. Its preparation routine creates the
    # exact subdivisions, per-submember loads, releases, and active case tables.
    started = perf_counter()
    Analysis._prepare_model(model)
    payload = _lower_frame(model, p_delta_max_iter)
    text = json.dumps(payload, allow_nan=False, separators=(",", ":"))
    sent = perf_counter()
    bundle = json.loads(rust_solve(text))
    received = perf_counter()
    max_force_error, max_moment_error, convergence = _restore_frame(model, payload, bundle)
    return {
        "engine": bundle["engine"], "schema": bundle["schema_version"], "formulation": payload["formulation"],
        "analysis_mode": payload["analysis_mode"], "timings_ms": bundle["timings"],
        "prepare_and_encode_ms": (sent - started) * 1000, "solve_round_trip_ms": (received - sent) * 1000,
        "restore_ms": (perf_counter() - received) * 1000,
        "max_force_equilibrium_residual_kn": max_force_error,
        "max_moment_equilibrium_residual_knm": max_moment_error,
        **({"p_delta_convergence_by_combo": convergence} if p_delta_max_iter is not None else {}),
    }
