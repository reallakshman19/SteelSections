"""Actual support concurrent reaction -> source-declared two-anchor concrete breakout."""
import json,math
from pathlib import Path
from copy import deepcopy
import pytest
from core.workbench_schema import ProjectModel
from core.us_aci_group_binding import prepare_group_binding
from core.solve_api import solve_json
from core.design_api import design_json

BASE=Path(__file__).parent/"fixtures/us-g2-major-control.json"
CASES=json.loads((BASE.parents[2]/"data/us_aci_breakout_benchmarks_r01.json").read_text())["cases"]
def model(mode,actions=None):
    raw=json.loads(BASE.read_text());raw["project_id"]="ACI-INDEPENDENT-HOST-"+mode
    raw["supports"][0]["baseplate"]={"n_bolts":2,"plate_B_mm":150,"plate_L_mm":200}
    raw["interface_loads"][0].update(target_type="port",target_id="A",xyz_m=[0.,0.,0.],actions_by_case={"L":actions if actions is not None else {"FY":10} if mode=="TENSION" else {"FX":-8}})
    return raw

def inputs(mode):
    return {"mode":mode,"edge_direction":"-X","host_rect":{"xmin_m":-.08,"xmax_m":.20,"zmin_m":-.25,"zmax_m":.25,"thickness_mm":120,"surface_y_m":0},"anchor_points_xz_m":[[0,-.05],[0,.05]],
        "product_id":"ESR2691_FHII12S_M8","fc_mpa":35,"hef_mm":60,"phi":.65 if mode=="TENSION" else .7,"lambda_a":1,"da_mm":None if mode=="TENSION" else 12,"le_mm":None if mode=="TENSION" else 24,
        "host_reference":"ESR2691 source case + explicitly declared test remote host witness, not actual source measured rectangle","product_reference":"ESR2691 Figure 5 or 7 source-specific TEST declaration, no installed product qualification",
        "source_reference":"ESR2691 static SI source breakout diagnostic; SI errata unresolved","load_path_reference":"TEST actual linear floor port sole isolated group force transport","confirmed_sole_concentric_path":True,"confirmed":True}

def bind(raw,mode,**changes):
    i={**inputs(mode),**changes}
    # Fixture action roles are explicit TEST witnesses, not production inference.
    if "manual_action_roles" not in changes and not any(k in raw["design_opts"] for k in ("us_asce_basic_receipt","us_asce_seismic_receipt")):
        i.update(manual_action_roles={k:"NONSEISMIC" for k,v in raw["load_combinations"]["ULS"]["G2-ULS"].items() if v!=0},manual_nonseismic_reference="TEST deliberately nonseismic action source")
    b=prepare_group_binding(ProjectModel.from_dict(raw),"S","G2-ULS",**i)
    assert json.loads(design_json(json.dumps({"command":"us_aci_group_prepare_binding","model":raw,"support_id":"S","case_id":"G2-ULS","input":i})))==b
    raw["design_opts"]["us_aci_breakout_bindings"]={"S":{"G2-ULS":b}};return b
def run(raw):return json.loads(solve_json(json.dumps(raw)))

@pytest.mark.parametrize(("mode","demand","idx"),[("TENSION",10,0),("SHEAR",8,1)])
def test_actual_source_group_capacity_and_signed_support_demand(mode,demand,idx):
    raw=model(mode);b=bind(raw,mode);r=run(raw);c=r["result"]["component_design"]["connections"]["S"];a=c["aci_breakout_cases"]["G2-ULS"]
    assert c["overall_anchor_status"]=="NOT_EVALUATED" and c["status"]=="NOT_EVALUATED" and a["status"]=="REVIEW"
    assert a["action"]["anchor_group_demand_kn"]==pytest.approx(demand)
    assert a["capacity"]["steps"]["factored_kn"]==pytest.approx(CASES[idx]["independent_factored_kn"],rel=1e-10)
    assert a["gov_ur"]==pytest.approx(demand/CASES[idx]["independent_factored_kn"])
    assert all(x["status"]=="PASS" for x in r["result"]["equilibrium_by_combo"].values())
    receipt=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.ACI."+mode)
    assert receipt["entity_kind"]=="supports" and receipt["entity_id"]=="S" and receipt["utilization"]==pytest.approx(a["gov_ur"])
    assert all(dep["step_ids"] for dep in receipt["dependencies"])
    assert all(r["clause_registry"]["inputs"][k]["entity_kind"]=="supports" for k in receipt["input_ids"])
    assert not r["clause_registry"]["coverage_complete"]
    raw["interface_loads"][0]["actions_by_case"]["L"]["FY" if mode=="TENSION" else "FX"]*=1.1
    stale=run(raw)["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"]
    assert stale["status"]=="NOT_EVALUATED" and "stale" in stale["reason"]

