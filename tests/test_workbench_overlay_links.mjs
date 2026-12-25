import {test} from "node:test";
import assert from "node:assert/strict";
import {memberOverlayLabels,resolveOverlayTarget,targetForControl,labelIdentity,labelCaption} from "../web/workbench-overlay-links.mjs";
const a={id:"M 1",section:"UB 254",role:"beam",rotation_deg:0}, b={...a,id:"M 2",rotation_deg:90};
const model={members:[a,b]};
test("exact typed entity and semantic field, not text/section match",()=>{
 const target=targetForControl(model,b.id,"edit-sec");
 assert.equal(resolveOverlayTarget(model,target).entity,b);
 assert.notEqual(labelIdentity(target),labelIdentity(targetForControl(model,a.id,"edit-sec")));
 assert.equal(memberOverlayLabels(model,b.id).length,3);
 assert.equal(labelCaption(resolveOverlayTarget(model,target)),"Section: UB 254");
 assert.equal(targetForControl(model,b.id,"edit-not-real"),null);
});
test("missing/ambiguous and stale target are unavailable; no fabricated default",()=>{
 const target={kind:"members",id:"M 1",field:"rotation_deg"};
 assert.equal(resolveOverlayTarget({members:[a,a]},target),null);
 assert.equal(resolveOverlayTarget({members:[b]},target),null);
 assert.equal(resolveOverlayTarget({members:[{...a,rotation_deg:null}]},target),null);
 assert.equal(resolveOverlayTarget(model,{...target,kind:"supports"}),null);
 assert.equal(resolveOverlayTarget(model,{...target,caseId:"F"}),null);
});
test("field preview is separate, canonical source unchanged, zero preserved",()=>{
 const target=targetForControl(model,a.id,"edit-rot"), before=JSON.stringify(model);
 const link=resolveOverlayTarget(model,target);
 assert.equal(labelCaption(link),"Rotation: 0°");
 assert.equal(labelCaption(link,"45"),"Rotation: 45° · draft");
 assert.equal(JSON.stringify(model),before);
 const changed={members:[{...a,rotation_deg:45},b]};
 assert.equal(labelCaption(resolveOverlayTarget(changed,target)),"Rotation: 45°");
});

import {modelOverlayLabels} from "../web/workbench-overlay-links.mjs";
import {patchWorkbenchEntity} from "../web/workbench-entity-inspector.mjs";
test("model labels preserve authoritative declared grade, coordinates, release and spring units",()=>{
 const m={grade:"S355",members:[{...a,xi_m:0,yi_m:0,zi_m:0,xj_m:3,yj_m:4,zj_m:0,releases_i:[false,false,false,false,true,false],releases_j:Array(6).fill(false)}],joint_ports:[{id:"P1",xyz_m:[0,1.23456789,-2]}],supports:[{id:"S",orientation:"floor_post",restraint_6dof:[true,false,true,false,false,false],spring_stiffness_6dof:{UY:2400},spring_directions:{UY:"-"}}]};
 const label=(kind,id,field)=>resolveOverlayTarget(m,{kind,id,field});
 assert.equal(label("members",a.id,"length_m").value,"5");
 assert.equal(label("members",a.id,"project_grade").route,"settings-box");
 assert.equal(label("members",a.id,"release_Ryi").value,true);
 assert.deepEqual(label("joint_ports","P1","xyz_m").value.split(", ").map(x=>Number(x)/1000),m.joint_ports[0].xyz_m);
 assert.equal(label("supports","S","restraint_UY").value,false);
 assert.match(labelCaption(label("supports","S","spring_UY")),/2400 kN\/m/);
 assert.equal(label("supports","S","spring_UX"),null);
 assert.equal(modelOverlayLabels(m,"supports","S").length,9);
 const before=JSON.stringify(m),next=patchWorkbenchEntity(m,"supports","S",{springs:{UY:"3000"}});
 assert.equal(next.supports[0].spring_stiffness_6dof.UY,3000);assert.equal(next.supports[0].spring_directions.UY,"-");
 assert.equal(JSON.stringify(m),before);
 assert.throws(()=>patchWorkbenchEntity(m,"supports","S",{springs:{UX:"3000"}}));
 assert.throws(()=>patchWorkbenchEntity(m,"supports","S",{springs:{UY:"0"}}));
 assert.throws(()=>patchWorkbenchEntity(m,"supports","S",{restraint:{1:true}}));
});

