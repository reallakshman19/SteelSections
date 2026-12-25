import test from "node:test";import assert from "node:assert/strict";import fs from "node:fs";import {execFileSync} from "node:child_process";
import {exactField,diagramGeometry,bernstein,polyValue,governingReceiptLinks} from "../web/member-diagram-fields.mjs";
test("actual native workbench fields generate cubic Bezier paths with exact endpoint and higher-degree source samples",()=>{
 const res=JSON.parse(execFileSync("python",["-c","from core.solve_api import solve_json;print(solve_json(open('tests/fixtures/audit-a1-mixed-span.json').read()))"],{encoding:"utf8",maxBuffer:8*1024*1024})).result;
 const sel=Object.keys(res.combination_factors.ULS)[0];const f=exactField(res,"ARM",sel,"f",4);assert.equal(f.status,"CONTINUOUS_LINEAR");
 const g=diagramGeometry(f);assert.ok(g.paths.every(p=>p.exactCubic&&p.d.includes(" C ")));
 const d=exactField(res,"ARM","S","d",1);assert.equal(d.status,"CONTINUOUS_LINEAR");assert.equal(d.segments[0].c.length,4);assert.ok(diagramGeometry(d).paths[0].exactCubic);
 const b=bernstein(d.segments[0].c,3);assert.ok(Math.abs(b[3]-polyValue(d.segments[0].c,1))<1e-8);
 const copy=structuredClone(res);copy.member_diagram_fields.members.ARM.S.segments[0].x1_m-=.1;assert.equal(exactField(copy,"ARM","S","d",1).status,"NOT_EVALUATED");
});
test("explicit discontinuity preserved, fifth-degree source displayed with samples, not fitted spline",()=>{
 const a={status:"CONTINUOUS_LINEAR",family:"f",L:2,label:"Vy",unit:"kN",segments:[{x0:0,x1:1,c:[-5,2]},{x0:1,x1:2,c:[4,-1]}]};
 const g=diagramGeometry(a);assert.equal(g.jumps.length,1);assert.equal(g.jumps[0].left,-3);assert.equal(g.jumps[0].right,4);
 const d={...a,family:"d",segments:[{x0:0,x1:2,c:[0,0,0,1,2,3]}]};assert.equal(diagramGeometry(d).paths[0].exactCubic,false);assert.equal(diagramGeometry(d).paths[0].d.split(" L ").length,49);
});
test("governing links require actual matching source identity, named case and reported ratio (including joint)",()=>{
 const r={steel_design:{members:{M:{"Gov. UR":1.3,"Gov. Combo":"U"}}},component_design:{joint_connections:{checks:[{member_id:"M",end:"j",status:"FAIL",cases:{U:{status:"FAIL",ur:1.4,clause_checks:{J2:{ur:1.4}}}}}]}}};
 const s=(id,kind,entity,combo,ur,check)=>({receipt_id:id,entity_kind:kind,entity_id:entity,combo_id:combo,utilization:ur,check_id:check,evaluation:"EVALUATED"});
 const registry={receipts:[s("correct","members","M","U",1.3,"H1"),s("wrong-case","members","M","X",1.3,"H1"),s("wrong-member","members","X","U",1.3,"H1"),s("joint","member_end",'["M","j"]',"U",1.4,"J2"),s("wrong-end","member_end",'["M","i"]',"U",1.4,"J2"),s("wrong-clause","member_end",'["M","j"]',"U",1.4,"J3")]};
 const out=governingReceiptLinks(r,registry,"M");assert.deepEqual(out.member.map(r=>r.receipt_id),["correct"]);assert.deepEqual(out.joints[0].matches.map(r=>r.receipt_id),["joint"]);
});
