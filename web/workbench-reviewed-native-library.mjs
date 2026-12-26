// Saved native batches are named, source-bound local drafts. Hashes detect
// changed bytes, not authorship, engineering approval or authenticity.
import {canonicalRecordJSON,modelRecordDigest,recordDigest} from "./workbench-source-record-core.mjs";
import {parseUniqueJSON,parseNativeBatch,stageNativeBatch,assertNativeBatch} from "./workbench-reviewed-native-plan.mjs";
import {readNativePortableArtifact} from "./workbench-native-batch-portable.mjs";

const SCHEMA="workbench-reviewed-native-batch/1";
export const NATIVE_BATCH_RECORD_PREFIX="steelsections-reviewed-native-batch:";
const KEYS="model_revision,model_sha256,name,origin,portable,project,raw,record_sha256,saved_at,schema,source,source_sha256,status,targets";
const sha=/^[0-9a-f]{64}$/;
const plain=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const trimmed=x=>typeof x==="string"&&!!x.trim()&&x===x.trim();
const exactName=x=>trimmed(x)&&!/[\u0000-\u001f\u007f]/u.test(x);
const same=(a,b)=>canonicalRecordJSON(a)===canonicalRecordJSON(b);
const own=(x,keys)=>plain(x)&&Object.keys(x).sort().join(",")===keys;
const clone=x=>structuredClone(x);
const fail=m=>{throw Error(m);};
const unique=(rows,id,label)=>{
  const found=(rows??[]).filter(x=>x.id===id);
  if(found.length!==1)fail("One exact "+label+" "+id+" required.");
  return found[0];
};

export function nativeBatchRecordKey(project,name){
  if(!trimmed(project)||!exactName(name))fail("Set an explicit project ID and exact saved native batch name.");
  return NATIVE_BATCH_RECORD_PREFIX+JSON.stringify([project,name]);
}
export function savedNativeBatchNames(storage,project){
  if(!trimmed(project))return [];
  const names=[];
  for(let i=0;i<storage.length;i++){
    const key=storage.key(i);
    if(!key?.startsWith(NATIVE_BATCH_RECORD_PREFIX))continue;
    try{
      const pair=JSON.parse(key.slice(NATIVE_BATCH_RECORD_PREFIX.length));
      if(Array.isArray(pair)&&pair.length===2&&pair[0]===project&&nativeBatchRecordKey(...pair)===key)names.push(pair[1]);
    }catch{}
  }
  return names.sort((a,b)=>a.localeCompare(b));
}
function identity(op){
  if(!plain(op))fail("Invalid exact native operation record.");
  const {family}=op;
  if(family==="physical-stub"){
    if(!trimmed(op.host_member_id)||!trimmed(op.load_id)||!Number.isFinite(op.station_mm))fail("Invalid exact stub identity.");
    return {family,host_member_id:op.host_member_id,load_id:op.load_id,station_mm:op.station_mm};
  }
  if(family==="joint-connection"){
    if(!trimmed(op.member_id)||!["i","j"].includes(op.end)||!trimmed(op.type))fail("Invalid exact connection end identity.");
    return {family,member_id:op.member_id,end:op.end,type:op.type};
  }
  if(!["foundation-reinforcement","sleeper-reinforcement"].includes(family)||!trimmed(op.target_id))fail("Invalid exact reinforcement identity.");
  return {family,target_id:op.target_id};
}
const targetKey=t=>t.family==="physical-stub"?JSON.stringify([t.family,t.load_id]):
  t.family==="joint-connection"?JSON.stringify([t.family,t.member_id,t.end]):JSON.stringify([t.family,t.target_id]);
