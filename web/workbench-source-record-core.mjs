// Explicit source schedule custody. Hashes detect corruption and model changes;
// they are not signatures, approvals or proof of applied engineering inputs.
export const SOURCE_FEATURES=Object.freeze(["physical-stub","joint-connection","foundation-reinforcement","sleeper-reinforcement","member-point-load","native-line-load"]);
export const RECORD_PREFIX="steelsections-workbench-record:";
const RECORD_KEYS="feature,model_sha256,project,saved_at,schema,source,source_sha256,status,target,tsv";
const REVISION_KEYS="feature,model_revision,model_sha256,project,saved_at,schema,source,source_sha256,status,target,tsv";
const sha=/^[0-9a-f]{64}$/;
export const canonicalRecordJSON=value=>JSON.stringify(value,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
export async function recordDigest(value){
  if(!globalThis.crypto?.subtle)throw Error("SHA-256 unavailable in this browser context; use the original editor.");
  const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));
  return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,"0")).join("");
}
export const modelRecordDigest=model=>recordDigest(canonicalRecordJSON(model));
export function recordKey(model,feature,target){
  return RECORD_PREFIX+JSON.stringify([model.project_id??null,feature,target]);
}
export function readSourceRows(text){
  if(typeof text!=="string"||!text.trim())throw Error("Paste explicit source fields.");
  if(text.trimStart().startsWith("{"))throw Error("Use two-column TSV (field, value), one field per line.");
  const data=Object.create(null);
  for(const row of text.replace(/\r?\n$/,"").split(/\r?\n/)){
    if(!row.trim())continue;
    const cells=row.split("\t");
    if(cells.length!==2)throw Error("Each source row requires exactly two tab-separated cells.");
    const [key,value]=cells;
    if(!key||Object.hasOwn(data,key))throw Error("Duplicate or blank source field: "+key);
    data[key]=value;
  }
  return data;
}
export async function makeSourceRecord(model,feature,target,tsv,source){
  const record={schema:"workbench-source-draft/1",project:model.project_id??null,feature,target,source,
    model_sha256:await modelRecordDigest(model),source_sha256:await recordDigest(tsv),
    tsv,saved_at:new Date().toISOString(),status:"draft-only"};
  if(Number.isSafeInteger(model.revision))record.model_revision=model.revision;
  await validateSourceRecord(record,record.project);
  return record;
}
export async function validateSourceRecord(record,project){
  if(!record||typeof record!=="object"||Array.isArray(record)||![RECORD_KEYS,REVISION_KEYS].includes(Object.keys(record).sort().join(","))||
     (Object.hasOwn(record,"model_revision")&&!Number.isSafeInteger(record.model_revision))||
     record.schema!=="workbench-source-draft/1"||record.project!==project||typeof record.feature!=="string"||!record.feature.trim()||
     typeof record.target!=="string"||!record.target.trim()||record.status!=="draft-only"||
     typeof record.source!=="string"||!record.source.trim()||!sha.test(record.model_sha256??"")||
     !sha.test(record.source_sha256??"")||typeof record.saved_at!=="string"||
     !Number.isFinite(Date.parse(record.saved_at))||new Date(record.saved_at).toISOString()!==record.saved_at||
     typeof record.tsv!=="string"||await recordDigest(record.tsv)!==record.source_sha256)
    throw Error("Saved record does not match this source or its integrity check failed.");
  const data=readSourceRows(record.tsv);
  if(data.target!==record.target||data.source!==record.source||!Object.keys(data).some(k=>k!=="target"&&k!=="source"))
    throw Error("Source/target metadata does not match the saved TSV.");
  return record;
}
export async function reviewSourceRecord(record,model,feature,target){
  if(record?.feature!==feature||record?.target!==target)throw Error("Saved record does not match this source or its integrity check failed.");
  await validateSourceRecord(record,model.project_id??null);
  const status=(await modelRecordDigest(model))===record.model_sha256?"current":"stale";
  if(status==="current"&&Object.hasOwn(record,"model_revision")&&record.model_revision!==model.revision)throw Error("Stored model revision conflicts with its model SHA-256.");
  return status;
}
