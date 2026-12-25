"""Independent structural serviceability falsifiers, not the private audit rack."""
from pathlib import Path
from copy import deepcopy
import json
import math
import pytest
from core.bs_sections import BS_SECTIONS
from core.workbench_schema import ProjectModel
from core.workbench_solver import solve_workbench_v2
from b5_public_benchmark import public_b5_model

def mixed_span_model():
    raw=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    raw["project_id"]="PUBLIC-A1-MIXED-SPAN"
    raw["code_basis"]="EUROCODE_EN1993_EN1992"
    raw["analysis"]["elastic_modulus_mpa"]=210000.
    raw["joint_ports"][1]["xyz_m"]=[1.6,0,0]
    raw["joint_ports"].append({**raw["joint_ports"][0],"id":"C","xyz_m":[-6.,0,0]})
    m=raw["members"][0]
    m.update(id="ARM",physical_span_id="ARM",xj_m=1.6,is_cantilever=True)
    raw["members"].append({**m,"id":"LONG","physical_span_id":"LONG","nj_port":"C","xj_m":-6.,"is_cantilever":False})
    raw["supports"].append({**raw["supports"][0],"id":"SC","port_id":"C","xyz_m":[-6.,0,0]})
    E=raw["analysis"]["elastic_modulus_mpa"]*1000
    I=BS_SECTIONS[m["section"]].Ixx
    force=3*E*I*.02657/1.6**3
    raw["interface_loads"][0].update(xyz_m=[1.6,0,0],actions_by_case={"D":{"FY":-force}})
    return raw

def span(result,span_id):
    return next(r for r in result["physical_span_serviceability"]["spans"] if r["span_id"]==span_id)

def test_mixed_span_cantilever_catches_legacy_global_false_pass():
    raw=mixed_span_model()
    r=solve_workbench_v2(ProjectModel.from_dict(raw))
    assert r["absolute_translation_screen"]["status"]=="PASS"
    assert r["max_defl_mm"]==pytest.approx(26.57,rel=1e-8)
    assert r["defl_limit_mm"]==30.
    arm=span(r,"ARM")
    assert arm["root_port"]=="A"
    assert arm["limit_mm"]==pytest.approx(1600/150)
    assert arm["cases"]["S"]["max_mm"]==pytest.approx(26.57,rel=1e-8)
    assert arm["cases"]["S"]["ur"]==pytest.approx(26.57/(1600/150),rel=1e-8)
    assert arm["status"]=="FAIL" and span(r,"LONG")["status"]=="PASS"
    assert r["deflection_status"]=="FAIL" and r["defl_ok"] is False
    assert r["frame_analysis_status"]=="FAIL"
    assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())

def test_cantilever_endpoint_reversal_and_artificial_split_invariant():
    raw=mixed_span_model()
    m=raw["members"][0]
    reverse=deepcopy(raw)
    reverse["members"][0].update(ni_port="B",nj_port="A",xi_m=1.6,xj_m=0.)
    r=solve_workbench_v2(ProjectModel.from_dict(reverse))
    assert span(r,"ARM")["root_port"]=="A"
    assert span(r,"ARM")["cases"]["S"]["max_mm"]==pytest.approx(26.57,rel=1e-8)
    split=deepcopy(raw)
    split["joint_ports"].append({**split["joint_ports"][0],"id":"MID","xyz_m":[.8,0,0]})
    split["members"][0].update(nj_port="MID",xj_m=.8)
    split["members"].append({**m,"id":"ARM2","ni_port":"MID","xi_m":.8})
    r=solve_workbench_v2(ProjectModel.from_dict(split))
    ar=span(r,"ARM")
    assert ar["member_ids"]==["ARM","ARM2"]
    assert ar["span_length_m"]==pytest.approx(1.6)
    assert ar["cases"]["S"]["max_mm"]==pytest.approx(26.57,rel=1e-8)

def test_b5_discrete_coverage_never_returns_true_boolean():
    raw=public_b5_model()
    r=solve_workbench_v2(ProjectModel.from_dict(raw))
    assert r["deflection_status"]=="REVIEW"
    assert r["defl_ok"] is None
    assert r["absolute_translation_screen"]["status"]=="REVIEW"
    assert r["frame_analysis_status"]=="FAIL"
    assert r["equilibrium_by_combo"]["B5-01"]["status"]=="FAIL"


def released_midspan_model(method):
    r=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    m=r["members"][0]
    m["releases_i"][5]=m["releases_j"][5]=True
    r["supports"].append({**r["supports"][0],"port_id":"B","id":"SB","xyz_m":[2,0,0],
                          "restraint_6dof":[False,True,True,True,True,True]})
    r["interface_loads"][0].update(target_type="member",target_id="M",station_ratio=.5,xyz_m=[1,0,0])
    r["metadata"]["analysis_method"]=method
    return r


def test_released_linear_handsolve_and_pdelta_incomplete_equilibrium():
    raw=released_midspan_model("linear")
    linear=solve_workbench_v2(ProjectModel.from_dict(raw))
    ref=1000*10*2**3/(48*205e6*BS_SECTIONS[raw["members"][0]["section"]].Ixx)
    assert span(linear,"M")["cases"]["S"]["max_mm"]==pytest.approx(ref,rel=1e-8)
    assert span(linear,"M")["cases"]["S"]["station_m"]==pytest.approx(1.)
    assert linear["defl_ok"] is True
    raw["metadata"]["analysis_method"]="p_delta"
    pd=solve_workbench_v2(ProjectModel.from_dict(raw))
    assert pd["defl_ok"] is None and pd["deflection_status"]=="REVIEW"
    assert pd["frame_analysis_status"]=="NOT_EVALUATED"
    for e in pd["equilibrium_by_combo"].values():
        assert e["force_status"]=="PASS" and e["moment_status"]=="NOT_EVALUATED"
        assert e["status"]=="NOT_EVALUATED" and e["unverified_released_member_fields"]==["M"]

def test_browser_loadable_fixtures_match_native_falsifiers():
    for name,reference in (("audit-a1-mixed-span",mixed_span_model()),("audit-a1-released-pdelta",released_midspan_model("p_delta"))):
        assert json.loads((Path(__file__).parent/"fixtures"/(name+".json")).read_text())==reference


def test_free_arm_without_cantilever_declaration_cannot_pass_chord_screen():
    raw=mixed_span_model()
    raw["members"][0]["is_cantilever"]=False
    r=solve_workbench_v2(ProjectModel.from_dict(raw))
    assert span(r,"ARM")["status"]=="NOT_EVALUATED"
    assert r["defl_ok"] is None and r["deflection_status"]=="REVIEW"
