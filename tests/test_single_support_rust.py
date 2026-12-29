"""The opt-in solver must preserve Single Support's normal report contract."""
from dataclasses import asdict
import json

import pytest
from Pynite import FEModel3D

from core.bs_sections import BS_SECTIONS
from core.frame_solver import SupportInput, build_and_solve
from core.pynite_rust import solve_prepared_frame
from core.solve_api import solve_json


def _analytic_cantilever(payload):
    model = json.loads(payload)
    assert model["analysis_mode"] == "LinearStatic"
    assert model["formulation"] == "EulerBernoulli"
    tip = next(row for row in model["joints"] if row["source_ref"] == "N_TIP")
    assert tip["coords_m"] == [2, 0, 0]
    load = model["primary_loads"]["primary:D"]["joint_wrenches"][str(tip["id"])]
    assert load == [0, -10, 0, 0, 0, 0]
    assert len(model["segments"]) == 1
    assert model["supports"][0]["fixed"] == [True] * 6
    member = model["segments"][0]
    section = next(sec for sec in model["sections"] if sec["id"] == member["section_id"])
    cantilever_ei = model["materials"][0]["e_kpa"] * section["iz_m4"]
    cases = {}
    for name, combination in model["load_combinations"].items():
        force = load[1] * dict(combination["factors"]).get("primary:D", 0)
        cases[name] = {
            "case_id": name,
            "joint_displacements": {
                "N_WALL": [0, 0, 0, 0, 0, 0],
                "N_TIP": [0, force * 8 / (3 * cantilever_ei), 0, 0, 0, force * 2 / cantilever_ei],
            },
            "fixed_reactions": {"N_WALL": [0, -force, 0, 0, 0, -2 * force]},
            "spring_reactions": {}, "prescribed_reactions": {},
            "segment_end_forces_local": {str(member["id"]): [0, -force, 0, 0, 0, -2 * force, 0, force, 0, 0, 0, 0]},
            "force_balance_err_kn": [0, 0, 0], "moment_balance_err_knm": [0, 0, 0],
        }
    return {
        "schema_version": "ss-ir-v1", "engine": "rust-native", "combinations": cases,
        "diagnostics": [], "timings": {},
    }


def _cantilever():
    section = "UB 203x133x25"
    assert section in BS_SECTIONS
    return SupportInput("Cantilever", 2, 2, "NONE", section, 10, 0, 0,
                        load_offset_ratio=1, include_self_weight=False)


def test_rust_cantilever_uses_standard_single_support_recovery():
    request = {"schema": "steel-sections/analysis-v1", "input": asdict(_cantilever())}
    ref = json.loads(solve_json(json.dumps(request)))["result"]
    answer = json.loads(solve_json(
        json.dumps({**request, "solver_backend": "rust"}),
        rust_solve=lambda payload: json.dumps(_analytic_cantilever(payload)),
    ))
    assert answer["solver"]["backend"] == "rust"
    solved = answer["result"]
    name = solved["sls_combo"]
    assert solved["rust_solver"]["engine"] == "rust-native"
    assert solved["node_disp_sls"]["N_TIP"] == pytest.approx(ref["node_disp_sls"]["N_TIP"])
    assert solved["max_defl_mm"] == pytest.approx(ref["max_defl_mm"])
    assert solved["reactions"]["N_WALL"]["SLS_combos"][name]["Fy_kn"] == pytest.approx(10)


def test_rust_cantilever_rejects_an_incomplete_solve():
    def missing(payload):
        result = _analytic_cantilever(payload)
        result["combinations"].pop(next(iter(result["combinations"])))
        return json.dumps(result)

    with pytest.raises(ValueError, match="every named combination"):
        build_and_solve(_cantilever(), rust_solve=missing)


def test_rust_frame_holds_unilateral_nodal_spring_before_dispatch():
    model = FEModel3D()
    model.add_node("A", 0, 0, 0)
    model.def_support_spring("A", "DY", 100, "-")

    def unreachable(_payload):
        pytest.fail("Unsupported frame should be held before dispatch")

    with pytest.raises(ValueError, match="unilateral springs"):
        solve_prepared_frame(model, unreachable)
