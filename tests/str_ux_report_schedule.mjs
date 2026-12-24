import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { parseSectionCatalogue } from "../web/db-catalog.mjs";
import { PUBLISHED_SHA256_R01, validatePublishedSupplement } from "../web/published-supplement.mjs";
import {buildWorkbenchSchedules,workbenchScheduleCSV,createWorkbenchReportHTML,matchingWorkbenchResult} from "../web/workbench-report-schedule.mjs";
const read=(f)=>readFileSync(new URL("../data/"+f,import.meta.url),"utf8");
const sections=parseSectionCatalogue(read("bs_sections_catalog.csv"));
const base=sections.find(r=>r.name==="UC 203x203x46");
const fixtures=[
 "T1_2Tier_Rack_BS5950", "T2_Mixed_Sleeper_Corridor_EC3","T3_Equipment_Combined_Footing_Plate2D_EC3"
];
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-10,`${a} != ${b}`);
const model=(section=base.name)=>({schema:"steel-sections/workbench-v2",project_id:"Test <unsafe>",revision:1,grade:"S275",code_basis:"BS5950_BS8110_LEGACY",units:"kN-m-deg",axes:{X:"transverse",Y:"vertical",Z:"longitudinal"},load_combinations:null,
  joint_ports:[{id:"A",xyz_m:[0,0,0]},{id:"B",xyz_m:[1,0,0]},{id:"C",xyz_m:[3,0,0]}],
  members:[
    {id:"M1",role:"beam",physical_span_id:"SPAN1",section,ni_port:"A",nj_port:"B",xi_m:0,yi_m:0,zi_m:0,xj_m:1,yj_m:0,zj_m:0,provenance:{physical_span_m:3}},
    {id:"M2",role:"beam",physical_span_id:"SPAN1",section,ni_port:"B",nj_port:"C",xi_m:1,yi_m:0,zi_m:0,xj_m:3,yj_m:0,zj_m:0,provenance:{physical_span_m:3}}
  ],supports:[{id:"A support",port_id:"A",xyz_m:[0,0,0],restraint_6dof:Array(6).fill(true)}],custom_sections:[],
  interface_loads:[{id:"=UNTRUSTED()",target_type:"member",target_id:"M2",station_ratio:0,
    xyz_m:[1,0,0],eccentricity_xyz_m:[0,0.3,-0.2],action_reference:"interface",actions_by_case:{D:{FY:-12,FX:0},W:{MZ:2}}}]
});
test("three real fixtures: native-centreline length, section mass, loads and joint counts",()=>{
 const p=spawnSync(process.env.PYTHON||"python",["-c",`
import json,sys
from pathlib import Path
from core.bs_sections import BS_SECTIONS
from core.workbench_schema import ProjectModel
def row(name):
    case=ProjectModel.from_dict(json.loads((Path('data/examples')/(name+'.json')).read_text()))
    return {
      'length':sum(x.length_m for x in case.members),
      'mass':sum(BS_SECTIONS[x.section].mass_kg_m*x.length_m for x in case.members),
      'spans':len({x.physical_span_id or x.id for x in case.members}),
      'segments':len(case.members),
      'loads':sum(len(x.actions_by_case) for x in case.interface_loads),
      'joints':len(case.joint_ports),
    }
print(json.dumps({name:row(name) for name in sys.argv[1:]}))
`,...fixtures],{encoding:"utf8"});
 assert.equal(p.status,0,p.stderr);
 const reference=JSON.parse(p.stdout);
 for(const f of fixtures){
   const m=JSON.parse(read("examples/"+f+".json"));
   const before=JSON.stringify(m), s=buildWorkbenchSchedules(m,sections), r=reference[f];
   close(s.totals.knownLength,r.length);
   close(s.totals.knownMass,r.mass);
   assert.equal(s.totals.completeMass,true,f);
   assert.equal(s.totals.spans,r.spans);
   assert.equal(s.totals.segments,r.segments);
   assert.equal(s.loads.length,r.loads);
   assert.equal(s.joints.length,r.joints);
   assert.equal(JSON.stringify(m),before);
 }
});
test("split physical span: no repeated declared span length, preserve signed load station and absent component",()=>{
 const s=buildWorkbenchSchedules(model(),sections);
 assert.equal(s.physicalSpans[0].length,3);
 close(s.physicalSpans[0].mass,138.3);
 assert.deepEqual(s.physicalSpans[0].segments,["M1","M2"]);
 close(s.takeoff[0].knownMass,138.3);
 assert.equal(s.takeoff[0].spans,1);
 assert.equal(s.loads[0].station,0);
 assert.equal(s.loads[0].FX,0);
 assert.equal(s.loads[0].FY,-12);
 assert.equal(s.loads[0].FZ,null);
 assert.equal(s.loads[0].loadCase,"D");
 assert.deepEqual(s.joints[1].members,["M1 j","M2 i"]);
 const csv=workbenchScheduleCSV("loads",s);
 assert.match(csv,/"'\=UNTRUSTED\(\)"/);
 assert.match(csv,/"0","-12","Not supplied"/);
});
test("duplicate/overlapping/disconnected spans or unresolved geometry cannot inflate mass",()=>{
 for(const variant of ["overlap","disconnected","mismatch"]){
  const m=model();
  if(variant==="overlap"){
   m.members[1].ni_port="A";m.members[1].xi_m=0;
  }else if(variant==="disconnected"){
   m.joint_ports.push({id:"Q",xyz_m:[2,0,0]});
   m.members[1].ni_port="Q";m.members[1].xi_m=2;
  }else m.members[1].xj_m=5;
  const s=buildWorkbenchSchedules(m,sections);
  assert.equal(s.totals.excluded,1);
  assert.equal(s.physicalSpans[0].mass,null);
  assert.equal(s.totals.knownMass,0);
  assert.equal(s.totals.completeMass,false);
 }
});
test("locked, embedded unverified, unresolved browser-local and versioned published identities distinct",()=>{
 const s0=buildWorkbenchSchedules(model(),sections);assert.equal(s0.members[0].identity,"Locked catalogue");
 const custom=model("CUSTOM");
 custom.custom_sections=[{...base,name:"CUSTOM",mass_kg_m:100}];
 assert.equal(buildWorkbenchSchedules(custom,sections).totals.knownMass,300);
 custom.custom_sections=[];
 assert.equal(buildWorkbenchSchedules(custom,[...sections,{...base,name:"CUSTOM",custom:true}]).takeoff[0].mass,null);
 const supplement=validatePublishedSupplement(JSON.parse(read("published_supplement_r01.json")),sections);
 const rec=supplement[0], pub=model(rec.name), rows=[...sections,...supplement];
 assert.equal(buildWorkbenchSchedules(pub,rows).takeoff[0].mass,null);
 pub.metadata={published_section_bindings:{[rec.name]:PUBLISHED_SHA256_R01}};
 close(buildWorkbenchSchedules(pub,rows).takeoff[0].mass,3*rec.mass_kg_m);
 pub.metadata.published_section_bindings[rec.name]="wrong";
 assert.equal(buildWorkbenchSchedules(pub,rows).takeoff[0].mass,null);
});
test("report omits stale/unbound result and preserves exact signed governing actions when current",()=>{
 const m=model(),s=buildWorkbenchSchedules(m,sections);
 const payload={input_sha256:"input-HASH",hashes:{canonical_sha256:"input-HASH"},solver:{name:"Test",version:"1"},
 result:{analysis_status:"REVIEW",frame_analysis_status:"PASS",max_defl_mm:2,steel_design:{members:{M1:{"Gov. Combo":"UX","Gov. UR":0.8,Status:"REVIEW"}}},
  member_local_end_actions:{UX:{M1:[0,-17,2,0,-5,9,0,17,-2,0,5,-9]}},equilibrium_by_combo:{UX:{status:"PASS"}},
  reactions:{A:{ULS_combos:{UX:{Fy_kn:12}}}}}};
 const bound={model:structuredClone(m),payload};
 const html=createWorkbenchReportHTML(m,s,bound);
 assert.match(html,/input-HASH/);
 assert.match(html,/Concurrent|concurrent/);
 assert.match(html,/<td>-17<\/td>/);
 assert.match(html,/<td>UX<\/td>/);
 assert.match(html,/Test &lt;unsafe&gt;/);
 assert.match(html,/Not construction documentation/);
 assert.doesNotMatch(html,/Test <unsafe>/);
 const edited=structuredClone(m);
 edited.interface_loads[0].actions_by_case.D.FY=-13; // Same revision alone cannot establish freshness.
 assert.equal(matchingWorkbenchResult(edited,bound),null);
 for(const bad of [payload,{...bound,model:edited}]){
   const withheld=createWorkbenchReportHTML(m,s,bad);
   assert.match(withheld,/Results withheld/);
   assert.doesNotMatch(withheld,/input-HASH|<td>-17<\/td>/);
 }
});
