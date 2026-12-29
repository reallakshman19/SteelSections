"""Translate reviewed Workbench soil inputs and Rust numerical receipts."""
import json
import math
import sys

from core.contact_polygon import Contact


_TRANSPORT_ERRORS = (RuntimeError, ValueError, TypeError)
if sys.platform == "emscripten":
    from pyodide.ffi import JsException

    _TRANSPORT_ERRORS += (JsException,)


def solve_soil(soil_solve, operation, **inputs):
    try:
        wire = json.dumps({"operation": operation, "input": inputs}, allow_nan=False)
        result = json.loads(soil_solve(wire))
    except _TRANSPORT_ERRORS as exc:
        raise ValueError(f"Rust {operation} held: {exc}") from exc
    if not isinstance(result, dict):
        raise ValueError(f"Rust {operation} returned an invalid receipt")
    return result


def _finite_fields(receipt, *fields):
    if any(not isinstance(receipt.get(field), (int, float)) or
           not math.isfinite(receipt[field]) for field in fields):
        raise ValueError("Rust soil receipt contains missing or non-finite result fields")


def rigid_contact(soil_solve, foundation, net_load, force, moment):
    B, L = foundation.B_m, foundation.L_m
    stiffness = foundation.soil_k_kn_m3
    # An affine compression pressure field is invariant under a uniform k_s rescaling.
    # Settlement is withheld by the caller when the physical modulus is absent.
    receipt = solve_soil(
        soil_solve, "rigid_footing", bx_m=B, bz_m=L,
        ks=stiffness if stiffness is not None else 1.0, p_down_kn=net_load,
        mx_app_knm=-float(moment[0]), mz_app_knm=-float(moment[2]),
        hx_kn=float(force[0]), hz_kn=float(force[2]),
        mu_slide=foundation.mu_soil if foundation.mu_soil is not None else 0.0,
    )
    state = receipt.get("contact_state")
    provenance = {"backend": "rust", "operation": "rigid_footing",
                  "contact_state": state, "physical_soil_modulus_used": stiffness is not None}
    if state == "LossOfEquilibrium":
        return Contact(9999., 0., 0., (), (), 0., "NO_EQUILIBRIUM"), provenance
    if state == "Indeterminate":
        return Contact(9999., 0., 0., (), (), 0., "NONCONVERGENCE"), provenance
    if state not in {"FullContact", "PartialContactUniaxial", "PartialContactBiaxial"}:
        raise ValueError("Rust rigid footing returned an unknown contact state")
    _finite_fields(receipt, "q_max_kpa", "q_min_kpa", "contact_area_ratio", "force_balance_err_kn")
    mx_error, mz_error = receipt["moment_balance_err_knm"]
    residual = max(abs(receipt["force_balance_err_kn"]) / net_load,
                   abs(mx_error) / (net_load * L / 2), abs(mz_error) / (net_load * B / 2))
    coefficients = tuple(receipt.get("pressure_coefficients_kpa") or ())
    vertices = tuple(map(tuple, receipt.get("contact_vertices_normalized") or ()))
    if (residual > 1e-6 or not math.isfinite(residual) or len(coefficients) != 3 or len(vertices) < 3
            or not all(math.isfinite(v) for row in (coefficients, *vertices) for v in row)):
        raise ValueError("Rust rigid footing did not return equilibrated pressure geometry")
    return Contact(receipt["q_max_kpa"], receipt["q_min_kpa"], 100 * receipt["contact_area_ratio"],
                   coefficients, vertices, residual, "EQUILIBRIUM"), provenance


def sleeper_spec(s, length, ei, factored_weight, stations):
    area = s.width_m * s.depth_m
    if factored_weight < 0:
        raise ValueError("Rust Winkler sleeper requires nonnegative factored self-weight")
    return {
        "kind": "GroundWinklerRc", "length_m": length, "bearing_width_b_m": s.width_m,
        "concrete_e_kpa": 1000 * s.concrete_E_mpa, "effective_ei_knm2": ei,
        "unit_weight_kn_m3": factored_weight / area, "cross_section_area_m2": area,
        "subgrade_modulus": s.soil_k_kn_m3, "seat_positions_m": stations,
        "end_restraints": [False, False],
    }


def winkler_demands(soil_solve, s, length, ei, points, weight, divisions, couples):
    if any(abs(moment) > 1e-9 for _, moment in couples):
        raise ValueError("Rust Winkler sleeper does not support concentrated vertical bending couples")
    spec = sleeper_spec(s, length, ei, weight, [i * length / divisions for i in range(divisions + 1)])
    loads = [
        {"x_m": station, "p_down_kn": p_down,
         "provenance": {"DirectAction": {"label": "Factored action at sleeper datum"}}}
        for station, p_down in points
    ]
    raw = solve_soil(soil_solve, "winkler_sleeper", spec=spec, loads=loads,
                     include_self_weight=weight != 0, max_elem_len_m=length / divisions * (1 + 1e-10))
    if not raw.get("converged"):
        raise ValueError("Rust Winkler sleeper lost contact equilibrium or did not converge")
    fields = {
        "max_pressure_kpa":"max_bearing_pressure_kpa", "max_displacement_m":"max_settlement_m",
        "max_abs_moment_knm":"max_moment_knm", "moment_min_knm":"moment_min_knm",
        "moment_max_knm":"moment_max_knm", "max_abs_shear_kn":"max_shear_with_weight_allowance_kn",
        "force_residual_kn":"force_balance_err_kn", "moment_residual_knm":"moment_balance_err_knm",
        "mesh_segments":"n_elements",
    }
    _finite_fields(raw, *fields.values())
    load_scale = max(1., sum(abs(p_down) for _, p_down in points) + weight * length)
    if (raw["force_balance_err_kn"] > 1e-4 * load_scale or
            raw["moment_balance_err_knm"] > 1e-4 * load_scale * length):
        raise ValueError("Rust Winkler sleeper failed force or moment equilibrium")
    result = {key: raw[value] for key, value in fields.items()}
    result["contact_nodes"] = sum(p > 1e-9 for p in raw["bearing_pressure_kpa"])
    result["soil_solver"] = {"backend": "rust", "operation": "winkler_sleeper"}
    return result


