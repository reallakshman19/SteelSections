"""Actual simply supported W18x50 uniform-load beam with explicit brace intervals.

Source companion F.1-2B/F.1-3B. Distributed-load transport uses explicit test
factor on actual member self-weight to reproduce 1.74 kip/ft, not ASCE design.
"""
import json,math
from pathlib import Path
from copy import deepcopy
import pytest
from core.workbench_schema import ProjectModel
from core.us_member_binding import prepare_member_binding,actual_geometry,FIELDS
from core.engineering_db import validate_custom_section
from core.design_api import design_json
from core.solve_api import solve_json
KSI=6.894757293168361;KIP=4.4482216152605;KIPFT=KIP*.3048;L=35*.3048
BASE=Path(__file__).parent/"fixtures/us-member-f2y-control.json"

def model(n):
    raw=json.loads(BASE.read_text());raw["project_id"]="US-F2LTB-W18x50-"+str(n)
    m=raw["members"][0];m.update(xj_m=L,is_cantilever=False,Le_x_m=L,Le_y_m=L,L_ltb_m=L)
    for p in raw["joint_ports"]:
        if p["id"]=="B":p["xyz_m"]=[L,0.,0.]
    raw["supports"][0]["restraint_6dof"]=[True,True,True,True,False,False]
    s=deepcopy(raw["supports"][0]);s.update(id="S-B",port_id="B",xyz_m=[L,0,0],restraint_6dof=[False,True,True,True,False,False]);raw["supports"].append(s)
    raw["interface_loads"]=[];raw["metadata"]["include_self_weight"]=True;raw["metadata"]["analysis_method"]="linear"
    w=raw["custom_sections"][0]["mass_kg_m"]*raw["analysis"]["gravity_m_s2"]/1000
    factor=(1.74*KIP/.3048)/w
    raw["load_combinations"]={"ULS":{"LTB-ULS":{"D":factor}},"SLS":{"LTB-SERVICE":{"D":1}}}
    raw["design_opts"]["us_code_basis"]["combination_reference"]="TEST uniform 1.74 kip/ft transport via explicit self-weight factor; not ASCE project load combination"
    return raw

def inputs(raw,n):
    g=actual_geometry(validate_custom_section(raw["custom_sections"][0]))
    return {"kind":"F2LTB","fy_mpa":50*KSI,"e_mpa":29000*KSI,"geometry":{k:g[k] for k in FIELDS["F2LTB"]},
        "section_reference":"Nucor W18x50 test source actual geometry; AISC F.1-2B/F.1-3B","material_reference":"AISC example Fy 50 E 29000 ksi",
        "brace_stations_m":[i*L/n for i in range(n)]+[L],"rts_mm":1.98*25.4,"ho_mm":17.4*25.4,
        "restraint_reference":"AISC published brace layout; reviewed test segment endpoints only, no brace resistance qualification","confirmed":True}
def bind(raw,n,**changes):
    i={**inputs(raw,n),**changes};b=prepare_member_binding(ProjectModel.from_dict(raw),"M","LTB-ULS",**i)
    assert json.loads(design_json(json.dumps({"command":"us_member_prepare_binding","model":raw,"member_id":"M","case_id":"LTB-ULS","input":i})))==b
    raw["design_opts"]["us_member_bindings"]={"M":{"LTB-ULS":{"F2LTB":b}}};return b
def run(raw):return json.loads(solve_json(json.dumps(raw)))
@pytest.mark.parametrize(("n","expected","cb"),[(3,304,1.01),(2,288,1.30)])
def test_actual_longitudinal_unbraced_intervals(n,expected,cb):
    raw=model(n);bind(raw,n);r=run(raw);a=r["result"];m=a["steel_design"]["members"]["M"]
    x=m["additional_member_case_checks"]["LTB-ULS"]["F2LTB"];c=x["check"];ss=x["interval_checks"]
    receipt=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.F2LTB");assert receipt["station"]["kind"]=="NATIVE_EXACT_EXTREMUM" and len(receipt["source"]["unbraced_intervals"])==n
    assert receipt["utilization"]==pytest.approx(c["ur"]) and sum(x["governing"] for x in receipt["source"]["unbraced_intervals"])==1
    assert all(dep["step_ids"] for dep in receipt["dependencies"])
    assert len(ss)==n and c["regime"]==("INELASTIC_LTB" if n==3 else "ELASTIC_LTB")
    assert c["cb"]==pytest.approx(cb,abs=.01) and abs(c["available_knm"]/(expected*KIPFT)-1)<.01
    assert c["demand_knm"]==pytest.approx(1.74*35**2/8*KIPFT,rel=1e-8)
    assert all(v["status"]=="PASS" for v in a["equilibrium_by_combo"].values())
    for q in ss:
        seg=q["segment"];peak=abs(seg["peak"]["moment_knm"])
        assert peak==pytest.approx(max(abs(1.74*KIP/.3048*x*(L-x)/2) for x in [seg["start_m"],seg["end_m"],max(seg["start_m"],min(seg["end_m"],L/2))]),rel=1e-8)
        for cut in seg["quarters"]:
            assert abs(cut["moment_knm"])==pytest.approx(1.74*KIP/.3048*cut["x_m"]*(L-cut["x_m"])/2,rel=1e-8)
    raw["load_combinations"]["ULS"]["LTB-ULS"]["D"]*=1.01
    stale=run(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]
    assert stale["Status"]=="NOT_EVALUATED" and "stale" in stale["reason"]

