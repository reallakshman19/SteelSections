"""Public Bentley W18x50 exact full-span UDL and independently sealed F2 targets."""
import json, math
from pathlib import Path
import pytest
from core.us_member_binding import FIELDS,actual_geometry,prepare_member_binding
from core.workbench_schema import ProjectModel,validate_solve_ready,compute_model_hashes
from core.engineering_db import validate_custom_section
from core.solve_api import solve_json
from core.staad_export import export_staad
from core.workbench_solver import solve_workbench_v2
from core.workbench_shear_3d import prepare
FIX=Path(__file__).parent/"fixtures/us-member-f2ltb16-control.json"
EXP=json.loads(FIX.with_name("us-member-f2ltb16-expected.json").read_text())
KSI=6.894757293168361;KIP=4.4482216152605;FT=.3048;M=KIP*FT
def raw():return json.loads(FIX.read_text())
def source(r):
 g=actual_geometry(validate_custom_section(r["custom_sections"][0]))
 L=35*FT
 return dict(kind="F2LTB16",fy_mpa=50*KSI,e_mpa=29000*KSI,geometry={k:g[k] for k in FIELDS["F2LTB16"]},clear_web_ratio=45.23,clear_web_reference="Bentley reported clear web ratio 45.23",section_reference="Bentley W18x50 actual report and Nucor dimensions",material_reference="Bentley ASTM A992 Fy50 ksi E29000 ksi",restraint_reference="Design thirds, ends twist restrained, both flanges declared at internal stations; no physical braces in source model",brace_stations_m=[0,L/3,2*L/3,L],brace_station_coverage=["TWIST_RESTRAINT","BOTH_FLANGES","BOTH_FLANGES","TWIST_RESTRAINT"],rts_mm=1.98*25.4,ho_mm=17.4*25.4,declared_cb=1.01,declared_cb_reference="Bentley declared CB 1.01 ALL; comparison only",confirmed=True)
def bind(r,**changes):
 b=prepare_member_binding(ProjectModel.from_dict(r),"M","B504-LRFD",**{**source(r),**changes})
 r["design_opts"]["us_member_bindings"]={"M":{"B504-LRFD":{"F2LTB16":b}}};return b
def solve(r):return json.loads(solve_json(json.dumps(r)))
def test_exact_native_uniform_and_f2_intervals():
 r=raw();bind(r);o=solve(r);result=o["result"]
 assert all(v["status"]=="PASS" for v in result["equilibrium_by_combo"].values())
 assert len(result["member_line_loads"])==2
 assert result["max_defl_mm"]==pytest.approx(EXP["sls_deflection_mm"],rel=1e-9)
 for node in ("A","B"):
  for name,group,key in (("B504-LRFD","ULS_combos","uls_reaction_kip"),("B504-SERVICE","SLS_combos","sls_reaction_kip")):
   assert result["reactions"][node][group][name]["Fy_kn"]/KIP==pytest.approx(EXP[key])
 a=result["steel_design"]["members"]["M"]["additional_member_case_checks"]["B504-LRFD"]["F2LTB16"]
 assert a["Status"]=="REVIEW",a
 assert a["check"]["resistance_edition"]=="360-16" and not a["check"]["engineering_qualified"]
 for x,y in zip(a["interval_checks"],EXP["segments"],strict=True):
  c=x["check"];s=x["segment"]
  assert s["start_m"]/FT==pytest.approx(y["start_ft"])
  assert s["peak"]["x_m"]/FT==pytest.approx(y["peak_x_ft"])
  assert s["peak"]["moment_knm"]/M==pytest.approx(-y["peak_kip_ft"])
  assert [q["moment_knm"]/M for q in s["quarters"]]==pytest.approx([-q for q in y["quarters_kip_ft"]])
  assert c["cb"]==pytest.approx(y["cb"])
  assert c["available_knm"]/M==pytest.approx(y["lrfd_kip_ft"])
  assert c["actual_cb_asd_available_knm"]/M==pytest.approx(y["asd_kip_ft"])
  assert c["ur"]==pytest.approx(y["ur"])
  assert x["brace_side_status"]=="SOURCE_DECLARED_SIDE_COMPATIBLE"
 c=a["check"];d=c["declared_cb_comparison"]
 assert a["governing_interval"]["start_m"]/FT==pytest.approx(35/3)
 assert c["cb"]!=d["cb"] and d["status"]=="COMPARISON_ONLY_NOT_GOVERNING"
 assert d["lrfd"]["available_knm"]/M==pytest.approx(EXP["declared_lrfd_kip_ft"])
 assert d["asd_available_knm"]/M==pytest.approx(EXP["declared_asd_kip_ft"])
 assert abs(d["lrfd"]["available_knm"]/M/EXP["vendor_lrfd_kip_ft"]-1)<EXP["strength_relative_tolerance"]
 assert abs(d["asd_available_knm"]/M/EXP["vendor_asd_kip_ft"]-1)<EXP["strength_relative_tolerance"]
 receipt=next(x for x in o["clause_registry"]["receipts"] if x["check_id"]=="US.F2LTB16")
 assert receipt["status"]=="REVIEW" and receipt["source"]["resistance_edition"]=="360-16"
 assert len(receipt["source"]["unbraced_intervals"])==3
 assert not o["clause_registry"]["coverage_complete"]
