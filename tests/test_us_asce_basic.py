"""Source-grounded basic LRFD generation and actual solver application tests."""
from dataclasses import replace
from pathlib import Path
import json
import pytest
from core.us_asce_combinations import TYPES,SPECIAL,generate_basic_strength,assess_applied_basic
from core.workbench_schema import ProjectModel
from core.solve_api import solve_json
from core.design_api import design_json

FIX=Path(__file__).parent/"fixtures"
SOURCE=json.loads((FIX.parents[1]/"data/us_tension_benchmarks_r01.json").read_text())
def inputs(groups):
    patterns={t:groups.get(t,[]) for t in TYPES}
    return dict(active_case_ids=sorted(k for g in patterns.values() for p in g for k in p),
                patterns=patterns,absent_types=[t for t in TYPES if not patterns[t]],special_absent=list(SPECIAL),confirmed=True,
                project_reference="TEST ONLY, source controls")

def test_published_aisc_gravity_actions_via_asce_base_clause():
    inp=inputs({"D":[["D"]],"L":[["L"]]})
    g=generate_basic_strength(**inp)
    assert g==json.loads(design_json(json.dumps({"command":"us_asce_basic_generate","input":inp})))
    assert g["engineering_qualified"] is False
    expected=[(1.4,0),(1.2,0),(1.2,1.6),(1.2,1),(.9,0)]
    assert {(v.get("D",0),v.get("L",0)) for v in g["combinations"].values()}==set(expected)
    for c in SOURCE["cases"]:
        assert max(v.get("D",0)*c["D"]+v.get("L",0)*c["L"] for v in g["combinations"].values())==pytest.approx(c["expected"]["LRFD"]["demand"])

def test_signed_alternatives_not_concurrent_and_2022_snow_factors():
    g=generate_basic_strength(**inputs({"D":[["D1","D2"]],"F":[["F"]],"L":[["L1","L2"],["L3"]],"Lr":[["LR"]],"S":[["S"]],"R":[["R"]],"W":[["W+X"],["W-X"]],"WT":[["WT"]]}))
    rows=list(g["combinations"].values())
    assert all(not ({"W+X","W-X"}<=set(v)) and not ("WT" in v and any(x in v for x in ("W+X","W-X"))) for v in rows)
    assert all(sum(k in v for k in ["LR","S","R"])<=1 for v in rows)
    assert all(v["D1"]==v["D2"] for v in rows)
    assert any(v=={"D1":1.2,"D2":1.2,"F":1.2,"L1":1.6,"L2":1.6,"S":.3} for v in rows)
    assert any(v=={"D1":1.2,"D2":1.2,"F":1.2,"S":1.0,"W-X":.5} for v in rows)
    assert any(v=={"D1":.9,"D2":.9,"W+X":1.0} for v in rows)
    assert all(f>=0 for v in rows for f in v.values()) # sign already present in supplied cases

@pytest.mark.parametrize("bad",["special","unmapped","duplicate","unconfirmed","undisclosed_absent","D_alternative"])
def test_no_silent_scope_loss(bad):
    i=inputs({"D":[["D"]],"L":[["L"]]})
    if bad=="special":i["special_absent"].remove("E")
    if bad=="unmapped":i["active_case_ids"].append("EQX")
    if bad=="duplicate":i["patterns"]["L"].append(["D"])
    if bad=="unconfirmed":i["confirmed"]=False
    if bad=="undisclosed_absent":i["absent_types"].remove("W")
    if bad=="D_alternative":i["patterns"]["D"].append(["L"])
    with pytest.raises(ValueError):generate_basic_strength(**i)

def test_applied_factors_actual_native_cantilever_and_stale_custody():
    model=ProjectModel.from_dict(json.loads((FIX/"us-source-reference-cantilever.json").read_text()))
    input=inputs({"D":[["D"]],"L":[["L"]]})
    r=generate_basic_strength(**input)
    model=replace(model,load_combinations={"ULS":r["combinations"],"SLS":model.load_combinations["SLS"]},
                  design_opts={**model.design_opts,"us_asce_basic_receipt":{"input":input,"factors_sha256":r["factors_sha256"]}})
    envelope=json.loads(solve_json(model.to_json()));out=envelope["result"]
    assert envelope["clause_registry"]["asce_basic_factor_receipt"]["status"]=="EXACT_BASIC_LRFD_FACTOR_REPLAY"
    factors=out["us_code_receipt"]["asce_basic_factor_receipt"]
    assert factors["status"]=="EXACT_BASIC_LRFD_FACTOR_REPLAY" and not factors["engineering_qualified"]
    for cname,f in r["combinations"].items():
        actual=out["reactions"]["A"]["ULS_combos"][cname]
        load=10*f.get("D",0)+20*f.get("L",0)
        assert actual["Fy_kn"]==pytest.approx(load,abs=1e-7)
        assert abs(actual["Mz_knm"])==pytest.approx(2*load,abs=1e-6)
    assert out["reactions"]["A"]["SLS_combos"]["US-SERVICE"]["Fy_kn"]==pytest.approx(30,abs=1e-7)
    assert all(x["status"]=="PASS" for x in out["equilibrium_by_combo"].values())
    override={**model.load_combinations["ULS"],"EXTRA":{"D":2}}
    assert assess_applied_basic(replace(model,load_combinations={**model.load_combinations,"ULS":override}))["status"]=="STALE_ASCE_FACTOR_REFERENCE"
