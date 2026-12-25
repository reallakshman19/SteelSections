"""Exact five source fixtures and source history must stay separate from a project."""
import hashlib,json,math
from pathlib import Path
import pytest
from core.bentley_benchmark_register import catalogue, model_download, linked_groups
from core.clause_registry import benchmark_groups
from core.solve_api import solve_json
from core.workbench_shear_frame import solve_shear_frame
from core.staad_export import export_staad
import test_us_w_compression as w22
import test_us_w_compression_2016 as w16
import test_us_f2_ltb_2016 as f2
import test_us_h1b16 as h1
from b5_public_benchmark import public_b5_model

KIP=4.4482216152605
KIPFT=KIP*.3048
DATA=Path(__file__).resolve().parents[1]/"data"
def public_models():
    m2=w22.raw();w22.binding(m2)
    m3=w16.raw();w16.bind(m3)
    m4=f2.raw();f2.bind(m4)
    return [public_b5_model(),m2,m3,m4,h1.bound()]

def assert_source_result(case_id,o,eb=None):
    r=o["result"]
    if case_id=="B5-01":
        assert r["frame_analysis_status"]=="FAIL"
        assert r["steel_design"]["status"]=="FAIL"
        assert all(v["status"]=="FAIL" for v in r["equilibrium_by_combo"].values())
        assert r["equilibrium_by_combo"]["B5-01"]["moment_norm_knm"]==pytest.approx(.0013489474973220617,rel=1e-7)
        assert r["deflection_peak"]["coverage"]=="DISCRETE_MESH_REVIEW"
        if eb is not None:
            assert eb["status"]=="REVIEW_ONLY" and eb["equilibrium"]["status"]=="PASS"
            assert eb["node_displacements_m_rad"]["P2"][0]==pytest.approx(1.14538*.0254,rel=.01)
            assert eb["support_reactions_kn_knm"]["SUP1"][2]==pytest.approx(61.36*KIP*.0254,rel=.005)
        return
    assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
    if case_id=="B5-02":
        a=r["steel_design"]["members"]["M"]["additional_member_case_checks"]["G2-ULS"]["WCOMP"]
        c=a["check"];assert a["Status"]=="REVIEW" and c["material_status"]=="FY_ONLY_GRADE_UNVERIFIED"
        assert c["available_kn"]/KIP==pytest.approx(262.034511775,rel=1e-9)
        assert c["ur"]==pytest.approx(.0572443679,rel=1e-6)
        assert [z["class"] for z in c["classification"].values()]==["SLENDER","NONSLENDER","NONCOMPACT","COMPACT"]
        assert r["steel_design"]["status"]=="NOT_EVALUATED"
    elif case_id=="B5-03":
        a=r["steel_design"]["members"]["M"]["additional_member_case_checks"]["B503-LRFD"]["WCOMP16"]
        c=a["check"];assert a["Status"]=="FAIL" and r["frame_analysis_status"]=="FAIL" and r["steel_design"]["status"]=="FAIL"
        assert c["governing_mode"]=="TORSIONAL_Z" and c["ur"]==pytest.approx(1.003570127058257,rel=1e-9)
        for k,v in [("FLEXURAL_X",927.45280132633),("FLEXURAL_Y",1002.63416933644),("TORSIONAL_Z",837.011761661613)]:
            assert c["modes"][k]["lrfd_kn"]/KIP==pytest.approx(v,rel=1e-9)
        assert r["elastic_stability"]["alpha_cr"]==pytest.approx(.9522355457376243,rel=1e-8)
    elif case_id=="B5-04":
        a=r["steel_design"]["members"]["M"]["additional_member_case_checks"]["B504-LRFD"]["F2LTB16"]
        c=a["check"];assert a["Status"]=="REVIEW" and r["steel_design"]["status"]=="NOT_EVALUATED"
        assert c["cb"]==pytest.approx(1.0135135135135136,rel=1e-9)
        assert c["available_knm"]/KIPFT==pytest.approx(306.4712871748567,rel=1e-9)
        assert c["declared_cb_comparison"]["lrfd"]["available_knm"]/KIPFT==pytest.approx(305.40885337931724,rel=1e-9)
        assert c["declared_cb_comparison"]["asd_available_knm"]/KIPFT==pytest.approx(203.19950324638538,rel=1e-9)
        assert len(r["member_line_loads"])==2
    elif case_id=="B5-05":
        h1.check_reference(r)
    else:raise AssertionError(case_id)
    linked=[g for g in o["clause_registry"]["benchmark_groups"] if g["group_id"]=="bentley-"+case_id.lower()]
    assert len(linked)==1 and linked[0]["validation_status"]=="HISTORICAL_PUBLIC_COMPARISON_NOT_CURRENT_RUN"