function witnesses(model,schedule){
  return schedule.operations.map(op=>{
    const t=identity(op),family=t.family;
    if(family==="joint-connection"){
      const member=unique(model.members,t.member_id,"member"),portId=member["n"+t.end+"_port"];
      const port=(model.joint_ports??[]).find(x=>x.id===portId)??null;
      const incident=(model.members??[]).filter(x=>x.ni_port===portId||x.nj_port===portId);
      const before=(model.design_opts?.joint_connection_checks??[]).find(x=>x.member_id===t.member_id&&x.end===t.end)??null;
      return {identity:t,owner:clone({member,port,incident_members:incident}),before:clone(before)};
    }
    if(family==="physical-stub"){
      const member=unique(model.members,t.host_member_id,"host member");
      const endpoints=[member.ni_port,member.nj_port].map(id=>(model.joint_ports??[]).find(p=>p.id===id)??null);
      const load=(model.interface_loads??[]).find(x=>x.id===t.load_id)??null,receipt=model.metadata?.physical_stubs?.[t.load_id]??null;
      return {identity:t,owner:clone({member,endpoints}),before:load||receipt?clone({load,receipt}):null};
    }
    const record=unique(family==="foundation-reinforcement"?model.foundations:model.sleepers,t.target_id,"reinforcement owner");
    const {rebar_layout,...owner}=record;
    return {identity:t,owner:clone({record:owner}),before:clone(rebar_layout??null)};
  });
}
function validateWitness(w){
  if(!own(w,"before,identity,owner"))fail("Saved native target witness shape is invalid.");
  const t=identity(w.identity),o=w.owner,b=w.before;
  if(!same(t,w.identity))fail("Saved native target identity has unknown fields.");
  if(t.family==="joint-connection"){
    if(!own(o,"incident_members,member,port")||o.member?.id!==t.member_id||!Array.isArray(o.incident_members)||
       !o.incident_members.some(m=>m?.id===t.member_id)||
       (o.port!==null&&o.port?.id!==o.member["n"+t.end+"_port"])||
       (b!==null&&(!plain(b)||b.member_id!==t.member_id||b.end!==t.end)))fail("Saved connection target witness does not match its exact end.");
  }else if(t.family==="physical-stub"){
    if(!own(o,"endpoints,member")||o.member?.id!==t.host_member_id||
       !Array.isArray(o.endpoints)||o.endpoints.length!==2||
       o.endpoints.some((p,i)=>p!==null&&p?.id!==o.member[i?"nj_port":"ni_port"])||b!==null)
      fail("Saved physical stub witness is not an exact new load/host.");
  }else if(!own(o,"record")||o.record?.id!==t.target_id||(b!==null&&!plain(b)))
    fail("Saved reinforcement owner witness does not match the exact owner.");
  return t;
}
const validOrigin=x=>x===null||(own(x,"model_sha256,record_sha256,source_sha256")&&Object.values(x).every(v=>sha.test(v??"")));
export const nativeRecordOrigin=record=>({record_sha256:record.record_sha256,model_sha256:record.model_sha256,source_sha256:record.source_sha256});

