import json,math
from copy import deepcopy
from pathlib import Path
from dataclasses import replace
import pytest
from core.workbench_schema import ProjectModel
from core.us_g2_binding import prepare_g2_binding,model_basis_sha
from core.us_h_binding import prepare_h_binding,model_basis_sha as h_basis
from core.solve_api import solve_json
from core.design_api import design_json

FIX=Path(__file__).parent/"fixtures/us-g2-major-control.json"
KSI=6.894757293168361
KIP=4.4482216152605
def fixture(**changes):
    raw=json.loads(FIX.read_text())
    for k,v in changes.items():raw[k]=v
    return raw

def declaration(raw):
    s=raw["custom_sections"][0]
    return {"mode":"W_MAJOR_G2_1A","fy_mpa":50*KSI,"e_mpa":29000*KSI,"depth_mm":1000*s["D"],"web_mm":1000*s["t"],
        "clear_web_ratio":50.1,"clear_web_reference":"Nucor PDF p66 W24x62 h/tw 50.1",
        "section_reference":"Nucor PDF pp66–67 geometry, TEST project declaration; no product approval",
        "material_reference":"AISC G.1B 50 ksi and 29,000 ksi; TEST declaration","confirmed":True}
def bind(raw,**changes):
    m=ProjectModel.from_dict(raw);i={**declaration(raw),**changes};b=prepare_g2_binding(m,"M","G2-ULS",**i)
    assert json.loads(design_json(json.dumps({"command":"us_g2_prepare_binding","model":raw,"member_id":"M","case_id":"G2-ULS","input":i})))==b
    raw["design_opts"]["us_g2_bindings"]={"M":{"G2-ULS":b}}
    assert model_basis_sha(ProjectModel.from_dict(raw))==b["model_basis_sha256"]
    return b
def result(raw):return json.loads(solve_json(json.dumps(raw)))

def test_actual_published_g1b_demand_and_exact_signed_envelope():
    raw=fixture();b=bind(raw);r=result(raw);m=r["result"]["steel_design"]["members"]["M"]
    c=m["g2_case_checks"]["G2-ULS"];v=c["check"]
    assert abs(v["available_kn"]/(306*KIP)-1)<.001 and v["demand_kn"]==pytest.approx(290*KIP)
    assert max(abs(x) for x in c["signed_major_shear_kn"].values())==pytest.approx(290*KIP)
    assert m["Gov. UR"]==pytest.approx(v["ur"]) and m["Status"]=="REVIEW"
    assert all(x["status"]=="PASS" for x in r["result"]["equilibrium_by_combo"].values())
    receipt=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.G2.MAJOR")
    assert receipt["utilization"]==pytest.approx(v["ur"]) and receipt["clause"]=="G2.1(a)" and receipt["resistance"]["value"]==v["available_kn"]
    assert r["clause_registry"]["coverage_complete"] is False
    raw["interface_loads"][0]["actions_by_case"]["L"]["FY"]*=1.1
    stale=result(raw)["result"]["steel_design"]["members"]["M"]["g2_case_checks"]["G2-ULS"]
    assert stale["Status"]=="NOT_EVALUATED" and stale["Gov. UR"] is None and "stale" in stale["reason"]

@pytest.mark.parametrize(("roll","swap"),[(90.0,False),(0.0,True)])
def test_rotated_actual_force_axes_and_failed_capacity(roll,swap):
    raw=fixture();raw["members"][0].update(rotation_deg=roll,rotated_90=swap)
    raw["interface_loads"][0]["actions_by_case"]["L"]={"FZ":350*KIP}
    bind(raw);r=result(raw)["result"];m=r["steel_design"]["members"]["M"];v=m["g2_case_checks"]["G2-ULS"]["check"]
    assert v["demand_kn"]==pytest.approx(350*KIP) and v["status"]=="FAIL" and m["Status"]=="FAIL"
    assert r["members"]["M"]["combo_forces"]["G2-ULS"]["Vz_kn"]==pytest.approx(0,abs=1e-7)
    assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())

@pytest.mark.parametrize("change",[{"mode":"W_MAJOR_G2_1B_CV1"},{"fy_mpa":0},{"e_mpa":205000},{"depth_mm":999},{"web_mm":1},{"confirmed":False},{"clear_web_ratio":54.6}])
def test_refuse_invalid_product_or_branch(change):
    raw=fixture()
    with pytest.raises(ValueError):bind(raw,**change)

def test_source_binding_cannot_promote_published_elastic_reference():
    raw=fixture();src=json.loads((FIX.parents[2]/"data/published_us_reference_r01.json").read_text())["records"][0]
    raw["members"][0]["section"]=src["name"]
    with pytest.raises(ValueError):bind(raw)

def test_independent_h1_and_g2_basis_stays_current():
    raw=fixture();raw["metadata"]["analysis_method"]="p_delta";m=ProjectModel.from_dict(raw)
    h=prepare_h_binding(m,"M","G2-ULS",axial_compression_kn=1e4,axial_tension_kn=1e4,major_available_knm=1e4,minor_available_knm=1e4,section_reference="TEST",capacity_reference="TEST ONLY",chapter_c_reference="TEST ONLY",confirmed=True)
    raw["design_opts"]["us_h_bindings"]={"M":{"G2-ULS":h}}
    b=bind(raw)
    assert model_basis_sha(ProjectModel.from_dict(raw))==h_basis(ProjectModel.from_dict(raw))==h["model_basis_sha256"]==b["model_basis_sha256"]