def coupled_case(soil_solve, frame, inputs, links, name, factors, include_weight, coarse_h):
    factor = factors.get("D", 0.) + factors.get("H", 0.) if include_weight else 0.
    specs = [
        sleeper_spec(d["s"], d["L"], d["EI"], d["s"].unit_weight_kn_m3 *
                     d["s"].width_m * d["s"].depth_m * factor, [])
        for d in inputs
    ]
    raw = solve_soil(
        soil_solve, "coupled_sleeper", frame_model=frame, sleepers=specs, seat_links=links,
        case_id=name, primary_factors=frame["load_combinations"][name]["factors"],
        include_sleeper_self_weight=include_weight, coarse_max_elem_m=coarse_h,
        source_binding_stale=False,
    )
    meshes = {}
    for label in ("coarse", "fine"):
        mesh = raw[label]
        if not mesh.get("converged") or raw.get("holds"):
            diagnostics = raw.get("holds") or mesh.get("diagnostics") or []
            detail = ", ".join(next(iter(d.get("code") or {}), "contact") for d in diagnostics)
            raise ValueError(f"Rust coupled sleeper {label} mesh held: {detail or 'contact did not converge'}")
        frame_nodes = mesh["frame_joint_displacements"]
        forces = dict(mesh["signed_seat_forces_on_sleeper_kn"])
        if set(forces) != {link["seat_id"] for link in links} or len(mesh["sleeper_meshes"]) != len(inputs):
            raise ValueError("Rust coupled sleeper returned incomplete strip or seat coverage")
        scale = max(1., sum(abs(value) for value in forces.values()))
        _finite_fields(mesh, "frame_to_sleeper_balance_err_kn", "sleeper_to_soil_balance_err_kn")
        if max(mesh["frame_to_sleeper_balance_err_kn"], mesh["sleeper_to_soil_balance_err_kn"]) > 1e-6 * scale:
            raise ValueError("Rust coupled sleeper interface force equilibrium failed")
        if label == "fine":
            meshes["frame"] = {
                "frame_nodes_m_rad": {joint["source_ref"]: frame_nodes[str(joint["id"])] for joint in frame["joints"]},
                **{key: mesh[key] for key in (
                    "frame_free_residual", "frame_force_residual_xyz_kn", "frame_moment_residual_xyz_knm",
                )},
            }
        meshes[label] = [
            _coupled_strip(strip, d["s"].width_m, d["L"], links[d["seat_slice"]], frame_nodes, forces)
            for d, strip in zip(inputs, mesh["sleeper_meshes"])
        ]
    return meshes


def _coupled_strip(strip, width, length, links, frame_nodes, forces):
    station = strip["node_x_m"]
    settlement = strip["settlement_m"]
    pressure = strip["bearing_pressure_kpa"]
    if not len(station) == len(settlement) == len(pressure) >= 2:
        raise ValueError("Rust coupled sleeper returned invalid strip station coverage")
    spacing = [b - a for a, b in zip(station, station[1:])]
    tributary = [(a + b) / 2 for a, b in zip([0., *spacing], [*spacing, 0.])]
    seat_w = [-frame_nodes[str(link["frame_joint_id"])][1] for link in links]
    seat_force = [forces[link["seat_id"]] for link in links]
    fields = {
        "max_pressure_kpa": "max_bearing_pressure_kpa", "max_abs_moment_knm": "max_moment_knm",
        "max_abs_shear_kn": "max_shear_kn", "force_residual_kn": "force_balance_err_kn",
        "moment_residual_knm": "moment_balance_err_knm", "mesh_segments": "n_elements",
        "iterations": "iterations",
    }
    _finite_fields(strip, *fields.values(), "moment_min_knm", "moment_max_knm", "total_applied_down_kn")
    if not all(math.isfinite(v) for rows in (station, settlement, pressure, seat_w, seat_force) for v in rows):
        raise ValueError("Rust coupled sleeper returned a non-finite ordinate")
    scale = max(1., abs(strip["total_applied_down_kn"]), sum(map(abs, seat_force)))
    if (strip["force_balance_err_kn"] > 1e-6 * scale or
            strip["moment_balance_err_knm"] > 1e-6 * scale * max(1., length)):
        raise ValueError("Rust coupled sleeper independent strip force or moment equilibrium failed")
    # The existing coupled cut-action convention reverses the independent sleeper signs.
    return dict(
        {key: strip[value] for key, value in fields.items()},
        station_m=station, settlement_m=settlement, pressure_kpa=pressure,
        ground_reaction_kn=[p * width * trib for p, trib in zip(pressure, tributary)],
        seat_settlement_m=seat_w, seat_force_down_kn=seat_force,
        moment_min_knm=-strip["moment_max_knm"], moment_max_knm=-strip["moment_min_knm"],
        max_abs_settlement_m=max(map(abs, settlement)),
        contact_nodes=sum(p * width * trib > 1e-8 for p, trib in zip(pressure, tributary)),
    )