@pytest.mark.parametrize(("mode","actions"),[("TENSION",{"FY":20}),("SHEAR",{"FX":-12})])
def test_actual_scoped_failure_remains_visible(mode,actions):
    raw=model(mode,actions);bind(raw,mode);r=run(raw);c=r["result"]["component_design"]["connections"]["S"]
    assert c["status"]=="FAIL" and c["overall_anchor_status"]=="NOT_EVALUATED" and c["gov_ur"]>1

@pytest.mark.parametrize("change",[{"confirmed":False},{"product_id":"OTHER"},{"hef_mm":59},{"phi":.9},{"lambda_a":.85},{"confirmed_sole_concentric_path":False},{"host_reference":""},{"anchor_points_xz_m":[[.01,-.05],[.01,.05]]},{"anchor_points_xz_m":[[-.01,-.05],[.01,.05]]},{"host_rect":{"xmin_m":-.08,"xmax_m":.05,"zmin_m":-.25,"zmax_m":.25,"thickness_mm":120,"surface_y_m":0}},{"host_rect":{"xmin_m":-.08,"xmax_m":.20,"zmin_m":-.09,"zmax_m":.25,"thickness_mm":120,"surface_y_m":0}}])
def test_scope_rejects_unknown_or_nonconcentric_geometry(change):
    with pytest.raises(ValueError):bind(model("TENSION"),"TENSION",**change)

def test_source_group_exact_axis_refusal_and_plate_count():
    raw=model("SHEAR",{"FX":8});bind(raw,"SHEAR");c=run(raw)["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"];assert c["status"]=="NOT_EVALUATED"
    raw=model("SHEAR");raw["supports"][0]["baseplate"]["n_bolts"]=4
    with pytest.raises(ValueError):bind(raw,"SHEAR")

def test_second_edge_orientation_actual_support_cases_and_stale_plate():
    raw=model("SHEAR",{"FZ":8})
    b=bind(raw,"SHEAR",edge_direction="+Z",host_rect={"xmin_m":-.25,"xmax_m":.25,"zmin_m":-.20,"zmax_m":.08,"thickness_mm":120,"surface_y_m":0},anchor_points_xz_m=[[-.05,0],[.05,0]])
    r=run(raw);a=r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"]
    assert a["status"]=="REVIEW" and a["action"]["anchor_group_demand_kn"]==pytest.approx(8)
    assert a["capacity"]["steps"]["factored_kn"]==pytest.approx(CASES[1]["independent_factored_kn"])
    raw["supports"][0]["baseplate"]["plate_B_mm"]=160
    assert run(raw)["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"]["status"]=="NOT_EVALUATED"

def test_no_silent_foundation_or_pedestal_substitution():
    raw=model("TENSION");raw["supports"][0]["foundation_id"]="F"
    raw["foundations"]=[{"id":"F","foundation_type":"isolated","support_ids":["S"],"center_xz_m":[0,0],"B_m":1,"L_m":1,"h_m":.3,"pedestal_m":.3,"pedestal_h_m":.3}]
    with pytest.raises(ValueError,match="independent concrete host"):bind(raw,"TENSION")

def test_known_seismic_action_case_not_static():
    raw=model("TENSION");raw["interface_loads"][0]["actions_by_case"]={"E":{"FY":10}}
    raw["load_combinations"]={"ULS":{"G2-ULS":{"E":1}},"SLS":{"SVC":{"E":1}}}
    with pytest.raises(ValueError,match="seismic"):bind(raw,"TENSION")

