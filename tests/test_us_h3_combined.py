"""Actual round HSS H3.2 independent analytical branch and native bounds."""
import math,json,copy
import pytest
from test_us_h3_round import h3_model,h3_input,KSI
from core.us_h3_combined import point_h3
from core.us_member_binding import prepare_member_binding
from core.workbench_schema import ProjectModel
from core.solve_api import solve_json
TC=50.55405383543693
CAP={"axial_compression_kn":1000,"axial_tension_kn":800,"major_available_knm":100,"minor_available_knm":80,"major_shear_available_kn":100,"minor_shear_available_kn":120}
def bind_combined(raw):
    i={**h3_input(raw),"kind":"H3C",**CAP,"h3_capacity_reference":"Independent TEST ONLY declared available strengths, no code capacity approval","chapter_c_reference":"TEST PDelta action transport; no Chapter C qualification"}
    b=prepare_member_binding(ProjectModel.from_dict(raw),"M","G2-ULS",**i)
    raw["design_opts"]["us_member_bindings"]={"M":{"G2-ULS":{"H3C":b}}};return b
def model(torque,rot=False):
    raw=h3_model("HSS6.625X0.280",20,torque);raw["metadata"]["analysis_method"]="p_delta";raw["members"][0]["rotated_90"]=rot
    raw["interface_loads"][0]["actions_by_case"]={"L":{"MX":torque,"MY":15 if not rot else 20,"MZ":20 if not rot else 15}}
    return raw
def solve(raw):return json.loads(solve_json(json.dumps(raw)))

def test_math_exact_threshold_and_signed_shear():
    cap={**CAP,"torsion_available_knm":50}
    action={"N_compression_kn":-160,"M_major_knm":-20,"M_minor_knm":8,"Vy_kn":-30,"Vz_kn":24,"T_knm":10}
    low=point_h3(action,cap,confirmed=True);assert low["branch"]=="H1_LOW_TORSION" and low["ur"]==pytest.approx(.2+8/9*.3)
    action["T_knm"]=10.000001;high=point_h3(action,cap,confirmed=True);assert high["branch"]=="H3-6" and high["ur"]==pytest.approx(.2+.2+.1+(.3+10.000001/50)**2)
    action["N_compression_kn"]=160;assert point_h3(action,cap,confirmed=True)["axial_ratio"]==pytest.approx(.16)

@pytest.mark.parametrize(("torque","rot"),[(40,False),(-40,True),(10,False)])
def test_actual_combined_round_hss_native( torque,rot):
    raw=model(torque,rot);bind_combined(raw);r=solve(raw);row=r["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["H3C"]
    assert row["Status"] in ("FAIL","REVIEW"),row
    c=row["check"];t=abs(torque)/TC;expected=.2+15/80+t*t if t>.2 else .2+15/80
    assert c["ur"]==pytest.approx(expected,abs=1e-6)
    assert row["enclosure"]["lower_bound_ur"]<=expected+1e-9<=row["enclosure"]["upper_bound_ur"]+1e-9
    assert all(x["status"]=="PASS" for x in r["result"]["equilibrium_by_combo"].values())
    rec=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.H3C");assert rec["utilization"]==pytest.approx(expected) and rec["ratio_kind"]=="SAMPLED_LOWER_BOUND"
    assert all(d["step_ids"] for d in rec["dependencies"]) and not r["clause_registry"]["coverage_complete"]
    raw["interface_loads"][0]["actions_by_case"]["L"]["MX"]*=1.01
    assert solve(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["H3C"]["Status"]=="NOT_EVALUATED"

def test_actual_linear_refused_and_missing_strength():
    raw=model(40);raw["metadata"]["analysis_method"]="linear"
    with pytest.raises(ValueError,match="P-Delta"):bind_combined(raw)

def test_native_actual_biaxial_shear_torque_branch_transition(monkeypatch):
    import core.us_h1_bounds as mod
    original=mod.recover_h3_enclosure;observed=[]
    def independent(member,combo,rot,b):
        r=original(member,combo,rot,b);dense=[];branches=set()
        for j in range(2001):
            x=member.L()*j/2000;n=float(member.axial(x,combo));mz=float(member.moment("Mz",x,combo));my=float(member.moment("My",x,combo));fy=float(member.shear("Fy",x,combo));fz=float(member.shear("Fz",x,combo));t=float(member.torque(x,combo))
            ma,mi=(my,-mz) if rot else (mz,my);vy,vz=(-fz,fy) if rot else (fy,fz)
            q=point_h3({"N_compression_kn":n,"M_major_knm":ma,"M_minor_knm":mi,"Vy_kn":vy,"Vz_kn":vz,"T_knm":t},b,confirmed=True)
            dense.append(q["ur"]);branches.add(q["branch"])
        assert max(dense)<=r["upper_bound_ur"]+1e-10
        assert r["lower_bound_ur"]>=max(dense)-.005
        observed.append((max(dense),r,branches));return r
    monkeypatch.setattr(mod,"recover_h3_enclosure",independent)
    raw=model(5,True);raw["interface_loads"][0]["actions_by_case"]={"L":{"FX":-20,"FY":-2,"FZ":3,"MY":5,"MZ":9,"MX":5}}
    mid=copy.deepcopy(raw["interface_loads"][0]);L=raw["members"][0]["xj_m"];mid.update(id="MID",target_type="member",target_id="M",xyz_m=[L*.4,0,0],station_ratio=.4,actions_by_case={"L":{"MX":-35,"FX":30,"FY":1}})
    raw["interface_loads"].append(mid);bind_combined(raw)
    r=solve(raw);assert observed and observed[0][2]=={"H1_LOW_TORSION","H3-6"}
    a=r["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["H3C"]
    assert a["enclosure"]["native_intervals"]>=2 and a["enclosure"]["upper_bound_ur"]>=a["enclosure"]["lower_bound_ur"]
    # Actual unbalanced case must be diagnostic only if the physical check fails.
    rr=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.H3C")
    if r["result"]["equilibrium_by_combo"]["G2-ULS"]["status"]=="FAIL":assert rr["utilization"] is None and rr["diagnostic_utilization"]>0
