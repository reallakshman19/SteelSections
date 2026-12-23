import test from "node:test";
import assert from "node:assert/strict";
import {evaluateLocalStrip,supportStripContext,stripForceKey,validStripForceKey} from "../web/support-local-strip.mjs";
import {evaluateSupportApplicability,sanitizeSupportApplicabilitySnapshot} from "../web/support-applicability.mjs";
const base={strip_width_mm:100,strip_lever_mm:50,strip_thickness_mm:10,strip_force_kn:-2,strip_allowable_mpa:100,source:"Synthetic explicit test allowable"};
test("manual signed rectangular strip agrees with elastic section modulus hand control",()=>{
 const r=evaluateLocalStrip(base);
 assert.equal(r.stress_mpa,60);assert.equal(r.signed_stress_mpa,-60);assert.equal(r.ur,.6);
 assert.equal(r.status,"MEETS_ENTERED_LIMIT");
 assert.equal(evaluateLocalStrip({...base,strip_force_kn:0}).stress_mpa,0);
 assert.equal(evaluateLocalStrip({...base,strip_thickness_mm:0}).status,"INVALID");
 assert.equal(evaluateLocalStrip({...base,source:""}).status,"CALCULATED");
 assert.equal(evaluateLocalStrip({...base,strip_allowable_mpa:0}).status,"INVALID");
});
test("mapped source and actual load win only when explicit; no fallback on missing/ambiguous identities",()=>{
 const key=stripForceKey("PL-1","D","FY"),m={interface_loads:[{id:"PL-1",target_type:"member",target_id:"M1",actions_by_case:{D:{FY:-2,FX:0}}}]};
 const rec={sections:{beam:"A"},ids:{members:["M1"],joint_ports:[]}},ctx=supportStripContext(m,rec,[{name:"A",T:.01,t:.005},{name:"B",T:.008,t:.006}]);
 const input={...base,thickness_role:"beam",thickness_property:"T",force_ref:key,strip_thickness_mm:99,strip_force_kn:99};
 let r=evaluateLocalStrip(input,ctx);assert.equal(r.stress_mpa,60);assert.equal(r.thickness_mm,10);assert.equal(r.force_kn,-2);
 const next=supportStripContext(m,{...rec,sections:{beam:"B"}},[{name:"A",T:.01,t:.005},{name:"B",T:.008,t:.006}]);
 r=evaluateLocalStrip(input,next);assert.equal(r.stress_mpa,93.75);assert.equal(r.thickness_mm,8);
 assert.equal(evaluateLocalStrip(input,{}).status,"NOT_EVALUATED");
 assert.equal(evaluateLocalStrip(input,{...ctx,forceOptions:[...ctx.forceOptions,...ctx.forceOptions]}).status,"NOT_EVALUATED");
 assert.equal(evaluateLocalStrip(input,{...ctx,forceOptions:[]}).status,"NOT_EVALUATED");
 assert.equal(validStripForceKey(key),true);assert.equal(validStripForceKey("bogus"),false);
});
test("candidate applicability keeps exact selector keys and reevaluates changed load/section",()=>{
 const key=stripForceKey("L","W","FZ");
 const snapshot=sanitizeSupportApplicabilitySnapshot({plate_strip:{...base,thickness_role:"beam",thickness_property:"T",force_ref:key,unknown:123}});
 assert.equal(snapshot.plate_strip.force_ref,key);assert.equal(snapshot.plate_strip.unknown,undefined);
 const shape={id:"TEST",hosts:[],members:[],parameters:[],sectionRoles:[{id:"beam"}]};
 const ctx={sectionByRole:{beam:{name:"A",T:.01}},forceOptions:[{key,value:4,label:"L W FZ",target:"M"}]};
 const r=evaluateSupportApplicability(shape,{},snapshot,ctx).checks.plate_strip;assert.equal(r.ur,1.2);assert.equal(r.status,"ABOVE_ENTERED_MAXIMUM");
});
