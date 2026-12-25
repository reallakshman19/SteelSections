import json
from pathlib import Path
import pytest
from core.us_aci_breakout import two_anchor_static_breakout
from core.design_api import design_json
D=json.loads((Path(__file__).parents[1]/"data/us_aci_breakout_benchmarks_r01.json").read_text())

@pytest.mark.parametrize("c",D["cases"])
def test_actual_published_static_subresult(c):
    r=two_anchor_static_breakout(**c["input"])
    v=r["steps"]["factored_kn"]
    assert v==pytest.approx(c["independent_factored_kn"],abs=1e-10)
    assert abs(v/c["expected_factored_kn"]-1)<.001
    assert r["engineering_qualified"] is False
    assert r["overall_anchor_status"]=="NOT_EVALUATED"
    assert r["source_correction_status"]=="ACI_318M_19_SI_ERRATA_NOT_RECEIVED"
    assert json.loads(design_json(json.dumps({"command":"us_aci_breakout_check","input":c["input"]})))==r
    assert json.loads(design_json('{"command":"us_aci_breakout_catalogue"}'))==D

@pytest.mark.parametrize("c",D["cases"])
@pytest.mark.parametrize("change",[{"confirmed":False},{"source_reference":""},{"phi":1.01},{"lambda_a":.75},{"spacing_mm":1000},{"side_edge_mm":1},{"thickness_mm":10},{"fc_mpa":1}])
def test_refuse_scope_leakage(c,change):
    with pytest.raises(ValueError):
        two_anchor_static_breakout(**{**c["input"],**change})

def test_shear_length_and_mode_not_transferable():
    c=D["cases"][1]["input"]
    with pytest.raises(ValueError):two_anchor_static_breakout(**{**c,"le_mm":30})
    with pytest.raises(ValueError):two_anchor_static_breakout(**{**c,"mode":"TENSION"})
