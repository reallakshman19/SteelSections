"""Public Bentley W14x90 360-16 comparison, presealed independently."""
import json,math
from pathlib import Path
import pytest
from core.us_member_eg import w_axial_compression
from core.us_member_binding import FIELDS,actual_geometry,prepare_member_binding
from core.workbench_schema import ProjectModel,validate_solve_ready
from core.solve_api import solve_json
from core.engineering_db import validate_custom_section

FIX=Path(__file__).parent/"fixtures/us-member-wcomp16-control.json"
KSI=6.894757293168361;KIP=4.4482216152605;IN=25.4
def raw():return json.loads(FIX.read_text())
def source(r):
 g=actual_geometry(validate_custom_section(r["custom_sections"][0]))
 return dict(kind="WCOMP16",fy_mpa=50*KSI,e_mpa=29000*KSI,g_mpa=29000*KSI/2.6,
    geometry={k:g[k] for k in FIELDS["WCOMP16"]},clear_web_ratio=(14-2*1.31)/.44,
    cw_mm6=15930*IN**6,lx_eff_mm=360*IN,ly_eff_mm=180*IN,lz_eff_mm=360*IN,
    section_reference="Bentley W14x90 output; dimensions per Nucor W14x90",material_reference="ASTM A992 source Fy=50 ksi, E=29000 ksi and G=E/2.6; no grade certification",
    clear_web_reference="Nucor h=d-2*kdes, matches Bentley output 25.86",
    restraint_reference="Bentley LX30, LY15, LZ30 ft: declared code design lengths, not actual physical bracing",
    w_property_reference="Bentley public output Cw=15930 in6, not Nucor rounded 16000",
    w_scope_reference="Doubly symmetric rolled W; centered supports; source physical model has no interior brace",confirmed=True)
def bind(r,**changes):
 b=prepare_member_binding(ProjectModel.from_dict(r),"M","B503-LRFD",**{**source(r),**changes})
 r["design_opts"]["us_member_bindings"]={"M":{"B503-LRFD":{"WCOMP16":b}}}
 return b
def formula(**changes):
 i=source(raw());i={k:i[k] for k in ("fy_mpa","e_mpa","g_mpa","geometry","clear_web_ratio","cw_mm6","lx_eff_mm","ly_eff_mm","lz_eff_mm","confirmed")}
 return w_axial_compression(**{**i,**changes},edition="360-16",method="LRFD",demand_kn=840*KIP)

def test_three_frozen_modes_and_critical_failure():
 c=formula()
 assert c["edition"]=="360-16" and c["governing_mode"]=="TORSIONAL_Z" and c["status"]=="FAIL"
 assert [x["class"] for x in c["classification"].values()]==["NONSLENDER","NONSLENDER","NONCOMPACT","COMPACT"]
 for key,cap in (("FLEXURAL_X",927.45280132633),("FLEXURAL_Y",1002.63416933644),("TORSIONAL_Z",837.011761661613)):
  mode=c["modes"][key]
  assert mode["lrfd_kn"]/KIP==pytest.approx(cap,rel=1e-10)
  assert mode["effective_area_mm2"]==pytest.approx(26.5*IN**2)
  assert "flange" not in mode and "web" not in mode and mode["area_basis"]=="GROSS_NONSLENDER_2016_E3_E4"
 assert c["ur"]==pytest.approx(1.003570127058257)
 assert "pure_axial_h1_ratio" not in c and not c["engineering_qualified"]

def test_strict_nonslender_2016_scope():
 with pytest.raises(ValueError,match="2016 E7"):
  formula(fy_mpa=100*KSI)
 with pytest.raises(ValueError):formula(lz_eff_mm=0)

@pytest.mark.parametrize("change",[{"fy_mpa":70*KSI},{"confirmed":False},{"w_scope_reference":None},{"g_mpa":None},
    {"cw_mm6":0},{"ly_eff_mm":0}])
def test_invalid_reference_refused(change):
 with pytest.raises(ValueError):bind(raw(),**change)

def test_no_cross_edition_member_bindings():
 r=raw();bind(r)
 with pytest.raises(ValueError,match="separate 360-22 scenario"):
  prepare_member_binding(ProjectModel.from_dict(r),"M","B503-LRFD",**{**source(r),"kind":"WCOMP"})
 r=raw();r["design_opts"]["us_member_bindings"]={"M":{"B503-LRFD":{"WCOMP":{}}}}
 with pytest.raises(ValueError,match="cannot mix"):bind(r)
 for k in ("us_tension_bindings","us_h_bindings","us_g2_bindings"):
  r=raw();r["design_opts"][k]={"M":{"B503-LRFD":{}}}
  with pytest.raises(ValueError,match="cannot mix"):bind(r)

def test_native_equilibrated_demand_with_separate_physical_stability_fail():
 r=raw();b=bind(r)
 assert b["physical_length_mm"]==pytest.approx(9144) and b["ly_eff_mm"]==pytest.approx(4572) and b["resistance_edition"]=="360-16"
 o=json.loads(solve_json(json.dumps(r)));actual=o["result"]
 assert all(x["status"]=="PASS" for x in actual["equilibrium_by_combo"].values())
 assert actual["elastic_stability"]["status"]=="FAIL" and actual["elastic_stability"]["alpha_cr"]==pytest.approx(.9517481169407341,rel=.005)
 assert actual["frame_analysis_status"]=="FAIL"
 a=actual["steel_design"]["members"]["M"]["additional_member_case_checks"]["B503-LRFD"]["WCOMP16"]
 assert a["Status"]=="FAIL",a
 c=a["check"];assert c["demand_kn"]==pytest.approx(840*KIP)
 assert c["ur"]==pytest.approx(1.003570127058257)
 assert actual["steel_design"]["status"]=="FAIL"
 receipt=next(x for x in o["clause_registry"]["receipts"] if x["check_id"]=="US.WCOMP16")
 assert receipt["status"]=="FAIL" and receipt["utilization"]==pytest.approx(c["ur"])
 assert receipt["source"]["resistance_edition"]=="360-16"
 assert receipt["source"]["declared_effective_lengths_mm"]["y"]==pytest.approx(4572)
 assert receipt["source"]["physical_length_mm"]==pytest.approx(9144)
 assert all(x["step_ids"] for x in receipt["dependencies"])
 assert not o["clause_registry"]["coverage_complete"]
 assert next(x for x in o["clause_registry"]["receipts"] if x["check_id"]=="US.WCOMP")["evaluation"]=="NOT_EVALUATED"
 assert "AISC_360_16_W_SCOPE" in o["clause_registry"]["source_intake"]["reviewed_formulae"]["US.WCOMP16"]["source_ids"]
 r["interface_loads"][0]["actions_by_case"]["D"]["FY"]*=1.01
 stale=json.loads(solve_json(json.dumps(r)))["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["B503-LRFD"]["WCOMP16"]
 assert stale["Status"]=="NOT_EVALUATED" and "stale" in stale["reason"]

def test_mixed_actions_and_forged_edition_are_held():
 r=raw();r["interface_loads"][0]["actions_by_case"]["D"]["MX"]=1
 bind(r)
 o=json.loads(solve_json(json.dumps(r)))["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["B503-LRFD"]["WCOMP16"]
 assert o["Status"]=="NOT_EVALUATED"
 r=raw();b=bind(r);b["resistance_edition"]="360-22"
 o=json.loads(solve_json(json.dumps(r)))["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["B503-LRFD"]["WCOMP16"]
 assert o["Status"]=="NOT_EVALUATED"
