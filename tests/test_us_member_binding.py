"""Actual FE demand transport + independent published scoped member strengths."""
import json,math
from pathlib import Path
from copy import deepcopy
from dataclasses import replace
import pytest
from core.workbench_schema import ProjectModel
from core.us_member_binding import prepare_member_binding,member_basis_sha,actual_geometry,FIELDS
from core.us_g2_binding import model_basis_sha
from core.us_h_binding import model_basis_sha as h_basis
from core.solve_api import solve_json
from core.design_api import design_json
from core.engineering_db import validate_custom_section

BASE=Path(__file__).parent/"fixtures/us-g2-major-control.json"
CAT=json.loads((BASE.parents[2]/"data/published_us_reference_r01.json").read_text())["records"]
KSI=6.894757293168361;KIP=4.4482216152605;KIPFT=KIP*.3048
CASES=[
    ("G6","W21x48","FZ",120*KIP,189*KIP,None,None,None,None),
    ("E3","W14x132","FX",-840*KIP,892*KIP,17.7,30*304.8,30*304.8,None),
    ("E3","W14x90","FX",-840*KIP,927*KIP,25.9,30*304.8,15*304.8,None),
    ("F2Y","W18x50","MZ",266*KIPFT,379*KIPFT,None,None,None,0),
]
def model(case):
    kind,section,axis,force,_,ratio,lx,ly,lb=case
    raw=json.loads(BASE.read_text());src=next(x for x in CAT if x["nominal_designation"]==section)
    fields="section_type mass_kg_m D B t T A Ixx Iyy Zxx Zyy Sxx Syy rxx ryy J".split()
    custom={k:src[k] for k in fields}
    custom.update(name="TEST DECLARED "+section,source_line="Nucor source geometry TEST transport only",u=.85,x=15)
    raw["custom_sections"]=[custom];raw["members"][0]["section"]=custom["name"];raw["interface_loads"][0]["actions_by_case"]={"L":{axis:force}}
    raw["project_id"]="US-MEMBER-ADAPTER-"+kind+"-"+section;raw["design_opts"]["us_code_basis"]["combination_reference"]="AISC source demand witness; test force transport only"
    return raw
def inputs(raw,case):
    kind,section,axis,force,expected,ratio,lx,ly,lb=case
    g=actual_geometry(validate_custom_section(raw["custom_sections"][0]))
    return {"kind":kind,"fy_mpa":50*KSI,"e_mpa":29000*KSI,"geometry":{k:g[k] for k in FIELDS[kind]},"section_reference":"Nucor "+section+" TEST source geometry",
          "material_reference":"AISC example 50 ksi / 29000 ksi TEST transport","clear_web_ratio":ratio,"clear_web_reference":"AISC v16 example h/tw" if ratio is not None else None,
          "lx_eff_mm":lx,"ly_eff_mm":ly,"lb_mm":lb,"restraint_reference":"AISC example TEST declared lengths; not actual project bracing qualification" if kind!="G6" else None,"confirmed":True}
def bind(raw,case,**changes):
    m=ProjectModel.from_dict(raw);i={**inputs(raw,case),**changes};b=prepare_member_binding(m,"M","G2-ULS",**i)
    api=json.loads(design_json(json.dumps({"command":"us_member_prepare_binding","model":raw,"member_id":"M","case_id":"G2-ULS","input":i})));assert api==b
    raw["design_opts"].setdefault("us_member_bindings",{}).setdefault("M",{}).setdefault("G2-ULS",{})[b["kind"]]=b
    assert member_basis_sha(ProjectModel.from_dict(raw))==b["model_basis_sha256"]==model_basis_sha(ProjectModel.from_dict(raw))==h_basis(ProjectModel.from_dict(raw))
    return b
def run(raw):return json.loads(solve_json(json.dumps(raw)))

