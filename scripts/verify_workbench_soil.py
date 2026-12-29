"""Compare Workbench soil paths against Python, analytical and published references."""
import argparse
from copy import deepcopy
import json
from math import isclose
from pathlib import Path

from core.foundation_detail import foundation_weights
from core.design_api import design_json
from core.workbench_schema import ProjectModel
from core.workbench_sleeper_transfer import SCHEMA, transfer_review_snapshot


ROOT = Path(__file__).resolve().parents[1]
SFA = "https://www.scribd.com/document/362416726/VerificationManual-En"
PORTAL = "R15D_coupled_portal"
RACK = "R15D_coupled_spatial_rack"


def example(name):
    return json.loads((ROOT / "data" / "examples" / f"{name}.json").read_text(encoding="utf-8"))


def footing(load=222.83, mx=0., mz=150.):
    raw = json.loads((ROOT / "tests/fixtures/shear-frame-cantilever.json").read_text())["model"]
    spec = deepcopy(example("T2_Mixed_Sleeper_Corridor_EC3")["foundations"][0])
    spec.update(id="F", B_m=2.6, L_m=2.6, h_m=.5, pedestal_m=.5, pedestal_h_m=1.,
                overburden_m=.5, soil_gamma_kn_m3=16., soil_k_kn_m3=30000.,
                support_ids=["SA"], center_xz_m=[0., 0.])
    weights = foundation_weights(2.6**2, .5, .5**2, 1., .5, 16., None)
    applied = load - sum(weights[key] for key in ("pad_kn", "pedestal_kn", "soil_kn"))
    raw["foundations"] = [spec]
    raw["supports"][0]["foundation_id"] = "F"
    raw["interface_loads"][0].update(target_id="A", xyz_m=[0., 0., 0.],
                                     actions_by_case={"D": {"FY": -applied, "MX": -mx, "MZ": -mz}})
    raw["metadata"]["include_self_weight"] = False
    return raw


def independent_sleeper(point_load):
    raw = example("T2_Mixed_Sleeper_Corridor_EC3")
    raw.update(members=[], supports=[], foundations=[], joint_ports=[], sleepers=raw["sleepers"][:1],
               load_combinations={"ULS": {"U": {"D": 1.35}}, "SLS": {"S": {"D": 1.}}})
    raw["metadata"]["include_self_weight"] = True
    raw["interface_loads"] = [{
        "id": "LOAD", "label": "Centered vertical load", "target_type": "sleeper",
        "target_id": "SL_WINK", "xyz_m": [2., 0., 4.], "station_ratio": .5,
        "eccentricity_xyz_m": [0., 0., 0.], "interface_kind": "anchor",
        "action_reference": "target", "actions_by_case": {"D": {"FY": -point_load}},
    }]
    return raw


def one_way_sleeper():
    raw = example(PORTAL)
    raw["metadata"].pop("coupled_sleeper_studies")
    raw["members"] = [m for m in raw["members"] if {m["ni_port"], m["nj_port"]} == {"A", "B"}]
    raw["supports"] = [s for s in raw["supports"] if s["port_id"] == "A"]
    raw["joint_ports"] = [p for p in raw["joint_ports"] if p["id"] in {"A", "B"}]
    raw["sleepers"][0].update(p1_xyz_m=[-1.2, 0., 0.], p2_xyz_m=[1.2, 0., 0.],
                              soil_k_kn_m3=30000.)
    model = ProjectModel.from_dict(raw)
    raw["metadata"]["sleeper_reaction_transfer_reviews"] = {"SL": {
        "schema": SCHEMA, "confirmed": True, "direct_loads_distinct": True,
        "source": "Verification control with separate direct loads",
        "snapshot": transfer_review_snapshot(model, model.sleepers[0]),
    }}
    return raw


def run(model, backend):
    command = "workbench_solve" if model["members"] else "workbench_component_screen"
    request = {"command": command, "workbench": model, "soil_backend": backend}
    reply = json.loads(design_json(json.dumps(request)))
    return reply["result"] if model["members"] else reply


