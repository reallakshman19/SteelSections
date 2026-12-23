import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {spawnSync} from "node:child_process";
import {test} from "node:test";
import {parseSectionCatalogue} from "../web/db-catalog.mjs";
import {PUBLISHED_SHA256_R01, validatePublishedSupplement} from "../web/published-supplement.mjs";
import {buildWorkbenchSchedules} from "../web/workbench-report-schedule.mjs";
import {generateGenericSupportShape,readGenericSupportShapes,validateGenericSupportShapes,GENERIC_SUPPORT_R01_SHA256} from "../web/generic-support-shapes.mjs";
const bytes=readFileSync(new URL("../data/generic_support_shapes_r01.json",import.meta.url));
const cat=await readGenericSupportShapes(async()=>new Response(bytes),"R01");
const sections=parseSectionCatalogue(readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8"));
const names={post:"UC 203x203x46",beam:"UB 254x146x31",brace:"EA 75x75x8"};
function args(shapeId,rest){
 const shape=cat.shapes.find(s=>s.id===shapeId);
 return {shapeId,params:Object.fromEntries(shape.parameters.map(p=>[p.id,p.id==="H_mm"?2400:p.id==="O_mm"?650:3000])),
   sections:Object.fromEntries(shape.sectionRoles.map(r=>[r.id,names[r.id]])),
   sectionRows:sections,restraint:"fixed",...rest};
}
const gen=(id,extra)=>generateGenericSupportShape(cat,args(id,extra));
const exp={
 POST:[2,1,1,2.4,"floor_post"],
 WALL_CANTILEVER:[2,1,1,3,"wall_bracket"],
 FLOOR_L:[3,2,1,5.4,"floor_post"],
 T_POST:[4,3,1,5.4,"floor_post"],
 GOALPOST:[4,3,2,7.8,"floor_post"],
 OVERHUNG_GOALPOST:[6,5,2,9.1,"floor_post"],
 OVERHEAD_L:[3,2,1,5.4,"overhead_hanger"],
 OVERHEAD_U:[4,3,2,7.8,"overhead_hanger"],
 BRACED_L:[5,5,1,5.4+Math.hypot(1.2,1.5),"floor_post"],
};
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-10,`${a} != ${b}`);

test("repository R01 bytes verified; missing or altered source unavailable",async()=>{
 const source=await readGenericSupportShapes(async url=>{
  assert.equal(url.pathname.split("/").at(-1),"generic_support_shapes_r01.json");
  return new Response(bytes);
 },"R01");
 assert.deepEqual(source,cat);
 assert.ok(Object.isFrozen(source.shapes[0].nodes[0]));
 assert.throws(()=>generateGenericSupportShape(JSON.parse(bytes),args("POST")),/verified repository/);
 await assert.rejects(readGenericSupportShapes(async()=>new Response(bytes.toString().replace("Floor post","Other post")),"R01"),/does not match R01/);
 await assert.rejects(readGenericSupportShapes(async()=>new Response(null,{status:404}),"R01"),/HTTP 404/);
});

test("nine public profiles produce connected exact XYZ with complete distinct ids and only explicit fixed hosts",()=>{
 assert.deepEqual(new Set(cat.shapes.map(x=>x.id)),new Set(Object.keys(exp)));
 for(const [shapeId,[pn,mn,sn,length,orientation]] of Object.entries(exp)){
  const {model,memberIds,portIds,supportIds}=gen(shapeId);
  assert.equal(portIds.length,pn);assert.equal(memberIds.length,mn);assert.equal(supportIds.length,sn);
  assert.ok(model.supports.every(s=>s.orientation===orientation&&s.restraint_6dof.every(Boolean)&&!Object.keys(s.baseplate).length));
  assert.ok(model.members.every(m=>m.provenance.catalogue_sha256===GENERIC_SUPPORT_R01_SHA256&&m.provenance.section_identity.reference));
  assert.deepEqual(model.interface_loads,[]);assert.deepEqual(model.foundations,[]);assert.deepEqual(model.sleepers,[]);
  assert.deepEqual(model.design_opts,{});
  const schedule=buildWorkbenchSchedules(model,sections);
  close(schedule.totals.knownLength,length);
  assert.equal(schedule.totals.completeMass,true);
 }
 assert.deepEqual(gen("OVERHEAD_U",{originMm:[1000,5000,20],direction:"Z-"}).model.joint_ports.map(p=>p.xyz_m),
    [[1,5,.02],[1,2.6,.02],[1,5,-2.98],[1,2.6,-2.98]]);
 const t=gen("T_POST",{restraint:"geometry-only"}).model;
 assert.deepEqual(t.supports,[]);
 assert.equal(t.members[1].physical_span_id,t.members[2].physical_span_id);
 assert.deepEqual(t.joint_ports.map(p=>p.xyz_m),[[0,0,0],[0,2.4,0],[-1.5,2.4,0],[1.5,2.4,0]]);
 const br=gen("BRACED_L").model;
 assert.equal(br.members.at(-1).pinned,true);
 assert.equal(buildWorkbenchSchedules(br,sections).totals.spans,3);
});

test("all generated fixed drafts import into the actual native contract",()=>{
 const states=Object.keys(exp).map(id=>gen(id).model);
 const r=spawnSync(process.env.PYTHON||"python",["-c",`
import json,sys
from core.workbench_schema import ProjectModel, validate_solve_ready
from core.workbench_validation import validate_contract
for raw in json.load(sys.stdin):
    model=ProjectModel.from_dict(raw)
    assert validate_contract(model)==[],validate_contract(model)
    outcome=validate_solve_ready(model)
    assert all(m.section in outcome['sections'] for m in model.members)
`],{input:JSON.stringify(states),encoding:"utf8"});
 assert.equal(r.status,0,r.stdout+r.stderr);
});

