import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {createWorkbenchStore,createEmptyWorkbench} from "../web/workbench-store.mjs";
import {planSectionReassignment,planBatchMemberReleases,memberPropertyOwner} from "../web/workbench-canvas-geometry.mjs";
import {attachmentHostOwner} from "../web/workbench-attachment.mjs";
import {jointEndOwnership} from "../web/workbench-joint-editor.mjs";
const fixture=()=>JSON.parse(fs.readFileSync(new URL("../data/examples/T1_2Tier_Rack_BS5950.json",import.meta.url)));
function branch(){
 const store=createWorkbenchStore(fixture());const old=store.getModel();
 const host=old.members[0],p=old.joint_ports.find(p=>p.id===host.nj_port);
 const tip=[p.xyz_m[0]+2,p.xyz_m[1],p.xyz_m[2]];
 const m=store.addMemberFromCoordsOrPorts(p.id,tip,{section:"UB 127x76x13",role:"beam",rotation_deg:0,explicitPortsOnly:true,source:"exact_canvas_authoring"});
 const d=structuredClone(store.getModel());d.member_line_loads=[{id:"AUDIT-LL",member_id:m.id,axes:"global",start_ratio:0,end_ratio:1,actions_by_case:{L:{start_kn_m:[0,-3,0],end_kn_m:[0,-3,0]}}}];
 return {model:d,id:m.id};
}
test("independent branch section and releases on array port without detaching or changing loads",()=>{
 const {model,id}=branch(),prior=structuredClone(model);
 assert.equal(memberPropertyOwner(model,id),null);assert.throws(()=>attachmentHostOwner(model,id),/unresolved station/);
 const selected=model.members.find(m=>m.id===id);assert.equal(jointEndOwnership(model,selected).editable,true);
 const plan=planSectionReassignment(model,{memberIds:[id],section:"UB 254x146x31",sections:[{name:"UB 254x146x31"}],instanceOverride:true});
 const pinned=planBatchMemberReleases(plan.model,{memberIds:[id],mode:"pin-both",instanceOverride:true}).model;
 const result=pinned.members.find(m=>m.id===id);assert.equal(result.section,"UB 254x146x31");assert.deepEqual(result.releases_i,[false,false,false,false,true,true]);assert.deepEqual(result.releases_j,result.releases_i);
 for(const key of ["array_instances","array_defs","joint_ports","supports","interface_loads","member_line_loads"])assert.deepEqual(pinned[key],model[key]);assert.deepEqual(model,prior);
 const corrupt=structuredClone(model);corrupt.members.find(m=>m.id===id).provenance.array_def_id="RACK1";assert.throws(()=>memberPropertyOwner(corrupt,id),/unresolved station/);
});
test("whole-project reset requires explicit confirmation, clears model atomically and undo is exact",()=>{
 const {model}=branch(),store=createWorkbenchStore(model);const before=structuredClone(store.getModel());
 assert.throws(()=>store.resetModel(),/confirmation/);assert.deepEqual(store.getModel(),before);
 // A spoofed ordinary canonical reason must not bypass the line-load guard.
 assert.throws(()=>store.applyCanonicalEdit(createEmptyWorkbench(),"new_blank_model"),/silently/);
 store.resetModel({confirmed:true});assert.equal(store.getModel().members.length,0);assert.equal(store.getModel().interface_loads.length,0);assert.equal(store.getModel().member_line_loads,undefined);assert.equal(store.getModel().array_instances.length,0);
 assert.equal(store.undo(),true);assert.deepEqual(store.getModel(),before);assert.equal(store.redo(),true);assert.equal(store.getModel().members.length,0);
});
