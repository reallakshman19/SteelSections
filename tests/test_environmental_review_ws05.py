"""Exact staged project factor receipt and actual native environmental resultants."""
import copy,json,subprocess
from pathlib import Path
import pytest
from core.solve_api import solve_json
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope="module")
def fixture():
    return json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/environmental-review-ws05.mjs")],cwd=ROOT,text=True))
def test_actual_native_project_review_receipt_and_concurrent_reactions(fixture):
    m=fixture["model"];r=json.loads(solve_json(json.dumps(m)))["result"]
    assert r["analysis_status"]!="PASS" and all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
    assert len(r["environmental_factor_reviews"])==4 and all(x["status"]=="REVIEWED_PROJECT_FACTORS" for x in r["environmental_factor_reviews"].values())
    fields=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
    expected={"W_TEST":[.1,3,2.75735,3.640025,-.176,.135],"Q_TEST":[0,3,1.1512,1.0268,-.104,.305]}
    for name,v in r["reactions"]["N0"]["SLS_combos"].items():
        k="W_TEST" if "W_TEST" in name else "Q_TEST";assert [v[x] for x in fields]==pytest.approx(expected[k],rel=1e-8,abs=1e-9)
    assert all("NOT_CODE" not in x["status"] or "REVIEW" in x["status"] for x in r["environmental_factor_reviews"].values())
def test_changed_factor_or_authority_cannot_claim_current_review(fixture):
    m=copy.deepcopy(fixture["model"]);name=next(iter(m["load_combinations"]["ULS"]));case=next(iter(m["load_combinations"]["ULS"][name]));m["load_combinations"]["ULS"][name][case]=1.2
    r=json.loads(solve_json(json.dumps(m)))["result"]
    assert r["environmental_factor_reviews"]["ULS|"+name]["status"]=="HOLD_STALE_OR_UNREVIEWED"
    m=copy.deepcopy(fixture["model"]);m["metadata"]["environmental_combination_reviews"][0]["scenarios"][0]["event"]="99 kPa"
    r=json.loads(solve_json(json.dumps(m)))["result"]
    assert all(x["status"]=="HOLD_STALE_OR_UNREVIEWED" for x in r["environmental_factor_reviews"].values())