@pytest.mark.parametrize("case",CASES)
def test_real_fe_actual_source_demand_and_published_strength(case):
    raw=model(case);b=bind(raw,case);r=run(raw);kind=case[0];m=r["result"]["steel_design"]["members"]["M"];c=m["additional_member_case_checks"]["G2-ULS"][kind]["check"]
    v=c["available_knm" if kind=="F2Y" else "available_kn"];d=c["demand_knm" if kind=="F2Y" else "demand_kn"]
    assert abs(v/case[4]-1)<.003 and d==pytest.approx(abs(case[3]),abs=1e-6)
    assert m["Gov. UR"]==pytest.approx(d/v) and m["Status"]=="REVIEW"
    assert all(x["status"]=="PASS" for x in r["result"]["equilibrium_by_combo"].values())
    cid={"G6":"US.G6.MINOR","E3":"US.E3","F2Y":"US.F2Y"}[kind]
    receipt=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]==cid)
    assert receipt["utilization"]==pytest.approx(d/v) and receipt["resistance"]["value"]==v and not r["clause_registry"]["coverage_complete"]
    inputs_by_id=r["clause_registry"]["inputs"];steps={x["id"]:x for x in receipt["steps"]}
    assert all(dep["step_ids"] for dep in receipt["dependencies"])
    def step_fields(key):return {inputs_by_id[x]["field"] for x in steps[key]["input_ids"]}
    if kind=="E3":assert "E3.ag_mm2" not in step_fields("slenderness_x") and "E3.ag_mm2" in step_fields("Pn_x")
    elif kind=="F2Y":assert "F2Y.lb_mm" not in step_fields("nominal") and "F2Y.lb_mm" in step_fields("lb_scope")
    else:assert "G6.T_knm" in step_fields("torsion_scope") and "G6.T_knm" not in step_fields("nominal")

    raw["interface_loads"][0]["actions_by_case"]["L"][case[2]]*=1.01
    g=run(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"][kind]
    assert g["Status"]=="NOT_EVALUATED" and "stale" in g["reason"]

def test_actual_g6_torsion_refusal_and_fail():
    case=CASES[0];raw=model(case);raw["interface_loads"][0]["actions_by_case"]["L"]["MX"]=10
    bind(raw,case);r=run(raw);c=r["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["G6"]
    assert c["Status"]=="NOT_EVALUATED" and "torsion" in c["reason"]
    raw=model(case);raw["interface_loads"][0]["actions_by_case"]["L"]["FZ"]=200*KIP
    bind(raw,case);r=run(raw);assert r["result"]["steel_design"]["members"]["M"]["Status"]=="FAIL"

@pytest.mark.parametrize(("index","change"),[(0,{"confirmed":False}),(0,{"clear_web_ratio":10,"clear_web_reference":"test"}),(1,{"lx_eff_mm":0}),(1,{"clear_web_ratio":100}),(1,{"restraint_reference":None}),(3,{"lb_mm":100000}),(3,{"e_mpa":205000}),(3,{"clear_web_ratio":100})])
def test_refuse_beyond_scoped_source(index,change):
    case=CASES[index];raw=model(case)
    with pytest.raises(ValueError):bind(raw,case,**change)

def test_no_alias_and_actual_source_geometry_mismatch():
    case=CASES[0];raw=model(case);raw["members"][0]["section"]=next(x for x in CAT if x["nominal_designation"]==case[1])["name"]
    with pytest.raises(ValueError):bind(raw,case)
    raw=model(case);g=inputs(raw,case)["geometry"];g["tf_mm"]*=2
    with pytest.raises(ValueError):bind(raw,case,geometry=g)

def test_combined_adapter_preserves_independent_g2_failure_and_e3_review():
    case=CASES[1];raw=model(case)
    raw["interface_loads"][0]["actions_by_case"]["L"]["FY"]=-3000
    m=ProjectModel.from_dict(raw);from core.us_g2_binding import prepare_g2_binding
    g=inputs(raw,case)["geometry"]
    g2=prepare_g2_binding(m,"M","G2-ULS",mode="W_MAJOR_G2_1A",fy_mpa=50*KSI,e_mpa=29000*KSI,depth_mm=g["d_mm"],web_mm=g["tw_mm"],clear_web_ratio=17.7,clear_web_reference="AISC E.1C geometry",section_reference="TEST W14x132 Nucor",material_reference="TEST AISC grade source",confirmed=True)
    raw["design_opts"]["us_g2_bindings"]={"M":{"G2-ULS":g2}}
    bind(raw,case);r=run(raw);m=r["result"]["steel_design"]["members"]["M"];receipts={x["check_id"]:x for x in r["clause_registry"]["receipts"]}
    assert m["Status"]=="FAIL" and receipts["US.G2.MAJOR"]["status"]=="FAIL" and receipts["US.E3"]["status"]=="REVIEW"
    assert m["case_checks"]["G2-ULS"]["G2 Major Shear UR"]==receipts["US.G2.MAJOR"]["utilization"]
    assert m["case_checks"]["G2-ULS"]["E3 Flexural Compression UR"]==receipts["US.E3"]["utilization"]
    assert all(x["status"]=="PASS" for x in r["result"]["equilibrium_by_combo"].values())

def test_g6_rotated_property_swap_uses_exact_minor_envelope():
    case=CASES[0];raw=model(case);raw["members"][0]["rotated_90"]=True
    raw["interface_loads"][0]["actions_by_case"]["L"]={"FY":120*KIP}
    bind(raw,case);r=run(raw);g=r["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["G6"]["check"]
    assert g["demand_kn"]==pytest.approx(120*KIP) and r["result"]["members"]["M"]["combo_forces"]["G2-ULS"]["Vy_kn"]==pytest.approx(0,abs=1e-7)

# Published F3/F6 formula witnesses, loaded in the actual native frame; the
# source section and force transport remain distinct from project qualification.
F36_CASES=[
 ("F3","W21x48","MZ",396*KIPFT,398*KIPFT,None,None,None,None),
 ("F6","W12x58","MY",113*KIPFT,122*KIPFT,None,None,None,None),
 ("F6","W14x82","MY",67.6*KIPFT,168*KIPFT,None,None,None,None),
 ("F6","W10x33","MY",13.1*KIPFT,52.5*KIPFT,None,None,None,None),
]
def f36_inputs(raw,case):
    i=inputs(raw,case)
    if case[0]=="F3":i["continuous_brace_coverage"]="BOTH_FLANGES_AND_END_TWIST"
    else:i["restraint_reference"]=None
    return i

@pytest.mark.parametrize("case",F36_CASES)
def test_f36_actual_published_and_trace(case):
    raw=model(case);bind(raw,case,**f36_inputs(raw,case));r=run(raw);kind=case[0]
    a=r["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"][kind]
    assert a["Status"]=="REVIEW",a
    c=a["check"];assert abs(c["available_knm"]/case[4]-1)<.01 and c["demand_knm"]==pytest.approx(abs(case[3]),abs=1e-6)
    assert all(x["status"]=="PASS" for x in r["result"]["equilibrium_by_combo"].values())
    row=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US."+kind)
    assert row["utilization"]==pytest.approx(c["ur"]);assert row["resistance"]["value"]==c["available_knm"]
    assert not r["clause_registry"]["coverage_complete"] and all(d["step_ids"] for d in row["dependencies"])
    by_id=r["clause_registry"]["inputs"];steps={x["id"]:x for x in row["steps"]}
    def fields(step):return {by_id[i]["field"] for i in steps[step]["input_ids"]}
    if kind=="F3":assert "F3.continuous_brace_coverage" in fields("restraint_scope") and "F3.sx_mm3" in fields("nominal")
    else:assert "F6.sy_mm3" in fields("elastic_cap") and "F6.zy_mm3" in fields("plastic")
    raw["interface_loads"][0]["actions_by_case"]["L"][case[2]]*=1.01
    assert run(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"][kind]["Status"]=="NOT_EVALUATED"

def test_f36_rotation_reversal_overload_and_torsion():
    case=F36_CASES[1]
    for rotated,axis in [(False,"MY"),(True,"MZ")]:
        for sign in (-1,1):
            raw=model(case);raw["members"][0]["rotated_90"]=rotated
            raw["interface_loads"][0]["actions_by_case"]["L"]={axis:sign*200*KIPFT}
            bind(raw,case,**f36_inputs(raw,case));r=run(raw);a=r["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["F6"]
            assert a["Status"]=="FAIL" and a["native_action_value"]==pytest.approx(200*KIPFT)
    for case in F36_CASES[:2]:
        raw=model(case);raw["interface_loads"][0]["actions_by_case"]["L"]["MX"]=5
        bind(raw,case,**f36_inputs(raw,case))
        a=run(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"][case[0]]
        assert a["Status"]=="NOT_EVALUATED" and "torsion" in a["reason"]

def test_f36_refuses_unqualified_scope():
    case=F36_CASES[0];raw=model(case)
    for change in ({"continuous_brace_coverage":None},{"continuous_brace_coverage":"SECTION_PLUS_Y"},{"clear_web_ratio":100,"clear_web_reference":"exceeds actual gross depth"}):
        with pytest.raises(ValueError):bind(raw,case,**{**f36_inputs(raw,case),**change})
    # F3 section is noncompact, so F6-1 must reject it.
    bad=("F6","W21x48","MY",50*KIPFT,1,None,None,None,None);raw=model(bad)
    with pytest.raises(ValueError,match="compact flange"):bind(raw,bad,**f36_inputs(raw,bad))