@pytest.mark.parametrize("change",[{"brace_stations_m":[0,L/2]},{"brace_stations_m":[0,L,L]},{"rts_mm":0},{"ho_mm":10000},{"restraint_reference":None},{"lb_mm":L*1000}])
def test_refuse_inapplicable_segment_inputs(change):
    raw=model(2)
    with pytest.raises(ValueError):bind(raw,2,**change)
def test_refuse_cantilever_and_pdelta_without_inferred_ltb():
    for mode in ("cantilever","p_delta"):
        raw=model(2)
        if mode=="cantilever":raw["members"][0]["is_cantilever"]=True
        else:raw["metadata"]["analysis_method"]="p_delta"
        with pytest.raises(ValueError):bind(raw,2)

def point_model(moment=False,rotated=False):
    raw=model(2);length=4.0;raw["members"][0].update(xj_m=length,Le_x_m=length,Le_y_m=length,L_ltb_m=length,rotated_90=rotated)
    for p in raw["joint_ports"]:
        if p["id"]=="B":p["xyz_m"]=[length,0,0]
    raw["supports"][1]["xyz_m"]=[length,0,0]
    raw["metadata"]["include_self_weight"]=False;raw["load_combinations"]={"ULS":{"LTB-ULS":{"L":1}},"SLS":{"LTB-SERVICE":{"L":1}}}
    x=1.0 if moment else .8;axis="MZ" if moment else "FZ" if rotated else "FY"
    raw["interface_loads"]=[{"id":"P","label":"P","target_type":"member","target_id":"M","xyz_m":[x,0,0],"station_ratio":x/length,"interface_kind":"shoe","friction_mu":None,"eccentricity_xyz_m":[0,0,0],"actions_by_case":{"L":{axis:500 if moment else -800}},"action_reference":"target"}]
    return raw

