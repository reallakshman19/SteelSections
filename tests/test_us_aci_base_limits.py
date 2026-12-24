"""Independent hand calculations from identified normative ACI formulae, not published worked examples."""
import pytest
from core.us_aci_base_limits import concrete_bearing,anchor_interaction

@pytest.mark.parametrize("host,depth,expected",[
 ([150,150,150,150],300,1491.75), # full square area only
 ([225,225,225,225],300,2237.625), # A2/A1=2.25, enhancement 1.5
 ([500,500,500,500],20,1889.55), # depth-controlled 380 mm frustum, factor 380/300
 ([500,500,500,500],300,2983.5), # cap 2
])
def test_bearing_source_hand_calcs(host,depth,expected):
    # 0.65*0.85*30*300^2=1491750 N independently.
    r=concrete_bearing(side_mm=300,host_distances_mm=host,host_depth_mm=depth,fc_mpa=30,demand_kn=1000,confirmed=True)
    assert r["available_kn"]==pytest.approx(expected)
    assert r["ur"]==pytest.approx(1000/expected) and r["engineering_qualified"] is False

@pytest.mark.parametrize("t,v,expected,branch",[
 (20,80,.8,"INTERACTION_EXEMPT"),(20.001,100,1.0000083333333334,"TRILINEAR_COMBINED"),
 (60,60,.9999999999999999,"TRILINEAR_COMBINED"),(70,60,1.3/1.2,"TRILINEAR_COMBINED"),
 (10,110,1.1,"INTERACTION_EXEMPT"),(110,10,1.1,"INTERACTION_EXEMPT")])
def test_interaction_source_hand_calcs(t,v,expected,branch):
    r=anchor_interaction(tension_kn=t,shear_kn=v,tension_available_kn=100,shear_available_kn=100,confirmed=True)
    assert r["ur"]==pytest.approx(expected) and r["branch"]==branch
    assert r["status"]==("FAIL" if expected>1+1e-10 else "REVIEW")

def test_invalid_scope():
    with pytest.raises(ValueError):concrete_bearing(side_mm=300,host_distances_mm=[149,200,200,200],host_depth_mm=300,fc_mpa=30,demand_kn=1000,confirmed=True)
    with pytest.raises(ValueError):anchor_interaction(tension_kn=20,shear_kn=20,tension_available_kn=100,shear_available_kn=100,confirmed=False)

def model_and_bind(kind,actions=None):
    import json
    from test_us_aci_group_binding import model
    from core.workbench_schema import ProjectModel
    from core.us_aci_base_binding import prepare_binding
    from core.design_api import design_json
    raw=model("TENSION",actions=actions if actions is not None else {"FY":-1000} if kind=="BEARING" else {"FY":70,"FX":-60})
    raw["project_id"]="ACI-BASE-"+kind
    raw["supports"][0]["baseplate"]={"plate_B_mm":300,"plate_L_mm":300,"n_bolts":2}
    inp={"kind":kind,"host_rect":{"xmin_m":-.225,"xmax_m":.225,"zmin_m":-.30,"zmax_m":.30,"thickness_mm":300,"surface_y_m":0},
         "source_reference":"ACI 318M-19 hand calculation source; test only","load_path_reference":"Actual independent support reaction port test only",
         "confirmed":True,"manual_action_roles":{"L":"NONSEISMIC"},"manual_nonseismic_reference":"TEST nonseismic load action declaration"}
    if kind=="BEARING":inp["fc_mpa"]=30
    else:inp.update(anchor_points_xz_m=[[0,-.05],[0,.05]],edge_direction="-X",tension_available_kn=100,shear_available_kn=100,product_reference="TEST independently declared governing available strengths, no installed product proof")
    binding=prepare_binding(ProjectModel.from_dict(raw),"S","G2-ULS",**inp)
    assert json.loads(design_json(json.dumps({"command":"us_aci_base_prepare_binding","model":raw,"support_id":"S","case_id":"G2-ULS","input":inp})))==binding
    raw["design_opts"]["us_aci_base_bindings"]={"S":{"G2-ULS":binding}}
    return raw

@pytest.mark.parametrize("kind,expected",[("BEARING",1000/2237.625),("INTERACTION",1.3/1.2)])
def test_native_actual_base_limit_and_stale(kind,expected):
    import json
    from core.solve_api import solve_json
    raw=model_and_bind(kind)
    def solve():return json.loads(solve_json(json.dumps(raw)))
    def run():return solve()["result"]
    result=solve();row=next(x for x in result["clause_registry"]["receipts"] if x["check_id"]=="US.ACI."+kind);assert row["utilization"]==pytest.approx(expected) and row["input_ids"] and all(d["step_ids"] for d in row["dependencies"])
    r=result["result"];c=r["component_design"]["connections"]["S"]["aci_base_limit_cases"]["G2-ULS"]
    assert c["ur"]==pytest.approx(expected) and all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
    assert r["component_design"]["connections"]["S"]["status"]==("FAIL" if expected>1 else "NOT_EVALUATED")
    raw["supports"][0]["baseplate"]["plate_B_mm"]=301
    assert run()["component_design"]["connections"]["S"]["aci_base_limit_cases"]["G2-ULS"]["status"]=="NOT_EVALUATED"

def test_native_refuses_mixed_bearing_and_moment():
    import json
    from core.solve_api import solve_json
    for kind,load in [("BEARING",{"FY":-1000,"FX":1}),("INTERACTION",{"FY":70,"FX":-60,"MZ":1})]:
        r=json.loads(solve_json(json.dumps(model_and_bind(kind,load))))
        assert r["result"]["component_design"]["connections"]["S"]["aci_base_limit_cases"]["G2-ULS"]["status"]=="NOT_EVALUATED"
