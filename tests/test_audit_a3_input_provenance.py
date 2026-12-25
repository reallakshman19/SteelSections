import copy,json
from pathlib import Path
import pytest
from core.workbench_schema import ProjectModel
from core.solve_api import solve_json
from core.material_stiffness_basis import stiffness_receipt,DATA

def model():
    m=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    m["code_basis"]="EUROCODE_EN1993_EN1992";m["grade"]="S275"
    m["analysis"]["elastic_modulus_mpa"]=205000.
    return m

def test_legacy_conflict_not_mutated_and_explicit_adoption_changes_stiffness():
    raw=model();a=json.loads(solve_json(json.dumps(raw)))["result"]
    r=a["material_stiffness_basis"];assert r["actual_E_mpa"]==205000 and r["reference"]["E_mpa"]==210000 and not r["matches_reference"]
    assert r["status"]=="NOT_EVALUATED_UNDECLARED"
    raw["analysis"]["elastic_modulus_mpa"]=210000.
    raw["metadata"]["elastic_modulus_basis"]={"mode":"ACCEPTED_REFERENCE","code_basis":raw["code_basis"],"E_mpa":210000,"source":r["reference"]["source"]}
    b=json.loads(solve_json(json.dumps(raw)))["result"]
    assert b["material_stiffness_basis"]["status"]=="REVIEW_REFERENCE_ACCEPTED"
    assert a["max_defl_mm"]/b["max_defl_mm"]==pytest.approx(210000/205000,rel=1e-8)
    for case,actions in a["reactions"]["A"]["ULS_combos"].items():
        for k,v in actions.items():assert b["reactions"]["A"]["ULS_combos"][case][k]==pytest.approx(v,abs=1e-8,rel=1e-8)
    raw["analysis"]["elastic_modulus_mpa"]=180000.
    assert stiffness_receipt(ProjectModel.from_dict(raw))["status"]=="NOT_EVALUATED_STALE"

def test_stale_connection_never_evaluates_old_weld_capacity():
    from dataclasses import replace
    from test_str08_joint_connections import fixture
    from core.workbench_solver import solve_workbench_v2
    m,_,_=fixture()
    before=solve_workbench_v2(m)
    rows=copy.deepcopy(m.design_opts["joint_connection_checks"])
    rows[0].update(reconfirm_required=True,reconfirm_reason="Connected member changed")
    changed=replace(m,design_opts={**m.design_opts,"joint_connection_checks":rows})
    after=solve_workbench_v2(changed)
    j=after["component_design"]["joint_connections"]["checks"][0]
    assert j["status"]=="NOT_EVALUATED" and not j["cases"] and j["reason"]=="Connected member changed"
    assert after["reactions"]==before["reactions"]
