"""Source WT7x34 geometry and E.7 axial-load native transport; no W alias."""
from pathlib import Path
import json,copy,math
import pytest
from core.workbench_schema import ProjectModel,validate_solve_ready
from core.engineering_db import validate_custom_section
from core.us_member_binding import prepare_member_binding,actual_geometry,FIELDS
from core.solve_api import solve_json
from core.design_api import design_json
KSI=6.894757293168361;KIP=4.4482216152605;IN=.0254;L=20*.3048
SOURCE="AISC Companion v16 E.7 E-49–E-53; WT7x34 source geometry and shear center; declared test"
def tee_model():
    raw=json.loads((Path(__file__).parent/"fixtures/us-member-f3-control.json").read_text())
    raw["project_id"]="US-E4-WT7x34-E7-AXIAL"
    raw["analysis"]["poisson_ratio"]=29000/(2*11200)-1
    raw["custom_sections"]=[{"name":"TEST DECLARED WT7x34","section_type":"WT","mass_kg_m":34*.45359237/.3048,
      "D":7.02*IN,"B":10*IN,"t":.415*IN,"T":.72*IN,"A":10*IN**2,"Ixx":32.6*IN**4,"Iyy":60.7*IN**4,
      "Zxx":5.69*IN**3,"Zyy":12.1*IN**3,"Sxx":10.4*IN**3,"Syy":18.4*IN**3,"rxx":1.81*IN,"ryy":2.46*IN,"J":1.5*IN**4,
      "u":None,"x":None,"cw_m6":3.21*IN**6,"shear_center_y0_m":.930*IN,"tee_axis_basis":"SOURCE_X_X_Y_Y_CENTROIDAL","tee_property_reference":SOURCE,
      "source_line":"AISC E.7 example and interim CMCcomb WT7x34 geometry; not official full shape database"}]
    raw["joint_ports"][1]["xyz_m"]=[L,0,0]
    raw["members"][0].update(section=raw["custom_sections"][0]["name"],xj_m=L,Le_x_m=L,Le_y_m=L,L_ltb_m=L,is_cantilever=False)
    a=raw["supports"][0];a["restraint_6dof"]=[True,True,True,True,False,False]
    b=copy.deepcopy(a);b.update(id="S2",port_id="B",xyz_m=[L,0,0],restraint_6dof=[False,True,True,False,False,False]);raw["supports"].append(b)
    raw["interface_loads"][0].update(xyz_m=[L,0,0],actions_by_case={"D":{"FX":-20*KIP},"L":{"FX":-60*KIP}})
    raw["load_combinations"]={"ULS":{"G2-ULS":{"D":1.2,"L":1.6}},"SLS":{"G2-SERVICE":{"D":1,"L":1}}}
    raw["design_opts"]["us_code_basis"]["combination_reference"]="AISC E.7 published 20 kip D, 60 kip L; actual combinations 1.2D+1.6L TEST"
    return raw
def tee_inputs(raw):
    s=raw["custom_sections"][0];sec=validate_custom_section(s,allow_us_wt=True);g=actual_geometry(sec)
    return {"kind":"E4","fy_mpa":50*KSI,"e_mpa":29000*KSI,"g_mpa":11200*KSI,"geometry":{k:g[k] for k in FIELDS["E4"]},"cw_mm6":s["cw_m6"]*1e18,"y0_mm":s["shear_center_y0_m"]*1000,"tee_property_reference":SOURCE,
            "lx_eff_mm":L*1000,"ly_eff_mm":L*1000,"lz_eff_mm":L*1000,"section_reference":SOURCE,"material_reference":"E.7 source ASTM A992, E and G","restraint_reference":"E.7 pinned-pinned 20-ft effective lengths and reviewed twist/warping scope; declared not physical design","confirmed":True}
def bound(raw,**changes):
    i={**tee_inputs(raw),**changes};m=ProjectModel.from_dict(raw);r=prepare_member_binding(m,"M","G2-ULS",**i)
    api=json.loads(design_json(json.dumps({"command":"us_member_prepare_binding","model":raw,"member_id":"M","case_id":"G2-ULS","input":i})));assert api==r
    raw["design_opts"]["us_member_bindings"]={"M":{"G2-ULS":{"E4":r}}};return r
