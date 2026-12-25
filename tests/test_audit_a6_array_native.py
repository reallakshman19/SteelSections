"""Actual repo T1 mixed ties: native solver parity and signed new-bay equilibrium."""
import json,math,subprocess
from pathlib import Path
from core.solve_api import solve_json

def assert_close(a,b):
    if isinstance(a,(int,float)) and not isinstance(a,bool):assert math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8),(a,b)
    elif isinstance(a,dict):
        assert set(a)==set(b)
        for k in a:assert_close(a[k],b[k])
    elif isinstance(a,list):
        assert len(a)==len(b)
        for u,v in zip(a,b):assert_close(u,v)
    else:assert a==b

def test_real_t1_mixed_tie_rebuild_preserves_actual_signed_mechanics_and_foundations():
    script="""
    import fs from 'node:fs';import {stageArrayGeometry} from './web/workbench-geometry-preview.mjs';
    const m=JSON.parse(fs.readFileSync('data/examples/T1_2Tier_Rack_BS5950.json'));const t=m.members.find(x=>x.role==='tie'&&x.provenance.array_instance_id==='RACK1_S2');
    Object.assign(t,{section:'UB 254x146x31',rotation_deg:15,pinned:false,releases_i:Array(6).fill(false),releases_j:Array(6).fill(false),Le_x_m:8,Le_y_m:6,L_ltb_m:5});
    const base=m.array_defs[0],same=stageArrayGeometry(m,base,[0,4.5,10,14],{connect_ties:true}),more=stageArrayGeometry(m,base,[0,4.5,10,14,18],{connect_ties:true,tie_section:'UB 127x76x13',pinned_ties:false});
    if(same.blocked.length||more.blocked.length)throw Error('Preview unexpectedly held');
    console.log(JSON.stringify([m,same.model,more.model]));"""
    raw=json.loads(subprocess.check_output(["node","--input-type=module","-e",script],text=True,cwd=Path(__file__).resolve().parents[1]))
    m,same,more=raw
    rows=[json.loads(solve_json(json.dumps(x)))["result"] for x in raw]
    for r in rows:
        assert len(r["equilibrium_by_combo"])==4 and all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
    for key in ("reactions","member_local_end_actions","node_displacements_all","steel_design","component_design"):
        assert_close(rows[0][key],rows[1][key])
    assert more["foundations"]==same["foundations"]==m["foundations"]
    assert more["interface_loads"]==same["interface_loads"]==m["interface_loads"]
    assert len(more["members"])==46 and len(more["supports"])==10
