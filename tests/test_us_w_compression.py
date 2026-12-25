"""Independently frozen Bentley public B5-02 numerical witness; not qualification."""
import math
import json
from pathlib import Path
from copy import deepcopy
import pytest
from core.us_member_binding import actual_geometry,FIELDS,prepare_member_binding
from core.workbench_schema import ProjectModel
from core.engineering_db import validate_custom_section
from core.us_member_eg import w_axial_compression
from core.solve_api import solve_json

FIX=Path(__file__).parent/"fixtures/us-member-wcomp-control.json"
KSI=6.894757293168361; KIP=4.4482216152605; IN=25.4
def raw():return json.loads(FIX.read_text())
def inputs(r):
    g=actual_geometry(validate_custom_section(r["custom_sections"][0]))
    return dict(kind="WCOMP",fy_mpa=70*KSI,e_mpa=29000*KSI,g_mpa=11200*KSI,
        geometry={k:g[k] for k in FIELDS["WCOMP"]},clear_web_ratio=(5.99-2*.51)/.23,
        cw_mm6=76.45*IN**6,lx_eff_mm=36*IN,ly_eff_mm=36*IN,lz_eff_mm=36*IN,
        section_reference="Public Bentley W6x15 data",material_reference="Public source Fy70 Fu65 inconsistent; Fy only",
        clear_web_reference="Public source clear web h=d-2kdes",restraint_reference="Public example pinned lateral restraints, declared K=1",
        w_property_reference="Public report Cw=76.45 in6",w_scope_reference="Doubly symmetric rolled W centered restraints, no offset bracing",
        confirmed=True)
def calculation(r=None,method="LRFD",demand=15*KIP,**changes):
    i=inputs(raw() if r is None else r)
    i={k:i[k] for k in ("fy_mpa","e_mpa","g_mpa","geometry","clear_web_ratio","cw_mm6","lx_eff_mm","ly_eff_mm","lz_eff_mm","confirmed")}
    return w_axial_compression(**{**i,**changes},method=method,demand_kn=demand)
def binding(r,**changes):
    b=prepare_member_binding(ProjectModel.from_dict(r),"M","G2-ULS",**{**inputs(r),**changes})
    r["design_opts"]["us_member_bindings"]={"M":{"G2-ULS":{"WCOMP":b}}};return b

def test_bentley_four_classes_three_nominal_modes_lrfd_and_asd():
    x=calculation()
    assert [v["class"] for v in x["classification"].values()]==["SLENDER","NONSLENDER","NONCOMPACT","COMPACT"]
    assert x["classification"]["compression_flange"]["ratio"]==pytest.approx(11.519230769)
    assert x["classification"]["compression_web"]["ratio"]==pytest.approx(21.608695652)
    assert x["governing_mode"]=="FLEXURAL_Y"
    for key,ref in [("FLEXURAL_X",303.85),("FLEXURAL_Y",291.15),("TORSIONAL_Z",291.31)]:
        assert x["modes"][key]["nominal_kn"]/KIP==pytest.approx(ref,rel=.005)
    assert x["modes"]["FLEXURAL_X"]["effective_area_mm2"]<4.43*IN**2
    assert x["modes"]["FLEXURAL_Y"]["effective_area_mm2"]==pytest.approx(4.43*IN**2)
    assert x["available_kn"]/KIP==pytest.approx(262.03,rel=.005)
    assert x["ur"]==pytest.approx(.057,abs=.0005)
    assert x["pure_axial_h1_ratio"]==pytest.approx(.029,abs=.0005)
    assert calculation(method="ASD")["available_kn"]/KIP==pytest.approx(174.34,rel=.005)
    assert x["status"]=="REVIEW" and not x["engineering_qualified"]

def test_torsion_governs_and_true_overload_preserved():
    v=calculation(lz_eff_mm=100*IN,demand=400*KIP)
    assert v["governing_mode"]=="TORSIONAL_Z" and v["status"]=="FAIL"
    assert v["pure_axial_h1_ratio"]==v["ur"]

def test_effective_width_continuity_and_both_local_elements():
    x=calculation(fy_mpa=165*KSI,clear_web_ratio=21.6)
    assert x["modes"]["FLEXURAL_X"]["flange"]["effective_width_mm"]<x["modes"]["FLEXURAL_X"]["flange"]["width_mm"]
    # A synthetic thin-web rolled geometry with internally consistent area/inertia,
    # tested separately from the Bentley input.
    g=inputs(raw())["geometry"].copy()
    g["tw_mm"]=2.0;g["ag_mm2"]=2*g["bf_mm"]*g["tf_mm"]+(g["d_mm"]-2*g["tf_mm"])*2
    g["rx_mm"]=math.sqrt(g["ix_mm4"]/g["ag_mm2"]);g["ry_mm"]=math.sqrt(g["iy_mm4"]/g["ag_mm2"])
    z=calculation(geometry=g,clear_web_ratio=60)
    assert z["classification"]["compression_web"]["class"]=="SLENDER"
    assert z["modes"]["FLEXURAL_X"]["web"]["area_reduction_mm2"]>0

@pytest.mark.parametrize("change",[{"g_mpa":None},{"cw_mm6":0},{"lz_eff_mm":0},{"clear_web_ratio":80},
    {"w_scope_reference":None},{"w_property_reference":None},{"confirmed":False},{"e_mpa":200000}])
def test_missing_or_incompatible_source_refused(change):
    with pytest.raises(ValueError):binding(raw(),**change)

def test_actual_signed_frame_and_clause_trace():
    r=raw();b=binding(r)
    out=json.loads(solve_json(json.dumps(r)))
    assert out.get("result"),out
    a=out["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["WCOMP"]
    c=a["check"];assert a["Status"]=="REVIEW" and c["material_status"]=="FY_ONLY_GRADE_UNVERIFIED"
    assert c["analysis_g_mpa"]!=c["code_calculation_g_mpa"]
    assert c["demand_kn"]==pytest.approx(15*KIP)
    assert c["available_kn"]==pytest.approx(262.034511775*KIP,rel=1e-6)
    assert out["result"]["steel_design"]["status"]=="NOT_EVALUATED"
    assert all(x["status"]=="PASS" for x in out["result"]["equilibrium_by_combo"].values())
    receipt=next(x for x in out["clause_registry"]["receipts"] if x["check_id"]=="US.WCOMP")
    assert receipt["utilization"]==pytest.approx(c["ur"])
    assert all(x["step_ids"] for x in receipt["dependencies"])
    assert receipt["source"]["classification"]==c["classification"]
    assert not out["clause_registry"]["coverage_complete"]
    r["interface_loads"][0]["actions_by_case"]["L"]["FX"]*=1.01
    stale=json.loads(solve_json(json.dumps(r)))["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["WCOMP"]
    assert stale["Status"]=="NOT_EVALUATED" and "stale" in stale["reason"]

def test_non_axial_demand_not_evaluated():
    r=raw();r["interface_loads"][0]["actions_by_case"]["L"]["MZ"]=1
    binding(r)
    out=json.loads(solve_json(json.dumps(r)))["result"]["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["WCOMP"]
    assert out["Status"]=="NOT_EVALUATED"