def actual(raw):return json.loads(solve_json(json.dumps(raw)))
def result(raw):return actual(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["E4"]

@pytest.mark.parametrize("rotated",[False,True])
def test_e7_actual_axial_native_and_source_resistance(rotated):
    raw=tee_model();raw["members"][0]["rotated_90"]=rotated;bound(raw);r=actual(raw);a=r["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["E4"]
    assert a["Status"]=="REVIEW",a
    check=a["check"];assert check["demand_kn"]==pytest.approx(120*KIP) and abs(check["available_kn"]/(128*KIP)-1)<.01
    assert check["governing_mode"]=="FLEXURAL_X"
    assert check["elastic_modes_mpa"]["FLEXURAL_X"]/KSI==pytest.approx(16.2,rel=.01)
    assert check["elastic_modes_mpa"]["FLEXURAL_TORSIONAL_YZ"]/KSI==pytest.approx(29.5,rel=.01)
    assert all(x["status"]=="PASS" for x in r["result"]["equilibrium_by_combo"].values())
    row=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.E4")
    assert row["utilization"]==pytest.approx(check["ur"]) and row["source"]["source_axis_basis"]=="CENTROIDAL_X_X_Y_Y"
    assert not r["clause_registry"]["coverage_complete"] and all(d["step_ids"] for d in row["dependencies"])
    assert "E4.cw_mm6" in {r["clause_registry"]["inputs"][i]["field"] for s in row["steps"] if s["id"]=="Fez" for i in s["input_ids"]}
    assert r["result"]["members"]["M"]["section_axis_basis"]=="SOURCE_CENTROIDAL_X_X_Y_Y_NOT_MAJOR_MINOR_ORDER"
    raw["interface_loads"][0]["actions_by_case"]["L"]["FX"]*=1.01
    assert result(raw)["Status"]=="NOT_EVALUATED"

def test_e4_holds_wrong_geometry_material_and_scope():
    raw=tee_model()
    with pytest.raises(ValueError):validate_custom_section(raw["custom_sections"][0])
    for changes in ({"cw_mm6":1},{"y0_mm":0},{"g_mpa":77000},{"lx_eff_mm":0},{"lz_eff_mm":0},{"tee_property_reference":"wrong"}):
        with pytest.raises(ValueError):bound(raw,**changes)
    # Do not accept WT as a rolled W (and vice versa).
    with pytest.raises(ValueError):bound(raw,kind="E3")
    raw["custom_sections"][0]["cw_m6"]=0
    with pytest.raises(ValueError):validate_solve_ready(ProjectModel.from_dict(raw))

def test_e4_withholds_bending_and_tension_overload_fails():
    raw=tee_model();p=copy.deepcopy(raw["interface_loads"][0]);p.update(id="MID",target_type="member",target_id="M",xyz_m=[L/2,0,0],station_ratio=.5,actions_by_case={"L":{"FY":-2}})
    raw["interface_loads"].append(p);bound(raw);a=result(raw);assert a["Status"]=="NOT_EVALUATED" and "axial compression only" in a["reason"]
    raw=tee_model();raw["interface_loads"][0]["actions_by_case"]["L"]["FX"]*=2;bound(raw);assert result(raw)["Status"]=="FAIL"
    raw=tee_model();raw["interface_loads"][0]["actions_by_case"]["D"]["FX"]*= -1;raw["interface_loads"][0]["actions_by_case"]["L"]["FX"]*= -1;bound(raw);assert result(raw)["Status"]=="NOT_EVALUATED"

@pytest.mark.parametrize("name,check_id,expected",[
 ("US_F3_W21x48_F3B","US.F3",.9950974039931446),("US_F6_W12x58_F5","US.F6",.9271794871794866),("US_E4_WT7x34_E7","US.E4",None)])
def test_loadable_actual_benchmarks_are_current(name,check_id,expected):
    raw=json.loads((Path(__file__).parents[1]/"data/examples"/(name+".json")).read_text());r=actual(raw)
    row=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]==check_id)
    assert row["status"]=="REVIEW" and row["utilization"] is not None
    if expected is not None:assert row["utilization"]==pytest.approx(expected)
    else:assert row["demand"]["value"]==pytest.approx(120*KIP) and abs(row["resistance"]["value"]/(128*KIP)-1)<.01

def test_wt_does_not_enter_legacy_workbench():
    raw=tee_model();raw["code_basis"]="BS5950_BS8110_LEGACY";raw["grade"]="S275"
    with pytest.raises(ValueError,match="valid name and family"):validate_solve_ready(ProjectModel.from_dict(raw))
