"""Native clause projection, actual model witnesses, no new resistance formula."""
from dataclasses import replace
import json
from pathlib import Path
import pytest
from core.clause_registry import build_clause_registry,PROFILES,SCHEMA
from core.solve_api import solve_json,_workbench_screening_report
from core.template_converter import solve_workbench_v2
from core.workbench_schema import ProjectModel,compute_model_hashes
from core.us_h_binding import prepare_h_binding

BASE=Path(__file__).parent/'fixtures'
def read(name):return ProjectModel.from_dict(json.loads((BASE/name).read_text()))
def run(m):return json.loads(solve_json(m.to_json()))
def row(registry,cid,case):
    return next(r for r in registry["receipts"] if r["check_id"]==cid and r["combo_id"]==case)
def fields(registry,r):
    return {(registry["inputs"][i]["owner_kind"],registry["inputs"][i]["field"]) for i in r["input_ids"]}
def validate_links(registry):
    ids=[r["receipt_id"] for r in registry["receipts"]]
    assert len(ids)==len(set(ids))
    assert all(i in registry["inputs"] for r in registry["receipts"] for i in r["input_ids"])
    for r in registry["receipts"]:
        assert all(i in r["input_ids"] for step in r["steps"] for i in step["input_ids"])
        assert all(d["input_id"] in r["input_ids"] and d["step_ids"] for d in r["dependencies"])
    assert registry["coverage_complete"] is False

def test_actual_d2_h1_separate_case_specific_trace():
    m=read("us-d2-h1-case-dispatch.json")
    b=prepare_h_binding(m,"M","ULS-C",axial_compression_kn=1000,axial_tension_kn=1000,
       major_available_knm=100,minor_available_knm=100,section_reference="TEST ONLY",
       capacity_reference="TEST ONLY",chapter_c_reference="TEST ONLY",confirmed=True)
    m=replace(m,design_opts={**m.design_opts,"us_h_bindings":{"M":{"ULS-C":b}}})
    a=run(m); reg=a["clause_registry"]
    assert reg["schema"]==SCHEMA and reg["input_sha256"]==a["input_sha256"]
    assert reg["profile"]["id"]=="US_DEVELOPMENT"
    validate_links(reg)
    net=row(reg,"US.D2.RUPTURE","ULS-T");gross=row(reg,"US.D2.YIELD","ULS-T"); h=row(reg,"US.H1","ULS-C")
    assert net["status"]=="FAIL" and net["utilization"]==pytest.approx(160/135)
    assert net["resistance"]=={"value":135,"unit":"kN"}
    assert gross["status"]=="REVIEW" and gross["utilization"]==pytest.approx(160/993.6)
    assert h["status"]=="REVIEW" and h["utilization"]==pytest.approx(.045)
    assert h["ratio_kind"]=="SAMPLED_LOWER_BOUND" and h["station"] is not None
    assert ("D2_BINDING","an_mm2") in fields(reg,net)
    assert ("D2_BINDING","an_mm2") not in fields(reg,gross)
    assert all(k!="D2_BINDING" for k,_ in fields(reg,h))
    assert row(reg,"US.H1","ULS-T")["evaluation"]=="NOT_EVALUATED"
    assert row(reg,"US.D2.RUPTURE","ULS-C")["evaluation"]=="NOT_EVALUATED"
    assert any(o["entity_kind"]=="members" and "MEMBER.STABILITY" in o["mechanism_ids"] and o["applicability"]=="UNKNOWN" for o in reg["scope_obligations"])
    assert all(v["status"]=="PASS" for v in a["result"]["equilibrium_by_combo"].values())
    # Existing solver result fields remain identical except measured timings.
    old=_workbench_screening_report(solve_workbench_v2(m))
    actual=a["result"]
    for k in ("reactions","members","steel_design","component_design","equilibrium_by_combo"):
        assert old[k]==actual[k]

