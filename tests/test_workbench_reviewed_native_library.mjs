import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {createHash} from "node:crypto";
import {parseSectionCatalogue} from "../web/db-catalog.mjs";
import {stageNativeBatch,assertNativeBatch} from "../web/workbench-reviewed-native-plan.mjs";
import {makeSavedNativeBatch,validateSavedNativeBatch,writeSavedNativeBatch,readSavedNativeBatch,deleteSavedNativeBatch,nativeBatchRecordKey,savedNativeBatchNames,previewSavedNativeBatch,nativeRecordOrigin} from "../web/workbench-reviewed-native-library.mjs";
import {canonicalRecordJSON,modelRecordDigest,recordDigest} from "../web/workbench-source-record-core.mjs";
import {readNativeBatchPortable,writeNativeBatchPortable,encodeNativePortableArtifact} from "../web/workbench-native-batch-portable.mjs";
import {createWorkbenchStore} from "../web/workbench-store.mjs";

const examples=["T1_2Tier_Rack_BS5950","T2_Mixed_Sleeper_Corridor_EC3","T3_Equipment_Combined_Footing_Plate2D_EC3"];
const fixture=i=>JSON.parse(fs.readFileSync(new URL("../data/examples/"+examples[i]+".json",import.meta.url),"utf8"));
const csv=fs.readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8");
const sections=parseSectionCatalogue(csv),sections_sha256=createHash("sha256").update(csv.replace(/\r\n/g,"\n")).digest("hex");
const options={sections,loadBearingCatalog:async()=>sections_sha256,bearingContext:(model,port)=>({version:2,sections_sha256,port_id:port,code_basis:model.code_basis,members:model.members.filter(m=>m.ni_port===port||m.nj_port===port).map(m=>m.id)})};
const source="R9 exact authored repeat schedule witness";
const schedule=(m,ops,ref=source)=>JSON.stringify({project:m.project_id,source:ref,operations:ops},null,2);
const beam=m=>m.members.find(x=>/^U[BC] /.test(x.section)&&x.yi_m===x.yj_m&&!x.rotation_deg&&!x.rotated_90);
const stubs=m=>[0,1].map(i=>({family:"physical-stub",host_member_id:beam(m).id,load_id:"R9-EXACT-STUB-"+i,
  station_mm:500+150*i,face_mode:"top_flange_center",axis:"+Y",major_axis:"+X",height_mm:100+25*i,
  section:"UC 152x152x37",force_mode:"tip",exclude_self_weight:true,actions_by_case:{D:{FX:2+i,FY:-5-i,FZ:1,MX:.3,MY:-.4,MZ:.6}}}));
const joints=m=>m.members.flatMap(x=>["i","j"].filter(e=>!m.supports.some(s=>s.port_id===x["n"+e+"_port"])&&m.members.filter(w=>w.ni_port===x["n"+e+"_port"]||w.nj_port===x["n"+e+"_port"]).length>=2).map(end=>({member_id:x.id,end}))).slice(0,2).map((target,i)=>({
  family:"joint-connection",...target,type:i?"bolt":"weld",plane:"x",reference:source+" / joint "+i,
  offset_nuv_mm:[50,-20,10],geometry_uv_mm:i?[[-80,-40],[80,-40],[-80,40],[80,40]]:[[-80,-40,80,-40],[-80,40,80,40]],
  parameters:i?{shear_capacity_kn:100,tension_capacity_kn:110}:m.code_basis==="BS5950_BS8110_LEGACY"?{throat_mm:5,allowable_mpa:120}:{throat_mm:5,fu_mpa:430,beta_w:.85,gamma_m2:1.25},
  plate_bounds_uv_mm:[-120,120,-80,80],plate_reference:source+" / plate "+i,
  ...(i?{bearing_rows:[["Ply A",100,null,110,120]]}:{})}));
const rebars=m=>[...m.foundations.slice(0,2).map((f,i)=>({family:"foundation-reinforcement",target_id:f.id,groups:{
  bottom:{bar_x_mm:16,spacing_x_mm:150+i*10,bar_z_mm:16,spacing_z_mm:150},top:{top_bar_x_mm:12,top_spacing_x_mm:180,top_bar_z_mm:12,top_spacing_z_mm:180},starter:{count:4,diameter_mm:16,cover_mm:40,link_mm:8}}})),
  ...m.sleepers.filter(s=>s.sleeper_type==="pedestal_rc").slice(0,1).map(s=>({family:"sleeper-reinforcement",target_id:s.id,faces:{bottom:{bar_mm:16,count:4,cover_mm:40},top:{bar_mm:16,count:4,cover_mm:42}}}))];
