import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {createHash} from "node:crypto";
import {parseSectionCatalogue} from "../web/db-catalog.mjs";
import {applyPhysicalStub} from "../web/workbench-physical-stub.mjs";
import {patchFoundationRebar,patchSleeperFaces} from "../web/workbench-site-detail.mjs";
import {planJointConnection} from "../web/workbench-joint-connection-plan.mjs";
import {parseNativeBatch,stageNativeBatch,assertNativeBatch} from "../web/workbench-reviewed-native-batch.mjs";
import {createWorkbenchStore} from "../web/workbench-store.mjs";

const examples=["T1_2Tier_Rack_BS5950","T2_Mixed_Sleeper_Corridor_EC3","T3_Equipment_Combined_Footing_Plate2D_EC3"];
const fixture=i=>JSON.parse(fs.readFileSync(new URL("../data/examples/"+examples[i]+".json",import.meta.url),"utf8"));
const csv=fs.readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8");
const sections=parseSectionCatalogue(csv),sections_sha256=createHash("sha256").update(csv.replace(/\r\n/g,"\n")).digest("hex");
const options={sections,loadBearingCatalog:async()=>sections_sha256,bearingContext:(model,port)=>({version:2,sections_sha256,port_id:port,code_basis:model.code_basis,members:model.members.filter(m=>m.ni_port===port||m.nj_port===port).map(m=>m.id)})};
const schedule=(m,ops)=>JSON.stringify({project:m.project_id,source:"Authored R8 native schedule test witness",operations:ops});
const stub=(m,i=0)=>{const eligible=m.members.filter(x=>x.section.startsWith("UB ")&&x.yi_m===x.yj_m&&!x.rotation_deg&&!x.rotated_90);return {
 family:"physical-stub",host_member_id:eligible[i%eligible.length].id,load_id:"R8-STUB-"+i,station_mm:500+i*150,face_mode:"top_flange_center",axis:"+Y",major_axis:"+X",height_mm:100+i*20,
 section:"UC 152x152x37",force_mode:"tip",exclude_self_weight:true,actions_by_case:{D:{FX:2+i,FY:-5-i,FZ:1,MX:.3,MY:-.4,MZ:.6}}};};
const ends=m=>m.members.flatMap(x=>["i","j"].filter(e=>!m.supports.some(s=>s.port_id===x["n"+e+"_port"])&&m.members.filter(w=>w.ni_port===x["n"+e+"_port"]||w.nj_port===x["n"+e+"_port"]).length>=2).map(e=>[x.id,e]));
const joint=(m,i=0)=>{const [member_id,end]=ends(m)[i];return {family:"joint-connection",member_id,end,type:"bolt",plane:"x",reference:"Actual R8 authored connection "+i,offset_nuv_mm:[50,-20,10],
 geometry_uv_mm:[[-80,-40],[80,-40],[-80,40],[80,40]],parameters:{shear_capacity_kn:100+i,tension_capacity_kn:100},plate_bounds_uv_mm:[-120,120,-80,80],plate_reference:"Actual R8 authored outline"};};
const rebar=(m,i=0)=>({family:"foundation-reinforcement",target_id:m.foundations[i].id,groups:{bottom:{bar_x_mm:16,spacing_x_mm:150+i*10,bar_z_mm:16,spacing_z_mm:150},top:{top_bar_x_mm:12,top_spacing_x_mm:180,top_bar_z_mm:12,top_spacing_z_mm:180},starter:{count:4,diameter_mm:16,cover_mm:40,link_mm:8}}});
const sleeper=m=>({family:"sleeper-reinforcement",target_id:m.sleepers.find(s=>s.sleeper_type==="pedestal_rc").id,faces:{bottom:{bar_mm:16,count:4,cover_mm:40},side_positive:{bar_mm:12,count:0,cover_mm:null}}});
const jointNative=async(m,o)=>planJointConnection(m,{memberId:o.member_id,end:o.end,type:o.type,plane:o.plane,reference:o.reference,offset:o.offset_nuv_mm,geometry:o.geometry_uv_mm,outlineValues:o.plate_bounds_uv_mm,plateReference:o.plate_reference,parameters:o.parameters,confirmed:true},options);
const native=async(m,o)=>{
 if(o.family==="joint-connection")return (await jointNative(m,o)).model;
 if(o.family==="physical-stub")return applyPhysicalStub(m,{hostId:o.host_member_id,stationMm:o.station_mm,faceMode:o.face_mode,axis:o.axis,majorAxis:o.major_axis,heightMm:o.height_mm,
   section:o.section,sections,loadId:o.load_id,actionsByCase:o.actions_by_case,selfWeightMode:"excluded"}).model;
 return o.family==="foundation-reinforcement"?patchFoundationRebar(m,o.target_id,o.groups):patchSleeperFaces(m,o.target_id,o.faces);
};
const guard=async(m,ops,pattern)=>{
 const before=JSON.stringify(m);await assert.rejects(stageNativeBatch(m,schedule(m,ops),options),pattern);assert.equal(JSON.stringify(m),before);
};
for(const [i,name] of examples.entries())test("Real "+name+" grouped native operations equal individual planners, one store transaction/undo/redo",async()=>{
 const m=fixture(i),ops=[stub(m),stub(m,1),joint(m),joint(m,1),rebar(m),rebar(m,1),...(i===1?[sleeper(m)]:[])],raw=schedule(m,ops),baseline=structuredClone(m);
 let expected=baseline;for(const o of ops)expected=await native(expected,o);
 const stage=await stageNativeBatch(m,raw,options);
 assert.deepEqual(stage.model,expected);assert.deepEqual(m,baseline);
 assert.equal(stage.changes.length,ops.length);
 const store=createWorkbenchStore(m),s=await stageNativeBatch(store.getModel(),raw,options);
 let commits=0;store.subscribe(()=>commits++);
 const reviewed=assertNativeBatch(s,{model:store.getModel(),raw,sections,canEdit:true,confirmed:true});
 store.applyCanonicalEdit(reviewed.model,"reviewed_native_batch",reviewed.options);
 const after=store.getModel();assert.equal(after.revision,(Number(m.revision)||1)+1);assert.equal(commits,1);
 assert.deepEqual({...after,revision:m.revision},expected);
 for(const k of ["members","supports","joint_ports","load_combinations"])assert.deepEqual(after[k],m[k]);
 store.undo();assert.deepEqual(store.getModel(),m);store.redo();assert.deepEqual(store.getModel(),after);
});

