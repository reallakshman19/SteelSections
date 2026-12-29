"""Verify the public Workbench P-Delta route against a beam-column and Bentley output.

Run from the repository root, with the Rust Python extension installed:
python -m scripts.verify_workbench_pdelta --staad-dir PATH --out pd-verification.json
"""
from __future__ import annotations

import argparse
import json
from math import isfinite, pi, sqrt, tan, tanh
from pathlib import Path
import re

from core.analysis_settings import AnalysisSettings
from core.design_api import design_json
from core.workbench_schema import InterfaceLoad, JointPort, PhysicalMember, ProjectModel, SupportAssembly


KIP_KN = 4.4482216152605
INCH_M = 0.0254
BENTLEY_DIRECT = (
    "https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v19/en/"
    "GUID-4E631D44-D7D9-497E-85C5-ABFA4E11CF76.html"
)
BENTLEY_LARGE_DELTA = (
    "https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v19/en/"
    "GUID-A271BC6F-0313-4D0A-8388-114D259A493F.html"
)
REFERENCE_TOLERANCE = 0.01
PYTHON_PARITY_TOLERANCE = 0.001


def cantilever_constants(length, ei, axial):
    """Return tip compliance and base moment per unit transverse tip force."""
    if axial == 0:
        return length**3 / (3 * ei), length
    k = sqrt(abs(axial) / ei)
    if axial > 0:
        if k * length >= pi / 2:
            raise ValueError("Closed-form reference must be below Euler buckling")
        return (tan(k * length) - k * length) / (k * axial), tan(k * length) / k
    return (k * length - tanh(k * length)) / (k * abs(axial)), tanh(k * length) / k


def column(length, axial, lateral, *, modulus_mpa, inertia, area, tip_z_restraint=False, spring=None):
    # Only the axial area and X-Y plane bending properties enter the witness.
    # Other section dimensions are synthetic. This is no steel design benchmark.
    section = {
        "name": "P-Delta witness", "section_type": "UB", "A": area,
        "mass_kg_m": 7850 * area, "D": 0.2, "B": 0.13, "t": 0.006, "T": 0.009,
        "Ixx": inertia, "Iyy": 0.4 * inertia, "J": 1.5e-7,
        "Zxx": inertia / 0.1, "Zyy": 0.4 * inertia / 0.065,
        "Sxx": 1.12 * inertia / 0.1, "Syy": 1.12 * 0.4 * inertia / 0.065,
        "rxx": sqrt(inertia / area), "ryy": sqrt(0.4 * inertia / area),
        "source_line": "Synthetic Euler-Bernoulli verification section",
    }
    ports = tuple(JointPort(f"N{i}", (0.0, length * i / 8, 0.0)) for i in range(9))
    members = tuple(
        PhysicalMember(f"C{i}", a.id, b.id, *a.xyz_m, *b.xyz_m, section["name"], "column")
        for i, (a, b) in enumerate(zip(ports, ports[1:]))
    )
    supports = [SupportAssembly("BASE", ports[0].id, ports[0].xyz_m)]
    if tip_z_restraint or spring is not None:
        supports.append(SupportAssembly(
            "TIP-SUPPORT", ports[-1].id, ports[-1].xyz_m,
            restraint_6dof=(False, False, tip_z_restraint, False, False, False),
            spring_stiffness_6dof={"DX": spring} if spring is not None else None,
            spring_directions={"DX": "+"} if spring is not None else {},
        ))
    positive = {"D": 1.0, "H": 1.0}
    strength = {"positive": positive}
    if spring is not None:
        strength["negative"] = {"D": 1.0, "H": -1.0}
    return ProjectModel(
        project_id="PD-VERIFY",
        analysis=AnalysisSettings(elastic_modulus_mpa=modulus_mpa),
        joint_ports=ports, members=members, supports=tuple(supports),
        interface_loads=(InterfaceLoad(
            "LOAD", "Tip force", "port", ports[-1].id, ports[-1].xyz_m,
            action_reference="target", actions_by_case={"D": {"FY": -axial}, "H": {"FX": lateral}},
        ),),
        load_combinations={"ULS": strength, "SLS": {"service": positive}},
        custom_sections=(section,),
        metadata={"include_self_weight": False, "analysis_method": "p_delta"},
    )


