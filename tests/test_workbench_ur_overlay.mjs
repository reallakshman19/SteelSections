import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {urBin,memberHeatDatum,placeHeatLabels,UR_STYLES,heatTitle} from "../web/workbench-utilization-overlay.mjs";
test("fixed numerical bins including exact threshold and malformed values",()=>{
  const vals=[0,.249999,.25,.499999,.5,.749999,.75,.899999,.9,.999999,1,1.000001,9,null,NaN,Infinity,-.01,".2"];
  assert.deepEqual(vals.map(urBin),["u0","u0","u1","u1","u2","u2","u3","u3","u4","u4","u4","u5","u5",null,null,null,null,null]);
});
test("status is independent from numeric bin, hard failures and N/E never look like zero",()=>{
 const result={steel_design:{code_basis:"example",members:{
   pass:{Status:"PASS","Gov. UR":.1,"Gov. Combo":"real"},
   review:{Status:"REVIEW","Gov. UR":.1,"Gov. Combo":"real"},
   bound:{Status:"FAIL","Gov. UR":.99,"Gov. UR is lower bound":true},
   hard:{Status:"FAIL","Gov. UR":100,resistance_limit:{reason:"Exhausted"}},
   missing:{Status:"NOT_EVALUATED","Gov. UR":.1},
   wrong:{Status:"PASS","Gov. UR":null},
   just:{Status:"REVIEW","Gov. UR":1.000001},
 }}};
 assert.equal(memberHeatDatum(result,"pass").style,"u0");
 assert.equal(memberHeatDatum(result,"review").style,"u0-review");
 assert.equal(memberHeatDatum(result,"review").ratio,.1);
 assert.equal(memberHeatDatum(result,"bound").style,"hard");
 assert.match(memberHeatDatum(result,"bound").label,/FAIL ≥0.99/);
 assert.equal(memberHeatDatum(result,"hard").ratio,null);
 assert.equal(memberHeatDatum(result,"hard").label,"FAIL");
 assert.equal(memberHeatDatum(result,"missing").ratio,null);
 assert.equal(memberHeatDatum(result,"missing").style,"missing");
 assert.equal(memberHeatDatum(result,"wrong").label,"N/E");
 assert.equal(memberHeatDatum(result,"unknown").label,"N/E");
 assert.equal(memberHeatDatum(result,"just").style,"u5");
 assert.equal(memberHeatDatum(result,"just").label,"1.000001");
 assert.match(heatTitle(memberHeatDatum(result,"pass")),/real/);
 for(const id of Object.keys(result.steel_design.members))assert.ok(UR_STYLES[memberHeatDatum(result,id).style]);
});
const refs=JSON.parse(fs.readFileSync(new URL("./fixtures/civil-ux06-source-reference.json",import.meta.url))).industrial;
for(const reference of refs)test(reference.file+" actual source ratios match exact (governing not display combo)",()=>{
 const results={steel_design:{status:reference.steel_status,members:Object.fromEntries(reference.members.map(x=>[x.member,{Status:x.status,"Gov. UR":x.governing_UR,"Gov. Combo":x.governing_combo,"Gov. UR is lower bound":x.lower_bound}]))}};
 for(const row of reference.members){
  const d=memberHeatDatum(results,row.member);
  assert.equal(d.status,row.status);assert.equal(d.combo,row.governing_combo);
  if(["PASS","REVIEW","FAIL"].includes(row.status)&&row.governing_UR!==null)assert.equal(d.ratio,row.governing_UR);
  else assert.equal(d.ratio,null);
 }
});
test("deterministic collision layout bounded, selected/fail priority and outside hidden",()=>{
 const candidates=Array.from({length:1000},(_,i)=>({x:(i%20)*30+10,y:(Math.floor(i/20)%12)*28+15,datum:{id:"M"+i,ratio:i%10*.1,fail:i===999,label:String(i%10*.1)}}));
 candidates.push({x:-1,y:12,datum:{id:"hidden",ratio:10,fail:true,label:"10"}});
 const options={width:640,height:350,font:13,mode:"all",selectedIds:["M1"]};
 const r=placeHeatLabels(candidates,options),s=placeHeatLabels(candidates,options);
 assert.deepEqual(r,s);assert.ok(r.labels.length<=150);assert.equal(r.visible,1000);
 assert.equal(r.labels[0].datum.id,"M1");assert.ok(r.labels.some(x=>x.datum.id==="M999"));
 assert.ok(!r.labels.some(x=>x.datum.id==="hidden"));
 for(let i=0;i<r.labels.length;i++){
  const a=r.labels[i].rect;assert.ok(a.x>=0&&a.y>=0&&a.x+a.w<=640&&a.y+a.h<=350);
  for(let j=0;j<i;j++){const b=r.labels[j].rect;assert.ok(a.x>=b.x+b.w||b.x>=a.x+a.w||a.y>=b.y+b.h||b.y>=a.y+a.h);}
 }
 const p=placeHeatLabels(candidates,{...options,mode:"priority"});assert.ok(p.labels.length<=12);
 assert.equal(placeHeatLabels(candidates,{...options,mode:"off"}).labels.length,0);
});

