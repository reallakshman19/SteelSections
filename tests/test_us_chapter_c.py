"""Actual C.1A source diagnostic retains strict physical equilibrium failure."""
import copy,json
from pathlib import Path
import pytest
from core.us_chapter_c import notional_force,tau_b,basis,KEY
from core.solve_api import solve_json
from core.workbench_schema import ProjectModel
DATA=Path(__file__).parents[1]/"data/examples"
def load(mode):return json.loads((DATA/("US_C1A_DAM_"+mode+"_order.json")).read_text())
def solve(raw):return json.loads(solve_json(json.dumps(raw)))
def reset(raw):raw["design_opts"][KEY]["model_basis_sha256"]=basis(ProjectModel.from_dict(raw));return raw
def receipt(raw):return solve(raw)["clause_registry"]["chapter_c_review"]

def test_c2_formula_branch_and_bounds():
    assert notional_force(288)==pytest.approx(.576)
    assert notional_force(192,1.6)==pytest.approx(.6144)
    assert tau_b(50,100)["tau"]==1
    assert tau_b(75,100)["tau"]==pytest.approx(.75)
    assert tau_b(100,100)["status"]=="FAIL"
    with pytest.raises(ValueError):notional_force(-1)

@pytest.mark.parametrize(("mode","status","equilibrium"),[("first","NOT_EVALUATED","PASS"),("second","FAIL","FAIL")])
def test_actual_c1a_source_model(mode,status,equilibrium):
    raw=load(mode);r=solve(raw);a=r["clause_registry"]["chapter_c_review"]
    assert a["status"]==status and a["equilibrium"]["status"]==equilibrium
    assert a["notional_check"]==a["stiffness_check"]=="MATCH"
    assert a["gravity_kn"]==pytest.approx(288*4.4482216152605)
    assert a["notional_actual_kn"]==pytest.approx(.576*4.4482216152605)
    assert a["reference_comparison"]["error_pct"]<2
    assert a["engineering_qualified"] is False
    assert r["result"]["steel_design"]["status"]=="NOT_EVALUATED"
    if mode=="second":assert a["p_delta_convergence"]["status"]=="CONVERGED" and a["equilibrium"]["moment_norm_knm"]>a["equilibrium"]["moment_tolerance_knm"]
    # Original benchmark only; don't mask unknown slender beam Pns.
    assert any(x["status"]=="NOT_EVALUATED" for x in a["member_tau"])

def test_c1a_stale_and_misallocated_actions():
    raw=load("first");raw["interface_loads"][-1]["actions_by_case"]["LOAD"]["FX"]*=1.2
    assert "stale" in receipt(raw)["reason"]
    a=receipt(reset(raw));assert a["status"]=="FAIL" and a["notional_check"]=="MISMATCH"
    raw=load("first");raw["design_opts"][KEY]["gravity_load_ids"].pop()
    assert receipt(reset(raw))["status"]=="NOT_EVALUATED"
    raw=load("first");raw["analysis"]["elastic_modulus_mpa"]*=1.1
    assert receipt(reset(raw))["stiffness_check"]=="MISMATCH"

def test_live_line_force_not_silently_omitted_from_notional_check():
    raw=load("first")
    raw["member_line_loads"]=[{"id":"LL-DAM","member_id":raw["members"][0]["id"],"start_ratio":0,"end_ratio":1,"axes":"global","actions_by_case":{"LOAD":{"start_kn_m":[0,-1,0],"end_kn_m":[0,-1,0]}}}]
    result=receipt(reset(raw))
    assert result["status"]=="NOT_EVALUATED" and "active member line loads" in result["reason"]