def application_solve(model, backend):
    request = {"command": "workbench_solve", "workbench": model.to_dict(), "solver_backend": backend}
    reply = json.loads(design_json(json.dumps(request, allow_nan=False)))
    if (reply["solver"].get("backend") == "rust") != (backend == "rust"):
        raise ValueError(f"Expected {backend} solver receipt, got {reply['solver']!r}")
    result = reply["result"]
    if not result["p_delta_active"]:
        raise ValueError("The Workbench result did not use P-Delta")
    receipt = result.get("rust_solver")
    if backend == "rust" and (not receipt or receipt["engine"] != "rust-native"
                              or receipt["analysis_mode"] != "PDeltaSmallRotation"):
        raise ValueError("The Workbench result did not come from the native Rust P-Delta solver")
    if backend == "python" and (receipt or reply["solver"].get("name") != "PyNiteFEA"):
        raise ValueError("The Python reference did not come from PyNiteFEA")
    return result

def observe(model, result, group, case):
    convergence = result["p_delta_convergence_by_combo"][case]
    if convergence["status"] != "CONVERGED" or convergence["tangent_stiffness_status"] != "VERIFIED_POSITIVE":
        raise ValueError(f"Unverified second-order convergence in {case}: {convergence}")
    displacements = result["node_displacements_all"][case]
    # The fixture applies only dead joint forces. Check the application statics
    # receipt independently using the actual displaced lever arms.
    force = [0.0, 0.0]
    moment = 0.0
    factors = model.load_combinations[group][case]
    for load in model.interface_loads:
        dx, dy = displacements[load.target_id][:2]
        x, y = load.xyz_m[:2]
        fx, fy = [
            sum(factor * load.actions_by_case.get(tag, {}).get(dof, 0.0)
                for tag, factor in factors.items())
            for dof in ("FX", "FY")
        ]
        force[0] += fx
        force[1] += fy
        moment += (x + dx) * fy - (y + dy) * fx

    reactions = {}
    for support in model.supports:
        reaction = result["reactions"][support.port_id][f"{group}_combos"][case]
        reactions[support.id] = reaction
        dx, dy = displacements[support.port_id][:2]
        x, y = support.xyz_m[:2]
        fx, fy = reaction["Fx_kn"], reaction["Fy_kn"]
        force[0] += fx
        force[1] += fy
        moment += reaction["Mz_knm"] + (x + dx) * fy - (y + dy) * fx

    audit = result["equilibrium_by_combo"][case]
    if audit["equilibrium_basis"] != "displaced_geometry_dead_loads_small_rotation":
        raise ValueError(f"The independent statics audit used the wrong basis for {case}")
    if any(abs(a - b) > 1e-8 for a, b in zip(force, audit["force_residual_kn"][:2], strict=True)):
        raise ValueError(f"Independent force residual disagrees with the Workbench audit for {case}")
    if abs(moment - audit["moment_residual_knm"][2]) > 1e-8:
        raise ValueError(f"Independent moment residual disagrees with the Workbench audit for {case}")
    if audit["force_norm_kn"] > audit["force_tolerance_kn"]:
        raise ValueError(f"Force equilibrium failed for {case}")
    expected_status = "PASS" if audit["moment_norm_knm"] <= audit["moment_tolerance_knm"] else "FAIL"
    if audit["status"] != expected_status or (expected_status == "FAIL" and result["frame_analysis_status"] != "FAIL"):
        raise ValueError(f"The physical-balance hold was lost for {case}")

    # For this unrotated vertical witness, the local z axis equals global z.
    root_member = model.members[0].id
    root_mz = result["member_local_end_actions"][case][root_member][5]
    return {
        "tip_dx_m": displacements[model.joint_ports[-1].id][0],
        "base_mz_knm": reactions["BASE"]["Mz_knm"], "root_member_mz_knm": root_mz,
        "tip_spring_fx_kn": reactions.get("TIP-SUPPORT", {}).get("Fx_kn", 0.0),
        "active_directional_springs": convergence["active_directional_springs"],
        "physical_equilibrium": audit["status"],
        "physical_moment_residual_knm": moment,
        "physical_moment_tolerance_knm": audit["moment_tolerance_knm"],
    }