import {heatScopes,scopedMemberHeatDatum,heatFilterMatches} from "../web/workbench-utilization-overlay.mjs";
test("named case does not reuse original envelope and explicit missing is N/E",()=>{
 const result={combination_factors:{ULS:{U1:{D:1},U2:{D:2},U3:{D:3}}},steel_design:{code_basis:"BS",members:{M:{
 Status:"FAIL","Gov. UR":1.2,"Gov. Combo":"U2",case_checks:{
 U1:{Status:"REVIEW","Gov. UR":.4,"Gov. Combo":"U1","Shear UR":.2,"Local UR":.4},
 U2:{Status:"FAIL","Gov. UR":1.2,"Gov. Combo":"U2","Shear UR":.1,"Local UR":1.2},
 U3:{Status:"REVIEW","Gov. UR":.8,"Gov. Combo":"U3","Shear UR":.7}
 }},N:{Status:"REVIEW","Gov. UR":.9,"Gov. Combo":"U1"}}}};
 const scopes=heatScopes(result);assert.deepEqual(scopes.combos,["U1","U2","U3"]);
 assert.deepEqual(scopes.metrics.map(x=>x[0]),["governing","shear","local"]);
 assert.equal(scopedMemberHeatDatum(result,"M",{combo:"U1"}).ratio,.4);
 assert.equal(scopedMemberHeatDatum(result,"M",{combo:"U2"}).ratio,1.2);
 assert.equal(scopedMemberHeatDatum(result,"M",{combo:"unknown"}).ratio,null);
 assert.equal(scopedMemberHeatDatum(result,"N",{combo:"U1"}).ratio,null);
 assert.equal(scopedMemberHeatDatum(result,"N",{metric:"shear"}).ratio,null);
 const shear=scopedMemberHeatDatum(result,"M",{metric:"shear"});assert.equal(shear.ratio,.7);assert.equal(shear.combo,"U3");assert.equal(shear.fail,true);
 assert.match(shear.label,/^! /);assert.match(shear.warning,/not necessarily this ratio/);
 const local=scopedMemberHeatDatum(result,"M",{metric:"local"});assert.equal(local.ratio,1.2);assert.equal(local.lowerBound,true);assert.match(local.label,/≥/);
 assert.equal(scopedMemberHeatDatum(result,"M",{combo:"U3",metric:"local"}).ratio,null);
 assert.equal(scopedMemberHeatDatum(result,"M",{combo:"U1",metric:"torsion"}).ratio,null);
 for(const f of ["fail","high","review","missing"])assert.equal(heatFilterMatches(shear,f),true);
 assert.equal(heatFilterMatches(scopedMemberHeatDatum(result,"M",{combo:"U1"}),"high"),false);
});
test("obstacle boxes prevent labels colliding with existing load text",()=>{
 const m=memberHeatDatum({steel_design:{members:{M:{Status:"REVIEW","Gov. UR":.4}}}},"M");
 const obstacle={x:102,y:70,w:45,h:32};const r=placeHeatLabels([{x:100,y:100,datum:m}],{width:300,height:200,font:13,mode:"all",obstacles:[obstacle]});
 assert.equal(r.labels.length,1);const b=r.labels[0].rect;
 assert.ok(b.x>=obstacle.x+obstacle.w||obstacle.x>=b.x+b.w||b.y>=obstacle.y+obstacle.h||obstacle.y>=b.y+b.h);
});