def w24x55_fixture():
    raw=fixture();s=raw["custom_sections"][0]
    # Owner-supplied third-party v16 exact geometry; d/tw and clear h/tw independently
    # checked against Nucor printed geometry. Test project declaration only.
    inch=.0254
    s.update(name="TEST DECLARED W24x55",mass_kg_m=55*1.48816394357,D=23.6*inch,B=7.01*inch,t=.395*inch,T=.505*inch,A=16.2*inch**2,Ixx=1350*inch**4,Iyy=29.1*inch**4,Zxx=114*inch**3,Zyy=8.3*inch**3,Sxx=134*inch**3,Syy=13.3*inch**3,rxx=9.11*inch,ryy=1.34*inch,J=1.18*inch**4)
    raw["members"][0]["section"]=s["name"];raw["interface_loads"][0]["actions_by_case"]["L"]["FY"]=-250*KIP
    return raw

def bind_w24x55(raw):
    return bind(raw,mode="W_MAJOR_G2_1B_CV1",clear_web_ratio=54.6,clear_web_reference="Nucor PDF p66 W24x55 h/tw 54.6",section_reference="Third-party v16 W24x55 test transport; Nucor p66 d/tw checked")

def test_g2_1b_actual_w24x55_source_geometry_and_independent_hand_capacity():
    raw=w24x55_fixture();bind_w24x55(raw)
    r=result(raw);g=r["result"]["steel_design"]["members"]["M"]["g2_case_checks"]["G2-ULS"]["check"]
    assert g["demand_kn"]==pytest.approx(250*KIP) and g["available_kn"]==pytest.approx(251.694*KIP,rel=1e-9)
    assert g["clauses"]==["G2.1(b)"] and g["ur"]==pytest.approx(250/251.694)
    assert all(x["status"]=="PASS" for x in r["result"]["equilibrium_by_combo"].values())

def test_failed_h1_not_suppressed_by_scoped_g2():
    raw=fixture();raw["metadata"]["analysis_method"]="p_delta";m=ProjectModel.from_dict(raw)
    h=prepare_h_binding(m,"M","G2-ULS",axial_compression_kn=1e4,axial_tension_kn=1e4,major_available_knm=10,minor_available_knm=10,section_reference="TEST",capacity_reference="TEST ONLY",chapter_c_reference="TEST ONLY",confirmed=True)
    raw["design_opts"]["us_h_bindings"]={"M":{"G2-ULS":h}}
    bind(raw);r=result(raw);row=r["result"]["steel_design"]["members"]["M"]
    assert row["Status"]=="FAIL" and row["case_checks"]["G2-ULS"]["method_checks"]["H1"]["Status"]=="FAIL"
    assert row["g2_case_checks"]["G2-ULS"]["Status"]=="REVIEW"
    receipts={x["check_id"]:x for x in r["clause_registry"]["receipts"]}
    assert receipts["US.H1"]["status"]=="FAIL" and receipts["US.G2.MAJOR"]["status"]=="REVIEW"

def test_off_quarter_signed_envelope_not_display_samples():
    raw=fixture();tip=raw["interface_loads"][0];tip["actions_by_case"]["L"]["FY"]=100
    for id,x,f in [("Q1",.30,-1100),("Q2",.40,900)]:
        ld=deepcopy(tip);ld.update(id=id,label=id,target_type="member",target_id="M",xyz_m=[x,0,0],station_ratio=x/2)
        ld["actions_by_case"]["L"]["FY"]=f;raw["interface_loads"].append(ld)
    bind(raw);r=result(raw)["result"];c=r["members"]["M"]["combo_forces"]["G2-ULS"]
    g=r["steel_design"]["members"]["M"]["g2_case_checks"]["G2-ULS"]
    assert g["check"]["demand_kn"]==pytest.approx(1000)
    assert max(abs(s["section"]["Vy_kn"]) for s in c["signed_station_actions"])<=100.000001
    assert min(g["signed_major_shear_kn"].values())<0<max(g["signed_major_shear_kn"].values())
    assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())

def test_w24x55_zero_quarter_pair_load_falsifies_wrong_g2_branch():
    raw=w24x55_fixture()
    raw["members"][0]["xj_m"]=4.0
    for port in raw["joint_ports"]:
        if port["id"]=="B":port["xyz_m"]=[4.0,0,0]
    for k in ("Le_x_m","Le_y_m","L_ltb_m"):raw["members"][0][k]=4.0
    template=raw["interface_loads"][0];raw["interface_loads"]=[]
    for id,x,f in [("Q1",.8,1200),("Q2",.9,-1200)]:
        ld=deepcopy(template);ld.update(id=id,label=id,target_type="member",target_id="M",xyz_m=[x,0,0],station_ratio=x/4)
        ld["actions_by_case"]["L"]["FY"]=f;raw["interface_loads"].append(ld)
    bind_w24x55(raw);r=result(raw)["result"];c=r["members"]["M"]["combo_forces"]["G2-ULS"];g=r["steel_design"]["members"]["M"]["g2_case_checks"]["G2-ULS"]
    assert g["check"]["demand_kn"]==pytest.approx(1200)
    assert g["check"]["ur"]==pytest.approx(1200/(251.694*KIP)) and g["Status"]=="FAIL"
    assert max(abs(s["section"]["Vy_kn"]) for s in c["signed_station_actions"])<1e-7
    reaction=r["reactions"]["A"]["ULS_combos"]["G2-ULS"]
    assert abs(reaction["Fy_kn"])<1e-7 and abs(reaction["Mz_knm"])==pytest.approx(120)
    assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
