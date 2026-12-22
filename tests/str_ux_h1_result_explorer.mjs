import test from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {ACTION_STATIONS, nodeTranslation, solvedReactions, solvedStationActions,
        utilizationFor, workbenchResultBody} from "../web/workbench-results-explorer.mjs";

const run = process.env.STR_UX_H1_NATIVE_PYTHON || "python";
const data=JSON.parse(execFileSync(run,["-c",`
from pathlib import Path
from core.solve_api import solve_json
print(solve_json(Path("data/examples/T1_2Tier_Rack_BS5950.json").read_text()))
`],{encoding:"utf-8", maxBuffer:2_000_000,env:{...process.env,OPENBLAS_NUM_THREADS:"1"}}));
const r=workbenchResultBody(data);
const member="RACK1_S1__BEAM_T1",port="RACK1_S1__L0";
test("governing utilization is the design combo, not the diagram display metric",()=>{
  const check=r.steel_design.members[member], active=utilizationFor(r,member);
  assert.equal(active.combo,check["Gov. Combo"]);
  assert.equal(active.ur,check["Gov. UR"]);
  assert.equal(utilizationFor(r,"member_not_in_result").status,"NOT_REPORTED");
  assert.equal(utilizationFor({...r,steel_design:{status:"NOT_EVALUATED"}} , member).status,"NOT_EVALUATED");
});
test("actual signed sampled member values match exact native JSON, no envelope or inferred samples",()=>{
  const combos=Object.keys(r.members[member].combo_forces);
  assert.ok(combos.length>1);
  let signs=new Set();
  for(const combo of combos){
    const original=r.members[member].combo_forces[combo].signed_station_actions;
    const actual=solvedStationActions(r,member,combo);
    assert.equal(actual.length,5);
    assert.deepEqual(actual, original.map(s=>({x:s.x_m,values:ACTION_STATIONS.map(([k])=>s.local[k])})));
    actual.flatMap(s=>s.values).forEach(v=>signs.add(Math.sign(v)));
  }
  assert.ok(signs.has(-1)&&signs.has(1));
  assert.deepEqual(solvedStationActions(r,member,"not-a-combo"),[]);
});
test("reactions use named ULS/SLS, and node translations use actual global values",()=>{
  for(const group of ["ULS","SLS"]){
    for(const combo of Object.keys(r.combination_factors[group])){
      const exact=r.reactions[port][group+"_combos"][combo];
      assert.deepEqual(solvedReactions(r,port,combo,group),["Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm"].map(k=>exact[k]));
      const node="RACK1_S1__L1";
      assert.deepEqual(nodeTranslation(r,node,combo),r.node_displacements_all[combo][node].slice(0,3));
    }
  }
  assert.equal(solvedReactions(r,port,"S1","ULS"),null);
  assert.equal(nodeTranslation(r,"__proto__","S1"),null);
});