def test_product_coupled_edge_spacing_installation_guard():
    raw=model("TENSION")
    with pytest.raises(ValueError,match="coupled edge-spacing"):
        bind(raw,"TENSION",anchor_points_xz_m=[[0,-.04],[0,.04]]) # c=80, s=80 < interpolation 90 mm
    with pytest.raises(ValueError,match="minimum thickness"):
        bind(raw,"TENSION",host_rect={"xmin_m":-.08,"xmax_m":.20,"zmin_m":-.25,"zmax_m":.25,"thickness_mm":110,"surface_y_m":0})

def test_zero_node_moment_does_not_authorize_offset_anchor_plane():
    raw=model("SHEAR");r=run(raw)["result"]["reactions"]["A"]["ULS_combos"]["G2-ULS"]
    assert abs(r["Fx_kn"])==pytest.approx(8) and abs(r["Mz_knm"])<1e-8
    rect=inputs("SHEAR")["host_rect"];rect["surface_y_m"]=-.20
    assert abs(r["Fx_kn"])*.20==pytest.approx(1.6)
    with pytest.raises(ValueError,match="transfer plane"):
        bind(raw,"SHEAR",host_rect=rect)

def named_case_manual(case="QE_X_NEG",factor=1):
    raw=model("SHEAR");raw["interface_loads"][0]["actions_by_case"]={case:{"FX":-8}}
    raw["interface_loads"][0]["label"]="TEST actual source-named action"
    raw["load_combinations"]={"ULS":{"G2-ULS":{case:factor}},"SLS":{"SVC":{case:1}}}
    return raw

def test_named_seismic_action_withholds_only_aci_not_native_fea():
    raw=named_case_manual()
    r=run(raw);assert all(v["status"]=="PASS" for v in r["result"]["equilibrium_by_combo"].values())
    assert abs(r["result"]["reactions"]["A"]["ULS_combos"]["G2-ULS"]["Fx_kn"])==pytest.approx(8)
    for role in ("SEISMIC","UNKNOWN"):
        with pytest.raises(ValueError,match="seismic|Unknown"):
            bind(raw,"SHEAR",manual_action_roles={"QE_X_NEG":role},manual_nonseismic_reference="TEST source classification")
    with pytest.raises(ValueError,match="classification"):
        bind(raw,"SHEAR",manual_action_roles=None,manual_nonseismic_reference=None)
    # Previous binding without explicit scope is held on reimport, no FEA block.
    old=model("SHEAR");record=bind(old,"SHEAR");record.pop("manual_action_roles");record.pop("manual_nonseismic_reference");record.pop("action_provenance")
    r=run(old);a=r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"]
    assert a["gov_ur"] is None and "classification" in a["reason"]
    assert all(v["status"]=="PASS" for v in r["result"]["equilibrium_by_combo"].values())

def test_explicit_nonseismic_alias_and_unrelated_zero_factor_E():
    raw=named_case_manual("WIND_X_NEG")
    raw["interface_loads"][0]["actions_by_case"]["E"]={"FX":-25}
    raw["load_combinations"]["ULS"]["G2-ULS"]["E"]=0
    raw["load_combinations"]["ULS"]["OTHER-E"]={"E":1}
    raw["load_combinations"]["SLS"]["SVC"]["E"]=1
    b=bind(raw,"SHEAR",manual_action_roles={"WIND_X_NEG":"NONSEISMIC"},manual_nonseismic_reference="TEST static wind source")
    r=run(raw);a=r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"]
    assert a["gov_ur"]==pytest.approx(8/CASES[1]["independent_factored_kn"])
    assert b["action_provenance"]["nonzero_factors"]=={"WIND_X_NEG":1}
    assert b["action_provenance"]["action_roles"]=={"WIND_X_NEG":"NONSEISMIC"}
    receipt=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.ACI.SHEAR")
    assert receipt["source"]["action_provenance"]==b["action_provenance"]
    assert all(v["status"]=="PASS" for v in r["result"]["equilibrium_by_combo"].values())

