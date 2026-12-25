"""Source geometry and independent hand arithmetic; no published H3 example claimed."""
from pathlib import Path
import json,math,copy
import pytest
from core.engineering_db import validate_custom_section
from core.workbench_schema import ProjectModel
from core.us_member_binding import prepare_member_binding,actual_geometry,FIELDS
from core.us_h3_round import round_hss_torsion
from core.solve_api import solve_json
from core.design_api import design_json
KSI=6.894757293168361;KIP=4.4482216152605;IN=.0254
SOURCE="CMCcomb AISC-v16-derived geometry; AISC 360-22 B4.2 and H3.1 analytical witness; product certificate not verified"
# Source rows: OD, design wall, nominal wall, nominal weight, design A,I,J,S,Z,r.
SHAPES={"HSS6.625X0.280":(6.63,.260,.280,18.99,5.2,26.4,52.7,7.96,10.5,2.25),
        "HSS26.000X0.313":(26,.291,.313,85.81,23.5,1940,3880,149,192,9.09)}
def h3_model(name,feet,torque):
    raw=json.loads((Path(__file__).parent/"fixtures/us-member-f3-control.json").read_text());d,t,tn,w,a,i,j,s,z,r=SHAPES[name]
    sec={"name":"TEST "+name,"section_type":"CHS","forming_process":"cold-formed source A500 declaration","us_hss_wall_basis":"ASTM_A500_B4_2_DESIGN_WALL","nominal_wall_m":tn*IN,"wall_thickness_reference":SOURCE,"mass_kg_m":w*.45359237/.3048,"D":d*IN,"B":d*IN,"t":t*IN,"T":t*IN,"A":a*IN**2,"Ixx":i*IN**4,"Iyy":i*IN**4,"Zxx":s*IN**3,"Zyy":s*IN**3,"Sxx":z*IN**3,"Syy":z*IN**3,"rxx":r*IN,"ryy":r*IN,"J":j*IN**4,"u":None,"x":None,"source_line":SOURCE}
    L=feet*.3048;raw["project_id"]="H3T-"+name+"-"+str(feet);raw["grade"]="ASTM A500 Gr.C";raw["custom_sections"]=[sec];raw["members"][0].update(section=sec["name"],xj_m=L,Le_x_m=L,Le_y_m=L,L_ltb_m=L);raw["joint_ports"][1]["xyz_m"]=[L,0,0]
    raw["interface_loads"][0].update(xyz_m=[L,0,0],actions_by_case={"L":{"MX":torque}})
    raw["metadata"]["include_self_weight"]=False
    raw["design_opts"]["us_code_basis"]["combination_reference"]="TEST isolated pure torque; no gravity or combined design"
    return raw
def h3_input(raw):
    sec=validate_custom_section(raw["custom_sections"][0],allow_us_hss=True);g=actual_geometry(sec)
    return {"kind":"H3T","fy_mpa":50*KSI,"e_mpa":29000*KSI,"geometry":{k:g[k] for k in FIELDS["H3T"]},"section_reference":SOURCE,"material_reference":"TEST declared ASTM A500 Grade C 50 ksi; no product approval","confirmed":True}
def bind(raw,**changes):
    i={**h3_input(raw),**changes};b=prepare_member_binding(ProjectModel.from_dict(raw),"M","G2-ULS",**i);api=json.loads(design_json(json.dumps({"command":"us_member_prepare_binding","model":raw,"member_id":"M","case_id":"G2-ULS","input":i})));assert api==b
    raw["design_opts"]["us_member_bindings"]={"M":{"G2-ULS":{"H3T":b}}};return b
def solve(raw):return json.loads(solve_json(json.dumps(raw)))
def check(raw):return solve(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["H3T"]

# Independent numeric witness obtained in US customary units using source D/t,
# specified L, Fy=50ksi E=29000ksi and conservative C. Values fixed independently
# of implementation; small difference from catalogue C is intentional.
@pytest.mark.parametrize(("name","feet","reference","regime"),[
 ("HSS6.625X0.280",20,50.55405383543693,"YIELDING_CAP"),
 ("HSS26.000X0.313",80,656.5224701111648,"H3-2a"),
 ("HSS26.000X0.313",120,632.9575529213414, "H3-2b")])
def test_h3_actual_native_source_hand_check(name,feet,reference,regime):
    raw=h3_model(name,feet,reference*.7);bind(raw);r=solve(raw);a=r["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["H3T"]
    assert a["Status"]=="REVIEW",a
    c=a["check"];assert c["regime"]==regime and c["available_knm"]==pytest.approx(reference,rel=.002)
    assert c["demand_knm"]==pytest.approx(reference*.7,abs=1e-6)
    assert all(v["status"]=="PASS" for v in r["result"]["equilibrium_by_combo"].values())
    row=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.H3T")
    assert row["utilization"]==pytest.approx(c["ur"]) and row["source"]["regime"]==regime
    assert all(v["step_ids"] for v in row["dependencies"]) and not r["clause_registry"]["coverage_complete"]

def test_h3_combined_overload_stale_wall_and_legacy_refusal():
    raw=h3_model("HSS6.625X0.280",20,-70);bind(raw);assert check(raw)["Status"]=="FAIL"
    raw["interface_loads"][0]["actions_by_case"]["L"]["MX"]=-40
    assert check(raw)["Status"]=="NOT_EVALUATED"
    raw=h3_model("HSS6.625X0.280",20,40);raw["interface_loads"][0]["actions_by_case"]["L"]["MZ"]=5;bind(raw);assert check(raw)["Status"]=="NOT_EVALUATED"
    raw=h3_model("HSS6.625X0.280",20,40);raw["custom_sections"][0]["nominal_wall_m"]*=2
    with pytest.raises(ValueError):bind(raw)
    raw=h3_model("HSS6.625X0.280",20,40)
    with pytest.raises(ValueError):validate_custom_section(raw["custom_sections"][0])