test("US H1 sampled source lower bound and D2 case scope are distinct",()=>{
 const h={steel_design:{code_basis:"AISC360_ASCE7_ACI318",members:{M:{"Status":"FAIL","Gov. UR":1.76,"Gov. UR is lower bound":true,code:"AISC 360-22 H1",case_checks:{U1:{"Status":"FAIL","Gov. UR":1.76,"Gov. UR is lower bound":true,"H1 Interaction UR":1.76,code:"AISC 360-22 H1",scope:"project-declared sampled screen"}}}}},combination_factors:{ULS:{U1:{}}}};
 const d=scopedMemberHeatDatum(h,"M",{metric:"h1"});assert.equal(d.ratio,1.76);assert.equal(d.lowerBound,true);assert.equal(d.status,"FAIL");assert.ok(d.label.startsWith("≥"));assert.equal(d.code,"AISC 360-22 H1");
 const t={steel_design:{code_basis:"AISC360_ASCE7_ACI318",members:{M:{"Status":"NOT_EVALUATED","Gov. UR":.2,case_checks:{U1:{"Status":"REVIEW","Gov. UR":.2,"D2 Tension UR":.2,code:"AISC 360-22 D2/D3"}}}}},combination_factors:{ULS:{U1:{},U2:{}}}};
 assert.equal(scopedMemberHeatDatum(t,"M").ratio,null);
 assert.equal(scopedMemberHeatDatum(t,"M",{metric:"d2",combo:"U1"}).ratio,.2);
 assert.equal(scopedMemberHeatDatum(t,"M",{metric:"d2",combo:"U2"}).ratio,null);
});

test("D2 independent from H1 in named case, shared failure retained",()=>{
 const result={steel_design:{code_basis:"AISC360_ASCE7_ACI318",members:{M:{Status:"FAIL","Gov. UR":160/135,"Gov. Combo":"ULS-T",case_checks:{"ULS-C":{Status:"REVIEW","Gov. UR":.045,"H1 Interaction UR":.045,"Gov. UR is lower bound":true},"ULS-T":{Status:"FAIL","Gov. UR":160/135,"D2 Tension UR":160/135,"H1 Interaction UR":.08,"Gov. UR is lower bound":true,metric_lower_bounds:{"D2 Tension UR":false,"H1 Interaction UR":true},method_checks:{D2:{code:"AISC D2"},H1:{code:"AISC H1"}},"Review warnings":"Reconcile tensile capacity"}}}}},combination_factors:{ULS:{"ULS-C":{},"ULS-T":{}}}};
 const d=scopedMemberHeatDatum(result,"M",{combo:"ULS-T",metric:"d2"});
 assert.equal(d.status,"FAIL");assert.equal(d.ratio,160/135);assert.equal(d.lowerBound,false);assert.equal(d.code,"AISC D2");
 const h=scopedMemberHeatDatum(result,"M",{combo:"ULS-T",metric:"h1"});
 assert.equal(h.status,"FAIL");assert.equal(h.ratio,.08);assert.equal(h.lowerBound,true);assert.equal(h.code,"AISC H1");assert.match(h.warning,/Reconcile tensile capacity/);
 const c=scopedMemberHeatDatum(result,"M",{combo:"ULS-C",metric:"h1"});
 assert.equal(c.status,"REVIEW");assert.equal(c.ratio,.045);assert.equal(c.lowerBound,true);
});

test("dynamic clause heat uses exact scoped receipt and retains independent failure",()=>{
 const result={steel_design:{code_basis:"AISC360_ASCE7_ACI318",members:{M:{Status:"FAIL","Gov. UR":1.185,"Gov. Combo":"T",case_checks:{C:{Status:"REVIEW"},T:{Status:"FAIL"}}}}},combination_factors:{ULS:{C:{},T:{}}}};
 const registry={schema:"steel-sections/clauses/1",input_sha256:"test",receipts:[
  {receipt_id:"net-t",check_id:"US.D2.RUPTURE",entity_kind:"members",entity_id:"M",combo_id:"T",status:"FAIL",evaluation:"EVALUATED",utilization:1.1851851147147952,ratio_kind:"SCOPED",code:"AISC 360-22",clause:"D2-2",mechanism_id:"MEMBER.TENSION.NET_RUPTURE"},
  {receipt_id:"gross-t",check_id:"US.D2.YIELD",entity_kind:"members",entity_id:"M",combo_id:"T",status:"REVIEW",evaluation:"EVALUATED",utilization:.161,ratio_kind:"SCOPED",code:"AISC 360-22",clause:"D2-1",mechanism_id:"MEMBER.TENSION.GROSS_YIELDING"}
 ]};
 const d=scopedMemberHeatDatum(result,"M",{combo:"T",metric:"clause:US.D2.RUPTURE",registry});
 assert.equal(d.ratio,registry.receipts[0].utilization);assert.equal(d.receiptId,"net-t");assert.equal(d.status,"FAIL");assert.equal(d.lowerBound,false);
 const g=scopedMemberHeatDatum(result,"M",{combo:"T",metric:"clause:US.D2.YIELD",registry});
 assert.equal(g.ratio,.161);assert.equal(g.status,"REVIEW");assert.equal(g.overallFailure,true);assert.equal(g.otherFailureReceiptId,"net-t");assert.equal(g.fail,false);
 const c=scopedMemberHeatDatum(result,"M",{combo:"C",metric:"clause:US.D2.RUPTURE",registry});
 assert.equal(c.status,"NOT_EVALUATED");assert.equal(c.ratio,null);
 const envelope=scopedMemberHeatDatum(result,"M",{metric:"clause:US.D2.RUPTURE",registry});
 assert.equal(envelope.lowerBound,true);
 const noRegistry=scopedMemberHeatDatum(result,"M",{combo:"T",metric:"clause:US.D2.RUPTURE"});
 assert.equal(noRegistry.ratio,null);assert.equal(noRegistry.status,"NOT_EVALUATED");assert.equal(noRegistry.overallFailure,true);
});

