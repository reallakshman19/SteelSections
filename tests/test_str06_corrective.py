"""Independent analytic regressions for STR-06: station custody and native reactions."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from core.workbench_arrays import apply_instance_override, detach_array_instance, instantiate_section_array
from core.workbench_schema import ArrayDef, InterfaceLoad, ProjectModel, SleeperSpec
from core.workbench_solver import solve_workbench_v2
from test_str03_falsifiers import _cantilever_column_model


@pytest.mark.parametrize("plane,axis", [("XY", 2), ("YZ", 0), ("XZ", 1)])
def test_array_insert_detach_and_no_serial_reuse(plane, axis):
    definition = ArrayDef("A", "Goalpost", plane, {"height_m": 3})
    if plane == "XZ":
        historic = json.loads((Path(__file__).with_name("fixtures")/"legacy_xz_arrays.json").read_text())
        model = ProjectModel.from_dict(historic["fixtures"]["str06_corrective"])
    else:
        model = instantiate_section_array(ProjectModel(), definition, [0, 5, 10], connect_ties=False)
    support = replace(model.supports[2], foundation_id="F", baseplate={"project_anchor_resistance": {"r": 1}})
    model = replace(model, supports=tuple(support if s.id == support.id else s for s in model.supports))
    model = apply_instance_override(model, "A_S2", "A_S2__COL_L1", section="UC 203x203x46")
    model = detach_array_instance(model, "A_S1")
    model = instantiate_section_array(model, definition, [10, 5, 2, 0], connect_ties=False)
    model = instantiate_section_array(model, definition, [0, 2, 5], connect_ties=False)
    model = ProjectModel.from_dict(model.to_dict())
    model = instantiate_section_array(model, definition, [0, 2, 5, 11], connect_ties=False)
    instances = {i.station_xyz_m[axis]: i for i in model.array_instances}
    assert instances[0].detached
    assert instances[5].id == "A_S2"
    assert instances[2].id == "A_S4"
    assert instances[11].id == "A_S5"
    assert next(m for m in model.members if m.id == "A_S2__COL_L1").section == "UC 203x203x46"
    assert next(s for s in model.supports if s.id == support.id) == support


@pytest.mark.parametrize("axial,lateral", [(120.0, 8.0), (45.0, -6.0)])
def test_pure_bilateral_spring_reaction_and_combo_collision(axial, lateral):
    model = _cantilever_column_model(axial_kn=axial, lateral_kn=lateral)
    support = replace(model.supports[0], restraint_6dof=(False,)*6,
                      spring_stiffness_6dof={d: 50000. for d in ("DX","DY","DZ","RX","RY","RZ")})
    model = replace(model, supports=(support,), load_combinations={"ULS":{"__UNIT_CASE__D":{"D":1.}}, "SLS":{"S1":{"D":1.}}})
    result = solve_workbench_v2(model)
    combo = "__UNIT_CASE__D"
    reaction = result["reactions"]["BASE"]["ULS_combos"][combo]
    assert reaction["Fx_kn"] == pytest.approx(-lateral)
    assert reaction["Fy_kn"] == pytest.approx(axial)
    assert reaction["Mz_knm"] == pytest.approx(4.0*lateral)
    assert result["equilibrium_by_combo"][combo]["status"] == "PASS"


def test_unknown_analysis_method_is_not_silently_linear():
    with pytest.raises(ValueError, match="Unsupported workbench analysis method"):
        solve_workbench_v2(_cantilever_column_model(), analysis_method="other")


def test_sleeper_only_hydro_reaches_mixed_combinations_without_frame_credit():
    m = _cantilever_column_model()
    sleeper = SleeperSpec("SL","pedestal_steel",(0.,0.,1.),(4.,0.,1.),section="UB 254x146x37",pedestal_stations_m=(0.,4.))
    load = InterfaceLoad("H","Hydro","sleeper","SL",(2.,0.,1.),station_ratio=.5,actions_by_case={"H":{"FY":-40.}})
    r = solve_workbench_v2(replace(m, sleepers=(sleeper,), interface_loads=(*m.interface_loads,load),load_combinations={}))
    supported = r["combination_factors"]
    assert any(v.get("H",0) for block in supported.values() for v in block.values())
    assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())


def test_native_piecewise_axial_field_drives_stability_with_zero_end_compression():
    m = _cantilever_column_model()
    loads = (
        InterfaceLoad("L1","Up","member","COL",(0.,1.,0.),station_ratio=.25,action_reference="target",actions_by_case={"D":{"FY":100.}}),
        InterfaceLoad("L2","Down","member","COL",(0.,3.,0.),station_ratio=.75,action_reference="target",actions_by_case={"D":{"FY":-100.}}),
    )
    r = solve_workbench_v2(replace(m,interface_loads=loads))
    rows = r["members"]["COL"]["combo_forces"]["U1"]["signed_station_actions"]
    assert rows[0]["local"]["N_compression_kn"] == pytest.approx(0., abs=1e-8)
    assert rows[-1]["local"]["N_compression_kn"] == pytest.approx(0., abs=1e-8)
    assert rows[2]["local"]["N_compression_kn"] == pytest.approx(100.)
    stability = r["elastic_stability"]["cases"]["U1"]
    assert stability["frame_alpha_fine"] == pytest.approx(3.3282173034356033, rel=.01)
    assert r["elastic_stability"]["coverage_complete"]


def test_coincident_interior_support_does_not_connect_canonical_beam():
    from core.workbench_schema import JointPort, SupportAssembly
    model = _cantilever_column_model(axial_kn=0., lateral_kn=8.)
    mid = JointPort("INDEPENDENT", (0.,2.,0.))
    support = SupportAssembly("OTHER","INDEPENDENT",mid.xyz_m,restraint_6dof=(True,)*6)
    result = solve_workbench_v2(replace(model,joint_ports=(*model.joint_ports,mid),supports=(*model.supports,support)))
    assert result["fe_compiled_edges"]["COL"] == [("BASE","TOP")]
    assert result["reactions"]["INDEPENDENT"]["ULS_combos"]["U1"]["Fx_kn"] == pytest.approx(0.)
    assert result["reactions"]["BASE"]["ULS_combos"]["U1"]["Mz_knm"] == pytest.approx(32.)


@pytest.mark.parametrize("kind",["Cantilever","Goalpost"])
def test_native_knee_braces_share_explicit_nodes_and_keep_parent_span(kind):
    defn = ArrayDef("R",kind,"XY",{"use_knee_brace":True})
    model = instantiate_section_array(ProjectModel(),defn,[0],connect_ties=False)
    braces = [m for m in model.members if m.role == "brace"]
    primaries = [m for m in model.members if m.role != "brace"]
    incidence = {x for m in primaries for x in (m.ni_port,m.nj_port)}
    assert braces and all({m.ni_port,m.nj_port} <= incidence for m in braces)
    grouped = {}
    for m in primaries:
        grouped.setdefault(m.physical_span_id, []).append(m)
    for member_parts in grouped.values():
        assert sum(m.length_m for m in member_parts) == pytest.approx(member_parts[0].provenance["physical_span_m"])
    r = solve_workbench_v2(model)
    assert all(r["fe_compiled_edges"][m.id] == [(m.ni_port,m.nj_port)] for m in model.members)
    assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())


def test_brace_regeneration_rebinds_unique_load_without_moving_global_datum():
    defn=ArrayDef("A","Goalpost","XY",{"height_m":3.,"width_m":2.})
    initial=instantiate_section_array(ProjectModel(),defn,[0])
    load=InterfaceLoad("L","Point","member","A_S1__BEAM_T1",(1.,3.,0.),station_ratio=.5,action_reference="target",
                       actions_by_case={"D":{"FY":-50.}})
    fitted=instantiate_section_array(replace(initial,interface_loads=(load,)),
                                     replace(defn,parameters={**defn.parameters,"use_knee_brace":True}),[0])
    new=fitted.interface_loads[0]
    assert new.target_id=="A_S1__BEAM_T1_SEG2"
    assert new.xyz_m==load.xyz_m and new.station_ratio==pytest.approx(.5)
    assert new.actions_by_case==load.actions_by_case
    result=solve_workbench_v2(fitted)
    assert all(x["status"]=="PASS" for x in result["equilibrium_by_combo"].values())