def test_register_identity_scope_and_source_models():
    rows=catalogue()["cases"]
    assert [r["id"] for r in rows]==[f"B5-{i:02d}" for i in range(1,6)]
    assert [r["historical_scoped_status"] for r in rows]==["REVIEW_ONLY","REVIEW","FAIL","REVIEW","REVIEW"]
    for c,model in zip(rows,public_models(),strict=True):
        exact=model_download(c["id"])
        assert hashlib.sha256(exact["model_json"].encode()).hexdigest()==c["model_sha256"]
        assert json.loads(exact["model_json"])==model
        assert model["project_id"].startswith("PUBLIC")
        assert c["licensed_staad"]=="NOT_RUN"
        assert all(len(c["historical_evidence"][k])==64 for k in ("historical_input_sha256","historical_result_file_sha256","historical_browser_receipt_sha256"))
    assert [r["linked_check_ids"] for r in linked_groups()]==[["US.WCOMP"],["US.WCOMP16"],["US.F2LTB16"],["US.H1B16"]]
    assert not benchmark_groups("UK_LEGACY") and not benchmark_groups("EUROCODE")
    with pytest.raises(ValueError):model_download("../B5-02")

@pytest.mark.parametrize("case_id",[f"B5-{i:02d}" for i in range(1,6)])
def test_all_source_model_downloads_solve_and_staad_export(case_id):
    raw=json.loads(model_download(case_id)["model_json"])
    o=json.loads(solve_json(json.dumps(raw)))
    eb=solve_shear_frame(raw,{"method":"corotational_eb","combination":"B5-01","subdivisions":16,"shear_areas":{},"use_aisc_gross_web":False}) if case_id=="B5-01" else None
    assert_source_result(case_id,o,eb)
    opt={"precision":"engineering"}
    if case_id=="B5-01":
        with pytest.raises(ValueError,match="Linear snapshot"):export_staad(raw,opt)
        opt["source_method"]="linear_snapshot"
    export=export_staad(raw,opt)
    assert export["mapping"]["external_validation"]=="STAAD_PRO_NOT_RUN"
    assert hashlib.sha256(export["std_text"].encode("ascii")).hexdigest()==export["mapping"]["std_sha256"]
    assert max(map(len,export["std_text"].splitlines()))<=79
    assert "PERFORM ANALYSIS" in export["std_text"]
    if case_id=="B5-01":assert "LINEAR_SNAPSHOT" in str(export["mapping"])
    if case_id=="B5-04":assert "UNI GY" in export["std_text"]

def test_b504_loaded_uxmlz_native_resolve():
    """Actual loaded source, not a geometry-only or synthetic receipt."""
    import subprocess
    root=DATA.parent
    model=json.loads(model_download("B5-04")["model_json"])
    original=json.loads(solve_json(json.dumps(model)))
    script="""
import fs from 'node:fs';
import {runExchangeTask} from './web/uxml/workbench-exchange-worker.mjs';
import {buildCurrentHandover} from './web/uxml/uxml-handover.mjs';
import {canonicalWorkbenchJSON} from './web/workbench-report-schedule.mjs';
const {model,payload}=JSON.parse(fs.readFileSync(0,'utf8'));
const a=await runExchangeTask({kind:'export',model,sections:[],bound:{model,payload}});
const p=await buildCurrentHandover({modelXml:a.xml,nativeXml:a.nativeXml,ga:a.ga});
const r=await runExchangeTask({kind:'restore',file:new Blob([p.bytes])});
if(r.state!=='EXACT_INPUT_RESTORED'||!r.localSolveRequired||canonicalWorkbenchJSON(model)!==canonicalWorkbenchJSON(r.model))throw Error('Loaded fixture custody failed');
console.log(JSON.stringify({model:r.model,state:r.state,historical:r.historicalResult,required:r.localSolveRequired,entryCount:r.packageManifest.entries.length}));
"""
    receipt=json.loads(subprocess.check_output(["node","--input-type=module","-e",script],input=json.dumps({"model":model,"payload":original}),cwd=root,text=True))
    assert receipt["required"] and receipt["historical"]=="CURRENT_SOURCE_BOUND"
    assert receipt["model"]["member_line_loads"]==model["member_line_loads"]
    new=json.loads(solve_json(json.dumps(receipt["model"])))
    assert new["input_sha256"]==original["input_sha256"]
    assert_source_result("B5-04",new)
    r=new["result"]
    for port in ("A","B"):
        assert r["reactions"][port]["ULS_combos"]["B504-LRFD"]["Fy_kn"]==pytest.approx(135.448348184681,rel=1e-7)
    assert r["reactions"]==original["result"]["reactions"]