@pytest.mark.parametrize(("profile","cid"),[("BS5950_BS8110_LEGACY","BS.SHEAR"),("EUROCODE_EN1993_EN1992","EC.SHEAR")])
def test_actual_legacy_shear_trace_keeps_existing_numerics(profile,cid):
    m=replace(read("us01-workbench-control.json"),code_basis=profile)
    a=run(m); r=a["result"]; reg=a["clause_registry"];validate_links(reg)
    s=row(reg,cid,"US-ULS")
    assert s["utilization"]==pytest.approx(r["steel_design"]["members"]["M"]["case_checks"]["US-ULS"]["Shear UR"],abs=.0005)
    assert ("MODEL","section") in fields(reg,s)
    assert ("MODEL","grade") in fields(reg,s)
    assert ("FEA_ACTION","Vy_kn") in fields(reg,s)
    assert all(t["value"] is not None for t in s["steps"])
    baseline=_workbench_screening_report(solve_workbench_v2(m))
    assert baseline["steel_design"]==r["steel_design"]
    assert baseline["reactions"]==r["reactions"]
    assert baseline["equilibrium_by_combo"]==r["equilibrium_by_combo"]

def test_explicit_unknown_profile_and_mismatch_withhold():
    m=read("us-d2-h1-case-dispatch.json")
    x=build_clause_registry(replace(m,code_basis="UNSUPPORTED"),{}, {}, {},"x")
    assert x["profile"] is None and x["receipts"]==[] and not x["coverage_complete"]
    m=replace(m,design_opts={**m.design_opts,"us_code_basis":{**m.design_opts["us_code_basis"],"adoption_reference":"OMAN_BUILDING_CODE_2025"}})
    out=run(m); r=out["clause_registry"]
    assert r["receipts"] and all(check["utilization"] is None for check in r["receipts"])
    assert out["result"]["us_code_receipt"]["jurisdiction_applicability"]["status"]=="EDITION_MISMATCH"

def test_exact_source_benchmark_catalogue_no_cross_code_claims():
    from core.clause_registry import benchmark_groups
    import hashlib
    all_groups=benchmark_groups("US_DEVELOPMENT")
    groups=[g for g in all_groups if g["validation_status"]=="LOADABLE_REFERENCE_CONTROL_NOT_CURRENT_RUN"]
    assert sum(g["method_control_count"] for g in groups)==88
    assert sum(g["source_case_count"] for g in groups)==55
    for g in groups:
        f=BASE.parents[1]/"data"/g["dataset"]
        assert hashlib.sha256(f.read_bytes()).hexdigest()==g["dataset_sha256"]
        assert g["validation_status"]=="LOADABLE_REFERENCE_CONTROL_NOT_CURRENT_RUN"
        assert all(c["methods"]==(["STATIC_STRENGTH_DIAGNOSTIC"] if g["group_id"]=="aci-breakout" else ["SOURCE_PRODUCT_LIMIT_DIAGNOSTIC"] if g["group_id"]=="aci-product" else ["SOURCE_GROUP_LRFD"] if g["group_id"]=="aci-esr-group" else ["PRESSURE_DIAGNOSTIC"] if g["group_id"]=="asce-wind" else ["LRFD"] if c["case_id"].startswith("R22-") else ["LRFD","ASD"]) for c in g["controls"])
    assert groups[0]["linked_check_ids"]==["US.D2.YIELD","US.D2.RUPTURE"]
    historical=[g for g in all_groups if g["validation_status"]=="HISTORICAL_PUBLIC_COMPARISON_NOT_CURRENT_RUN"]
    assert len(historical)==4 and sum(g["method_control_count"] for g in historical)==7
    assert [g["linked_check_ids"] for g in historical]==[["US.WCOMP"],["US.WCOMP16"],["US.F2LTB16"],["US.H1B16"]]
    assert all(g["licensed_staad"]=="NOT_RUN" for g in historical)
    assert benchmark_groups("UK_LEGACY")==() and benchmark_groups("EUROCODE")==()

