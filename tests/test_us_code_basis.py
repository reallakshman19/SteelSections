"""US-code opt-in gates and actual independently published AISC D2 benchmarks."""
import json, math
from dataclasses import replace
from pathlib import Path
import pytest
from core.us_code_basis import US_CODE, tension_strength, us_basis_gaps, evaluate_us_steel
from core.bs_sections import BS_SECTIONS
from core.workbench_schema import ProjectModel, JointPort, PhysicalMember, InterfaceLoad, SupportAssembly, validate_solve_ready
from core.solve_api import solve_json

REF=Path(__file__).parents[1]/'data/us_tension_benchmarks_r01.json'
KIP=4.4482216152605
KSI=6.894757293168
IN2=645.16

@pytest.mark.parametrize("case",json.loads(REF.read_text())["cases"],ids=lambda c:c["id"])
@pytest.mark.parametrize("method",["LRFD","ASD"])
def test_actual_published_D2_reference(case,method):
    demand=(1.2*case["D"]+1.6*case["L"] if method=="LRFD" else case["D"]+case["L"])*KIP
    r=tension_strength(case["Ag"]*IN2,case["An"]*IN2,case["U"],case["Fy"]*KSI,case["Fu"]*KSI,demand,method)
    e=case["expected"][method]
    for k,v in [("demand_kn",e["demand"]),("yielding_available_kn",e["yielding"]),("rupture_available_kn",e["rupture"])]:
        assert math.isclose(r[k],v*KIP,rel_tol=.01)
    assert r["governing"]=="net_rupture"
    assert r["engineering_qualified"] is False
    assert r["status"]=="REVIEW"
    assert tension_strength(case["Ag"]*IN2,case["An"]*IN2,case["U"],case["Fy"]*KSI,case["Fu"]*KSI,2*r["available_kn"],method)["status"]=="FAIL"

def test_missing_or_invalid_D2_input():
    for bad in [{"ag_mm2":0},{"an_mm2":101},{"shear_lag":1.1},{"fy_mpa":401},{"demand_kn":-1},{"method":"unknown"},{"an_mm2":None}]:
        inp=dict(ag_mm2=100,an_mm2=80,shear_lag=.8,fy_mpa=345,fu_mpa=400,demand_kn=10,method="LRFD")
        inp.update(bad)
        with pytest.raises(ValueError): tension_strength(**inp)

def model():
    sec="UB 203x133x25"
    combo={"ULS":{"US-ULS":{"D":1.2,"L":1.6}},"SLS":{"US-SERVICE":{"D":1,"L":1}}}
    return ProjectModel(project_id="US-01",code_basis=US_CODE,grade="PROJECT_UNVERIFIED",
        joint_ports=(JointPort(id="A",xyz_m=(0.,0.,0.)),JointPort(id="B",xyz_m=(2.,0.,0.))),
        members=(PhysicalMember(id="M",ni_port="A",nj_port="B",xi_m=0,yi_m=0,zi_m=0,xj_m=2,yj_m=0,zj_m=0,section=sec,role="beam",is_cantilever=True,Le_x_m=2,Le_y_m=2,L_ltb_m=2,physical_span_id="M"),),
        supports=(SupportAssembly(id="S",port_id="A",xyz_m=(0.,0.,0.),restraint_6dof=(True,)*6),),
        interface_loads=(InterfaceLoad(id="L",label="L",target_type="port",target_id="B",xyz_m=(2.,0.,0.),actions_by_case={"D":{"FY":-10.},"L":{"FY":-20.}},action_reference="target"),),
        load_combinations=combo,metadata={"include_self_weight":False},
        design_opts={"us_code_basis":{"aisc":"360-22","asce":"7-22","aci":"318-19","method":"LRFD","jurisdiction":"Test project, not jurisdiction adoption","combination_reference":"AISC companion Chapter D gravity combination used for load transport test"}})

def test_us_explicit_cases_and_no_fallback():
    m=model()
    assert not us_basis_gaps(m)
    r=json.loads(solve_json(m.to_json()))["result"]
    assert r["analysis_status"] in ("NOT_EVALUATED","FAIL")
    assert r["us_code_receipt"]["engineering_qualified"] is False
    assert r["steel_design"]["status"]=="NOT_EVALUATED"
    assert r["steel_design"]["max_ur"] is None
    assert r["reactions"]["A"]["ULS_combos"]["US-ULS"]["Fy_kn"]==pytest.approx(44)
    assert r["reactions"]["A"]["SLS_combos"]["US-SERVICE"]["Fy_kn"]==pytest.approx(30)
    assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
    uk=replace(m,code_basis="BS5950_BS8110_LEGACY",grade="S275",design_opts={})
    old=json.loads(solve_json(uk.to_json()))["result"]
    assert old["reactions"]==r["reactions"]
    assert "us_code_receipt" not in old
    for bad in [replace(m,load_combinations={}),replace(m,design_opts={}),replace(m,grade="S275"),replace(m,load_combinations={"ULS":{"u":{"D":1}},"SLS":{"s":{"D":1}}})]:
        with pytest.raises(ValueError): validate_solve_ready(bad)
    with pytest.raises(ValueError):validate_solve_ready(replace(m,code_basis="AISC360_ACI318_GULF"))

