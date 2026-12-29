"""Actual frame-to-independent-sleeper transfer; signed named loads and no double factors."""
import copy,json,math
import pytest
from core.solve_api import solve_json
from core.workbench_schema import ProjectModel
from core.workbench_sleeper_transfer import transfer_review_snapshot,SCHEMA
from test_workbench_shear_3d import setup

def fixture(horizontal=0.,offset=0.):
    raw=setup(point=(0.,2.,0.),load=(0,0,0,0,0,0));raw["code_basis"]="EUROCODE_EN1993_EN1992"
    raw["interface_loads"][0]["actions_by_case"]={"D":{"FX":horizontal,"FY":-10.}};raw["interface_loads"][0]["action_reference"]="target"
    raw["load_combinations"]={"ULS":{"U":{"D":1.35}},"SLS":{"S":{"D":1.}}};raw["metadata"]["include_self_weight"]=False
    raw["supports"][0]["sleeper_id"]="SL";raw["sleepers"]=[{"id":"SL","sleeper_type":"ground_winkler_rc","p1_xyz_m":[-1.2,-offset,0],"p2_xyz_m":[1.2,-offset,0],"width_m":.4,"depth_m":.35,"concrete_E_mpa":30000.,"unit_weight_kn_m3":25.,"soil_k_kn_m3":30000.,"q_allow_kpa":150.,"mu_soil":.35,"fcu_mpa":35.,"fy_mpa":500.,"cover_mm":40.}]
    model=ProjectModel.from_dict(raw);snap=transfer_review_snapshot(model,model.sleepers[0])
    return raw,{"schema":SCHEMA,"source":"Synthetic control confirmed datum, direct loads distinct","confirmed":True,"direct_loads_distinct":True,"snapshot":snap}

def solve(m):return json.loads(solve_json(json.dumps(m)))["result"]

@pytest.mark.parametrize("horizontal,offset",[(0.,0.),(2.,.1)])
def test_actual_native_frame_and_Winkler_one_way_transfer(horizontal,offset):
    raw,rec=fixture(horizontal,offset);initial=solve(raw);assert initial["component_design"]["sleepers"]["SL"]["status"]=="NOT_EVALUATED"
    raw["metadata"]["sleeper_reaction_transfer_reviews"]={"SL":rec};result=solve(raw)
    assert result["reactions"]==initial["reactions"] # no soil-to-frame stiffness or load changes
    sleeper=result["component_design"]["sleepers"]["SL"];transfer=sleeper["reaction_transfer"]
    assert transfer["status"]=="REPORTED_ONE_WAY_REVIEW_ONLY" and transfer["scope"]=="ONE_WAY_NO_FRAME_FEEDBACK"
    assert len(transfer["cases"])==2
    for c in transfer["cases"]:
        factor=1.35 if c["group"]=="ULS" else 1.
        assert c["sleeper_action_at_target"]["FY"]==pytest.approx(-10*factor,abs=1e-8)
        assert c["sleeper_action_at_target"]["FX"]==pytest.approx(horizontal*factor,abs=1e-8)
        assert c["sleeper_action_at_target"]["MZ"]==pytest.approx(-horizontal*(2+offset)*factor,abs=1e-8)
        assert c["moment_transport_residual_knm"]<1e-9 and c["already_factored_unity_internal"]
        screen=sleeper["cases"][c["combo_id"]];assert screen["force_residual_kn"]<1e-6 and screen["moment_residual_knm"]<1e-6;assert screen["max_pressure_kpa"]>0
    assert all(v["status"]=="PASS" for v in result["equilibrium_by_combo"].values())
    stale=copy.deepcopy(raw);stale["sleepers"][0]["p1_xyz_m"][0]-=.2
    z=solve(stale)["component_design"]["sleepers"]["SL"];assert z["status"]=="NOT_EVALUATED" and z["reaction_transfer"]["status"]=="HOLD" and not z["cases"]