def compare(actual, expected, relative_limit):
    errors = {}
    for key, reference in expected.items():
        value = actual[key]
        if not (isfinite(value) and isfinite(reference)):
            raise ValueError(f"Non-finite {key} benchmark value")
        errors[key] = abs(value - reference)
    return {
        "absolute_errors": errors,
        "relative_errors": {key: error / abs(expected[key]) if expected[key] else None for key, error in errors.items()},
        "relative_limit": relative_limit,
        "passed": all(errors[key] <= max(abs(expected[key]) * relative_limit, 1e-8) for key in errors),
    }


def run_case(name, model, analytical, *, staad=None):
    observations = {}
    for backend in ("python", "rust"):
        solved = application_solve(model, backend)
        observations[backend] = {
            case: observe(model, solved, group, case)
            for group, cases in model.load_combinations.items()
            for case in cases
        }
    result = {"case": name, "compared": {}, "passed": True}
    for case, expected in analytical.items():
        py = observations["python"][case]
        rust = observations["rust"][case]
        comparisons = {
            "python_vs_analytical": compare(py, expected, REFERENCE_TOLERANCE),
            "rust_vs_analytical": compare(rust, expected, REFERENCE_TOLERANCE),
            "rust_vs_python": compare(rust, {key: py[key] for key in expected}, PYTHON_PARITY_TOLERANCE),
        }
        if staad is not None and case == "positive":
            comparisons["python_vs_staad"] = compare(py, staad["results"], REFERENCE_TOLERANCE)
            comparisons["rust_vs_staad"] = compare(rust, staad["results"], REFERENCE_TOLERANCE)
        result["compared"][case] = {
            "python": py, "rust": rust, "analytical": expected, "comparisons": comparisons,
        }
        result["passed"] &= all(item["passed"] for item in comparisons.values())
    if staad is not None:
        result["staad"] = staad
    return result

def cantilever_case(name, length, axial, lateral, *, modulus_mpa=200_000.0, inertia=1e-4,
                    area=0.01, staad=None, tip_z_restraint=False, spring=None):
    model = column(length, axial, lateral, modulus_mpa=modulus_mpa, inertia=inertia, area=area,
                   tip_z_restraint=tip_z_restraint, spring=spring)
    compliance, moment_coefficient = cantilever_constants(length, 1000 * modulus_mpa * inertia, axial)
    dx = compliance * lateral / (1 + compliance * (spring or 0))
    fx = -(spring or 0) * dx
    root_moment = moment_coefficient * (lateral + fx)
    positive = {
        "tip_dx_m": dx, "base_mz_knm": root_moment, "root_member_mz_knm": root_moment,
        "tip_spring_fx_kn": fx, "active_directional_springs": int(spring is not None),
    }
    expected = {"positive": positive, "service": positive}
    if spring is not None:
        reverse_moment = -moment_coefficient * lateral
        expected["negative"] = {
            "tip_dx_m": -compliance * lateral, "base_mz_knm": reverse_moment,
            "root_member_mz_knm": reverse_moment,
            "tip_spring_fx_kn": 0.0, "active_directional_springs": 0,
        }
    return run_case(name, model, expected, staad=staad)


def post_critical_hold():
    case = column(5.0, 2_150.0, 10.0, modulus_mpa=200_000.0, inertia=1e-4, area=0.01)
    holds = {}
    for backend in ("python", "rust"):
        try:
            application_solve(case, backend)
        except (ValueError, RuntimeError) as error:
            message = str(error)
            reason = message.lower()
            matched = any(token in reason for token in (
                "mechanism", "tangent", "unstable", "positive definite", "nonconvergence",
            ))
            holds[backend] = {"held": matched, "message": message}
        else:
            holds[backend] = {"held": False}
    return {
        "case": "analytical_post_critical_hold", "euler_critical_kn": pi**2 * 20_000 / (4 * 5**2),
        "applied_compression_kn": 2150.0, "results": holds,
        "passed": all(value["held"] for value in holds.values()),
    }