def compare(value, reference, relative=1e-5, absolute=1e-8):
    if not isclose(value, reference, rel_tol=relative, abs_tol=absolute):
        raise AssertionError(f"{value:.12g} vs {reference:.12g} (rtol={relative:g}, atol={absolute:g})")
    return {"actual": value, "reference": reference, "absolute_error": abs(value-reference),
            "relative_error_pct": abs(value/reference-1)*100 if reference else None}


def pair(model):
    return [run(model, backend) for backend in ("python", "rust")]


def foundation_case(load, mx, mz):
    python, rust = pair(footing(load, mx, mz))
    cases = [result["component_design"]["foundations"]["F"]["cases"]["S"] for result in (python, rust)]
    assert cases[1]["soil_solver"]["backend"] == "rust", cases[1]
    return cases


def verify_footings():
    partial = foundation_case(222.83, 0., 150.)
    contact = [case["soil_contact"] for case in partial]
    assert contact[0]["status"] == contact[1]["status"] == "EQUILIBRIUM"
    width, pressure = 2.6, 2 * 222.83 / (2.6 * (3 * (1.3 - 150 / 222.83)))
    uplift = width**2 * (1 - contact[1]["area_pct"] / 100)
    full = [case["soil_contact"] for case in foundation_case(400., 30., 35.)]
    mean, gradient = 400 / width**2, 6 * (30 + 35) / width**3
    biaxial = [case["soil_contact"] for case in foundation_case(300., -255., 270.)]
    corner_area = .5 * (4 * (width / 2 - 270. / 300.)) * (4 * (width / 2 - 255. / 300.))
    lost = foundation_case(222.83, 0., 310.)
    assert all(case["status"] == "FAIL" and case["soil_contact"]["status"] == "NO_EQUILIBRIUM"
               for case in lost), lost
    return {
        "partial_python": {k: compare(contact[1][k], contact[0][k]) for k in ("q_max", "q_min", "area_pct")},
        "partial_analytical_peak": compare(contact[1]["q_max"], pressure),
        "partial_analytical_uplift_area": compare(uplift, width**2 - width * 3 * (1.3 - 150 / 222.83)),
        "partial_staad_sfa": {"source": SFA, "section": "6.4 / table 63",
                              "peak_kpa": compare(contact[1]["q_max"], 91.149, .001),
                              "minimum_kpa": compare(contact[1]["q_min"], 0.),
                              "uplift_area_m2": compare(uplift, 1.89, .02)},
        "full_python": {k: compare(full[1][k], full[0][k]) for k in ("q_max", "q_min", "area_pct")},
        "full_analytical_peak": compare(full[1]["q_max"], mean + gradient),
        "full_analytical_minimum": compare(full[1]["q_min"], mean - gradient),
        "biaxial_partial_python": {k: compare(biaxial[1][k], biaxial[0][k])
                                    for k in ("q_max", "q_min", "area_pct")},
        "biaxial_partial_analytical_peak": compare(biaxial[1]["q_max"], 3 * 300. / corner_area),
        "biaxial_partial_analytical_area": compare(biaxial[1]["area_pct"], 100 * corner_area / width**2),
        "loss_of_equilibrium": "both backends report FAIL",
    }