import {loadActionControl,loadSourceFields} from "../web/workbench-overlay-links.mjs";
import {basisFixture} from "./fixtures/wind_ws02_fixtures.mjs";
import {seismicFixture} from "./fixtures/seismic_ws03_fixtures.mjs";
test("exact case, signed component, load identity and station; zero vs absent",()=>{
 const row={id:"L1",label:"Same",target_type:"member",target_id:"M",station_ratio:.5,xyz_m:[1,0,0],action_reference:"target",actions_by_case:{'L "quoted"':{FX:-3,MY:0},"L quoted":{FX:5}}};
 const m={interface_loads:[row,{...row,id:"L2"}]};
 const controls=modelOverlayLabels(m,"interface_loads","L1");
 const link=controls.find(x=>x.target.caseId==='L "quoted"'&&x.target.component==="FX");
 assert.equal(link.value,-3);assert.equal(link.target.station,.5);
 assert.equal(link.field.control,loadActionControl('L "quoted"',"FX"));
 assert.equal(targetForControl(m,"L1",link.field.control,"interface_loads").caseId,'L "quoted"');
 assert.notEqual(labelIdentity(link.target),labelIdentity({...link.target,id:"L2"}));
 assert.equal(resolveOverlayTarget(m,{...link.target,station:.7}),null);
 assert.equal(resolveOverlayTarget(m,{...link.target,component:"FZ"}),null);
 assert.equal(controls.find(x=>x.target.component==="MY").value,0);
 assert.match(labelCaption(link,""),/Not supplied/);
 assert.equal(modelOverlayLabels({interface_loads:[row,row]},"interface_loads","L1").length,0);
});
test("generated wind and seismic source labels are read-only and stale-source-safe",()=>{
 const w=basisFixture().model,load=w.interface_loads[0];
 let links=modelOverlayLabels(w,"interface_loads",load.id);
 assert(links.every(x=>x.field.readOnly));
 assert.equal(links.find(x=>x.target.field==="source_pressure").value,1.25);
 const F=w.metadata.environmental_wind_receipts[0].members[0].total_force_kN[0];
 assert.equal(links.find(x=>x.target.field==="line_force_X").value,F/3);
 assert.throws(()=>patchWorkbenchEntity(w,"interface_loads",load.id,{actions:{ENVW_TEST:{FX:999}}}),/read only/);
 const bad=structuredClone(w);bad.interface_loads[0].actions_by_case.ENVW_TEST.FX+=1;
 assert(loadSourceFields(bad,bad.interface_loads[0]).some(f=>f.key==="source_hold"));
 assert(!loadSourceFields(bad,bad.interface_loads[0]).some(f=>f.key.startsWith("line_force_")));
 const s=seismicFixture().model,sl=s.interface_loads[0];
 links=modelOverlayLabels(s,"interface_loads",sl.id);
 assert(links.every(x=>x.field.readOnly));
 assert.equal(links.find(x=>x.target.field==="source_direction").value,"+X");
 assert.equal(links.find(x=>x.target.field==="source_acceleration").value,s.metadata.environmental_seismic_receipts[0].inputs.acceleration_m_s2);
});
import {compactLabelCaption} from "../web/workbench-overlay-links.mjs";
test("compact label keeps signed value and unit while complete label stays exact",()=>{
 const m={interface_loads:[{id:"L",label:"L",target_type:"member",target_id:"M",station_ratio:.5,actions_by_case:{"Very long user named case":{FX:-0.123456789123}}}]};
 const link=modelOverlayLabels(m,"interface_loads","L").find(l=>l.target.component==="FX");
 assert.match(compactLabelCaption(link),/-0\.123457 kN$/);
 assert.match(labelCaption(link),/-0\.123456789123 kN$/);
});
