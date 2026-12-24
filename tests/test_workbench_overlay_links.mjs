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
