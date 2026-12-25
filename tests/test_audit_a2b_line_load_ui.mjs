import {test} from "node:test";import assert from "node:assert/strict";import fs from "node:fs";
import {validateLineLoads,splitLineLoads,assertLineLoadEdit} from "../web/workbench-line-loads.mjs";
import {planMemberSplit} from "../web/workbench-canvas-geometry.mjs";
import {createWorkbenchStore} from "../web/workbench-store.mjs";
import {actualActionCases} from "../web/workbench-combination-register.mjs";
import {inspectRawWorkbench} from "../web/workbench-raw-contract.mjs";
const fixture=()=>JSON.parse(fs.readFileSync(new URL("./fixtures/shear-frame-cantilever.json",import.meta.url))).model;
function model(){const m=fixture();m.interface_loads=[];m.member_line_loads=[{id:"LL-1",member_id:"M",axes:"global",start_ratio:.25,end_ratio:.75,actions_by_case:{L:{start_kn_m:[0,-2,0],end_kn_m:[0,-6,0]}}}];return m}
test("explicit line validation and case registrar",()=>{
 const m=model();assert.deepEqual(actualActionCases(m),["L"]);assert.equal(validateLineLoads(m).length,1);assert.equal(inspectRawWorkbench(m).length,0);
 for(const corrupt of [l=>l.start_ratio=.75,l=>l.actions_by_case.L.start_kn_m[1]="-2",l=>l.axes="projected",l=>l.member_id="unknown",l=>l.actions_by_case={PCD_U:l.actions_by_case.L}]){
  const q=model();corrupt(q.member_line_loads[0]);assert.throws(()=>validateLineLoads(q));assert.ok(inspectRawWorkbench(q).length);
 }
});
test("exact split clips intervals and preserves signed intensity",()=>{
 const m=model();const p=planMemberSplit(m,{memberId:"M",mode:"midspan"});const ls=p.model.member_line_loads;assert.equal(ls.length,2);assert.equal(ls[0].start_ratio,.5);assert.equal(ls[0].end_ratio,1);assert.equal(ls[1].start_ratio,0);assert.equal(ls[1].end_ratio,.5);assert.equal(ls[0].actions_by_case.L.end_kn_m[1],-4);assert.equal(ls[1].actions_by_case.L.start_kn_m[1],-4);assert.notEqual(ls[0].id,ls[1].id);
 const store=createWorkbenchStore(m);store.applyCanonicalEdit(p.model,"canvas_member_split");assert.deepEqual(store.getModel().member_line_loads,ls);store.undo();assert.deepEqual(store.getModel().member_line_loads,m.member_line_loads);store.redo();assert.deepEqual(store.getModel().member_line_loads,ls);
});
test("unsupported geometry and silently discarded line records cannot commit",()=>{
 const m=model(),store=createWorkbenchStore(m);
 assert.throws(()=>store.updateMember("M",{rotation_deg:30}),/Loaded member geometry/);
 assert.throws(()=>store.deleteEntity("M"),/missing member|Line load/);
 const next=structuredClone(m);delete next.member_line_loads;assert.throws(()=>assertLineLoadEdit(m,next,"build_array"),/silently/);
 assert.deepEqual(store.getModel(),m);
 store.applyCanonicalEdit(next,"member_line_load_edit");assert.equal(store.getModel().member_line_loads,undefined);
});
