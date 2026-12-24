import math
import pytest
from core.us_aci_foundation_limits import isolated_square_pad,rc_strip
P=dict(side_m=2,thickness_m=.4,pedestal_side_m=.4,pedestal_height_m=.5,dx_mm=330,dz_mm=310,asx_mm2_m=1200,asz_mm2_m=1200,fc_mpa=30,fy_mpa=420,concrete_gamma_kn_m3=24,uls_reaction_kn=400,sls_reaction_kn=280,dead_factor=1.2,allowable_gross_kpa=100,confirmed=True)
def test_square_pad_independent_hand_calculation():
    r=isolated_square_pad(**P)
    # Independent equilibrium and section actions (kN, metres) from R13.2.6.3.
    assert r["pad_self_weight_kn"]==pytest.approx(38.4)
    assert r["pedestal_self_weight_kn"]==pytest.approx(1.92)
    assert r["gross_uls_kpa"]==pytest.approx(112.096)
    assert r["gross_sls_kpa"]==pytest.approx(80.08)
    assert r["net_structural_kpa"]==pytest.approx(100.576)
    assert r["checks"]["flexure_x"]["demand"]==pytest.approx(32.18432)
    assert r["checks"]["shear_z"]["demand"]==pytest.approx(49.28224)
    assert r["checks"]["punching"]["demand"]==pytest.approx(100.576*(4-.72**2))
    # Independent flexure section arithmetic, N-mm; no generated targets.
    a=504000/(.85*30*1000)
    assert r["checks"]["flexure_x"]["resistance"]==pytest.approx(.9*504000*(330-a/2)/1e6)
    assert r["checks"]["punching"]["resistance"]==pytest.approx(.75*.33*math.sqrt(2/(1+.004*320))*math.sqrt(30)*2880*320/1000)
    assert not r["engineering_qualified"]
def test_foundation_structural_failure_and_missing_steel():
    r=isolated_square_pad(**{**P,"uls_reaction_kn":4000})
    assert any(v["status"]=="FAIL" for v in r["checks"].values())
    with pytest.raises(ValueError,match="minimum"):isolated_square_pad(**{**P,"asx_mm2_m":200})
    with pytest.raises(ValueError,match="punching"):isolated_square_pad(**{**P,"pedestal_side_m":1.8})

def native_model():
    from test_us_aci_group_binding import model
    from core.workbench_schema import ProjectModel
    from core.us_aci_foundation_binding import prepare_binding
    from core.design_api import design_json
    import json
    raw=model("TENSION",{"FY":-400});raw["project_id"]="ACI-ISOLATED-SQUARE-PAD"
    raw["supports"][0]["foundation_id"]="F"
    raw["foundations"]=[{"id":"F","foundation_type":"isolated","support_ids":["S"],"center_xz_m":[0,0],"B_m":2,"L_m":2,"h_m":.4,"pedestal_m":.4,"pedestal_h_m":.5,"overburden_m":0,"q_allow_kpa":100,"uls_dead_factor":1.2}]
    raw["load_combinations"]["SLS"]={"SERVICE":{"L":.7}}
    inp={k:P[k] for k in ("fc_mpa","fy_mpa","concrete_gamma_kn_m3","dx_mm","dz_mm","asx_mm2_m","asz_mm2_m")}
    inp.update(source_reference="ACI 318M-19 source hand calculation; test only",reinforcement_reference="TEST explicit actual bottom orthogonal Grade420 steel areas and depths",soil_reference="TEST explicitly declared gross allowable only",confirmed=True,manual_action_roles={"L":"NONSEISMIC"},manual_nonseismic_reference="TEST nonseismic scope")
    b=prepare_binding(ProjectModel.from_dict(raw),"F","G2-ULS","SERVICE",**inp)
    assert json.loads(design_json(json.dumps({"command":"us_aci_foundation_prepare_binding","model":raw,"foundation_id":"F","uls_case":"G2-ULS","sls_case":"SERVICE","input":inp})))==b
    raw["design_opts"]["us_aci_foundation_bindings"]={"F":b}
    return raw

def test_actual_native_foundation_sls_uls_and_stale():
    import json
    from core.solve_api import solve_json
    raw=native_model()
    def run():return json.loads(solve_json(json.dumps(raw)))["result"]
    envelope=json.loads(solve_json(json.dumps(raw)));r=envelope["result"];f=r["component_design"]["foundations"]["F"]
    rows=[x for x in envelope["clause_registry"]["receipts"] if x["entity_kind"]=="foundations"];assert len(rows)==6 and all(x["utilization"] is not None for x in rows)
    assert f["status"]=="NOT_EVALUATED" and f["engineering_qualified"] is False
    assert f["gross_sls_kpa"]==pytest.approx(80.08) and f["net_structural_kpa"]==pytest.approx(100.576)
    assert f["uls_reaction"]["Fy_kn"]==pytest.approx(400) and f["sls_reaction"]["Fy_kn"]==pytest.approx(280)
    assert f["checks"]["flexure_x"]["demand"]==pytest.approx(32.18432)
    raw["foundations"][0]["h_m"]=.41
    assert "stale" in run()["component_design"]["foundations"]["F"]["reason"].lower()

def sleeper_model():
    from test_us_aci_group_binding import model
    from core.workbench_schema import ProjectModel
    from core.us_aci_sleeper_binding import prepare_binding
    raw=model("TENSION",{"FY":-10});raw["project_id"]="ACI-RC-SLEEPER"
    raw["sleepers"]=[{"id":"SL","sleeper_type":"pedestal_rc","p1_xyz_m":[0,0,2],"p2_xyz_m":[2,0,2],"width_m":.4,"depth_m":.35,"pedestal_stations_m":[0,2],"unit_weight_kn_m3":24}]
    raw["interface_loads"].append({"id":"SL-LOAD","label":"isolated sleeper actual point force","target_type":"sleeper","target_id":"SL","xyz_m":[1,0,2],"station_ratio":.5,"interface_kind":"shoe","eccentricity_xyz_m":[0,0,0],"actions_by_case":{"L":{"FY":-10}},"action_reference":"target"})
    b=prepare_binding(ProjectModel.from_dict(raw),"SL","G2-ULS",fc_mpa=30,fy_mpa=420,effective_depth_mm=300,steel_area_mm2=600,dead_factor=1.2,source_reference="TEST simple span source",reinforcement_reference="TEST actual installed Grade420 reinforcement",confirmed=True,manual_action_roles={"L":"NONSEISMIC"},manual_nonseismic_reference="TEST nonseismic action")
    raw["design_opts"]["us_aci_sleeper_bindings"]={"SL":b}
    return raw

def test_actual_rc_sleeper_simple_span():
    import json
    from core.solve_api import solve_json
    raw=sleeper_model()
    r=json.loads(solve_json(json.dumps(raw)))["result"]["component_design"]["sleepers"]["SL"]
    # P*L/4 + w L²/8; R=P/2+w L/2.
    assert r["action"]["max_abs_moment_knm"]==pytest.approx(7.016)
    assert r["action"]["max_abs_shear_kn"]==pytest.approx(9.032)
    assert r["status"]=="NOT_EVALUATED" and r["checks"]["flexure"]["status"]=="REVIEW"
