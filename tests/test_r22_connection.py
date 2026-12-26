import copy,json,math
from pathlib import Path
import pytest
from core.us_joint_limits import source_control,eccentric_bearing_group,eccentric_fillet_group
from core.solve_api import solve_json
CASES=json.loads(Path("data/us_joint_limits_benchmarks_r01.json").read_text())["cases"][-2:]
BO=CASES[0]["input"]["spec"];WE=CASES[1]["input"]["spec"]
A=[0,0,80,4,0,0]

@pytest.mark.parametrize("case",CASES)
def test_independent_controls(case):
    r=source_control(case["id"],"LRFD")
    assert len(r["comparison"])>=4
    assert all(x["error_pct"]<1e-8 for x in r["comparison"])

def test_signed_plies_and_bound():
    r=eccentric_bearing_group(A,BO)
    expected=[[12.5,7.5],[-12.5,7.5],[12.5,32.5],[-12.5,32.5]]
    for i in range(4):
        assert r["plate_plies"][0]["bolts"][i]["signed_force_uv_kn"]==pytest.approx(expected[i])
        assert r["plate_plies"][1]["bolts"][i]["signed_force_uv_kn"]==pytest.approx([-x for x in expected[i]])
    assert r["clause_checks"]["US.J3.GROUP.TEAROUT"]["ur"] is None
    assert r["clause_checks"]["US.J3.GROUP.TEAROUT"]["conservative_screen_ur"]>0
    # Asymmetric small ply: exact directional lower edge vs inner forward hole; reverse sign on second ply.
    a=copy.deepcopy(BO);a["plate_plies"][0]["bounds_uv_mm"]=a["detail_plate_bounds_uv_mm"]=[-80,80,-80,70]
    r=eccentric_bearing_group([0,0,80,0,0,0],a)
    assert r["plate_plies"][0]["bolts"][3]["tearout"]["steps"]["lc_mm"]==pytest.approx(19.68125)
    assert r["plate_plies"][1]["bolts"][3]["tearout"]["steps"]["lc_mm"]==pytest.approx(59.3625)
    assert r["plate_plies"][0]["bolts"][3]["tearout"]["ligament_basis"]=="EXACT_AXIS"
    # Lower bound exceeded but bearing & bolt remain non-failing.
    a=copy.deepcopy(BO);a["plate_plies"][0]["bounds_uv_mm"]=a["detail_plate_bounds_uv_mm"]=[-66,66,-66,66];a["plate_plies"][0]["thickness_mm"]=5
    x=eccentric_bearing_group([0,0,100,6,0,0],a)["clause_checks"]["US.J3.GROUP.TEAROUT"]
    assert x["status"]=="NOT_EVALUATED" and x["ur"] is None and x["conservative_screen_ur"]>1

@pytest.mark.parametrize("which",["spacing","edge","length","normal","weld-off-edge"])
def test_fit_refusals(which):
    b=copy.deepcopy(BO);w=copy.deepcopy(WE)
    if which=="spacing":
        b["bolts_uv_mm"][0]=[-40,-5];fn=lambda:eccentric_bearing_group(A,b);msg="spacing"
    elif which=="edge":
        b["plate_plies"][0]["bounds_uv_mm"]=b["detail_plate_bounds_uv_mm"]=[-60,80,-80,80];fn=lambda:eccentric_bearing_group(A,b);msg="edge distance"
    elif which=="length":
        w["segments_uv_mm"][0]=[-40,-10,-40,10];fn=lambda:eccentric_fillet_group(A,w);msg="length"
    elif which=="weld-off-edge":
        w["segments_uv_mm"][0]=[-30,-60,-30,60];fn=lambda:eccentric_fillet_group(A,w);msg="plate edge"
    else:fn=lambda:eccentric_bearing_group([1,0,80,4,0,0],b);msg="Normal"
    with pytest.raises(ValueError,match=msg):fn()

@pytest.mark.parametrize("name,check", [("bolt","US.J3.GROUP.SHEAR"),("weld","US.J2.GROUP.WELD")])
def test_actual_model_and_stale(name,check):
    raw=json.loads(Path("data/examples/R22_eccentric_"+name+".json").read_text())
    def solve():return json.loads(solve_json(json.dumps(raw)))
    x=solve();r=x["result"]
    c=r["component_design"]["joint_connections"]["checks"][0]["cases"]["G2-ULS"]
    assert c["face_actions"]==pytest.approx(A,abs=1e-7)
    assert c["status"]=="REVIEW" and c["joint_balance"]["status"]=="PASS" and r["equilibrium_by_combo"]["G2-ULS"]["status"]=="PASS"
    row=next(v for v in x["clause_registry"]["receipts"] if v["check_id"]==check and v["entity_kind"]=="member_end")
    assert row["utilization"]==pytest.approx(c["clause_checks"][check]["ur"])
    if name=="weld":assert row["demand"]["unit"]=="MPa" and row["resistance"]["unit"]=="MPa"
    raw["members"][0]["rotation_deg"]=30
    assert solve()["result"]["component_design"]["joint_connections"]["checks"][0]["status"]=="NOT_EVALUATED"
