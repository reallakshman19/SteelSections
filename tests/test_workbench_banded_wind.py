import copy
import json
from pathlib import Path

import pytest

from core.bs_sections import BS_SECTIONS
from core.workbench_banded_wind import META, banded_wind_errors, plan_banded_wind
from core.workbench_schema import ProjectModel, validate_solve_ready
from core.solve_api import solve_json


def cantilever():
    path = Path(__file__).parent / "fixtures" / "shear-frame-cantilever.json"
    model = json.loads(path.read_text())["model"]
    model["joint_ports"][1]["xyz_m"] = [0.0, 2.0, 0.0]
    model["members"][0].update(xj_m=0.0, yj_m=2.0)
    model["interface_loads"] = []
    model["load_cases"] = {
        "WX": {"name": "Wind in negative X", "category": "wind", "zero": False},
        "ZERO": {"name": "No seismic action", "category": "seismic", "zero": True},
    }
    model["load_combinations"] = {
        "ULS": {"U Wind": {"WX": 1.0}, "U Empty": {"ZERO": 1.0}},
        "SLS": {"S Wind": {"WX": 1.0}},
    }
    return model


def banded_result(model):
    return plan_banded_wind(model, {
        "case_id": "WX", "direction": "-X", "datum_y_m": 0.0, "member_ids": ["M"],
        "exposure_multiplier": 0.75, "open_envelope_reviewed": True, "source_ref": "Benchmark pressures",
        "bands": [{"top_m": 1.0, "pressure_kn_m2": 2.0}, {"top_m": 2.0, "pressure_kn_m2": 1.0}],
    })


def test_named_zero_case_and_native_banded_wind_preserve_signed_resultants():
    model = cantilever()
    with pytest.raises(ValueError, match="case WX is waiting for loads") as pending:
        validate_solve_ready(ProjectModel.from_dict(model))
    assert "U Empty" not in str(pending.value)

    result = banded_result(model)
    width = BS_SECTIONS[model["members"][0]["section"]].B
    force = 2.25 * width
    moment = 1.875 * width
    assert result["total_force_kn"] == pytest.approx([-force, 0.0, 0.0])
    assert result["total_moment_origin_knm"] == pytest.approx([0.0, 0.0, moment])
    assert [(row["start_ratio"], row["end_ratio"]) for row in result["generated_rows"]] == [(0, 0.5), (0.5, 1)]
    model["member_line_loads"] = result["generated_rows"]
    model["metadata"][META] = {"WX": result}

    parsed = ProjectModel.from_dict(model)
    assert parsed.to_dict()["load_cases"] == model["load_cases"]
    solved = json.loads(solve_json(json.dumps(model)))["result"]
    reactions = solved["reactions"]["A"]["ULS_combos"]
    assert reactions["U Wind"]["Fx_kn"] == pytest.approx(force)
    assert reactions["U Wind"]["Mz_knm"] == pytest.approx(-moment)
    assert all(value == pytest.approx(0) for value in reactions["U Empty"].values())


def test_generated_wind_detects_unreviewed_changes_before_analysis():
    model = cantilever()
    result = banded_result(model)
    model["member_line_loads"] = copy.deepcopy(result["generated_rows"])
    model["metadata"][META] = {"WX": result}
    assert not banded_wind_errors(model, require_combinations=True)

    missing_case = copy.deepcopy(model)
    missing_case["load_combinations"] = {"ULS": {"U Empty": {"ZERO": 1}}, "SLS": {"S Empty": {"ZERO": 1}}}
    assert banded_wind_errors(missing_case, require_combinations=True) == [
        "Banded wind: include wind case WX in an explicit load combination"
    ]
    model["member_line_loads"][0]["actions_by_case"]["WX"]["start_kn_m"][0] *= 2
    with pytest.raises(ValueError, match="wind line WBL_WX_1 no longer matches its preview"):
        ProjectModel.from_dict(model)