def staad_inventory(directory):
    """Do not treat first-order companion files as second-order references."""
    if directory is None:
        return {"status": "NOT_SUPPLIED"}
    decks = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.suffix.casefold() != ".std":
            continue
        lines = [
            line.strip().upper() for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
            if line.strip() and not line.lstrip().startswith("*")
        ]
        second_order = any(re.match(r"(P[- ]?DELTA|PERFORM\s+DIRECT\s+ANALYSIS|(?:PERFORM\s+)?NONLINEAR\s+ANALYSIS)\b", line)
                           for line in lines)
        linear = any(re.match(r"PERFORM\s+ANALYS(?:IS|I)?\b", line) for line in lines)
        native = sorted({item.suffix.casefold() for item in path.parent.iterdir()
                         if item.stem.casefold() == path.stem.casefold()
                         and item.suffix.casefold() in {".anl", ".dsp", ".rea"}})
        decks.append({
            "deck": path.relative_to(directory).as_posix(),
            "analysis": "SECOND_ORDER_CANDIDATE" if second_order else "FIRST_ORDER" if linear else "UNKNOWN",
            "companions": native,
        })
    return {"status": "SCANNED", "decks": decks,
            "second_order_companion_candidates": [
                deck["deck"] for deck in decks
                if deck["analysis"] == "SECOND_ORDER_CANDIDATE" and deck["companions"]
            ]}


def verify(directory=None):
    e_mpa = 29_000 * KIP_KN / (1_000 * INCH_M**2)
    cases = [
        cantilever_case("analytical_no_axial_load", 5.0, 0.0, 10.0),
        cantilever_case("analytical_compression", 5.0, 600.0, 10.0),
        cantilever_case("analytical_tension", 5.0, -600.0, 10.0),
        cantilever_case("analytical_directional_support_reversal", 5.0, 600.0, 10.0, spring=1_000.0),
        cantilever_case(
            "bentley_direct_analysis_column", 300 * INCH_M, 30 * KIP_KN, 0.09 * KIP_KN,
            modulus_mpa=e_mpa, inertia=61.9 * INCH_M**4, area=18 * 0.45359237 / (0.3048 * 7850),
            tip_z_restraint=True,
            staad={
                "source": BENTLEY_DIRECT, "method": "Published STAAD.Pro Direct Analysis",
                "scope": "Comparative displacement and moment for the same load and bending stiffness; no direct-analysis code qualification.",
                "results": {"tip_dx_m": 1.14538 * INCH_M, "base_mz_knm": 61.36 * KIP_KN * INCH_M},
            },
        ),
        cantilever_case(
            "bentley_large_delta_column", 144 * INCH_M, 3 * KIP_KN, 5 * KIP_KN,
            modulus_mpa=e_mpa, inertia=30.80 * INCH_M**4, area=10 * 0.45359237 / (0.3048 * 7850),
            staad={
                "source": BENTLEY_LARGE_DELTA, "method": "Published STAAD.Pro P-Delta LARGEDELTA",
                "scope": "Compare the native base moment from the output in kip-in; Workbench also includes member geometric stiffness.",
                "results": {"base_mz_knm": 736.72 * KIP_KN * INCH_M},
            },
        ),
        post_critical_hold(),
    ]
    return {
        "method": "Workbench P-Delta small-rotation Euler-Bernoulli, eight elements per column",
        "staad_companion_inventory": staad_inventory(directory),
        "cases": cases, "passed": all(case["passed"] for case in cases),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staad-dir", type=Path, help="Optional supplied STAAD companion directory to classify")
    parser.add_argument("--out", type=Path, required=True, help="Local JSON report")
    args = parser.parse_args()
    if args.staad_dir is not None and not args.staad_dir.is_dir():
        parser.error("--staad-dir must be a directory")
    result = verify(args.staad_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for case in result["cases"]:
        print(f"{'PASS' if case['passed'] else 'FAIL'} {case['case']}")
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