function localStorage(){
  const data=new Map();
  return {get length(){return data.size;},key:i=>[...data.keys()][i]??null,getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,String(v)),removeItem:k=>data.delete(k)};
}
const create=async(m,ops,name="Exact scheduled group",extra={})=>{
  const raw=extra.raw??schedule(m,ops),stage=await stageNativeBatch(m,raw,options);
  const record=await makeSavedNativeBatch(stage,{model:m,raw,sections,canEdit:true,name,...extra});
  return {raw,stage,record};
};
const redigest=async record=>{
  const {record_sha256,...body}=record;
  return {...body,record_sha256:await recordDigest(canonicalRecordJSON(body))};
};
for(const [i,example] of examples.entries())for(const [kind,opsFor] of [["stubs",stubs],["weld/bolt",joints],["reinforcement",rebars]])test("Actual "+example+" "+kind+" named reuse matches fresh native group exactly, one edit and undo/redo",async()=>{
  const m=fixture(i),before=structuredClone(m),store=createWorkbenchStore(m),current=store.getModel();
  const storage=localStorage(),ops=opsFor(current),{record,stage,raw}=await create(current,ops);
  const key=await writeSavedNativeBatch(storage,record);
  assert.deepEqual(store.getModel(),before);assert.equal(record.status,"reviewed-draft-only");
  assert.equal(record.model_revision,before.revision);assert.equal(record.model_sha256,await modelRecordDigest(current));
  assert.equal(record.source_sha256,await recordDigest(raw));assert.equal(record.targets.length,ops.length);
  assert.deepEqual(savedNativeBatchNames(storage,m.project_id),[record.name]);
  assert.deepEqual(await readSavedNativeBatch(storage,m.project_id,record.name),{record,key,raw:storage.getItem(key)});
  const preview=await previewSavedNativeBatch(record,current,options);
  assert.equal(preview.modelStatus,"current");
  assert.ok(preview.comparisons.every(x=>!x.beforeChanged&&!x.ownerChanged));
  assert.deepEqual(preview.stage.model,stage.model);assert.deepEqual(preview.stage.changes,stage.changes);
  assert.throws(()=>assertNativeBatch(preview.stage,{model:current,raw,sections,canEdit:true,confirmed:false}),/Confirm/);
  let commits=0;store.subscribe(()=>commits++);
  const reviewed=assertNativeBatch(preview.stage,{model:current,raw,sections,canEdit:true,confirmed:true});
  store.applyCanonicalEdit(reviewed.model,"reviewed_native_batch",reviewed.options);
  const after=store.getModel();assert.equal(commits,1);assert.equal(after.revision,before.revision+1);
  assert.deepEqual({...after,revision:before.revision},stage.model);
  store.undo();assert.deepEqual(store.getModel(),before);store.redo();assert.deepEqual(store.getModel(),after);
});
test("Critical: exact project scope; no fallback to identically named draft in another project",async()=>{
  const a=fixture(0),b=fixture(1),storage=localStorage(),{record}=await create(a,joints(a));
  await writeSavedNativeBatch(storage,record);assert.deepEqual(savedNativeBatchNames(storage,b.project_id),[]);
  await assert.rejects(readSavedNativeBatch(storage,b.project_id,record.name),/removed/);
  await assert.rejects(previewSavedNativeBatch(record,b,options),/schema, project/);
  const other=(await create(b,rebars(b),record.name)).record;await writeSavedNativeBatch(storage,other);
  assert.deepEqual((await readSavedNativeBatch(storage,a.project_id,record.name)).record,record);
});
test("Critical: no silent duplicate name overwrite; explicit CAS and exact replacement or deletion",async()=>{
  const m=fixture(1),storage=localStorage(),{record}=await create(m,joints(m));
  const key=await writeSavedNativeBatch(storage,record),original=storage.getItem(key);
  const changed=(await create(m,rebars(m),record.name)).record;
  await assert.rejects(writeSavedNativeBatch(storage,changed,{expectedPrior:original}),/already exists/);
  assert.equal(storage.getItem(key),original);
  await assert.rejects(writeSavedNativeBatch(storage,changed,{replace:true,expectedPrior:"not exact prior"}),/changed/);
  await assert.rejects(writeSavedNativeBatch(storage,changed,{replace:true,expectedPrior:original,assertCurrent:()=>{throw Error("current model changed");}}),/current model changed/);
  assert.equal(storage.getItem(key),original);
  await writeSavedNativeBatch(storage,changed,{replace:true,expectedPrior:original});
  assert.deepEqual((await readSavedNativeBatch(storage,m.project_id,record.name)).record,changed);
  assert.throws(()=>deleteSavedNativeBatch(storage,key,original),/changed/);
  deleteSavedNativeBatch(storage,key,storage.getItem(key));assert.equal(storage.getItem(key),null);
});
test("Critical: reject source digest, duplicate JSON fields, target identity and current-owner witness corruption",async()=>{
  const m=fixture(1),storage=localStorage(),{record}=await create(m,joints(m));
  const key=await writeSavedNativeBatch(storage,record),original=storage.getItem(key);
  storage.setItem(key,original.replace('"source":','"source":"forged duplicate","source":'));
  await assert.rejects(readSavedNativeBatch(storage,m.project_id,record.name),/Duplicate source field/);
  await assert.rejects(validateSavedNativeBatch({...record,raw:record.raw+" "},m.project_id,record.name),/SHA-256/);
  const wrong=structuredClone(record);wrong.targets[0].identity.member_id="NONEXISTENT";
  await assert.rejects(validateSavedNativeBatch(await redigest(wrong),m.project_id,record.name),/witness/);
  const forged=structuredClone(record);forged.targets[0].owner.member.rotation_deg=777;
  await assert.rejects(previewSavedNativeBatch(await redigest(forged),m,options),/current canonical model/);
  await assert.rejects(previewSavedNativeBatch(await redigest({...record,model_revision:999}),m,options),/hash and revision conflict/);
});
test("Critical: stale model remains a new current native preview with visible owner/prior differences",async()=>{
  const m=fixture(1),ops=rebars(m),{record}=await create(m,ops);
  const changed=structuredClone(m);changed.revision++;changed.foundations[0].rebar_layout={bar_x_mm:12,spacing_x_mm:180};
  const preview=await previewSavedNativeBatch(record,changed,options),fresh=await stageNativeBatch(changed,record.raw,options);
  assert.equal(preview.modelStatus,"stale");assert.equal(preview.comparisons[0].beforeChanged,true);
  assert.deepEqual(preview.stage.model,fresh.model);assert.equal(changed.foundations[0].rebar_layout.bar_x_mm,12);
  assert.throws(()=>assertNativeBatch(preview.stage,{model:m,raw:record.raw,sections,canEdit:true,confirmed:true}),/changed/);
  const newDraft=(await create(changed,ops,"Re-reviewed",{origin:nativeRecordOrigin(record)})).record;
  assert.deepEqual(newDraft.origin,nativeRecordOrigin(record));assert.equal(newDraft.model_revision,changed.revision);
});
test("Critical: removed targets and changed stub collisions cannot remap or partially apply on stale reopening",async()=>{
  const m=fixture(1),{record,stage}=await create(m,stubs(m));
  const applied=structuredClone(stage.model);applied.revision++;
  let before=canonicalRecordJSON(applied);
  await assert.rejects(previewSavedNativeBatch(record,applied,options),/stale.*already exists/);
  assert.equal(canonicalRecordJSON(applied),before);
  const missing=structuredClone(m);missing.revision++;missing.members=missing.members.filter(x=>x.id!==record.targets[0].identity.host_member_id);
  before=canonicalRecordJSON(missing);
  await assert.rejects(previewSavedNativeBatch(record,missing,options),/stale.*exact member/);
  assert.equal(canonicalRecordJSON(missing),before);
});
test("Critical: no edit/Apply if source text, catalogue, canonical identity or edit state has changed",async()=>{
  const m=fixture(1),{raw,stage}=await create(m,stubs(m));
  for(const [key,value] of [["raw",raw+" "],["model",structuredClone(m)],["sections",[]],["canEdit",false]])
    assert.throws(()=>assertNativeBatch(stage,{model:m,raw,sections,canEdit:true,confirmed:true,[key]:value}));
});
test("General: exact portable source bytes remain bound to named draft; changed raw/hash rejected",async()=>{
  const m=fixture(1),raw=schedule(m,joints(m)),written=await writeNativeBatchPortable(raw,"csv",m);
  const receipt=await readNativeBatchPortable(written.bytes,"csv",m),portable=encodeNativePortableArtifact(receipt);
  const {record}=await create(m,joints(m),"Imported exact schedule",{raw:receipt.raw,portable});
  const storage=localStorage();await writeSavedNativeBatch(storage,record);
  assert.deepEqual((await readSavedNativeBatch(storage,m.project_id,record.name)).record.portable,portable);
  await assert.rejects(validateSavedNativeBatch(await redigest({...record,portable:{...portable,source_sha256:"a".repeat(64)}}),m.project_id,record.name),/SHA-256|integrity/);
  await assert.rejects(validateSavedNativeBatch(await redigest({...record,raw:record.raw+" ",source_sha256:await recordDigest(record.raw+" ")}),m.project_id,record.name),/artifact does not match/);
  assert.equal(record.status,"reviewed-draft-only");
});
test("General: exact names are explicit distinct project-scoped keys and cannot be blank/auto-trimmed",()=>{
  const m=fixture(1);
  assert.notEqual(nativeBatchRecordKey(m.project_id,"Schedule"),nativeBatchRecordKey(m.project_id,"schedule"));
  for(const name of [""," "," Trim","Trim ","line\nbreak"])assert.throws(()=>nativeBatchRecordKey(m.project_id,name),/explicit/);
});
