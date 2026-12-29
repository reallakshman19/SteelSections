import json
from pathlib import Path

import pytest

from core.design_api import design_json
from core.engineering_db import validate_custom_section
from core.eurocode_check import get_fy_fu_ec3
from core.staad_european_sections import author_pipe_section, european_authoring_catalogue


ROOT = Path(__file__).resolve().parents[1]


def _cantilever():
    fixture = json.loads((ROOT / "tests/fixtures/shear-frame-cantilever.json").read_text())["model"]
    section = european_authoring_catalogue()["sections"][3]
    fixture.update(code_basis="EUROCODE_EN1993_EN1992", grade="S235", custom_sections=[section])
    fixture["metadata"].update(analysis_method="timoshenko", include_self_weight=False)
    fixture["members"][0].update(section=section["name"], Le_x_m=3, Le_y_m=4, L_ltb_m=5)
    fixture["member_line_loads"] = [{
        "id": "UDL", "member_id": "M", "axes": "local", "start_ratio": 0, "end_ratio": 1,
        "actions_by_case": {"W": {"start_kn_m": [0, -5, 0], "end_kn_m": [0, -5, 0]}},
    }]
    fixture["load_combinations"] = {"ULS": {"C": {"D": 1.5, "W": 1.2}, "Alternate": {"W": 0.5}},
                                    "SLS": {"S": {"D": 1, "W": 1}, "S2": {"W": 1}}}
    return fixture, section


def _solve(model):
    return json.loads(design_json(json.dumps({"command": "workbench_solve", "workbench": model})))


def test_beam_station_finds_the_shear_zero_under_a_triangular_load():
    import numpy as np
    from core.staad_import_design import _max_mz_station

    # Simply supported 4 m member with a 0–12 kN/m downward load.
    local_end_actions = [0, 8, 0, 0, 0, 0] + [0, 16, 0, 0, 0, 0]
    loads = [(1, ("LINE", 0.0, 4.0, np.zeros(3), np.array([0, -12, 0])))]
    station, before_point = _max_mz_station(4, local_end_actions, loads)
    assert station == pytest.approx((16 / 3) ** 0.5)
    assert not before_point


def test_workbench_member_temperature_changes_displacement_and_analysis_hash():
    model, _ = _cantilever()
    previous = _solve(model)["input_sha256"]
    model["load_cases"] = {"TH": {"name": "Uniform heating", "category": "thermal", "zero": False}}
    model["load_combinations"]["ULS"]["Thermal strength"] = {"TH": 1.5}
    model["load_combinations"]["SLS"]["Thermal service"] = {"TH": 1.0}
    model["design_opts"]["timoshenko_temperature_loads"] = [
        {"id": "TH-M", "member_id": "M", "case_id": "TH", "alpha": 12e-6, "delta": 50,
         "gradient_y": 0, "gradient_z": 0},
    ]
    reply = _solve(model)
    assert reply["input_sha256"] != previous
    assert reply["result"]["node_displacements_all"]["Thermal service"]["B"][0] == pytest.approx(0.0012)
    assert reply["result"]["equilibrium_by_combo"]["Thermal strength"]["status"] == "PASS"
    model["metadata"]["analysis_method"] = "p_delta"
    with pytest.raises(ValueError, match="Member temperature loads require Linear Timoshenko"):
        _solve(model)


