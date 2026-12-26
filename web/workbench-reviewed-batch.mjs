// A staged plan uses the existing domain planners; the canonical commit remains
// owned by the Workbench store (including environmental and load custody).
import {planBatchMemberReleases,planBatchMemberRotation} from "./workbench-canvas-geometry.mjs";
import {modelRecordDigest,recordKey} from "./workbench-source-records.mjs";
export const batchOperations=Object.freeze({"rotate-90":"Rotate +90°","rotate-minus-90":"Rotate −90°","pin-both":"Release local Ry/Rz at both ends","fix-both":"Fix local Ry/Rz at both ends"});
const sameIds=(a,b)=>a.length===b.length&&new Set(a).size===a.length&&a.every(x=>b.includes(x));
export function stageReviewedBatch(model,ids,operation,convertLegacyPins=false){
  if(!Object.hasOwn(batchOperations,operation))throw Error("Choose an explicit batch operation.");
  const rotate=operation.startsWith("rotate");
  const legacy=!rotate&&model.members.some(m=>ids.includes(m.id)&&m.pinned);
  if(legacy&&!convertLegacyPins)throw Error("Preview requires explicit confirmation to convert these legacy axial-only ties into frame members.");
  const plan=rotate?planBatchMemberRotation(model,{memberIds:ids,deltaDeg:operation==="rotate-90"?90:-90,instanceOverride:true}):
    planBatchMemberReleases(model,{memberIds:ids,mode:operation,instanceOverride:true,convertLegacyPins:legacy&&convertLegacyPins});
  const describe=m=>rotate?String(m.rotation_deg??0)+"°":
    ["i","j"].map(e=>e+" Ry/Rz "+(m["releases_"+e]??Array(6).fill(false)).slice(4,6).map(v=>v?"released":"fixed").join("/")).join(" · ")+(m.pinned?" · axial-only tie":"");
  const changes=ids.map(id=>({id,before:describe(model.members.find(m=>m.id===id)),after:describe(plan.model.members.find(m=>m.id===id))}));
  return {base:model,ids:[...ids],operation,plan,changes,reason:rotate?"canvas_batch_rotate":"canvas_batch_release"};
}
export function assertReviewedBatch(stage,model,ids,operation,canEdit){
  if(!stage||!canEdit||stage.base!==model||!sameIds(stage.ids,ids)||stage.operation!==operation)
    throw Error("Selection, operation or model changed since preview. Review current targets again; no changes applied.");
  return stage;
}
export function openReviewedBatch({document:doc,getModel,getIds,select,commit,canEdit,onStatus}){
  doc.querySelector("[data-reviewed-batch]")?.remove();
  const make=(tag,text)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
  const dialog=make("dialog");dialog.dataset.reviewedBatch="true";dialog.className="wb-reviewed-batch";dialog.setAttribute("aria-label","Review exact member batch");
  const title=make("h3","Review exact member batch"),operation=make("select");operation.setAttribute("aria-label","Reviewed batch operation");
  operation.append(new Option("Choose operation",""),...Object.entries(batchOperations).map(([v,t])=>new Option(t,v)));
  const count=make("p"),table=make("div"),status=make("output");status.setAttribute("aria-live","polite");
  const legacy=make("input");legacy.type="checkbox";const legacyLabel=make("label"," Confirm legacy axial-only tie conversion if needed");legacyLabel.prepend(legacy);
  const name=make("input");name.placeholder="Schedule reference / name";name.setAttribute("aria-label","Batch schedule reference");
  const saved=make("p");let staged=null,working=false;
  const button=(label,fn)=>{const b=make("button",label);b.type="button";b.onclick=async()=>{if(working)return;working=true;try{await fn()}catch(e){status.textContent="REVIEW · "+(e.message||e);}finally{working=false}};return b;};
  const invalidate=()=>{staged=null;table.replaceChildren();status.textContent="Review current targets before applying.";};
  operation.onchange=invalidate;legacy.onchange=invalidate;
  const review=()=>{invalidate();if(!canEdit())throw Error("Review pending canonical JSON edits first.");
    const model=getModel(),ids=getIds();staged=stageReviewedBatch(model,ids,operation.value,legacy.checked);count.textContent=ids.length+" exact members";
    const t=make("table"),h=t.createTHead().insertRow();for(const x of ["Member ID","Before","Proposed"])h.append(make("th",x));
    const body=t.createTBody();for(const r of staged.changes){const row=body.insertRow();for(const x of [r.id,r.before,r.after])row.insertCell().textContent=x;}
    table.append(t);status.textContent=staged.plan.warnings.join(" ")+" Preview only; no canonical changes.";
  };
  const current=()=>assertReviewedBatch(staged,getModel(),getIds(),operation.value,canEdit());
  const key=()=>recordKey(getModel(),"reviewed-batch",name.value.trim());
  const row=make("div");row.className="wb-tools";
  row.append(button("Review batch",review),button("Apply reviewed batch",()=>{
      const s=current();commit(s.plan.model,s.reason);select(s.ids);onStatus("Applied reviewed batch to "+s.ids.length+" exact members. "+s.plan.warnings.join(" "));dialog.close();
    }),button("Close",()=>dialog.close()));
  const persistence=make("div");persistence.className="wb-tools";
  persistence.append(name,button("Save reviewed batch",async()=>{
    const s=current(),ref=name.value.trim();if(!ref)throw Error("Enter a batch schedule reference.");
    const model_sha256=await modelRecordDigest(s.base);current();if(name.value.trim()!==ref)throw Error("Schedule reference changed; review again.");
    localStorage.setItem(key(),JSON.stringify({schema:"workbench-reviewed-batch/1",project:s.base.project_id??null,source:ref,
      model_sha256,ids:s.ids,operation:s.operation,saved_at:new Date().toISOString()}));
    saved.textContent="Saved exact target set and operation · "+ref+" · "+model_sha256.slice(0,12)+".";
  }),button("Load saved batch",async()=>{
    const model=getModel(),ref=name.value.trim();if(!ref)throw Error("Enter a saved schedule reference.");
    const raw=localStorage.getItem(key());if(!raw)throw Error("No saved batch with this project and reference.");
    const r=JSON.parse(raw);
    if(r.schema!=="workbench-reviewed-batch/1"||r.project!==(model.project_id??null)||r.source!==ref||
      !Array.isArray(r.ids)||!r.ids.length||new Set(r.ids).size!==r.ids.length||
      !r.ids.every(id=>model.members.some(m=>m.id===id))||!Object.hasOwn(batchOperations,r.operation))
      throw Error("Saved batch has missing or invalid exact targets; review on the original model.");
    const digest=await modelRecordDigest(model);if(getModel()!==model||name.value.trim()!==ref)throw Error("Model or reference changed while reading saved batch.");
    invalidate();select(r.ids);operation.value=r.operation;legacy.checked=false;count.textContent=r.ids.length+" exact members";
    saved.textContent=digest===r.model_sha256?"Saved batch matches this model. Review current targets.":"REVIEW · Original snapshot differs; exact IDs selected, but a new preview and Apply are required.";
  }),button("Forget saved batch",()=>{if(!name.value.trim())throw Error("Enter a saved schedule reference.");localStorage.removeItem(key());saved.textContent="Saved batch removed; model unchanged.";}));
  count.textContent=getIds().length+" exact members";dialog.append(title,count,operation,legacyLabel,row,table,status,persistence,saved);
  dialog.addEventListener("close",()=>dialog.remove());doc.body.append(dialog);dialog.show();return dialog;
}