test("attachment only reuses declared exact host, preserves state and rejects ambiguous/unsupported targets",()=>{
 const base=gen("POST").model, before=JSON.stringify(base);
 const target=base.members[0].nj_port;
 const a=gen("WALL_CANTILEVER",{baseModel:base,originMm:[0,2400,0],hostPortIds:{wall:target},restraint:"geometry-only"});
 assert.equal(a.model.members.at(-1).ni_port,target);
 assert.equal(a.portIds.length,1);assert.deepEqual(a.linkedHostPortIds,[target]);assert.deepEqual(a.supportIds,[]);
 assert.equal(a.model.supports.length,1);
 assert.equal(JSON.stringify(base),before);
 assert.throws(()=>gen("WALL_CANTILEVER",{baseModel:base,originMm:[0,2400,0]}),/coincides/);
 assert.throws(()=>gen("WALL_CANTILEVER",{baseModel:base,originMm:[0,2300,0],hostPortIds:{wall:target}}),/exact port/);
 const altered=structuredClone(base);altered.joint_ports.find(p=>p.id===target).connection_kind="pinned";
 assert.throws(()=>gen("WALL_CANTILEVER",{baseModel:altered,originMm:[0,2400,0],hostPortIds:{wall:target}}),/released/);
 const repeated=gen("POST",{baseModel:base,originMm:[2000,0,0]});
 assert.equal(new Set(repeated.model.joint_ports.map(p=>p.id)).size,4);
});

test("invalid dimensions/roles fail before edits, explicit published and custom definitions retain source",()=>{
 for(const {H_mm} of [{H_mm:0},{H_mm:NaN},{H_mm:1e12},{H_mm:"2400"}])
  assert.throws(()=>gen("POST",{params:{H_mm}}),/Enter Height/);
 assert.throws(()=>gen("POST",{params:{H_mm:2400,L_mm:22}}),/selected shape/);
 assert.throws(()=>gen("POST",{restraint:undefined}),/explicitly/);
 assert.throws(()=>gen("POST",{sections:{post:"invented"}}),/unavailable/);
 const raw=JSON.parse(readFileSync(new URL("../data/published_supplement_r01.json",import.meta.url),"utf8"));
 const pub=validatePublishedSupplement(raw,sections)[0];
 assert.throws(()=>gen("POST",{sections:{post:pub.name}}),/published section/);
 const model=gen("POST",{sections:{post:pub.name},sectionRows:[...sections,pub]}).model;
 assert.equal(model.metadata.published_section_bindings[pub.name],PUBLISHED_SHA256_R01);
 const custom={...sections.find(r=>r.name===names.post),name:"Custom R01",source_line:"test specimen"};
 const q=gen("POST",{sections:{post:custom.name},customSections:[custom]}).model;
 assert.deepEqual(q.custom_sections,[custom]);
 assert.equal(q.members[0].provenance.section_identity.identity,"embedded_custom_unverified");
 const wrong=structuredClone(cat);wrong.shapes[0].nodes[1].y_H=0;
 assert.throws(()=>validateGenericSupportShapes(wrong),/Duplicate generic geometric/);
});

test("overhang O is explicit and independent from floor host span; beam stays one physical span",()=>{
 const a=gen("OVERHUNG_GOALPOST").model;
 assert.deepEqual(a.joint_ports.map(p=>p.xyz_m),[[0,0,0],[0,2.4,0],[3,0,0],[3,2.4,0],[-.65,2.4,0],[3.65,2.4,0]]);
 assert.deepEqual(a.supports.map(s=>s.xyz_m),[[0,0,0],[3,0,0]]);
 const beam=a.members.slice(2);
 assert.equal(new Set(beam.map(r=>r.physical_span_id)).size,1);
 assert.ok(beam.every(m=>m.provenance.physical_span_m===4.3));
 const schedule=buildWorkbenchSchedules(a,sections);
 const physical=schedule.physicalSpans.find(s=>s.id===beam[0].physical_span_id);
 close(physical.length,4.3);
 assert.deepEqual(physical.segments,beam.map(m=>m.id));
 close(schedule.totals.knownLength,9.1);
 close(physical.mass,4.3*sections.find(r=>r.name===names.beam).mass_kg_m);
 const changed=gen("OVERHUNG_GOALPOST",{params:{H_mm:2400,L_mm:3000,O_mm:1250}}).model;
 assert.deepEqual(changed.supports.map(s=>s.xyz_m),a.supports.map(s=>s.xyz_m));
 assert.deepEqual(changed.joint_ports.slice(4).map(p=>p.xyz_m),[[-1.25,2.4,0],[4.25,2.4,0]]);
 const turned=gen("OVERHUNG_GOALPOST",{direction:"Z-",originMm:[1000,2000,3000]}).model;
 assert.deepEqual(turned.joint_ports.slice(4).map(p=>p.xyz_m),[[1,4.4,3.65],[1,4.4,-.65]]);
 for(const O_mm of [undefined,0,-2,NaN,"650",1000001])assert.throws(
   ()=>gen("OVERHUNG_GOALPOST",{params:{H_mm:2400,L_mm:3000,O_mm}}),/Each beam overhang O/);
 const wrong=structuredClone(cat);
 wrong.shapes.find(s=>s.id==="POST").nodes[0].u_O=1;
 assert.throws(()=>validateGenericSupportShapes(wrong),/undefined dimension/);
 const excessive=structuredClone(cat);
 excessive.shapes.find(s=>s.id==="OVERHUNG_GOALPOST").nodes.at(-1).u_O=3;
 assert.throws(()=>validateGenericSupportShapes(excessive),/excessive coefficient/);
});