def test_linear_timoshenko_point_and_line_actions_feed_named_ec3_check():
    model, section = _cantilever()
    reply = _solve(model)
    assert reply["solver"]["name"] == "SteelSections spatial Timoshenko"
    result = reply["result"]
    E = model["analysis"]["elastic_modulus_mpa"] * 1000
    G = E / (2 * (1 + model["analysis"]["poisson_ratio"]))
    EI, GA, length = E * section["Ixx"], G * section["shear_area_y_m2"], 2
    point = 10 * (length**3 / (3*EI) + length / GA)
    line = 5 * (length**4 / (8*EI) + length**2 / (2*GA))
    assert result["node_displacements_all"]["S"]["B"][1] == pytest.approx(-point-line)
    assert result["node_displacements_all"]["S2"]["B"][1] == pytest.approx(-line)
    assert result["reactions"]["A"]["ULS_combos"]["C"]["Fy_kn"] == pytest.approx(27)
    check = result["steel_design"]["members"]["M"]
    assert check["Gov. Combo"] == "C"
    assert check["Station (m)"] == 0
    assert check["concurrent_demands"]["Le_x_m"] == 3
    assert check["concurrent_demands"]["L_ltb_m"] == 5
    assert abs(check["concurrent_demands"]["Vy_kn"]) == pytest.approx(27)
    assert abs(check["concurrent_demands"]["Mx_knm"]) == pytest.approx(42)
    assert set(check["case_checks"]) == {"C", "Alternate"}
    assert all(case["status"] == "PASS" for case in result["equilibrium_by_combo"].values())
    model["interface_loads"][0]["actions_by_case"]["D"]["FY"] *= 100
    changed = _solve(model)
    assert changed["input_sha256"] != reply["input_sha256"]
    assert changed["result"]["steel_design"]["members"]["M"]["Status"] == "FAIL"


def test_ui_authored_truss_survives_timoshenko_release_recovery():
    model, _ = _cantilever()
    member = model["members"][0]
    member.update(pinned=True, releases_i=[False, False, False, True, True, True],
                  releases_j=[False, False, False, False, True, True],
                  provenance={"analysis_member_kind": "TRUSS"})
    model["supports"].append({"id": "SB", "port_id": "B", "xyz_m": [2, 0, 0],
                              "restraint_6dof": [False, True, True, False, False, False]})
    model["interface_loads"][0]["actions_by_case"]["D"]["FX"] = 12
    result = _solve(model)["result"]
    assert result["reactions"]["A"]["ULS_combos"]["C"]["Fx_kn"] == pytest.approx(-18)
    check = result["steel_design"]["members"]["M"]["concurrent_demands"]
    assert check["F_tens_kn"] == pytest.approx(18)
    assert check["Mx_knm"] == check["My_knm"] == 0
    assert all(case["status"] == "PASS" for case in result["equilibrium_by_combo"].values())

    member["releases_i"][0] = True
    with pytest.raises(ValueError, match="translational end releases"):
        _solve(model)


def test_locked_sections_require_elastic_shear_areas_and_use_reviewed_pair():
    model, _ = _cantilever()
    member = model["members"][0]
    member["section"] = "UB 127x76x13"
    with pytest.raises(ValueError, match="positive elastic shear areas"):
        _solve(model)
    model["design_opts"]["timoshenko_shear_areas"] = {
        member["section"]: {"major_mm2": 550, "minor_mm2": 780, "source": "Reviewed test properties"},
    }
    result = _solve(model)["result"]
    assert result["section_shear_areas"]["M"] == {
        "Ay_m2": pytest.approx(550e-6), "Az_m2": pytest.approx(780e-6), "basis": "Reviewed test properties",
    }


def test_source_sections_and_parametric_pipe_are_portable_and_bound():
    catalogue = european_authoring_catalogue()
    assert catalogue == json.loads((ROOT / "data/staad_european_authoring.json").read_text())
    section = next(row for row in catalogue["sections"] if row["name"].endswith("HE200A"))
    assert validate_custom_section(section).root_radius_m == pytest.approx(0.018)
    with pytest.raises(ValueError, match="properties or provenance changed"):
        validate_custom_section({**section, "root_radius_m": 0.021})
    pipe = author_pipe_section("Pipe test", .08, .074)
    validated = validate_custom_section(pipe)
    assert validated.t == pytest.approx(0.003)
    assert validated.J == pytest.approx(2 * validated.Ixx)
    with pytest.raises(ValueError, match="OD"):
        author_pipe_section("Pipe test", .08, .09)
    assert get_fy_fu_ec3("S235", 0.05) == (215, 360, 0.8)
    assert get_fy_fu_ec3("S235", 0.05, hollow=True) == (215, 340, 0.8)


