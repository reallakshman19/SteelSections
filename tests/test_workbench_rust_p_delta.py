"""Regression coverage for Workbench's Rust small-rotation P-Delta handoff."""

from dataclasses import replace
import json

import pytest

from core.bs_sections import BS_SECTIONS
from core.rust_backend import make_native_rust_solver
from core.pynite_rust import solve_prepared_frame
from core.workbench_schema import SupportAssembly
from core.workbench_solver import solve_workbench_v2
from test_str03_falsifiers import _cantilever_column_model


@pytest.fixture
def rust_solver():
    pytest.importorskip("ss_py")
    return make_native_rust_solver()


def test_rust_p_delta_uses_named_combinations_and_recovers_member_actions(rust_solver):
    model = _cantilever_column_model(axial_kn=80, lateral_kn=5)
    load = replace(model.interface_loads[0], actions_by_case={"D": {"FY": -10000, "FX": 5}})
    model = replace(
        model, interface_loads=(load,),
        load_combinations={"ULS": {"U1": {"D": 0.008}}, "SLS": {"S1": {"D": 0.008}}},
    )

    native_output = {}

    def record_native_output(payload):
        result = rust_solver(payload)
        native_output.update(json.loads(result))
        return result

    python = solve_workbench_v2(model, analysis_method="p_delta")
    rust = solve_workbench_v2(model, analysis_method="p_delta", rust_solve=record_native_output)
    assert rust["rust_solver"]["analysis_mode"] == "PDeltaSmallRotation"
    assert not native_output["primary_cases"]
    assert rust["p_delta_active"]
    assert not rust["stiffness_cache_hit"]
    assert set(rust["p_delta_convergence_by_combo"]) == {"U1", "S1"}
    for name, receipt in rust["p_delta_convergence_by_combo"].items():
        assert receipt["status"] == "CONVERGED"
        assert receipt["tangent_stiffness_status"] == "VERIFIED_POSITIVE"
        assert 1 < receipt["iterations"] <= receipt["iteration_limit"] == 30
        assert rust["node_displacements_all"][name]["TOP"] == pytest.approx(
            python["node_displacements_all"][name]["TOP"], rel=5e-4, abs=1e-9,
        )
        end_actions = rust["member_local_end_actions"][name]["COL"]
        native_actions, = native_output["combinations"][name]["segment_end_forces_local"].values()
        assert end_actions == native_actions
        assert end_actions == pytest.approx(
            python["member_local_end_actions"][name]["COL"], rel=5e-4, abs=1e-7,
        )


def test_rust_p_delta_stitches_split_physical_member_end_actions(rust_solver):
    from Pynite import FEModel3D

    frame = FEModel3D()
    frame.add_node("BASE", 0, 0, 0)
    frame.add_node("MID", 0, 2, 0)
    frame.add_node("TOP", 0, 4, 0)
    frame.def_support("BASE", True, True, True, True, True, True)
    frame.add_material("Steel", 205e6, 79e6, 0.3, 77)
    frame.add_section("I", 0.01, 4e-5, 6e-5, 1e-5)
    frame.add_member("COL", "BASE", "TOP", "Steel", "I")
    frame.add_node_load("MID", "FX", 1, case="D")
    frame.add_node_load("TOP", "FY", -80, case="D")
    frame.add_load_combo("U1", {"D": 1})

    native_output = {}

    def record_native_output(payload):
        result = rust_solver(payload)
        native_output.update(json.loads(result))
        return result

    solve_prepared_frame(frame, record_native_output, p_delta_max_iter=30)
    assert len(frame.members["COL"].sub_members) == 2
    first, last = native_output["combinations"]["U1"]["segment_end_forces_local"].values()
    assert frame.members["COL"].f("U1").ravel().tolist() == [*first[:6], *last[6:]]


