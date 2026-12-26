// Local source schedules retain their exact R6 keys and original editor actions.
import {recordKey,makeSourceRecord,reviewSourceRecord} from "./workbench-source-record-core.mjs";
import {mountPortableSourceLibrary} from "./workbench-source-library-ui.mjs";
export * from "./workbench-source-record-core.mjs";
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
      result.textContent="Saved draft schedule · "+record.source+" · model "+record.model_sha256.slice(0,12)+" · source "+record.source_sha256.slice(0,12)+". Not an applied engineering receipt.";
      library.refresh();
    }),
    button("Load saved source schedule",async()=>{
      const previous=input.value,value=localStorage.getItem(key);if(!value)throw Error("No saved schedule for this project, editor and exact target.");
      const record=JSON.parse(value),status=await reviewSourceRecord(record,model,feature,target);check();if(input.value!==previous)throw Error("Source text changed during saved schedule review.");parse(record.tsv);
      input.value=record.tsv;
      result.textContent=status==="current"?"Saved schedule matches this model snapshot. Review then populate.":
        "REVIEW · Saved schedule is from a different model snapshot; review and explicitly populate or edit the source. No fields changed.";
      result.textContent+=" · model "+record.model_sha256.slice(0,12)+" · source "+record.source_sha256.slice(0,12);
    }),
    button("Forget saved schedule",()=>{
      localStorage.removeItem(key);result.textContent="Saved draft removed; current inputs unchanged.";library.refresh();
    })
  );
  parent.append(row);
  const library=mountPortableSourceLibrary(parent,{model,feature,target,isCurrent});
}
