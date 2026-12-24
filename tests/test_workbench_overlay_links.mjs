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
