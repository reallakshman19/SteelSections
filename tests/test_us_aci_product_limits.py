"""Source-specific product steel/pryout with independent published subresults."""
import json
from pathlib import Path
import pytest
from core.us_aci_product_limits import product_limits
from core.design_api import design_json
from test_us_aci_group_binding import model,bind,run
D=json.loads((Path(__file__).parents[1]/"data/us_aci_product_limits_benchmarks_r01.json").read_text())

@pytest.mark.parametrize("c",D["cases"])
def test_published_loadable_product_source(c):
    i={**D["input"],"mode":c["mode"]};r=product_limits(**i);v=r[c["kind"]]
    assert abs(v["available_kn"]/c["expected_factored_kn"]-1)<.001
    assert json.loads(design_json(json.dumps({"command":"us_aci_product_check","input":i})))==r
    assert json.loads(design_json('{"command":"us_aci_product_catalogue"}'))==D
    assert not v["engineering_qualified"]
    if c["kind"]=="STEEL_SHEAR":assert v["nominal_kn"]==66 and v["available_kn"]==42.9 and "68" in v["scope"]

def actual(mode,actions=None,**changes):
    raw=model(mode,actions);b=bind(raw,mode,product_limits_confirmed=True,product_limits_reference="TEST equal product participation; ESR2691 Table3 and Fig5/7",**changes)
    return raw,b,run(raw)

@pytest.mark.parametrize(("mode","expected","demand"),[("TENSION",{"STEEL_TENSION":43.5},10),("SHEAR",{"STEEL_SHEAR":42.9,"PRYOUT":19.133554751638},8)])
def test_actual_source_product_limit_receipts_and_demand(mode,expected,demand):
    raw,b,r=actual(mode);comp=r["result"]["component_design"]["connections"]["S"];case=comp["aci_breakout_cases"]["G2-ULS"]
    assert comp["overall_anchor_status"]=="NOT_EVALUATED"
    for kind,v in expected.items():
        a=case["product_limit_checks"][kind];assert a["available_kn"]==pytest.approx(v,rel=1e-9) and a["demand_kn"]==demand
        cid={"STEEL_TENSION":"US.ACI.STEEL.TENSION","STEEL_SHEAR":"US.ACI.STEEL.SHEAR","PRYOUT":"US.ACI.PRYOUT"}[kind]
        c=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]==cid)
        assert c["entity_kind"]=="supports" and c["utilization"]==pytest.approx(demand/v) and all(x["step_ids"] for x in c["dependencies"])
    assert all(v["status"]=="PASS" for v in r["result"]["equilibrium_by_combo"].values())

def test_no_promotion_of_existing_breakout_binding():
    raw=model("SHEAR");bind(raw,"SHEAR");r=run(raw)
    case=r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"];assert case["product_limit_checks"]=={}
    assert all(x["status"]=="NOT_EVALUATED" for x in r["clause_registry"]["receipts"] if x["check_id"] in ("US.ACI.STEEL.SHEAR","US.ACI.PRYOUT"))
    with pytest.raises(ValueError):bind(model("SHEAR"),"SHEAR",product_limits_confirmed=True)
    with pytest.raises(ValueError):bind(model("SHEAR"),"SHEAR",product_limits_reference="unused")

def test_actual_product_limit_failures_and_pryout_scope():
    _,_,r=actual("SHEAR",{"FX":-50});case=r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"]
    assert case["status"]=="FAIL" and case["product_limit_checks"]["STEEL_SHEAR"]["status"]=="FAIL" and case["product_limit_checks"]["PRYOUT"]["status"]=="FAIL"
    _,_,r=actual("SHEAR",host_rect={"xmin_m":-.1,"xmax_m":.2,"zmin_m":-.3,"zmax_m":.3,"thickness_mm":150,"surface_y_m":0})
    case=r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"]
    assert case["product_limit_checks"]["PRYOUT"]["status"]=="NOT_EVALUATED" and case["product_limit_checks"]["STEEL_SHEAR"]["status"]=="REVIEW"

def test_tension_pullout_no_invented_resistance():
    _,_,r=actual("TENSION");p=r["result"]["component_design"]["connections"]["S"]["aci_breakout_cases"]["G2-ULS"]["product_limit_checks"]["PULLOUT"]
    assert p["status"]=="NOT_EVALUATED" and p["ur"] is None and "no independent numeric" in p["reason"]
    q=next(c for c in r["clause_registry"]["receipts"] if c["check_id"]=="US.ACI.PULLOUT")
    assert q["evaluation"]=="NOT_EVALUATED" and q["utilization"] is None and "no independent numeric" in q["reason"]