@pytest.mark.parametrize("profile",list(PROFILES))
def test_edition_manifest_obligations_not_inferred_from_results(profile):
    m=replace(read("us01-workbench-control.json"),code_basis=profile)
    a=build_clause_registry(m,{"combination_factors":{"ULS":{"X":{}}}}, {}, {},"pinned")
    definitions={d["check_id"]:d for d in a["definitions"]}
    assert len(definitions)==len(a["definitions"])
    assert a["receipts"] and all(r["check_id"] in definitions for r in a["receipts"])
    assert all(r["combo_id"]=="X" and r["status"]=="NOT_EVALUATED" and r["utilization"] is None for r in a["receipts"])
    assert all(r["applicability"]=="UNKNOWN" for r in a["receipts"])
    assert any(o["entity_kind"]=="members" and o["status"]=="NOT_EVALUATED" for o in a["scope_obligations"])
    assert a["input_sha256"]=="pinned" and not a["coverage_complete"]
    assert len(a["manifest_sha256"])==64
    assert not any(r["code"].startswith("AISC") for r in a["receipts"]) if profile!="AISC360_ASCE7_ACI318" else True

def test_actual_mixed_component_obligations_are_not_code_passes():
    p=Path(__file__).parents[1]/"data/examples/T2_Mixed_Sleeper_Corridor_EC3.json"
    m=ProjectModel.from_dict(json.loads(p.read_text()))
    out=run(m);reg=out["clause_registry"]
    scope=reg["scope_obligations"]
    for kind,group in (("supports","connections"),("foundations","foundations"),("sleepers","sleepers")):
        for entity in getattr(m,kind):
            checks=[o for o in scope if o["entity_kind"]==kind and o["entity_id"]==entity.id]
            assert checks and all(o["mechanism_ids"] and o["status"]=="NOT_EVALUATED" and o["applicability"]=="UNKNOWN" for o in checks)
            actual=out["result"]["component_design"][group].get(entity.id,{})
            if actual: assert all(o["existing_screen"]["status"]==actual["status"] for o in checks)
    assert not any(o["status"]=="PASS" for o in scope)
    assert len({o["obligation_id"] for o in scope})==len(scope)

@pytest.mark.parametrize(("profile","expected_common","expected_specific"),[
 ("BS5950_BS8110_LEGACY","clause_registry.py","bs5950_check.py"),
 ("EUROCODE_EN1993_EN1992","clause_registry.py","eurocode_check.py"),
 ("AISC360_ASCE7_ACI318","clause_registry.py","us_code_basis.py")])
def test_exact_evaluator_custody(profile,expected_common,expected_specific):
    from core.clause_registry import evaluator_sources
    import hashlib
    model=replace(read("us01-workbench-control.json"),code_basis=profile)
    r=build_clause_registry(model,{"combination_factors":{"ULS":{"X":{}}}}, {}, {},"pinned")
    hashes=r["evaluator_source_sha256"]
    root=Path(__file__).parents[1]/"core"
    for file in (expected_common,expected_specific):assert hashes[file]==hashlib.sha256((root/file).read_bytes()).hexdigest()
    assert hashes==evaluator_sources(PROFILES[profile]["id"])

@pytest.mark.parametrize("mutation",[
 {"section_product_verified":False},{"net_area_reference":""},{"ag_mm2":32000},
 {"an_mm2":3500},{"U":1.1},{"fy_mpa":500},
])
def test_invalid_declared_d2_binding_retains_unevaluated_obligation(mutation):
    m=read("us-d2-h1-case-dispatch.json")
    b={**m.design_opts["us_tension_bindings"]["M"],**mutation}
    m=replace(m,design_opts={**m.design_opts,"us_tension_bindings":{"M":b}})
    out=run(m);reg=out["clause_registry"]
    for cid in ("US.D2.YIELD","US.D2.RUPTURE"):
        result=row(reg,cid,"ULS-T")
        assert result["status"]=="NOT_EVALUATED" and result["utilization"] is None
        assert not result["input_ids"]
    assert all(v["status"]=="PASS" for v in out["result"]["equilibrium_by_combo"].values())

@pytest.mark.parametrize("mutation",[
 {"aisc":"360-16"},{"asce":"7-16"},{"aci":"318-25"},
 {"method":"ASD"},{"adoption_reference":"UNKNOWN_PROFILE"},{"jurisdiction":""},
])
def test_edition_or_basis_mismatch_not_accepted_as_other_package(mutation):
    from core.us_code_basis import us_basis_gaps
    m=read("us-d2-h1-case-dispatch.json")
    m=replace(m,design_opts={**m.design_opts,"us_code_basis":{**m.design_opts["us_code_basis"],**mutation}})
    assert us_basis_gaps(m)
    with pytest.raises(ValueError): run(m)
