// Reviewed engineering load schedules are local, source-bound drafts. A digest
// detects altered bytes, not authenticity or authority to change a model.
import {canonicalRecordJSON,modelRecordDigest,recordDigest} from './workbench-source-record-core.mjs';
import {readDelimitedRecords} from './workbench-bulk-load-register.mjs';
import {parseReviewedLoadSchedule,stageReviewedLoadSchedule,assertReviewedLoadSchedule} from './workbench-reviewed-load-plan.mjs';

const SCHEMA='workbench-reviewed-load-schedule/1';
export const SCHEDULE_RECORD_PREFIX='steelsections-reviewed-load-schedule:';
const keys='model_revision,model_sha256,name,origin,project,record_sha256,saved_at,schema,source,source_sha256,status,targets,tsv';
const hash=/^[0-9a-f]{64}$/;
const exact=x=>typeof x==='string'&&!!x.trim()&&x===x.trim()&&!/[\u0000-\u001f\u007f]/u.test(x);
const fail=m=>{throw Error(m);};
const same=(a,b)=>canonicalRecordJSON(a)===canonicalRecordJSON(b);
const stableTime=t=>typeof t==='string'&&Number.isFinite(Date.parse(t))&&new Date(t).toISOString()===t;
const clone=x=>structuredClone(x);
const ownership=t=>({kind:t.kind,operation:t.operation,memberId:t.memberId,id:t.id});
const memberWitness=(m,id)=>m.members.find(x=>x.id===id);
const beforeWitness=(m,t)=>t.kind==='point'?(m.interface_loads??[]).find(x=>x.id===t.id&&x.target_type==='member'&&x.target_id===t.memberId)??null:
  (m.member_line_loads??[]).find(x=>x.id===t.id&&x.member_id===t.memberId)??null;

