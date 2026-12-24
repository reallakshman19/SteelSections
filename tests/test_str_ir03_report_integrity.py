"""F06 actual overloaded Workbench members keep typed failure; no epsilon UR."""
import json
import pytest
from core.solve_api import solve_json
from ir03_reporting_fixture import rack

@pytest.mark.parametrize("code",["BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992"])
def test_no_residual_capacity_reports_actual_demands_not_epsilon_ratio(code):
    result=json.loads(solve_json(json.dumps(rack(1,code=code))))["result"]
    steel=result["steel_design"];last=steel["members"]["M-0000"]
    assert steel["status"]=="FAIL" and steel["max_ur"] is None
    assert last["Status"]=="FAIL" and last["Gov. UR"] is None
    limit=last["resistance_limit"]
    assert limit["kind"]=="NO_RESIDUAL_BENDING_CAPACITY"
    assert limit["demand_knm"]["major"]==pytest.approx(3000.)
    assert limit["shear_demand_kn"]["y"]==pytest.approx(1000.)
    assert limit["shear_resistance_kn"]["y"]>0
    assert last["Mcx (kNm)"]==0 and last["Local UR"] is None
    assert not any("3000000000000" in s or "2999999999999" in s for s in last["calc_steps"])
    assert result["equilibrium_by_combo"]["S"]["status"]=="PASS"

def test_301_actual_separate_cantilever_model_governing_failure_and_balance():
    result=json.loads(solve_json(json.dumps(rack())))["result"]
    assert result["analysis_status"]=="FAIL"
    assert sum(r["SLS_combos"]["S"]["Fy_kn"] for r in result["reactions"].values())==pytest.approx(1300.)
    assert all(x["status"]=="PASS" for x in result["equilibrium_by_combo"].values())
    steel=result["steel_design"]
    assert steel["hard_resistance_failure_count"]==1
    assert steel["members"]["M-0300"]["Status"]=="FAIL" and steel["members"]["M-0300"]["Gov. UR"] is None
    assert len(steel["members"])==301

def test_ordinary_member_stays_numeric_without_new_sentinel():
    result=json.loads(solve_json(json.dumps(rack(1,overload=False))))["result"]
    row=result["steel_design"]["members"]["M-0000"]
    assert isinstance(row["Gov. UR"],float)
    assert "resistance_limit" not in row