@pytest.mark.parametrize("rotated",[False,True])
def test_off_quarter_point_load_exact_peak(rotated):
    raw=point_model(rotated=rotated);bind(raw,2,brace_stations_m=[0,4])
    r=run(raw);a=r["result"];c=a["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]
    segment=c["governing_interval"];assert segment["peak"]["x_m"]==pytest.approx(.8)
    assert c["check"]["demand_knm"]==pytest.approx(800*.8*3.2/4)
    assert max(abs(q["moment_knm"]) for q in segment["quarters"])<abs(segment["peak"]["moment_knm"])
    assert all(v["status"]=="PASS" for v in a["equilibrium_by_combo"].values())

def test_point_moment_at_quarter_preserves_both_sides_conservative_cb():
    raw=point_model(moment=True);bind(raw,2,brace_stations_m=[0,4]);a=run(raw)["result"]
    segment=a["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]["governing_interval"]
    q=segment["quarters"][0];assert q["x_m"]==pytest.approx(1)
    assert len(q["one_sided_moments_knm"])==2 and abs(q["one_sided_moments_knm"][0]-q["one_sided_moments_knm"][1])==pytest.approx(500)
    assert abs(q["moment_knm"])==max(abs(v) for v in q["one_sided_moments_knm"])
    assert all(v["status"]=="PASS" for v in a["equilibrium_by_combo"].values())

def test_untrusted_stored_excessive_braces_withhold_not_crash():
    raw=model(2);bind(raw,2)
    raw["design_opts"]["us_member_bindings"]["M"]["LTB-ULS"]["F2LTB"]["brace_stations_m"]=[L*i/1000 for i in range(1001)]
    a=run(raw)["result"]
    row=a["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]
    assert row["Status"]=="NOT_EVALUATED" and "exact member" in row["reason"]
    assert all(x["status"]=="PASS" for x in a["equilibrium_by_combo"].values())

@pytest.mark.parametrize("rotated,sign,compression",[(False,-1,"SECTION_PLUS_Y"),(False,1,"SECTION_MINUS_Y"),(True,-1,"SECTION_MINUS_Y"),(True,1,"SECTION_PLUS_Y")])
def test_typed_brace_matches_physical_axis_and_reversal(rotated,sign,compression):
    # Horizontal +X beam, local y=global Y and local z=global Z.
    # Property swap places section y'=-local z; opposite vertical plane
    # therefore has opposite compression side for the same native sign.
    raw=point_model(rotated=rotated);raw["interface_loads"][0]["actions_by_case"]["L"]={"FZ" if rotated else "FY":sign*800}
    bind(raw,2,brace_stations_m=[0,2,4],brace_station_coverage=["TWIST_RESTRAINT",compression,"TWIST_RESTRAINT"])
    r=run(raw);a=r["result"];v=a["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]
    assert v["Gov. UR"] is not None
    assert all(q["segment"]["compression_flange_sides"]==[compression] for q in v["interval_checks"])
    assert all(q["brace_side_status"]=="SOURCE_DECLARED_SIDE_COMPATIBLE" for q in v["interval_checks"])
    assert max(q["check"]["demand_knm"] for q in v["interval_checks"])==pytest.approx(512)
    assert all(q["status"]=="PASS" for q in a["equilibrium_by_combo"].values())
    receipt=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.F2LTB")
    assert receipt["source"]["unbraced_intervals"][0]["compression_flange_sides"]==[compression]
    other="SECTION_MINUS_Y" if compression=="SECTION_PLUS_Y" else "SECTION_PLUS_Y"
    bind(raw,2,brace_stations_m=[0,2,4],brace_station_coverage=["TWIST_RESTRAINT",other,"TWIST_RESTRAINT"])
    r=run(raw);receipt=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.F2LTB")
    assert receipt["evaluation"]=="NOT_EVALUATED" and "does not cover actual interval compression" in receipt["reason"]
    assert all(q["status"]=="PASS" for q in r["result"]["equilibrium_by_combo"].values())
    bind(raw,2,brace_stations_m=[0,2,4],brace_station_coverage=["TWIST_RESTRAINT","BOTH_FLANGES","TWIST_RESTRAINT"])
    w=run(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]
    assert w["Gov. UR"]==pytest.approx(v["Gov. UR"])

def test_actual_sign_changing_moment_requires_both_flange_or_twist_coverage():
    raw=point_model(moment=True)
    bind(raw,2,brace_stations_m=[0,2,4],brace_station_coverage=["TWIST_RESTRAINT","BOTH_FLANGES","TWIST_RESTRAINT"])
    a=run(raw)["result"];v=a["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]
    seg=v["interval_checks"][0]["segment"]
    assert seg["signed_min"]["moment_knm"]<0<seg["signed_max"]["moment_knm"]
    assert set(seg["compression_flange_sides"])=={"SECTION_PLUS_Y","SECTION_MINUS_Y"}
    assert v["interval_checks"][0]["brace_side_status"]=="SOURCE_DECLARED_SIDE_COMPATIBLE"
    for side in ("SECTION_PLUS_Y","SECTION_MINUS_Y"):
        bind(raw,2,brace_stations_m=[0,2,4],brace_station_coverage=["TWIST_RESTRAINT",side,"TWIST_RESTRAINT"])
        v=run(raw)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]
        assert v["Status"]=="NOT_EVALUATED"

@pytest.mark.parametrize("coverage",[["TWIST_RESTRAINT","TWIST_RESTRAINT"],["SECTION_PLUS_Y","BOTH_FLANGES","TWIST_RESTRAINT"],["TWIST_RESTRAINT","unknown","TWIST_RESTRAINT"]])
def test_typed_brace_requires_exact_stations_and_end_twist(coverage):
    raw=model(2)
    with pytest.raises(ValueError):bind(raw,2,brace_station_coverage=coverage)

def test_legacy_brace_declaration_explicitly_not_side_qualified():
    raw=model(2);bind(raw,2);a=run(raw)["result"]
    v=a["steel_design"]["members"]["M"]["additional_member_case_checks"]["LTB-ULS"]["F2LTB"]
    assert "BRACE_SIDE_NOT_EVALUATED" in v["scope"] and all(q["brace_side_status"]=="BRACE_SIDE_NOT_EVALUATED" for q in v["interval_checks"])