def test_workbench_rust_checks_result_coverage_and_physical_balance():
    from core.workbench_schema import ProjectModel
    from core.workbench_solver import solve_workbench_v2

    raw, _ = _cantilever()
    model = ProjectModel.from_dict(raw)

    def missing_cases(payload_json):
        return json.dumps({"engine": "rust-native", "schema_version": "ss-ir-v1", "combinations": {}})

    with pytest.raises(ValueError, match="load combinations"):
        solve_workbench_v2(model, rust_solve=missing_cases)

    def zero_balance(payload_json):
        payload = json.loads(payload_json)
        return json.dumps({
            "engine": "rust-native", "schema_version": "ss-ir-v1",
            "combinations": {case_id: {
                "case_id": case_id,
                "joint_displacements": {joint["source_ref"]: [0] * 6 for joint in payload["joints"]},
                "segment_end_forces_local": {str(segment["id"]): [0] * 12 for segment in payload["segments"]},
                "fixed_reactions": {"A": [0] * 6},
                "spring_reactions": {},
                "prescribed_reactions": {},
            } for case_id in payload["load_combinations"]},
        })

    with pytest.raises(ValueError, match="physical equilibrium failed"):
        solve_workbench_v2(model, rust_solve=zero_balance)


def test_workbench_rust_holds_thermal_loads_and_second_order():
    from core.workbench_schema import ProjectModel
    from core.workbench_solver import solve_workbench_v2

    raw, _ = _cantilever()

    def unexpected(_):
        pytest.fail("Held models must not invoke Rust")

    with pytest.raises(ValueError, match="Select the Python solver for P-Delta"):
        solve_workbench_v2(ProjectModel.from_dict(raw), analysis_method="p_delta", rust_solve=unexpected)

    raw["load_cases"] = {"TH": {"name": "Uniform heating", "category": "thermal", "zero": False}}
    raw["load_combinations"]["ULS"]["Thermal strength"] = {"TH": 1.5}
    raw["load_combinations"]["SLS"]["Thermal service"] = {"TH": 1.0}
    raw["design_opts"]["timoshenko_temperature_loads"] = [
        {"id": "TH-M", "member_id": "M", "case_id": "TH", "alpha": 12e-6, "delta": 50,
         "gradient_y": 0, "gradient_z": 0},
    ]
    with pytest.raises(ValueError, match="does not support THERMAL member actions"):
        solve_workbench_v2(ProjectModel.from_dict(raw), rust_solve=unexpected)


@pytest.mark.parametrize("method", ["linear", "timoshenko"])
def test_workbench_rust_matches_python_recovery_when_extension_available(method):
    from core.workbench_schema import ProjectModel
    from core.workbench_solver import solve_workbench_v2

    ss_py = pytest.importorskip("ss_py")
    raw, _ = _cantilever()
    model = ProjectModel.from_dict(raw)
    session = ss_py.PyEngineSession()

    def native(payload):
        receipt = json.loads(session.validate_and_compile(payload.encode(), 1))
        assert not receipt["has_blocking_error"], receipt["diagnostics"]
        outcome = json.loads(session.solve_all(receipt["compiled_id"], 14))
        return session.export_verified_json(outcome["session_id"])[0]

    expected = solve_workbench_v2(model, analysis_method=method)
    actual = solve_workbench_v2(model, analysis_method=method, rust_solve=native)
    assert actual["rust_solver"]["engine"] == "rust-native"
    assert actual["rust_solver"]["analysis_mode"] == "LinearStatic"
    for field in ("node_displacements_all", "member_local_end_actions"):
        for case, rows in expected[field].items():
            for name, vector in rows.items():
                assert actual[field][case][name] == pytest.approx(vector, abs=1e-9)
    for level in ("ULS_combos", "SLS_combos"):
        for case, vector in expected["reactions"]["A"][level].items():
            assert actual["reactions"]["A"][level][case] == pytest.approx(vector, abs=1e-9)
    assert actual["steel_design"]["members"]["M"]["Gov. UR"] == pytest.approx(
        expected["steel_design"]["members"]["M"]["Gov. UR"], abs=1e-9,
    )
    assert all(row["status"] == "PASS" for row in actual["equilibrium_by_combo"].values())