test("H1 heat menu family stable across reversed sample-branch receipts",()=>{
 const result={steel_design:{members:{M:{case_checks:{A:{Status:"REVIEW"},B:{Status:"REVIEW"}}}}},combination_factors:{ULS:{A:{},B:{}}}};
 const h=(id,combo,clause,ur)=>({receipt_id:id,entity_kind:"members",entity_id:"M",check_id:"US.H1",evaluation:"EVALUATED",combo_id:combo,clause,code:"AISC 360-22",mechanism_id:"MEMBER.INTERACTION",utilization:ur,status:"REVIEW",ratio_kind:"SAMPLED_LOWER_BOUND"});
 const def={check_id:"US.H1",clause:"H1",code:"AISC 360-22",mechanism_id:"MEMBER.INTERACTION"},a=h("a","A","H1-1a",.8),b=h("b","B","H1-1b",.3);
 for(const receipts of [[a,b],[b,a]]){
  const registry={schema:"steel-sections/clauses/1",definitions:[def],receipts};
  const option=heatScopes(result,registry).metrics.find(m=>m[0]==="clause:US.H1");
  assert.equal(option[1],"AISC 360-22 H1 · MEMBER.INTERACTION");
  const d=scopedMemberHeatDatum(result,"M",{combo:"A",metric:"clause:US.H1",registry});assert.equal(d.receiptId,"a");assert.match(d.scope,/H1-1a/);
 }
});

test("explicit H1.B ASD source case never leaks into selected LRFD heat",()=>{
 const lrfd={"Status":"REVIEW","Gov. UR":.929,"Gov. Combo":"U","Independent source check method":"LRFD"};
 const asd={"Status":"FAIL","Gov. UR":1.03,"Gov. Combo":"A","Independent source check method":"ASD"};
 const result={combination_factors:{ULS:{U:{ULT:1}},SLS:{A:{SERV:1},ORDINARY:{D:1}}},steel_design:{code_basis:"AISC360_ASCE7_ACI318",members:{M:{Status:"FAIL","Gov. UR":1.03,"Gov. Combo":"A",case_checks:{U:lrfd,A:asd}}}}};
 const registry={schema:"steel-sections/clauses/1",definitions:[{check_id:"US.H1B16",code:"AISC 360-16",clause:"H1"}],receipts:[
 {check_id:"US.H1B16",entity_kind:"members",entity_id:"M",combo_id:"U",receipt_id:"lrfd",evaluation:"EVALUATED",status:"REVIEW",utilization:.929,clause:"H1-1a"},
 {check_id:"US.H1B16",entity_kind:"members",entity_id:"M",combo_id:"A",receipt_id:"asd",evaluation:"EVALUATED",status:"FAIL",utilization:1.03,clause:"H1-1a"}
 ]};
 assert.deepEqual(heatScopes(result,registry).combos,["U","A"]);
 for(const [combo,ratio,status,rid] of [["U",.929,"REVIEW","lrfd"],["A",1.03,"FAIL","asd"]]){
  const exact=scopedMemberHeatDatum(result,"M",{combo,metric:"clause:US.H1B16",registry});
  assert.equal(exact.ratio,ratio);assert.equal(exact.status,status);assert.equal(exact.receiptId,rid);assert.equal(exact.combo,combo);
  const generic=scopedMemberHeatDatum(result,"M",{combo,metric:"governing",registry});
  assert.equal(generic.ratio,ratio);assert.equal(generic.status,status);assert.equal(generic.combo,combo);
 }
 assert.equal(scopedMemberHeatDatum(result,"M",{metric:"clause:US.H1B16",registry}).receiptId,"asd");
 assert.equal(scopedMemberHeatDatum(result,"M",{combo:"ORDINARY",metric:"clause:US.H1B16",registry}).ratio,null);
});