def verify_winkler():
    metrics = ("max_pressure_kpa", "max_displacement_m", "max_abs_moment_knm", "max_abs_shear_kn")
    evidence = {}
    for load, case in ((0., "uniform"), (20., "point")):
        cases = [result["component_design"]["sleepers"]["SL_WINK"]["cases"]["S"]
                 for result in pair(independent_sleeper(load))]
        reference, rust = cases
        assert rust.get("soil_solver", {}).get("operation") == "winkler_sleeper", rust
        # The uniform load has zero continuum bending. The two recovery
        # routines can report different sub-element extrema on a nodal spring mesh.
        pressure = .45 * 24.
        mesh_length = 4. / rust["mesh_segments"]
        discrete_moment_bound = pressure * .45 * mesh_length**2 / 4.
        evidence[case] = {
            key: compare(rust[key], reference[key], .002,
                         discrete_moment_bound if case == "uniform" and key == "max_abs_moment_knm" else 1e-6)
            for key in metrics
        }
        for key in ("force_residual_kn", "moment_residual_knm"):
            evidence[case][key] = compare(rust[key], 0., absolute=1e-5)
        if case == "uniform":
            evidence[case]["analytical_pressure_kpa"] = compare(rust["max_pressure_kpa"], pressure, .0001)
            evidence[case]["analytical_settlement_m"] = compare(rust["max_displacement_m"], pressure / 25000., .0001)
            evidence[case]["analytical_moment_knm"] = compare(
                rust["max_abs_moment_knm"], 0., absolute=discrete_moment_bound,
            )
            evidence[case]["discrete_moment_bound_knm"] = discrete_moment_bound
    return evidence


def verify_one_way():
    model = one_way_sleeper()
    python, rust = pair(model)
    assert rust["reactions"] == python["reactions"]
    receipts = [result["component_design"]["sleepers"]["SL"] for result in (python, rust)]
    transfer = receipts[1]["reaction_transfer"]
    assert transfer["status"] == "REPORTED_ONE_WAY_REVIEW_ONLY", transfer
    transferred = next(case for case in transfer["cases"] if case["combo_id"] == "S")
    p, r = [receipt["cases"]["S"] for receipt in receipts]
    assert r["soil_solver"]["operation"] == "winkler_sleeper", r
    return {
        "pressure_kpa": compare(r["max_pressure_kpa"], p["max_pressure_kpa"], .002),
        "settlement_m": compare(r["max_displacement_m"], p["max_displacement_m"], .002),
        "beam_moment_knm": compare(r["max_abs_moment_knm"], p["max_abs_moment_knm"], .002),
        "transferred_force_kn": compare(transferred["sleeper_action_at_target"]["FY"], -10.),
        "force_residual_kn": compare(r["force_residual_kn"], 0., absolute=1e-5),
        "moment_residual_knm": compare(r["moment_residual_knm"], 0., absolute=1e-5),
    }


def verify_coupled(name, applied_load):
    python, rust = pair(example(name))
    assert rust["reactions"] == python["reactions"]
    evidence, sum_seats = {}, 0.
    for sleeper_id, receipt in rust["coupled_sleeper_studies"].items():
        assert receipt["status"] == "REVIEW_ONLY" and receipt["backend"] == "rust", receipt
        assert receipt["code_check_status"] == "NOT_EVALUATED", receipt
        case = receipt["cases"]["S"]
        r = case["fine"]
        p = python["coupled_sleeper_studies"][sleeper_id]["cases"]["S"]["fine"]
        sum_seats += sum(r["seat_force_down_kn"])
        evidence[sleeper_id] = {
            key: compare(r[key], p[key], .015) for key in ("max_pressure_kpa", "max_abs_settlement_m")
        }
        for key in ("seat_force_down_kn", "seat_settlement_m"):
            evidence[sleeper_id][key] = [
                compare(a, b, .015, 1e-6) for a, b in zip(r[key], p[key], strict=True)
            ]
        for key in ("force_residual_kn", "moment_residual_knm"):
            evidence[sleeper_id][key] = compare(r[key], 0., absolute=1e-5)
    evidence["analytical_vertical_seat_total_kn"] = compare(sum_seats, applied_load)
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    evidence = {
        "rigid_footings": verify_footings(),
        "independent_winkler": verify_winkler(),
        "one_way_winkler_transfer": verify_one_way(),
        "coupled_portal": verify_coupled(PORTAL, 10.),
        "coupled_spatial_rack": verify_coupled(RACK, 18.),
        "staad_sleeper": ("No equivalent soil contact output in the reviewed Pipe Support companion results. "
                          "Analytical and Python comparisons are reported above."),
    }
    report = json.dumps(evidence, indent=2, allow_nan=False)
    if args.out:
        args.out.write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