def test_review_never_accepts_missing_or_ambiguous_support_link():
    raw,rec=fixture();raw["metadata"]["sleeper_reaction_transfer_reviews"]={"SL":{**rec,"direct_loads_distinct":False}}
    r=solve(raw)["component_design"]["sleepers"]["SL"];assert r["status"]=="NOT_EVALUATED" and not r["cases"]


def test_direct_load_edit_holds_only_transfer_until_reconfirmed(monkeypatch):
    from core import workbench_sleeper_transfer as module
    captured=[];actual=module.sleeper_screen
    def capture(s,loads,*args,**kwargs):
        captured.append([(l.id,copy.deepcopy(l.actions_by_case)) for l in loads]);return actual(s,loads,*args,**kwargs)
    monkeypatch.setattr(module,"sleeper_screen",capture)
    raw,rec=fixture();raw["metadata"]["sleeper_reaction_transfer_reviews"]={"SL":rec};base=solve(raw);before=len(captured)
    direct={"id":"DIRECT","label":"Independent direct installation load","target_type":"sleeper","target_id":"SL","xyz_m":[0,0,0],"station_ratio":.5,"eccentricity_xyz_m":[0,0,0],"interface_kind":"anchor","action_reference":"target","actions_by_case":{"D":{"FY":-5}}}
    raw["interface_loads"]=list(raw["interface_loads"])+[direct];held=solve(raw);z=held["component_design"]["sleepers"]["SL"];assert z["reaction_transfer"]["status"]=="HOLD" and "Direct sleeper load register changed" in z["reason"] and not z["cases"]
    assert held["reactions"]==base["reactions"] and len(captured)==before
    model=ProjectModel.from_dict(raw);rec["snapshot"]=transfer_review_snapshot(model,model.sleepers[0]);checked=solve(raw);assert checked["reactions"]==base["reactions"]
    z=checked["component_design"]["sleepers"]["SL"];assert z["reaction_transfer"]["direct_load_count"]==1 and z["reaction_transfer"]["status"]=="REPORTED_ONE_WAY_REVIEW_ONLY"
    assert captured[-1][0][0]=="DIRECT" and captured[-1][0][1]=={"D":{"FY":-5.0}}
    assert z["cases"]["U"]["max_pressure_kpa"]>base["component_design"]["sleepers"]["SL"]["cases"]["U"]["max_pressure_kpa"]
    for k,v in [("label","Changed source"),("station_ratio",.25),("actions_by_case",{"D":{"FY":-10}})]:
        edited=copy.deepcopy(raw);edited["interface_loads"][-1][k]=v
        if k=="station_ratio":edited["interface_loads"][-1]["xyz_m"]=[-.6,0,0]
        r=solve(edited);z=r["component_design"]["sleepers"]["SL"];assert z["reaction_transfer"]["status"]=="HOLD" and r["reactions"]==base["reactions"]
    removed=copy.deepcopy(raw);removed["interface_loads"].pop();assert solve(removed)["component_design"]["sleepers"]["SL"]["reaction_transfer"]["status"]=="HOLD"


def test_rust_one_way_sleeper_holds_concentrated_vertical_couples():
    raw, review = fixture(horizontal=2., offset=.1)
    raw["metadata"]["sleeper_reaction_transfer_reviews"] = {"SL": review}
    raw["soil_backend"] = "rust"

    def callback(_payload):
        pytest.fail("Unsupported concentrated couple must not enter the Rust point-force solver")

    result = json.loads(solve_json(json.dumps(raw), soil_solve=callback))["result"]
    component = result["component_design"]["sleepers"]["SL"]
    assert component["reaction_transfer"]["status"] == "REPORTED_ONE_WAY_REVIEW_ONLY"
    assert component["cases"]["S"]["status"] == "NOT_EVALUATED"
    assert "concentrated vertical bending couple" in component["cases"]["S"]["reason"]
    assert result["soil_solver"]["operations"] == []
    assert result["equilibrium_by_combo"]["S"]["status"] == "PASS"