export async function makeSavedNativeBatch(stage,{model,raw,sections,canEdit,name,portable=null,origin=null}){
  // Confirmed here only as a structural guard on the preview; this function
  // cannot Apply. Persisted status is draft, not engineering confirmation.
  assertNativeBatch(stage,{model,raw,sections,canEdit,confirmed:true});
  nativeBatchRecordKey(stage.schedule.project,name);
  if(!Number.isSafeInteger(model.revision))fail("Current canonical model revision is not recorded.");
  const body={schema:SCHEMA,project:stage.schedule.project,name,source:stage.source,raw,
    source_sha256:await recordDigest(raw),model_revision:model.revision,model_sha256:await modelRecordDigest(model),
    targets:witnesses(model,stage.schedule),portable:clone(portable),origin:clone(origin),
    saved_at:new Date().toISOString(),status:"reviewed-draft-only"};
  return validateSavedNativeBatch({...body,record_sha256:await recordDigest(canonicalRecordJSON(body))},body.project,name);
}
export async function validateSavedNativeBatch(record,project,name){
  if(!own(record,KEYS)||record.schema!==SCHEMA||record.project!==project||record.name!==name||
     !trimmed(record.project)||!exactName(record.name)||!trimmed(record.source)||typeof record.raw!=="string"||
     !Number.isSafeInteger(record.model_revision)||record.status!=="reviewed-draft-only"||
     ![record.source_sha256,record.model_sha256,record.record_sha256].every(v=>sha.test(v??""))||
     typeof record.saved_at!=="string"||!Number.isFinite(Date.parse(record.saved_at))||new Date(record.saved_at).toISOString()!==record.saved_at||
     !Array.isArray(record.targets)||!record.targets.length||!validOrigin(record.origin))fail("Saved native batch schema, project, name or revision does not match.");
  const {record_sha256,...body}=record;
  if(await recordDigest(record.raw)!==record.source_sha256||await recordDigest(canonicalRecordJSON(body))!==record_sha256)
    fail("Saved native batch SHA-256 integrity check failed.");
  const parsed=parseNativeBatch(record.raw,{project_id:project}),identities=record.targets.map(validateWitness);
  if(parsed.source!==record.source||!same(parsed.operations.map(identity),identities)||new Set(identities.map(targetKey)).size!==identities.length)
    fail("Saved source and exact native target witnesses do not match.");
  if(record.portable!==null){
    const receipt=await readNativePortableArtifact(record.portable,{project_id:project});
    if(receipt.raw!==record.raw)fail("Original portable artifact does not match this exact native draft.");
  }
  return record;
}
export async function readSavedNativeBatch(storage,project,name){
  const key=nativeBatchRecordKey(project,name),raw=storage.getItem(key);
  if(raw===null)fail("Named saved native batch was removed. Choose an existing draft.");
  let record;try{record=parseUniqueJSON(raw);}catch(e){fail("Invalid saved native batch JSON · "+e.message);}
  await validateSavedNativeBatch(record,project,name);
  if(storage.getItem(key)!==raw)fail("Saved native batch changed while checking integrity. Select again.");
  return {record,key,raw};
}
export async function writeSavedNativeBatch(storage,record,{replace=false,expectedPrior=null,assertCurrent=()=>{}}={}){
  await validateSavedNativeBatch(record,record.project,record.name);
  assertCurrent();
  const key=nativeBatchRecordKey(record.project,record.name),prior=storage.getItem(key);
  if(prior!==expectedPrior)fail("Saved native batch changed since the save request. Review before replacing.");
  if(prior!==null&&!replace)fail("That exact name already exists. Choose a different name or explicitly replace.");
  storage.setItem(key,JSON.stringify(record));
  return key;
}
export function deleteSavedNativeBatch(storage,key,expectedRaw){
  if(storage.getItem(key)!==expectedRaw)fail("Saved native batch changed since review; reopen before deleting.");
  storage.removeItem(key);
}
export async function previewSavedNativeBatch(record,model,options){
  await validateSavedNativeBatch(record,model.project_id,record.name);
  const digest=await modelRecordDigest(model),modelStatus=digest===record.model_sha256?"current":"stale";
  if(modelStatus==="current"&&model.revision!==record.model_revision)fail("Saved model hash and revision conflict.");
  let stage;
  try{stage=await stageNativeBatch(model,record.raw,options);}
  catch(e){fail((modelStatus==="stale"?"Saved model revision/hash is stale. ":"")+e.message);}
  const current=witnesses(model,stage.schedule);
  if(modelStatus==="current"&&!same(record.targets,current))fail("Saved target witnesses do not match the current canonical model.");
  const comparisons=record.targets.map((saved,i)=>({identity:saved.identity,saved,current:current[i],
    ownerChanged:!same(saved.owner,current[i].owner),beforeChanged:!same(saved.before,current[i].before)}));
  return {stage,modelStatus,comparisons,origin:nativeRecordOrigin(record)};
}