def bind_generated(raw,case,**changes):
    i={**inputs("SHEAR"),**changes};b=prepare_group_binding(ProjectModel.from_dict(raw),"S",case,**i)
    raw["design_opts"]["us_aci_breakout_bindings"]={"S":{case:b}}
    return b

def test_current_basic_typed_wind_and_manual_override_refused():
    from test_us_asce_basic import inputs as basic_inputs
    from core.us_asce_combinations import generate_basic_strength
    raw=named_case_manual("WIND_X_NEG")
    inp=basic_inputs({"W":[["WIND_X_NEG"]]});g=generate_basic_strength(**inp)
    raw["load_combinations"]["ULS"]=g["combinations"]
    raw["design_opts"]["us_asce_basic_receipt"]={"input":inp,"factors_sha256":g["factors_sha256"]}
    case=next(k for k,v in g["combinations"].items() if v["WIND_X_NEG"]==1)
    b=bind_generated(raw,case)
    assert b["action_provenance"]["action_roles"]=={"WIND_X_NEG":"W"}
    r=run(raw);a=r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"][case]
    assert a["gov_ur"]==pytest.approx(8/CASES[1]["independent_factored_kn"])
    with pytest.raises(ValueError,match="override"):bind_generated(raw,case,manual_action_roles={"WIND_X_NEG":"NONSEISMIC"},manual_nonseismic_reference="TEST")
    raw["load_combinations"]["ULS"]["MANUAL_COPY"]={"WIND_X_NEG":1}
    with pytest.raises(ValueError,match="Stale"):bind_generated(raw,"MANUAL_COPY")
    assert run(raw)["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"][case]["status"]=="NOT_EVALUATED"

def test_current_seismic_generator_basic_case_and_copied_seismic_alias():
    from test_us_asce_seismic import inputs as seismic_inputs
    from core.us_asce_seismic import generate_seismic_strength
    from core.us_asce_combinations import TYPES
    raw=model("SHEAR");raw["interface_loads"][0]["actions_by_case"]={"D":{"FX":-8},"QE_X_NEG":{"FX":-8}}
    basic={k:[] for k in TYPES};basic["D"]=[["D"]]
    inp=seismic_inputs(active_case_ids=["D","QE_X_NEG"],basic_patterns=basic,absent_types=[k for k in TYPES if k!="D"],horizontal_patterns=[["QE_X_NEG"]],live_reduction=False,live_lo_psf=None,garage_or_public_assembly=None,live_reference=None)
    g=generate_seismic_strength(**inp);raw["load_combinations"]={"ULS":g["combinations"],"SLS":{"SVC":{"D":1,"QE_X_NEG":1}}}
    raw["design_opts"]["us_asce_seismic_receipt"]={"input":inp,"factors_sha256":g["factors_sha256"]}
    base=next(row["case_id"] for row in g["rows"] if row["stage"]=="BASIC_NON_SEISMIC")
    eq=next(row["case_id"] for row in g["rows"] if row["stage"]=="ORDINARY_SEISMIC")
    b=bind_generated(raw,base);assert b["action_provenance"]["action_roles"]=={"D":"D"}
    a=run(raw)["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"][base]
    assert a["gov_ur"]==pytest.approx(8*g["combinations"][base]["D"]/CASES[1]["independent_factored_kn"])
    with pytest.raises(ValueError,match="seismic"):bind_generated(raw,eq)
    raw["load_combinations"]["ULS"]["ORDINARY_NAMED_ULS"]=g["combinations"][eq]
    with pytest.raises(ValueError,match="Stale"):bind_generated(raw,"ORDINARY_NAMED_ULS")
    with pytest.raises(ValueError,match="override"):bind_generated(raw,"ORDINARY_NAMED_ULS",manual_action_roles={"D":"NONSEISMIC","QE_X_NEG":"NONSEISMIC"},manual_nonseismic_reference="TEST incorrectly overriding typed source")
    r=run(raw);assert all(v["status"]=="PASS" for v in r["result"]["equilibrium_by_combo"].values())
    assert r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"][base]["gov_ur"] is None
