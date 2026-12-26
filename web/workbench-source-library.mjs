// Portable project libraries contain exact existing source records, never model
// data or inferred schedules. Import review and persistence are separate steps.
import {canonicalRecordJSON,recordDigest,modelRecordDigest,recordKey,validateSourceRecord,RECORD_PREFIX,SOURCE_FEATURES} from "./workbench-source-record-core.mjs";
const SCHEMA="workbench-source-library/1";
const KEYS="library_sha256,project,records,schema";
export function portableProject(model){
  const project=model.project_id;
  if(typeof project!=="string"||!project.trim())throw Error("Set an explicit project ID before exchanging its portable library; the original source editor remains available.");
  return project;
}
export async function scanSourceLibrary(storage,model){
  const project=portableProject(model),records=[],rejected=[],modelSha256=await modelRecordDigest(model);
  for(const key of Array.from({length:storage.length},(_,i)=>storage.key(i))){
    if(!key?.startsWith(RECORD_PREFIX))continue;
    let identity;
    try{identity=JSON.parse(key.slice(RECORD_PREFIX.length));}catch{continue;}
    if(!Array.isArray(identity)||identity.length!==3||identity[0]!==project)continue;
    try{
      const record=JSON.parse(storage.getItem(key));
      await validateSourceRecord(record,project);
      if(!SOURCE_FEATURES.includes(record.feature))throw Error("Unsupported portable source adapter: "+record.feature);
      if(recordKey(model,record.feature,record.target)!==key)throw Error("Stored record does not match its exact key.");
      if(record.model_sha256===modelSha256&&Object.hasOwn(record,"model_revision")&&record.model_revision!==model.revision)throw Error("Stored model revision conflicts with its model SHA-256.");
      records.push(record);
    }catch(e){rejected.push({feature:identity[1],target:identity[2],error:e.message||String(e)});}
  }
  records.sort((a,b)=>a.feature.localeCompare(b.feature)||a.target.localeCompare(b.target));
  return {project,records,rejected,modelSha256};
}
export async function reviewLibraryRevisions(records,model,modelSha256=null){
  modelSha256??=await modelRecordDigest(model);
  return records.map(record=>{
    const revision=record.model_sha256===modelSha256?"current":"stale";
    if(revision==="current"&&Object.hasOwn(record,"model_revision")&&record.model_revision!==model.revision)throw Error("Stored model revision conflicts with its model SHA-256.");
    return {record,revision,modelSha256};
  });
}
export async function makeSourceLibrary(model,records){
  const project=portableProject(model),seen=new Set();
  if(!Array.isArray(records))throw Error("Expected an explicit schedule list.");
  for(const record of records){
    await validateSourceRecord(record,project);
    if(!SOURCE_FEATURES.includes(record.feature))throw Error("Unsupported portable source adapter: "+record.feature);
    const key=recordKey(model,record.feature,record.target);
    if(seen.has(key))throw Error("Duplicate exact source target: "+record.feature+" / "+record.target);
    seen.add(key);
  }
  const bundle={schema:SCHEMA,project,records};
  return {...bundle,library_sha256:await recordDigest(canonicalRecordJSON(bundle))};
}
export async function readSourceLibrary(text,model){
  let bundle;
  try{bundle=JSON.parse(text);}catch{throw Error("Invalid source library JSON.");}
  const project=portableProject(model);
  if(!bundle||Array.isArray(bundle)||Object.keys(bundle).sort().join(",")!==KEYS||
     bundle.schema!==SCHEMA||!Array.isArray(bundle.records)||bundle.project!==project)
    throw Error("Portable library schema/project does not match this project.");
  const checked=await makeSourceLibrary(model,bundle.records);
  if(bundle.library_sha256!==checked.library_sha256)throw Error("Portable library integrity check failed (SHA-256).");
  return reviewLibraryRevisions(bundle.records,model);
}
export function planLibraryImport(storage,model,reviewed,{replaceExact=false}={}){
  const project=portableProject(model);
  return reviewed.map(item=>{
    const {record}=item;
    if(record.project!==project)throw Error("Import review no longer matches this project.");
    const key=recordKey(model,record.feature,record.target),prior=storage.getItem(key);
    let same=false;
    try{same=canonicalRecordJSON(JSON.parse(prior))===canonicalRecordJSON(record);}catch{}
    const disposition=prior===null?"add":same?"already saved":replaceExact?"replace exact target":"keep local";
    return {...item,key,prior,disposition};
  });
}
// Re-read actual stored bytes before writing; a cross-tab change must never be
// silently overwritten by a review prepared against earlier library contents.
export function commitLibraryImport(storage,plan){
  const writes=plan.filter(x=>["add","replace exact target"].includes(x.disposition));
  for(const item of plan)if(storage.getItem(item.key)!==item.prior)
    throw Error("Saved source library changed since review. Review the file again before importing.");
  const written=[];
  try{
    for(const item of writes){
      storage.setItem(item.key,JSON.stringify(item.record));
      written.push(item);
    }
  }catch(e){
    try{for(const item of written.reverse())item.prior===null?storage.removeItem(item.key):storage.setItem(item.key,item.prior);}
    catch(rollbackError){throw Error("Schedule storage failed and could not be fully restored; inspect saved entries. "+(rollbackError.message||rollbackError));}
    throw Error("Schedule storage failed; previous schedules restored. "+(e.message||e));
  }
  return {added:writes.filter(x=>x.disposition==="add").length,replaced:writes.filter(x=>x.disposition==="replace exact target").length,retained:plan.length-writes.length};
}