export function scheduleRecordKey(project,name){
  if(!exact(project)||!exact(name))fail('Set an explicit project ID and exact schedule name.');
  return SCHEDULE_RECORD_PREFIX+JSON.stringify([project,name]);
}
export function savedScheduleNames(storage,project){
  if(!exact(project))return [];
  const result=[];
  for(let i=0;i<storage.length;i++){
    const key=storage.key(i);
    if(!key?.startsWith(SCHEDULE_RECORD_PREFIX))continue;
    try{
      const id=JSON.parse(key.slice(SCHEDULE_RECORD_PREFIX.length));
      if(Array.isArray(id)&&id.length===2&&id[0]===project&&scheduleRecordKey(...id)===key)result.push(id[1]);
    }catch{}
  }
  return result.sort((a,b)=>a.localeCompare(b));
}
const mapKeys='memberId,id,targetMemberId,targetId';
function validMapEntry(m){
  return m&&Object.keys(m).sort().join(',')===mapKeys.split(',').sort().join(',')&&Object.values(m).every(exact);
}
function validateOrigin(origin,targets){
  if(origin===null)return;
  if(!origin||Object.keys(origin).sort().join(',')!=='mapping,model_sha256,record_sha256,source_sha256'||
     ![origin.model_sha256,origin.record_sha256,origin.source_sha256].every(v=>hash.test(v??''))||
     !Array.isArray(origin.mapping)||origin.mapping.length!==targets.length||
     !origin.mapping.every(validMapEntry)||
     new Set(origin.mapping.map(m=>m.id)).size!==targets.length||
     !origin.mapping.every((m,i)=>m.targetMemberId===targets[i].memberId&&m.targetId===targets[i].id))
    fail('Saved remap lineage does not match the recorded exact targets.');
}
export async function makeSavedSchedule(stage,model,tsv,canEdit,name,origin=null){
  assertReviewedLoadSchedule(stage,model,tsv,canEdit);
  scheduleRecordKey(stage.project,name);
  if(!Number.isSafeInteger(model.revision))fail('Current canonical model revision is not recorded.');
  const targets=stage.changes.map(t=>({...ownership(t),member:clone(memberWitness(model,t.memberId)),before:clone(t.before??null)}));
  const body={schema:SCHEMA,project:stage.project,name,source:stage.source,tsv,
    model_revision:model.revision,model_sha256:await modelRecordDigest(model),
    source_sha256:await recordDigest(tsv),saved_at:new Date().toISOString(),
    status:'reviewed-draft-only',targets,origin:clone(origin)};
  const record={...body,record_sha256:await recordDigest(canonicalRecordJSON(body))};
  return validateSavedSchedule(record,stage.project,name);
}
export async function validateSavedSchedule(record,project,name){
  if(!record||Array.isArray(record)||Object.keys(record).sort().join(',')!==keys||
     record.schema!==SCHEMA||record.project!==project||record.name!==name||!exact(record.project)||!exact(record.name)||
     !exact(record.source)||typeof record.tsv!=='string'||!Number.isSafeInteger(record.model_revision)||
     ![record.model_sha256,record.source_sha256,record.record_sha256].every(v=>hash.test(v??''))||
     !stableTime(record.saved_at)||record.status!=='reviewed-draft-only'||!Array.isArray(record.targets)||!record.targets.length)
    fail('Saved load schedule schema, project or exact name does not match.');
  const {record_sha256,...body}=record;
  if(await recordDigest(record.tsv)!==record.source_sha256||await recordDigest(canonicalRecordJSON(body))!==record_sha256)
    fail('Saved load schedule SHA-256 integrity check failed.');
  for(const t of record.targets){
    if(!t||Object.keys(t).sort().join(',')!=='before,id,kind,member,memberId,operation'||
       !exact(t.id)||!exact(t.memberId)||!['point','line'].includes(t.kind)||!['add','edit'].includes(t.operation)||
       !t.member||t.member.id!==t.memberId)fail('Saved target witness is invalid.');
    if(t.operation==='add'?t.before!==null:!t.before||t.before.id!==t.id||
       (t.kind==='point'?t.before.target_type!=='member'||t.before.target_id!==t.memberId:t.before.member_id!==t.memberId))
      fail('Saved target load witness is invalid.');
  }
  const parsed=parseReviewedLoadSchedule(record.tsv,{project_id:project,members:record.targets.map(t=>t.member)});
  if(parsed.source!==record.source||!same(parsed.targets.map(ownership),record.targets.map(ownership)))
    fail('Saved source and exact target witnesses do not match the TSV.');
  validateOrigin(record.origin,record.targets);
  return record;
}
export async function readSavedSchedule(storage,project,name){
  const key=scheduleRecordKey(project,name),raw=storage.getItem(key);
  if(raw===null)fail('Named saved load schedule was removed. Choose an existing draft.');
  let record;try{record=JSON.parse(raw);}catch{fail('Invalid saved load schedule JSON.');}
  await validateSavedSchedule(record,project,name);
  if(storage.getItem(key)!==raw)fail('Saved load schedule changed while checking integrity. Choose again.');
  return {record,key,raw};
}
export async function writeSavedSchedule(storage,record,{replace=false,expectedPrior=null,assertCurrent=()=>{}}={}){
  await validateSavedSchedule(record,record.project,record.name);
  assertCurrent();
  const key=scheduleRecordKey(record.project,record.name),prior=storage.getItem(key);
  if(prior!==expectedPrior)fail('Saved load schedule changed since the save request. Review before replacing.');
  if(prior!==null&&!replace)fail('That exact schedule name already exists. Choose another name or explicitly replace it.');
  storage.setItem(key,JSON.stringify(record));
  return key;
}
export function deleteSavedSchedule(storage,key,expectedRaw){
  if(storage.getItem(key)!==expectedRaw)fail('Saved load schedule changed since review. Reopen it before deleting.');
  storage.removeItem(key);
}
export function retainedTargetMapping(record){
  return record.targets.map(t=>({memberId:t.memberId,id:t.id,targetMemberId:t.memberId,targetId:t.id}));
}
function canonicalMapping(record,mapping){
  if(!Array.isArray(mapping)||mapping.length!==record.targets.length||!mapping.every(validMapEntry))fail('Specify every exact target remap row.');
  const byId=new Map(mapping.map(m=>[m.id,m]));
  if(byId.size!==mapping.length)fail('Duplicate remap source load ID.');
  const result=record.targets.map(t=>{
    const m=byId.get(t.id);
    if(!m||m.memberId!==t.memberId)fail('Remap source member/load must match the saved schedule exactly.');
    return clone(m);
  });
  if(new Set(result.map(m=>m.targetId)).size!==result.length)fail('Remap target load IDs must be unique.');
  const forward=new Map(),back=new Map();
  for(const m of result){
    if((forward.has(m.memberId)&&forward.get(m.memberId)!==m.targetMemberId)||
       (back.has(m.targetMemberId)&&back.get(m.targetMemberId)!==m.memberId))
      fail('One-to-one source member remapping required; multiple loads on one source member may retain that member relationship.');
    forward.set(m.memberId,m.targetMemberId);back.set(m.targetMemberId,m.memberId);
  }
  return result;
}
const quoteTSV=v=>/["\t\r\n]/.test(v)?'"'+v.replaceAll('"','""')+'"':v;
function remappedTSV(record,mapping){
  if(mapping.every(m=>m.memberId===m.targetMemberId&&m.id===m.targetId))return record.tsv;
  const byId=new Map(mapping.map(m=>[m.id,m]));
  const rows=readDelimitedRecords(record.tsv.replace(/^\uFEFF/u,''),'\t').map(({cells},i)=>{
    if(i<3)return cells;
    const m=byId.get(cells[3]);if(!m||cells[2]!==m.memberId)fail('Remap source row does not match saved target.');
    return [...cells.slice(0,2),m.targetMemberId,m.targetId,...cells.slice(4)];
  });
  return rows.map(row=>row.map(quoteTSV).join('\t')).join('\n');
}
export async function previewSavedSchedule(record,model,mapping=retainedTargetMapping(record)){
  await validateSavedSchedule(record,model.project_id,record.name);
  const remap=canonicalMapping(record,mapping),modelSha=await modelRecordDigest(model);
  if(modelSha===record.model_sha256&&model.revision!==record.model_revision)fail('Saved model hash and revision conflict.');
  const tsv=remappedTSV(record,remap);
  // Same native planners, explicit current model and all signed/datum fields.
  // If a target is absent or a new ID collides, the full preview fails atomically.
  const stage=stageReviewedLoadSchedule(model,tsv);
  const comparisons=record.targets.map((old,i)=>{
    const m=remap[i],target={...ownership(old),memberId:m.targetMemberId,id:m.targetId};
    return {mapping:m,savedMember:old.member,currentMember:memberWitness(model,target.memberId),
      savedBefore:old.before,currentBefore:beforeWitness(model,target),
      targetChanged:m.memberId!==m.targetMemberId||m.id!==m.targetId,
      memberChanged:!same(old.member,memberWitness(model,target.memberId)),
      loadChanged:!same(old.before,beforeWitness(model,target))};
  });
  const origin={record_sha256:record.record_sha256,model_sha256:record.model_sha256,
    source_sha256:record.source_sha256,mapping:remap};
  return {stage,tsv,comparisons,origin,modelStatus:modelSha===record.model_sha256?'current':'stale'};
}
