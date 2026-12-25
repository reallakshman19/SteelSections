import {test} from "node:test";import assert from "node:assert/strict";import fs from "node:fs";
import {declaredStiffnessBasis} from "../web/workbench-material-basis.mjs";
import {markStaleConnections} from "../web/workbench-connection-freshness.mjs";
import {createWorkbenchStore} from "../web/workbench-store.mjs";
import {jointCapacityContext} from "../web/workbench-joint-editor.mjs";
const ref=JSON.parse(fs.readFileSync(new URL("../data/material_stiffness_reference.json",import.meta.url))).references.EUROCODE_EN1993_EN1992;
test("code change retains existing E; reference is explicit user choice",()=>{
 const a={code:"EUROCODE_EN1993_EN1992",E:205000,previousCode:"BS5950_BS8110_LEGACY",previousE:205000,reference:ref};
 assert.equal(declaredStiffnessBasis(a).mode,"RETAINED_EXISTING");
 assert.throws(()=>declaredStiffnessBasis({...a,accepted:true}),/changed/);
 const b=declaredStiffnessBasis({...a,E:210000,accepted:true});
 assert.equal(b.mode,"ACCEPTED_REFERENCE");assert.equal(b.source,ref.source);
 assert.equal(declaredStiffnessBasis({...a,E:180000,reason:"reduced project stiffness"}).mode,"PROJECT_OVERRIDE");
});
test("grade or section change flags existing weld, not silent re-use; undo restores",()=>{
 const m=JSON.parse(fs.readFileSync(new URL("./fixtures/shear-frame-cantilever.json",import.meta.url))).model;
 const member=m.members[0],port=member.nj_port;
 m.design_opts.joint_connection_checks=[{member_id:member.id,end:"j",port_id:port,section:member.section,code_basis:m.code_basis,rotation_deg:member.rotation_deg,rotated_90:member.rotated_90,axis_xyz:[1,0,0],offset_nuv_mm:[0,0,0],plane:"x",type:"weld",segments_uv_mm:[[0,0,10,0]],reference:"test weld"}];
 const store=createWorkbenchStore(m);
 store.updateMember(member.id,{section:"UB 203x133x25"});
 const row=store.getModel().design_opts.joint_connection_checks[0];
 assert.equal(row.reconfirm_required,true);assert.deepEqual(row.segments_uv_mm,m.design_opts.joint_connection_checks[0].segments_uv_mm);
 store.undo();assert.equal(store.getModel().design_opts.joint_connection_checks[0].reconfirm_required,undefined);
 const next=structuredClone(m);next.grade="S355";assert.equal(markStaleConnections(m,next,"project_settings"),1);
 assert.equal(jointCapacityContext(next,port,next.members[0],"j").freshness,"RECONFIRM_REQUIRED");
});
