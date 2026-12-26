// Local, explicitly saved draft custody. No canonical model changes.
export const canonicalRecordJSON=value=>JSON.stringify(value,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
export async function recordDigest(value){
  if(!globalThis.crypto?.subtle)throw Error("SHA-256 unavailable in this browser context; use the original editor.");
  const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));
  return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,"0")).join("");
}
export const modelRecordDigest=model=>recordDigest(canonicalRecordJSON(model));
export function recordKey(model,feature,target){
  return "steelsections-workbench-record:"+JSON.stringify([model.project_id??null,feature,target]);
}
export async function makeSourceRecord(model,feature,target,tsv,source){
  return {schema:"workbench-source-draft/1",project:model.project_id??null,feature,target,source,
    model_sha256:await modelRecordDigest(model),source_sha256:await recordDigest(tsv),
    tsv,saved_at:new Date().toISOString(),status:"draft-only"};
}
export async function reviewSourceRecord(record,model,feature,target){
  if(!record||record.schema!=="workbench-source-draft/1"||record.project!==(model.project_id??null)||
     record.feature!==feature||record.target!==target||record.status!=="draft-only"||
     typeof record.tsv!=="string"||await recordDigest(record.tsv)!==record.source_sha256)
    throw Error("Saved record does not match this source or its integrity check failed.");
  return (await modelRecordDigest(model))===record.model_sha256?"current":"stale";
}
export function mountSourceRecordActions(parent,{model,feature,target,input,result,isCurrent,parse}){
  const doc=parent.ownerDocument,key=recordKey(model,feature,target),row=doc.createElement("div");
  row.className="wb-tools";row.dataset.sourceRecords="true";
  let working=false;
  const button=(label,action)=>{
    const b=doc.createElement("button");b.type="button";b.className="secondary";b.textContent=label;
    b.onclick=async()=>{
      if(working)return;working=true;
      try{if(!isCurrent()||!parent.isConnected)throw Error("Source editor changed; reopen it.");await action();}
      catch(e){result.textContent="REVIEW · "+(e.message||e);}
      finally{working=false;}
    };return b;
  };
  const check=()=>{if(!isCurrent()||!parent.isConnected)throw Error("Source editor changed during record review.");};
  row.append(
    button("Save source schedule",async()=>{
      const tsv=input.value,staged=parse(tsv);if(!staged.source.trim())throw Error("Include a source document reference before saving.");
      const record=await makeSourceRecord(model,feature,target,tsv,staged.source);check();
      if(input.value!==tsv)throw Error("Source text changed while saving; review it again.");
      localStorage.setItem(key,JSON.stringify(record));
      result.textContent="Saved draft schedule · "+record.source+" · "+record.model_sha256.slice(0,12)+". Not an applied engineering receipt.";
    }),
    button("Load saved source schedule",async()=>{
      const value=localStorage.getItem(key);if(!value)throw Error("No saved schedule for this project, editor and exact target.");
      const record=JSON.parse(value),status=await reviewSourceRecord(record,model,feature,target);check();parse(record.tsv);
      input.value=record.tsv;
      result.textContent=status==="current"?"Saved schedule matches this model snapshot. Review then populate.":
        "REVIEW · Saved schedule is from a different model snapshot; review and explicitly populate or edit the source. No fields changed.";
    }),
    button("Forget saved schedule",()=>{
      localStorage.removeItem(key);result.textContent="Saved draft removed; current inputs unchanged.";
    })
  );
  parent.append(row);
}