test("Native reviewed plan rejects mismatched project, duplicate JSON keys, missing source and unknown fields",()=>{
 const m=fixture(1),raw=schedule(m,[joint(m)]);
 assert.throws(()=>parseNativeBatch(raw.replace(m.project_id,"WRONG"),m),/exact project/);
 assert.throws(()=>parseNativeBatch(raw.replace('"operations":','"source":"Duplicate","operations":'),m),/Duplicate source field source/);
 assert.throws(()=>parseNativeBatch(raw.replace('"parameters":{','"parameters":{"shear_capacity_kn":30,'),m),/Duplicate source field shear_capacity_kn/);
 assert.throws(()=>parseNativeBatch(raw.replace('"source":"Authored R8 native schedule test witness"','"source":""'),m),/reference/);
 assert.throws(()=>parseNativeBatch(raw.replace('"operations":','"unit":"inch","operations":'),m),/unknown field unit/);
});
test("Invalid late operation never writes earlier reviewed rows; missing/mismatched exact targets",async()=>{
 const m=fixture(1);
 await guard(m,[stub(m),{...rebar(m),target_id:"MISSING"}],/Operation 2.*exact foundation/);
 await guard(m,[joint(m),{...stub(m),host_member_id:"MISSING"}],/Operation 2.*exact member/);
 await guard(m,[rebar(m),{...joint(m),member_id:"MISSING"}],/Operation 2.*exact member/);
});
test("Duplicate exact connection, reinforcement owner and equivalent-load ID are refused",async()=>{
 const m=fixture(1);
 await guard(m,[joint(m),{...joint(m),type:"weld"}],/Operation 2/);
 await guard(m,[rebar(m),rebar(m)],/Repeated exact reinforcement owner/);
 await guard(m,[stub(m),{...stub(m),station_mm:800}],/Repeated exact stub ID/);
 await guard(m,[{...stub(m),load_id:m.interface_loads[0].id}],/already exists/);
});
test("Stub units, signed axes, raw actions, station envelope and excluded self weight",async()=>{
 const m=fixture(1),o=stub(m);
 for(const [bad,err] of [[{station_mm:99999},/station/i],[{major_axis:o.axis},/perpendicular/],[{exclude_self_weight:false},/exclude/],
   [{actions_by_case:{D:{FY:"-5 kN"}}},/finite/],[{force_xyz_mm:[1,2,3]},/does not use XYZ/],[{face_mode:"explicit"},/Measured base/],
   [{actions_by_case:{D:{typo:-5}}},/unknown field/]])await guard(m,[{...o,...bad}],err);
 await guard(m,[{...o,load_id:"ENVW_FORGED"}],/wind|ENVW|receipt/i);
});
test("Joint code/plane/end and effective geometry validate with native domain checks",async()=>{
 const m=fixture(1),o=joint(m);
 for(const [bad,err] of [[{plane:"GLOBAL"},/face plane/],[{end:"left"},/member end/],[{geometry_uv_mm:[[-80,-40],[-80,-40]]},/Duplicate effective geometry/],
  [{geometry_uv_mm:[[1000,1000]]},/outside documented/],[{parameters:{shear_capacity_kn:0,tension_capacity_kn:120}},/positive/],
  [{type:"us_single_bearing_bolt",parameters:{diameter_mm:19.05}},/code profile/],[{offset_nuv_mm:[0,0,null]},/finite/]])await guard(m,[{...o,...bad}],err);
});
test("Foundation/sleeper groups retain omitted owners and fields; explicit clear distinct from partial group",async()=>{
 const m=fixture(1),o=rebar(m),a=await stageNativeBatch(m,schedule(m,[o]),options);
 const b=await stageNativeBatch(a.model,schedule(a.model,[{...o,groups:{top:{top_bar_x_mm:null,top_spacing_x_mm:null,top_bar_z_mm:null,top_spacing_z_mm:null}}},sleeper(m)]),options);
 const f=b.model.foundations[0];assert.equal(f.rebar_layout.bar_x_mm,16);assert.equal(f.rebar_layout.top_bar_x_mm,undefined);assert.equal(f.rebar_layout.starter_layout.count,4);
 assert.deepEqual(b.model.foundations[1],m.foundations[1]);
 assert.equal(b.model.sleepers.find(x=>x.id===sleeper(m).target_id).rebar_layout.faces.side_positive.count,0);
 await guard(m,[{...o,groups:{bottom:{bar_x_mm:16}}}],/missing explicit/);
 await guard(m,[{...o,groups:{bottom:{...o.groups.bottom,spacing_x_mm:10}}}],/fit/);
 await guard(m,[{...sleeper(m),target_id:"SL_PED_STL"}],/concrete sleeper/);
});
test("Exact review binds model, source text, direct edit state, catalogue and explicit confirmation",async()=>{
 const m=fixture(1),raw=schedule(m,[stub(m)]),s=await stageNativeBatch(m,raw,options),v={model:m,raw,sections,canEdit:true,confirmed:true};
 for(const bad of [{model:structuredClone(m)},{raw:raw+" "},{canEdit:false},{sections:[]},{confirmed:false}])
   assert.throws(()=>assertNativeBatch(s,{...v,...bad}),/changed|Confirm/);
 assert.equal(assertNativeBatch(s,v),s);
 await assert.rejects(stageNativeBatch(m,raw,{...options,isCurrent:()=>false}),/changed/);
});
test("Scoped connection reconfirmation clears only reviewed stale exact end, preserves untouched stale end",async()=>{
 const initial=fixture(1),o=joint(initial),p=joint(initial,1);
 const m=(await stageNativeBatch(initial,schedule(initial,[o,p]),options)).model;
 for(const x of m.design_opts.joint_connection_checks){x.reconfirm_required=true;x.reconfirm_reason="Previous geometry revision.";}
 const store=createWorkbenchStore(m),b=store.getModel(),raw=schedule(b,[{...o,reference:"Reviewed changed joint reference"}]),s=await stageNativeBatch(b,raw,options);
 store.applyCanonicalEdit(s.model,"reviewed_native_batch",s.options);
 const checks=store.getModel().design_opts.joint_connection_checks;
 assert.equal(checks.find(x=>x.member_id===o.member_id&&x.end===o.end).reconfirm_required,undefined);
 assert.equal(checks.find(x=>x.member_id===p.member_id&&x.end===p.end).reconfirm_required,true);
 store.undo();assert.deepEqual(store.getModel(),m);
 // Caller without reviewed-end proof may not clear a prior flag.
 const stripped=structuredClone(s.model);store.applyCanonicalEdit(stripped,"reviewed_native_batch");
 assert.equal(store.getModel().design_opts.joint_connection_checks.find(x=>x.member_id===o.member_id&&x.end===o.end).reconfirm_required,true);
 store.undo();
 // Geometry change still reflags even supplied exact review option.
 const changed=structuredClone(s.model);changed.grade="S355";
 store.applyCanonicalEdit(changed,"reviewed_native_batch",s.options);
 assert.equal(store.getModel().design_opts.joint_connection_checks.find(x=>x.member_id===o.member_id&&x.end===o.end).reconfirm_required,true);
});
test("Shared native joint planner retains explicit AISC and bearing connection context paths",async()=>{
 const m=fixture(1),o=joint(m);
 const draft={memberId:o.member_id,end:o.end,type:o.type,plane:o.plane,reference:o.reference,offset:o.offset_nuv_mm,geometry:o.geometry_uv_mm,outlineValues:o.plate_bounds_uv_mm,plateReference:o.plate_reference,parameters:o.parameters,confirmed:true,bearing:"PlyA,120,,120,120"};
 const r=await planJointConnection(m,draft,options);
 assert.equal(r.spec.bearing_parts[0].u_neg,null);assert.equal(r.spec.bearing_context.sections_sha256,sections_sha256);
 await assert.rejects(planJointConnection(m,{...draft,confirmed:false},options),/confirm/);
 await assert.rejects(planJointConnection(m,{...draft,bearing:"PlyA,100,120,,100\nPlyA,100,120,,100"},options),/distinct/);
 await assert.rejects(planJointConnection(m,draft,{...options,loadBearingCatalog:async()=>{throw Error("source unavailable")}}),/source unavailable/);
 // Profile branch test only (not an AISC resistance benchmark).
 const us={...m,code_basis:"AISC360_ASCE7_ACI318"};
 const out=await planJointConnection(us,{...draft,type:"us_single_bearing_bolt",geometry:[[0,0]],parameters:{diameter_mm:19.05},bearing:""},options);
 assert.equal(out.spec.sole_concentric_path,true);assert.equal(out.spec.group,"120");assert.equal(out.spec.threads,"N");assert.equal(out.spec.shear_planes,1);
 assert.equal(out.spec.connection_context.sections_sha256,sections_sha256);
});
