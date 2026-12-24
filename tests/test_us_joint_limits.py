import math
import pytest
from core.us_joint_limits import fillet_longitudinal,bearing_bolt
KIP=4.4482216152605
KSI=6.894757293168361
J1=dict(leg_mm=3/16*25.4,length_mm=27*25.4,plate_thickness_mm=1/4*25.4,edge_plate_mm=1/4*25.4,plate_fu_mpa=65*KSI,electrode_mpa=70*KSI,confirmed=True,dimensional_basis="US_CUSTOMARY")
J3=dict(diameter_mm=.75*25.4,group="120",threads="N",shear_planes=1,confirmed=True)

@pytest.mark.parametrize("method,force,weld,base",[("LRFD",200,206,395),("ASD",133,137,264)])
def test_source_j1(method,force,weld,base):
    # Independent AISC V16 Example J.1 printed available strengths.
    r=fillet_longitudinal([0,0,force*KIP,0,0,0],**J1,method=method)
    assert r["US.J2.WELD"]["available_kn"]/KIP==pytest.approx(weld,rel=.005)
    assert r["US.J2.BASE"]["available_kn"]/KIP==pytest.approx(base,rel=.005)
    assert r["US.J2.WELD"]["steps"]["beta"]==pytest.approx(.912)
    assert all(x["status"]=="REVIEW" for x in r.values())

@pytest.mark.parametrize("method,tension,shear,cap",[("LRFD",23.4,8.0,25.5),("ASD",15.5,5.33,17.0)])
def test_source_j3(method,tension,shear,cap):
    # Independent AISC V16 Example J.3 strength, not an evaluator-generated target.
    r=bearing_bolt([tension*KIP,shear*KIP,0,0,0,0],**J3,method=method)
    assert r["US.J3.TENSION"]["available_kn"]/KIP==pytest.approx(cap,rel=.005)
    assert r["US.J3.SHEAR"]["available_kn"]/KIP==pytest.approx(math.pi*.75**2/4*54*(.75 if method=="LRFD" else .5))
    assert not r["US.J3.TENSION"]["steps"]["interaction_exempt"]

def test_scope_and_failure_controls():
    with pytest.raises(ValueError,match="longitudinal"):fillet_longitudinal([0,1,10,0,0,0],**J1,method="LRFD")
    with pytest.raises(ValueError,match="bounds"):fillet_longitudinal([0,0,10,0,0,0],**{**J1,"leg_mm":7},method="LRFD")
    with pytest.raises(ValueError,match="Compression"):bearing_bolt([-1,10,0,0,0,0],**J3,method="LRFD")
    with pytest.raises(ValueError,match="eccentric"):bearing_bolt([1,10,0,1,0,0],**J3,method="LRFD")
    r=bearing_bolt([100,1000,0,0,0,0],**J3,method="LRFD")
    assert r["US.J3.SHEAR"]["status"]=="FAIL" and r["US.J3.TENSION"]["status"]=="FAIL" and r["US.J3.TENSION"]["ur"] is None
    for multiple,beta in [(100,1),(200,.8),(300,.6),(400,.45)]:
        r=fillet_longitudinal([0,0,10,0,0,0],**{**J1,"length_mm":J1["leg_mm"]*multiple},method="LRFD")
        assert r["US.J2.WELD"]["steps"]["beta"]==pytest.approx(beta)

def actual_model(kind):
    from pathlib import Path
    import json,copy
    from core.workbench_schema import ProjectModel
    from core.workbench_joint_connections import bearing_context
    from core.solve_api import solve_json
    raw=json.loads((Path(__file__).parent/"fixtures/us-member-f3-control.json").read_text())
    raw["joint_ports"].append({**copy.deepcopy(raw["joint_ports"][1]),"id":"C","xyz_m":[4,0,0]})
    raw["members"].append({**copy.deepcopy(raw["members"][0]),"id":"M2","physical_span_id":"M2","ni_port":"B","nj_port":"C","xi_m":2,"xj_m":4})
    if kind=="us_longitudinal_fillet":
        force={"FX":200*KIP};specific={k:v for k,v in J1.items() if k!="confirmed"};plane="y";specific["segments_uv_mm"]=[[-9*25.4,-13.5*25.4,-9*25.4,13.5*25.4],[9*25.4,-13.5*25.4,9*25.4,13.5*25.4]]
    else:
        force={"FX":23.4*KIP,"FY":8*KIP,"MZ":-16*KIP};specific={k:v for k,v in J3.items() if k!="confirmed"};plane="x";specific["bolts_uv_mm"]=[[0,0]]
    raw["interface_loads"][0].update(target_type="port",target_id="C",xyz_m=[4,0,0],action_reference="target",actions_by_case={"L":force})
    raw["metadata"].update(include_self_weight=False,analysis_method="linear")
    spec={"member_id":"M2","end":"i","port_id":"B","section":raw["members"][1]["section"],"axis_xyz":[1,0,0],"rotation_deg":0.,"rotated_90":False,"code_basis":raw["code_basis"],"type":kind,"plane":plane,"offset_nuv_mm":[0,0,0],"sole_concentric_path":True,"reference":"AISC V16 J.1 or J.3 independent source force transport, not installed connection",**specific}
    spec["connection_context"]=bearing_context(ProjectModel.from_dict(raw),"B")
    raw["design_opts"]["joint_connection_checks"]=[spec]
    return raw

@pytest.mark.parametrize("kind",["us_longitudinal_fillet","us_single_bearing_bolt"])
def test_actual_native_signed_member_end_and_stale_basis(kind):
    import json
    from core.solve_api import solve_json
    raw=actual_model(kind)
    def solve():return json.loads(solve_json(json.dumps(raw)))
    r=solve();assert "result" in r,r
    rec=r["result"]["component_design"]["joint_connections"]["checks"][0]
    c=rec["cases"]["G2-ULS"]
    assert c["status"]=="REVIEW",c
    assert c["joint_balance"]["status"]=="PASS"
    assert r["result"]["equilibrium_by_combo"]["G2-ULS"]["status"]=="PASS"
    rows=[v for v in r["clause_registry"]["receipts"] if v["entity_kind"]=="member_end"]
    assert len(rows)==2 and all(v["utilization"]>0 and v["input_ids"] for v in rows),rows
    for v in rows:assert v["utilization"]==pytest.approx(c["clause_checks"][v["check_id"]]["ur"])
    raw["members"][0]["rotation_deg"]=30
    assert solve()["result"]["component_design"]["joint_connections"]["checks"][0]["status"]=="NOT_EVALUATED"

@pytest.mark.parametrize("case_id",["J.1","J.3"])
@pytest.mark.parametrize("method",["LRFD","ASD"])
def test_actual_source_api_controls(case_id,method):
    import json
    from core.design_api import design_json
    result=json.loads(design_json(json.dumps({"command":"us_joint_limits_source","case_id":case_id,"method":method})))
    assert all(r["error_pct"]<.5 for r in result["comparison"])
    assert not result["engineering_qualified"]
