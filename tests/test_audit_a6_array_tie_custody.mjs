import test from "node:test";import assert from "node:assert/strict";import fs from "node:fs";import {stageArrayGeometry} from "../web/workbench-geometry-preview.mjs";import {createWorkbenchStore,existingTieBasis} from "../web/workbench-store.mjs";
const src=()=>JSON.parse(fs.readFileSync("data/examples/T1_2Tier_Rack_BS5950.json","utf8"));
function mixed(){const m=src(),t=m.members.find(r=>r.role==="tie"&&r.provenance.array_instance_id==="RACK1_S2");Object.assign(t,{section:"UB 254x146x31",rotation_deg:15,pinned:false,releases_i:[false,false,false,false,false,false],releases_j:[false,false,false,false,false,false],Le_x_m:8,Le_y_m:6,L_ltb_m:5});return m;}
const ties=m=>m.members.filter(x=>x.role==="tie");
test("actual T1 mixed sections and exact nonuniform mechanics survive unchanged rebuild",()=>{
 const m=mixed(),d=m.array_defs[0],before=JSON.stringify(m);
 const basis=existingTieBasis(ties(m));assert.deepEqual(basis.sections,["UB 203x133x25","UB 254x146x31"]);assert.equal(basis.section,null);assert.equal(basis.pinned,null);
 const a=stageArrayGeometry(m,d,[0,4.5,10,14],{connect_ties:true});assert.deepEqual(a.blocked,[]);
 for(const x of ties(m))assert.deepEqual(a.model.members.find(r=>r.id===x.id),x);
 assert.deepEqual(a.model.foundations,m.foundations);assert.deepEqual(a.model.interface_loads,m.interface_loads);assert.equal(JSON.stringify(m),before);
 assert.deepEqual(a.diff.changes.members.added,[]);assert.equal(a.diff.lines.length,0);
 for(const id of a.diff.changes.members.changed){const before=m.members.find(x=>x.id===id),after=a.model.members.find(x=>x.id===id);
  const {physical_span_m,...rest}=after.provenance;assert.equal(physical_span_m,Math.hypot(...["x","y","z"].map(k=>after[k+"j_m"]-after[k+"i_m"])));
  assert.deepEqual({...after,provenance:rest},before);
 }
});
test("explicit new bay policy does not silently average or overwrite mixed existing ties",()=>{
 const m=mixed(),d=m.array_defs[0],before=JSON.stringify(m),store=createWorkbenchStore(m);
 assert.throws(()=>store.buildSectionArray(d,[0,4.5,10,14,18],{connect_ties:true}),/requires an explicit section and conventional end policy/);
 assert.equal(JSON.stringify(store.getModel()),before);assert.equal(store.canUndo(),false);
 const stage=stageArrayGeometry(m,d,[0,4.5,10,14,18],{connect_ties:true,tie_section:"UB 127x76x13",pinned_ties:false});
 assert.deepEqual(stage.blocked,[]);const old=new Set(ties(m).map(t=>t.id));
 const created=ties(stage.model).filter(t=>!old.has(t.id));assert.equal(created.length,4);
 assert.ok(created.every(t=>t.section==="UB 127x76x13"&&!t.pinned&&t.releases_i.concat(t.releases_j).every(v=>v===false)));
 for(const t of ties(m))assert.deepEqual(stage.model.members.find(x=>x.id===t.id),t);
 assert.deepEqual(stage.model.interface_loads,m.interface_loads);assert.deepEqual(stage.model.foundations,m.foundations);
 store.applyCanonicalEdit(stage.model,"build_array");assert.ok(store.undo());assert.equal(JSON.stringify(store.getModel()),before);
 store.redo();assert.deepEqual(store.getModel(),stage.model);
});
test("mixed rebuild still holds removal of loaded station and associated foundations",()=>{
 const m=mixed(),d=m.array_defs[0];const r=stageArrayGeometry(m,d,[0,4.5,14],{connect_ties:true,tie_section:"UB 127x76x13",pinned_ties:false});
 assert.ok(r.blocked.join(" ").includes("PL_RACK1_S3__BEAM_T1"));assert.ok(r.blocked.join(" ").includes("F_ISO_2_0"));
});
test("explicit selected cross-station tie property overrides do not weaken attachment ownership",async()=>{
 const {planSectionReassignment,planBatchMemberRotation,planBatchMemberReleases}=await import("../web/workbench-canvas-geometry.mjs");
 const {attachmentHostOwner}=await import("../web/workbench-attachment.mjs");
 const m=mixed(),t=ties(m).find(t=>t.provenance.array_instance_id==="RACK1_S2"),old=JSON.stringify(m);
 assert.throws(()=>attachmentHostOwner(m,t.id),/Cross-station/);
 const sec={memberIds:[t.id],section:"UB 127x76x13",sections:[{name:"UB 127x76x13"}]};
 assert.throws(()=>planSectionReassignment(m,sec),/Cross-station/);
 const revised=planSectionReassignment(m,{...sec,instanceOverride:true}).model;
 const r=revised.members.find(x=>x.id===t.id);assert.equal(r.section,sec.section);assert.equal(r.rotation_deg,15);
 const owner=revised.array_instances.find(i=>i.id==="RACK1_S2");assert.equal(owner.override_ownership[t.id],"instance_override");assert.equal(owner.detached,false);
 const rotated=planBatchMemberRotation(revised,{memberIds:[t.id],deltaDeg:90,instanceOverride:true}).model;
 assert.equal(rotated.members.find(x=>x.id===t.id).rotation_deg,105);
 const pinned=planBatchMemberReleases(rotated,{memberIds:[t.id],mode:"pin-both",instanceOverride:true}).model;
 const p=pinned.members.find(x=>x.id===t.id);assert.equal(p.pinned,false);assert.deepEqual(p.releases_i.slice(4),[true,true]);assert.deepEqual(p.releases_j.slice(4),[true,true]);
 assert.throws(()=>attachmentHostOwner(pinned,t.id),/Cross-station/);assert.equal(JSON.stringify(m),old);
 const rebuild=stageArrayGeometry(pinned,m.array_defs[0],[0,4.5,10,14],{connect_ties:true});assert.deepEqual(rebuild.model.members.find(x=>x.id===t.id),p);
});
test("legacy axial-only tie pin conversion requires explicit action; new frame pins are not axial-only",async()=>{
 const {planBatchMemberReleases}=await import("../web/workbench-canvas-geometry.mjs");
 const m=src(),t=ties(m).find(t=>t.provenance.array_instance_id==="RACK1_S2");
 assert.throws(()=>planBatchMemberReleases(m,{memberIds:[t.id],mode:"pin-both",instanceOverride:true}),/legacy axial-only/i);
 const changed=planBatchMemberReleases(m,{memberIds:[t.id],mode:"pin-both",instanceOverride:true,convertLegacyPins:true}).model;
 assert.equal(changed.members.find(x=>x.id===t.id).pinned,false);assert.equal(t.pinned,true);
});
test("unequal tier elevations and explicit brace offset produce actual geometry; invalid entries not silently equalized",()=>{
 const m=createWorkbenchStore(),d={id:"A",template_id:"floor_goalpost",plane:"XY",parameters:{height_m:5.5,width_m:3.2,tiers:2,tier_heights_m:[3,5.5],post_section:"UC 203x203x46",beam_section:"UB 254x146x31",brace_section:"EA 75x75x8",brace_offset_m:.4,use_knee_brace:true}};
 m.buildSectionArray(d,[0,6],{connect_ties:true,tie_section:"UB 127x76x13"});
 const model=m.getModel(),p=id=>model.joint_ports.find(x=>x.id===id);
 assert.equal(p("A_S1__L1").xyz_m[1],3);assert.equal(p("A_S1__L2").xyz_m[1],5.5);
 assert.equal(p("A_S1__BLP1").xyz_m[1],2.6);assert.ok(model.members.filter(x=>x.role==="brace").every(x=>x.section==="EA 75x75x8"));
 const old=m.getModel();assert.throws(()=>m.buildSectionArray({...d,parameters:{...d.parameters,tier_heights_m:[3,3]}},[0,6],{}),/strictly increasing/);assert.equal(m.getModel(),old);
 assert.throws(()=>m.buildSectionArray({...d,parameters:{...d.parameters,brace_offset_m:2.9}},[0,6],{}),/Knee brace offset/);assert.equal(m.getModel(),old);
});