@pytest.mark.parametrize("rotation_deg", [0.0, 32.0])
def test_workbench_rust_uses_same_zero_gauge_for_a_released_end(rotation_deg):
    from core.rust_backend import make_native_rust_solver
    from core.workbench_schema import ProjectModel
    from core.workbench_solver import solve_workbench_v2

    pytest.importorskip("ss_py")
    raw, _ = _cantilever()
    raw["joint_ports"][1]["connection_kind"] = "major_pin"
    member = raw["members"][0]
    member["rotation_deg"] = rotation_deg
    member["releases_j"] = [False, False, False, False, False, True]
    model = ProjectModel.from_dict(raw)
    expected = solve_workbench_v2(model)
    actual = solve_workbench_v2(model, rust_solve=make_native_rust_solver())
    for field in ("node_displacements_all", "member_local_end_actions"):
        for case, rows in expected[field].items():
            for name, vector in rows.items():
                assert actual[field][case][name] == pytest.approx(vector, abs=1e-9)
    assert actual["support_nodes"] == ["A"]
    for case, reaction in expected["reactions"]["A"]["SLS_combos"].items():
        assert actual["reactions"]["A"]["SLS_combos"][case] == pytest.approx(reaction, abs=1e-9)
    assert all(case["status"] == "PASS" for case in actual["equilibrium_by_combo"].values())


def test_workbench_rust_holds_a_moment_on_a_released_end_gauge():
    from core.rust_backend import make_native_rust_solver
    from core.workbench_schema import ProjectModel
    from core.workbench_solver import solve_workbench_v2

    pytest.importorskip("ss_py")
    raw, _ = _cantilever()
    raw["joint_ports"][1]["connection_kind"] = "major_pin"
    raw["members"][0]["releases_j"] = [False, False, False, False, False, True]
    raw["interface_loads"][0]["actions_by_case"]["D"]["MZ"] = 2.0
    model = ProjectModel.from_dict(raw)
    with pytest.raises(ValueError, match="moment applied on disconnected rotational gauge"):
        solve_workbench_v2(model, rust_solve=make_native_rust_solver())



@pytest.mark.parametrize("method", ["linear", "timoshenko"])
def test_workbench_rust_recovers_reactions_on_a_fully_restrained_frame(method):
    pytest.importorskip("ss_py")
    raw, _ = _cantilever()
    raw["metadata"]["analysis_method"] = method
    end_port = next(port for port in raw["joint_ports"] if port["id"] == "B")
    raw["supports"].append({
        **raw["supports"][0], "id": "B_RESTRAINT", "port_id": "B", "xyz_m": end_port["xyz_m"],
    })

    expected = _solve(raw)["result"]
    answer = json.loads(design_json(json.dumps({
        "command": "workbench_solve", "workbench": raw, "solver_backend": "rust",
    })))
    assert answer["solver"]["backend"] == "rust"
    actual = answer["result"]
    for node in ("A", "B"):
        assert actual["node_displacements_all"]["S"][node] == pytest.approx([0] * 6)
        assert actual["reactions"][node]["SLS_combos"]["S"] == pytest.approx(
            expected["reactions"][node]["SLS_combos"]["S"], abs=1e-9,
        )
    assert actual["reactions"]["B"]["SLS_combos"]["S"]["Fy_kn"] == pytest.approx(15)
    assert all(row["status"] == "PASS" for row in actual["equilibrium_by_combo"].values())
