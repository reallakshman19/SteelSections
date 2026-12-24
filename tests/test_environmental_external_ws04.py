"""Independent original source hash, actual signed equilibrium, and refusal tests."""
import copy,json,subprocess
from pathlib import Path
import pytest
from core.solve_api import solve_json
from core.workbench_schema import ProjectModel
from core.workbench_solver import solve_workbench_v2
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope="module")
def case():
    return json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/external-environmental-ws04.mjs")],cwd=ROOT,text=True))
def test_actual_native_signed_external_and_direct_cases(case):
    r=json.loads(solve_json(json.dumps(case["model"])))["result"]
    assert r["environmental_assessment"]["status"]=="PROJECT_INPUT_DIRECT_AND_EXTERNAL_ENVIRONMENTAL_SCREENING_ONLY"
    assert r["analysis_status"]!="PASS"
    assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
    # Hand outside source + rotated/reversed force, original point moment,
    # global source offset and steel centreline distribution:
    # F_W=(-0.1,-3,-2), M_target=(.496,.176,-.285);
    # F_Q=(0,-3,-1), M_target=(.7,.104,-.305).
    direct_w=1.25*1.2*.1683*3;direct_q=25.2*3*2/1000
    expected={"S_W":[.1,3,2+direct_w,2.504+1.5*direct_w,-.176,.135],"S_Q":[0,3,1+direct_q,.8+1.5*direct_q,-.104,.305]}
    fields=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
    for c,want in expected.items():
        actual=r["reactions"]["N0"]["SLS_combos"][c]
        assert [actual[k] for k in fields]==pytest.approx(want,rel=1e-8,abs=1e-9)
def test_raw_hash_and_typed_external_actions_custody(case):
    m=case["model"]
    for edit in [
        lambda x:x["metadata"]["environmental_external_receipts"][0]["original_source"].update(sha256="0"*64),
        lambda x:x["metadata"]["environmental_external_receipts"][0]["original_source"].update(source_text=x["metadata"]["environmental_external_receipts"][0]["original_source"]["source_text"]+" "),
        lambda x:x["interface_loads"][-1]["actions_by_case"][case["W"]].update(MY=999),
        lambda x:x["metadata"].pop("environmental_external_pairings"),
        lambda x:x["load_combinations"]["ULS"]["U_W"].update(ENVS_DQ=1),
        lambda x:x["members"][0].update(yj_m=5),
    ]:
        bad=copy.deepcopy(m);edit(bad)
        with pytest.raises(ValueError,match="HOLD"):solve_json(json.dumps(bad))
    source_only=copy.deepcopy(m);source_only["interface_loads"]=[l for l in source_only["interface_loads"] if l["id"].startswith("ENVR_")]
    for k in ("environmental_external_pairings","environmental_wind_receipts","environmental_seismic_receipts"):source_only["metadata"].pop(k,None)
    source_only["load_combinations"]={"ULS":{"UW":{case["W"]:1},"UQ":{case["Q"]:1}},"SLS":{"SW":{case["W"]:1},"SQ":{case["Q"]:1}}}
    with pytest.raises(ValueError,match="External environmental HOLD"):solve_json(json.dumps({"schema":"steel-sections/workbench-v2","model":source_only,"analysis_method":"p_delta"}))

def test_external_service_and_strength_level_groups_are_enforced_native():
    js="""import {externalFixture,sourceFixture,sourceText} from './tests/fixtures/external-environmental-ws04.mjs';
const s=JSON.parse(sourceText);s.cases[0].load_level='SERVICE';s.cases[1].load_level='STRENGTH';
const c=externalFixture({pair:false,source:sourceFixture(JSON.stringify(s))}),m=c.model;
m.load_combinations={ULS:{U_DW:{ENVW_DW:1},U_DQ:{ENVS_DQ:1},U_E:{[c.Q]:1}},SLS:{S_DW:{ENVW_DW:1},S_DQ:{ENVS_DQ:1},S_E:{[c.W]:1}}};console.log(JSON.stringify({model:m,W:c.W,Q:c.Q}));"""
    c=json.loads(subprocess.check_output(["node","--input-type=module","-e",js],cwd=ROOT,text=True));m=c["model"]
    r=json.loads(solve_json(json.dumps(m)))["result"]
    assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
    bad=copy.deepcopy(m);bad["load_combinations"]["ULS"]["U_E"][c["Q"]]=1.2
    with pytest.raises(ValueError,match="strength source unity"):solve_json(json.dumps(bad))
    bad=copy.deepcopy(m);bad["load_combinations"]["SLS"]["S_E"][c["W"]]=1.2
    with pytest.raises(ValueError,match="service source unity"):solve_json(json.dumps(bad))