@pytest.mark.parametrize("direction", ["-", "+"])
def test_rust_p_delta_directional_spring_state_is_independent_by_combination(rust_solver, direction):
    model = _cantilever_column_model(axial_kn=80, lateral_kn=5)
    spring = SupportAssembly(
        "TOPSPR", "TOP", (0, 4, 0), restraint_6dof=(False,) * 6,
        spring_stiffness_6dof={"DX": 200}, spring_directions={"DX": direction},
    )
    load = replace(model.interface_loads[0], actions_by_case={"D": {"FY": -80}, "H": {"FX": 5}})
    combinations = {"positive": {"D": 1, "H": 1}, "negative": {"D": 1, "H": -1}}
    model = replace(
        model, supports=(*model.supports, spring), interface_loads=(load,),
        load_combinations={"ULS": combinations, "SLS": {"S1": combinations["positive"]}},
    )

    rust = solve_workbench_v2(model, analysis_method="p_delta", rust_solve=rust_solver)
    for name, factor in combinations.items():
        active = (factor["H"] > 0) == (direction == "+")
        dx = rust["node_displacements_all"][name]["TOP"][0]
        top = rust["reactions"]["TOP"]["ULS_combos"][name]
        assert rust["p_delta_convergence_by_combo"][name]["active_directional_springs"] == int(active)
        assert top["Fx_kn"] == pytest.approx(-200 * dx if active else 0, abs=1e-8)


def test_rust_p_delta_recovers_fully_fixed_reactions_without_tangent_pivots(rust_solver):
    model = _cantilever_column_model(axial_kn=80, lateral_kn=5)
    fixed_top = SupportAssembly("TOPFIXED", "TOP", (0, 4, 0), restraint_6dof=(True,) * 6)
    model = replace(model, supports=(*model.supports, fixed_top))

    rust = solve_workbench_v2(model, analysis_method="p_delta", rust_solve=rust_solver)
    assert rust["p_delta_convergence_by_combo"]["U1"]["tangent_stiffness_status"] == "NO_FREE_DOFS"
    assert rust["node_displacements_all"]["U1"]["TOP"] == [0.] * 6
    assert rust["equilibrium_by_combo"]["U1"]["status"] == "PASS"
    assert rust["reactions"]["TOP"]["ULS_combos"]["U1"]["Fy_kn"] == pytest.approx(80.)
    assert rust["reactions"]["TOP"]["ULS_combos"]["U1"]["Fx_kn"] == pytest.approx(-5.)


def test_rust_p_delta_rejects_iteration_limit_without_publishing_results(rust_solver):
    model = _cantilever_column_model(axial_kn=80, lateral_kn=5)
    model = replace(model, metadata={**model.metadata, "p_delta_max_iter": 1})
    with pytest.raises((ValueError, RuntimeError), match="P_DELTA_NONCONVERGENCE.*MaxIterationsExceeded"):
        solve_workbench_v2(model, analysis_method="p_delta", rust_solve=rust_solver)


def test_rust_p_delta_rejects_negative_tangent(rust_solver):
    weakest_inertia = BS_SECTIONS["UC 152x152x30"].Iyy
    model = _cantilever_column_model(axial_kn=10 * 205e6 * weakest_inertia / 4**2)
    with pytest.raises((ValueError, RuntimeError), match="NegativeTangentRejected"):
        solve_workbench_v2(model, analysis_method="p_delta", rust_solve=rust_solver)


def test_rust_p_delta_refuses_result_without_named_convergence_receipt():
    model = _cantilever_column_model(axial_kn=80, lateral_kn=5)

    def old_solver(text):
        payload = json.loads(text)
        assert payload["analysis_mode"] == "PDeltaSmallRotation"
        assert payload["workbench_p_delta_max_iter"] == 30
        return json.dumps({
            "engine": "rust-native", "schema_version": "ss-ir-v1", "diagnostics": [],
            "combinations": {name: {} for name in payload["load_combinations"]},
        })

    with pytest.raises(ValueError, match="did not certify every named P-Delta combination"):
        solve_workbench_v2(model, analysis_method="p_delta", rust_solve=old_solver)
