import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { resultReviewRows, resultCoverage, sourceSteelDetails, solvedStationActions, solvedReactions, utilizationFor } from "../web/workbench-results-explorer.mjs";
const refs=JSON.parse(fs.readFileSync(new URL("./fixtures/civil-ux06-source-reference.json",import.meta.url))).industrial;
for(const source of refs){
  test(source.file+" source-exact steel severity and governing combo",()=>{
    const model={members:source.members.map(x=>({id:x.member,section:x.section}))};
    const members=Object.fromEntries(source.members.map(x=>[x.member,{"Status":x.status,"Gov. UR":x.governing_UR,"Gov. Combo":x.governing_combo,"Gov. UR is lower bound":x.lower_bound}]));
    const result={steel_design:{status:source.steel_status,members},members:Object.fromEntries(source.members.map(x=>[x.member,{gov_combo:x.legacy_display_combo}]))};
    const rows=resultReviewRows(model,result);
    assert.equal(rows.length,source.members.length);
    for(const x of source.members){
      const row=rows.find(r=>r.id===x.member);
      assert.equal(row.combo,x.governing_combo);assert.equal(row.ur,x.governing_UR);assert.equal(row.status,x.status);
      if(x.governing_combo!==x.legacy_display_combo)assert.notEqual(row.combo,x.legacy_display_combo);
    }
    const failed=rows.filter(x=>x.category==="fail");assert.equal(failed.length,source.members.filter(x=>x.status==="FAIL"||x.governing_UR>1).length);
    const rank={fail:0,review:1,missing:2,pass:3};
    for(let i=1;i<rows.length;i++){assert.ok(rank[rows[i-1].category]<=rank[rows[i].category]);if(rows[i-1].category===rows[i].category)assert.ok(rows[i-1].ur>=rows[i].ur);}
  });
}
test("coverage distinguishes actual source frame/steel/component, deflection and equilibrium",()=>{
  for(const s of refs){
    const v=resultCoverage({analysis_status:s.overall_status,frame_analysis_status:s.frame_status,steel_design:{status:s.steel_status},component_design:{status:s.component_status},defl_ok:s.deflection.ok,equilibrium_by_combo:Object.fromEntries(Object.entries(s.equilibrium).map(([k,status])=>[k,{status}]))});
    assert.deepEqual([v.overall,v.frame,v.steel,v.component,v.deflection],[s.overall_status,s.frame_status,s.steel_status,s.component_status,s.deflection.ok?"PASS":"FAIL"]);
    assert.ok(v.equilibrium.every(x=>x.status==="PASS"&&x.force===null&&x.moment===null));
  }
});
test("missing coverage stays missing, lower bound status held, no case inference",()=>{
  const model={members:[{id:"A"},{id:"B"},{id:"C"}]};
  const result={steel_design:{status:"NOT_EVALUATED",members:{A:{Status:"FAIL","Gov. UR":0.99,"Gov. UR is lower bound":true},C:{Status:"PASS","Gov. UR":null}}},component_design:{connections:{S:{status:"NOT_EVALUATED",gov_ur:null,compression_screen:{ur:0.1}}},joint_connections:{checks:[{member_id:"A",end:"j",status:"REVIEW",cases:{U1:{ur:0.9}}}]}}};
  const rows=resultReviewRows(model,result);
  assert.equal(rows.find(x=>x.id==="A").category,"fail");assert.equal(rows.find(x=>x.id==="A").lowerBound,true);
  assert.equal(rows.find(x=>x.id==="B").status,"NOT_EVALUATED");assert.equal(rows.find(x=>x.id==="C").category,"missing");
  assert.equal(rows.find(x=>x.id==="S").ur,null);const j=rows.find(x=>x.id==="A / j");assert.equal(j.combo,null);assert.equal(j.ur,null);assert.equal(j.selectId,"A");assert.equal(j.selectEnd,"j");
  assert.equal(resultReviewRows(model,null).length,0);
  assert.equal(resultCoverage(null).overall,"NOT_REPORTED");
});
test("exact source terms available only, actual signed station and reactions retain null/missing",()=>{
 const r={steel_design:{members:{M:{"F_comp (kN)":2,"Mx (kN·m)":-3,"Gov. UR":0.4,"Local UR":0.2,"Pc_x (kN)":8,"Mcy (kNm)":null}}},members:{M:{combo_forces:{U:{signed_station_actions:[{x_m:0,local:{N_compression_kn:-1,Fy_kn:0}}]}}}},reactions:{P:{ULS_combos:{U:{Fx_kn:1,Fy_kn:-2,Fz_kn:3,Mx_knm:-4,My_knm:5,Mz_knm:-6}}}}};
 assert.deepEqual(sourceSteelDetails(r,"M"),[["F_comp (kN)",2],["Mx (kN·m)",-3],["Local UR",0.2],["Pc_x (kN)",8]]);
 assert.deepEqual(solvedStationActions(r,"M","U"),[{x:0,values:[-1,0,null,null,null,null]}]);assert.deepEqual(solvedStationActions(r,"M","S"),[]);
 assert.deepEqual(solvedReactions(r,"P","U","ULS"),[1,-2,3,-4,5,-6]);assert.equal(solvedReactions(r,"P","U","SLS"),null);
});