@pytest.mark.parametrize("changes",[{"brace_station_coverage":None},{"clear_web_ratio":None},{"declared_cb_reference":None},{"declared_cb":-1},{"brace_stations_m":[0,1,2]},{"fy_mpa":70*KSI}])
def test_invalid_scope(changes):
 with pytest.raises(ValueError):bind(raw(),**changes)
@pytest.mark.parametrize("change",["dual_representation","nonfinite","old_id","missing_case"])
def test_udl_refuses_invalid(change):
 r=raw();a=r["member_line_loads"]
 if change=="dual_representation":r["metadata"]["uniform_member_loads"]=[{"id":"UDL-D"}]
 elif change=="nonfinite":a[0]["actions_by_case"]["D"]["start_kn_m"][1]="3"
 elif change=="old_id":a[1]["id"]=a[0]["id"]
 elif change=="missing_case":a[0]["actions_by_case"][""]=a[0]["actions_by_case"].pop("D")
 with pytest.raises(ValueError):validate_solve_ready(ProjectModel.from_dict(r))
def test_load_hash_and_stale_source():
 r=raw();bind(r);m=ProjectModel.from_dict(json.loads(json.dumps(r)));r["member_line_loads"][0]["actions_by_case"]["D"]["start_kn_m"][1]*=2
 n=ProjectModel.from_dict(r);assert compute_model_hashes(m)!=compute_model_hashes(n)
 a=solve(r)["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["B504-LRFD"]["F2LTB16"]
 assert a["Status"]=="NOT_EVALUATED" and "stale" in a["reason"]
def test_alternative_routes_refuse_and_export_exact():
 r=raw()
 with pytest.raises(ValueError,match="line loads"):prepare(r,{"method":"linear_shear_3d","combination":"B504-LRFD"})
 o=export_staad(r,{"precision":"engineering"})
 assert o["std_text"].count(" UNI GY ")==2
 assert o["mapping"]==json.loads(json.dumps(o["mapping"])) # exact API/JSON/UI custody, no tuple drift
 assert len(o["mapping"]["member_line_loads"])==2
 assert {v["load_id"] for v in o["mapping"]["member_line_loads"]}=={"UDL-D","UDL-L"}
 geo=export_staad(r,{"scope":"geometry","precision":"engineering"})
 assert geo["mapping"]["member_line_loads"]==[] and geo["mapping"]["omitted"]["all_loads_and_combinations"]
 assert " UNI GY " not in geo["std_text"]
