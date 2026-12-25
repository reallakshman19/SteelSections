import json,subprocess,math
from pathlib import Path
from core.solve_api import solve_json

def test_created_pad_and_linked_sleeper_actual_native_coverage_and_reactions():
    script="""
    import fs from 'node:fs';import {stageIsolatedPads,stageLinkedGroundSleeper} from './web/workbench-site-detail.mjs';
    const m=JSON.parse(fs.readFileSync('tests/fixtures/shear-frame-cantilever.json')).model; const s=m.supports[0].id;
    const p=stageIsolatedPads(m,{supportIds:[s],input:{B_m:1.5,L_m:1.5,h_m:.4,pedestal_m:.4,pedestal_h_m:.4,overburden_m:0,soil_gamma_kn_m3:18,fcu_mpa:35,fy_mpa:460,cover_mm:50,q_allow_kpa:150,reference:'Native source witness'}}).model;
    const sl=stageLinkedGroundSleeper(m,{supportId:s,input:{length_m:2,width_m:.4,depth_m:.35,below_support_m:.175,axis:'X',fcu_mpa:35,fy_mpa:460,cover_mm:40,reference:'Native source witness'}}).model;
    console.log(JSON.stringify([m,p,sl]));"""
    models=json.loads(subprocess.check_output(["node","--input-type=module","-e",script],text=True,cwd=Path(__file__).resolve().parents[1]))
    results=[json.loads(solve_json(json.dumps(m)))["result"] for m in models]
    for r in results:
        assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
        assert r["reactions"]==results[0]["reactions"]
    pad=results[1]["component_design"]["foundations"][models[1]["foundations"][-1]["id"]]
    assert pad["status"]!="PASS"
    sleeper=results[2]["component_design"]["sleepers"][models[2]["sleepers"][-1]["id"]]
    assert sleeper["status"]=="NOT_EVALUATED" and "coupl" in str(sleeper).lower()