def test_explicit_D2_binding_never_reuses_invalid_or_combined_demand():
    m=model();sec=BS_SECTIONS[m.members[0].section]
    binding={"section":sec.name,"section_product_verified":True,"grade":"ASTM A992","material_reference":"Project verified material","section_reference":"Project verified shape","net_area_reference":"Project reviewed connection","ag_mm2":sec.A*1e6,"an_mm2":sec.A*1e6*.8,"U":.9,"fy_mpa":345.,"fu_mpa":450.}
    m=replace(m,grade="ASTM A992",design_opts={**m.design_opts,"us_tension_bindings":{"M":binding}})
    f={"F_comp_kn":0.,"Mx_knm":0.,"My_knm":0.,"Vy_kn":0.,"Vz_kn":0.,"T_knm":0.,"F_tens_kn":100.}
    result={"M":{"section":sec.name,"combo_forces":{"tension":f,"bending":{**f,"Mx_knm":1.}}}}
    out=evaluate_us_steel(m,result,BS_SECTIONS)
    assert out["members"]["M"]["combo_checks"]["tension"]["status"]=="REVIEW"
    assert out["members"]["M"]["combo_checks"]["bending"]["status"]=="NOT_EVALUATED"
    assert out["status"]=="NOT_EVALUATED"
    binding["section_product_verified"]=False
    assert evaluate_us_steel(m,result,BS_SECTIONS)["members"]["M"]["Gov. UR"] is None


def test_explicit_oman_adoption_is_not_us_development_capacity():
    from core.us_code_basis import jurisdiction_applicability
    m=model()
    assert jurisdiction_applicability(m)['status']=='REVIEW_REQUIRED'
    unconfirmed=replace(m,design_opts={**m.design_opts,'us_code_basis':{**m.design_opts['us_code_basis'],'jurisdiction':'Oman office (not a project adoption)'}})
    assert jurisdiction_applicability(unconfirmed)['status']=='REVIEW_REQUIRED'
    sec=BS_SECTIONS[m.members[0].section]
    b={"section":sec.name,"section_product_verified":True,"grade":"ASTM A992","material_reference":"test only","section_reference":"test only","net_area_reference":"test only","ag_mm2":sec.A*1e6,"an_mm2":sec.A*1e6*.8,"U":.9,"fy_mpa":345.,"fu_mpa":450.}
    m=replace(m,grade="ASTM A992",design_opts={**m.design_opts,"us_tension_bindings":{"M":b}})
    f={"F_comp_kn":0.,"Mx_knm":0.,"My_knm":0.,"Vy_kn":0.,"Vz_kn":0.,"T_knm":0.,"F_tens_kn":100.}
    forces={"M":{"section":sec.name,"combo_forces":{"tension":f}}}
    assert evaluate_us_steel(m,forces,BS_SECTIONS)["members"]["M"]["Gov. UR"] is not None
    om=replace(m,design_opts={**m.design_opts,"us_code_basis":{**m.design_opts["us_code_basis"],"adoption_reference":"OMAN_BUILDING_CODE_2025"}})
    assert not us_basis_gaps(om) # elasticity remains available without claiming adoption
    ref=jurisdiction_applicability(om)
    assert ref['status']=='EDITION_MISMATCH' and ref['references']['asce']=='7-16 with Supplement 1'
    assert evaluate_us_steel(om,forces,BS_SECTIONS)["members"]["M"]["Gov. UR"] is None
    before=json.loads(solve_json(m.to_json()))["result"];after=json.loads(solve_json(om.to_json()))["result"]
    assert before["reactions"]==after["reactions"]
    assert after["us_code_receipt"]["jurisdiction_applicability"]["status"]=="EDITION_MISMATCH"
    assert after["steel_design"]["status"]=="NOT_EVALUATED"
    assert any("US_ADOPTION_EDITION_MISMATCH" in w for w in after["analysis_warnings"])
    assert all(v["status"]=="PASS" for v in after["equilibrium_by_combo"].values())
