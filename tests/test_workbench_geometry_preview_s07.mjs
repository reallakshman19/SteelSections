import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {stageArrayGeometry,danglingReferences,geometryDiff} from "../web/workbench-geometry-preview.mjs";
import {createWorkbenchStore,createEmptyWorkbench,savedArrayTopologyId} from "../web/workbench-store.mjs";
import {captureAssembly,placeAssembly} from "../web/workbench-assembly-library.mjs";
const model=()=>JSON.parse(fs.readFileSync("data/examples/T1_2Tier_Rack_BS5950.json"));
const cfg=m=>{const d=m.array_defs[0],t=m.members.find(x=>x.role==="tie");return [{...d,template_id:savedArrayTopologyId(m,d)},{connect_ties:true,tie_section:t.section,pinned_ties:t.pinned}];};
const stage=(m,stations)=>{const [d,o]=cfg(m);return stageArrayGeometry(m,d,stations,o);};

test("array preview binds exact local and European section properties",()=>{
  const base=createEmptyWorkbench();
  const catalogue=JSON.parse(fs.readFileSync(new URL("../data/staad_european_authoring.json",import.meta.url),"utf8")).sections;
  const post=catalogue.find(row=>row.name==="STAAD European HE200A");
  const beam={...catalogue.find(row=>row.name==="STAAD European IPE180"),name:"Authored array beam",source:"USER_SUPPLIED_UNVERIFIED"};
  const result=stageArrayGeometry(base,{id:"SECTIONS",template_id:"floor_goalpost",plane:"XY",
    parameters:{post_section:post.name,beam_section:beam.name}},[0,3],{connect_ties:true,tie_section:beam.name,
      sectionCatalogue:[{...post,custom:true},{...beam,custom:true}]});
  assert.deepEqual(result.blocked,[]);
  assert.deepEqual(base.custom_sections,[]);
  assert.deepEqual(result.model.custom_sections.map(row=>row.name).sort(),[beam.name,post.name].sort());
  assert.equal(result.model.custom_sections.find(row=>row.name===post.name).root_radius_m,post.root_radius_m);
  assert.ok(result.model.members.some(member=>member.role==="tie"&&member.section===beam.name));
});
test("actual T1 unchanged settings preserve all IDs and detached station and original actions",()=>{
 const m=model(),before=JSON.stringify(m),r=stage(m,[0,4.5,10,14]);
 assert.equal(JSON.stringify(m),before);assert.deepEqual(r.blocked,[]);assert.deepEqual(r.diff.changes.members.added,[]);assert.deepEqual(r.diff.changes.members.removed,[]);
 assert.deepEqual(r.model.interface_loads,m.interface_loads);assert.deepEqual(r.model.foundations,m.foundations);
 assert.deepEqual(r.instances.filter(i=>i.detached).map(i=>i.id),["RACK1_S1"]);
 assert.equal(r.diff.lines.length,0);
});
test("actual T1 removal catches both existing dangling load and foundation support IDs with no source mutation",()=>{
 const m=model(),before=JSON.stringify(m),r=stage(m,[0,4.5,14]);
 const blocks=r.blocked.join("\n");
 for(const id of ["PL_RACK1_S3__BEAM_T1","PL_RACK1_S3__BEAM_T2","F_ISO_2_0","F_ISO_2_1"])assert.ok(blocks.includes(id),blocks);
 assert.equal(r.model.members.length,26);assert.equal(r.model.interface_loads.length,8);assert.equal(r.model.foundations.length,6);
 assert.ok(r.requiresReview);assert.equal(JSON.stringify(m),before);assert.equal(danglingReferences(r.model).length,4);
});
test("actual T1 add 18m exactly matches existing builder and one canonical undo/redo",()=>{
 const m=model(),before=JSON.stringify(m),r=stage(m,[0,4.5,10,14,18]),[d,o]=cfg(m),s=createWorkbenchStore(m);
 assert.deepEqual(r.blocked,[]);assert.equal(r.diff.changes.members.added.length,10);assert.equal(r.diff.changes.joint_ports.added.length,6);assert.equal(r.diff.changes.supports.added.length,2);
 const direct=createWorkbenchStore(m);direct.buildSectionArray(d,[0,4.5,10,14,18],o);
 assert.deepEqual(r.model,direct.getModel());assert.deepEqual(r.model.interface_loads,m.interface_loads);
 s.applyCanonicalEdit(r.model,"build_array");assert.deepEqual(s.getModel(),r.model);assert.equal(s.canUndo(),true);
 s.undo();assert.equal(JSON.stringify(s.getModel()),before);assert.equal(s.canUndo(),false);s.redo();assert.deepEqual(s.getModel(),r.model);
 for(const l of r.diff.lines)assert.ok(l.a.every(Number.isFinite)&&l.b.every(Number.isFinite)&&l.ni&&l.nj);
});
test("a loaded station dimension change is held when target datum would become inconsistent",()=>{
 const m=model(),[d,o]=cfg(m);d.parameters={...d.parameters,height_m:6.5};
 const r=stageArrayGeometry(m,d,[0,4.5,10,14],o);
 assert.ok(r.blocked.some(s=>s.includes("LOAD_DATUM_MISMATCH")||s.includes("load")),r.blocked);
 assert.equal(m.array_defs[0].parameters.height_m,5.5);
});
test("coincident independent ports are not joined; exact separate IDs and review warning",()=>{
 const m=createEmptyWorkbench(),d={id:"A",template_id:"floor_goalpost",plane:"XY",parameters:{height_m:2,width_m:2,tiers:1,post_section:"UC 152x152x30",beam_section:"UB 203x133x25"}};
 const a=stageArrayGeometry(m,d,[0],{connect_ties:false});assert.deepEqual(a.blocked,[]);
 const b=stageArrayGeometry(a.model,{...d,id:"B"},[0],{connect_ties:false});
 assert.equal(b.model.joint_ports.length,a.model.joint_ports.length*2);
 assert.ok(b.warnings.some(x=>x.includes("COINCIDENT_INDEPENDENT_PORTS")));
 assert.ok(b.requiresReview);
 for(const x of a.model.joint_ports)assert.ok(b.model.joint_ports.some(y=>y.id!==x.id&&JSON.stringify(y.xyz_m)===JSON.stringify(x.xyz_m)));
});
test("converted snapshot guard is preserved during pure stage",()=>{
 const m=createEmptyWorkbench();m.array_defs=[{id:"ADEF-01",template_id:"floor_goalpost",plane:"XY",parameters:{_source_kind:"parametric_snapshot"}}];
 assert.throws(()=>stageArrayGeometry(m,m.array_defs[0],[0],{}),/separate array with a new ID/);assert.equal(m.members.length,0);
});
test("array-owned detached provenance stays held; independent actual T2 gantry placement preserves signs/spans",()=>{
 const rack=model(),ids=rack.members.filter(r=>r.provenance?.array_instance_id==="RACK1_S1"&&r.role!=="tie").map(x=>x.id);
 assert.throws(()=>captureAssembly(rack,{name:"Owned",memberIds:ids,includeLoads:true,includeSupports:false}),/array-owned/);
 const m=JSON.parse(fs.readFileSync("data/examples/T2_Mixed_Sleeper_Corridor_EC3.json"));
 const a=captureAssembly(m,{name:"Actual independent gantry",memberIds:m.members.map(x=>x.id),includeLoads:true,includeSupports:false});
 const before=JSON.stringify(m),names=[...new Set(a.members.map(x=>x.section))],result=placeAssembly(m,a,{anchor:[30,0,0],repeat:2,step:[0,0,6],sections:names.map(name=>({name,section_type:name.split(" ")[0]})),includeLoads:true,includeSupports:false});
 const diff=geometryDiff(m,result.model);assert.equal(JSON.stringify(m),before);assert.equal(diff.changes.members.added.length,a.members.length*2);
 assert.equal(diff.changes.interface_loads.added.length,a.interface_loads.length*2);assert.ok(diff.lines.every(x=>x.change==="added"));
 const copyLoads=result.model.interface_loads.filter(x=>result.added.interface_loads.includes(x.id));assert.equal(copyLoads.length,a.interface_loads.length*2);
 for(const x of copyLoads)assert.ok(a.interface_loads.some(y=>JSON.stringify(y.actions_by_case)===JSON.stringify(x.actions_by_case)));
 assert.ok(diff.lines.every(x=>x.span&&x.ni&&x.nj));
});
test("existing configured member-end basis change cannot silently reuse physical detail",()=>{
 const d={id:"A",template_id:"floor_goalpost",plane:"XY",parameters:{height_m:2,width_m:2,tiers:1,post_section:"UC 152x152x30",beam_section:"UB 203x133x25"}};
 const first=stageArrayGeometry(createEmptyWorkbench(),d,[0],{connect_ties:false}).model;
 const beam=first.members.find(x=>x.role==="beam");
 first.design_opts.joint_connection_checks=[{member_id:beam.id,end:"i",port_id:beam.ni_port}];
 const second=stageArrayGeometry(first,{...d,parameters:{...d.parameters,height_m:3}},[0],{connect_ties:false});
 assert.deepEqual(second.blocked,[]);
 assert.ok(second.warnings.some(w=>w.includes("Existing connection basis changed")&&w.includes(beam.id)));
 assert.ok(second.requiresReview);
 const check=second.model.design_opts.joint_connection_checks[0];
 assert.equal(check.reconfirm_required,true);assert.match(check.reconfirm_reason,/Reconfirm/);
 const {reconfirm_required,reconfirm_reason,...retained}=check;
 assert.deepEqual(retained,first.design_opts.joint_connection_checks[0]);
});
