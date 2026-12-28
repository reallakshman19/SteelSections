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
