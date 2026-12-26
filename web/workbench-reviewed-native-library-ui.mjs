import {savedNativeBatchNames,NATIVE_BATCH_RECORD_PREFIX} from "./workbench-reviewed-native-library.mjs";
const el=(doc,tag,label)=>{const e=doc.createElement(tag);if(label!==undefined)e.textContent=label;return e;};
export function browserNativeBatchStorage(doc){
  try{return doc.defaultView?.localStorage??null;}catch{return null;}
}
export function mountNativeBatchPicker({anchor,getModel,open,onStatus}){
  const doc=anchor.ownerDocument,storage=browserNativeBatchStorage(doc);
  const label=el(doc,"label","Saved native batch "),select=el(doc,"select");
  select.dataset.wb="saved-native-batch";select.setAttribute("aria-label","Review saved native batch");
  label.style.maxWidth="100%";select.style.maxWidth="min(12rem,100%)";label.hidden=true;
  label.append(select);anchor.after(label);
  let projectBefore,namesBefore="";
  function refresh(){
    const project=getModel()?.project_id;
    if(!storage)return;
    try{
      const names=savedNativeBatchNames(storage,project),signature=JSON.stringify(names),changed=project!==projectBefore||signature!==namesBefore;
      projectBefore=project;namesBefore=signature;
      if(changed){
        const placeholder=el(doc,"option","Choose exact saved batch");placeholder.value="";select.replaceChildren(placeholder);
        for(const name of names){const option=el(doc,"option",name);option.value=name;select.append(option);}
      }
      label.hidden=!names.length;
    }catch(e){label.hidden=true;onStatus("Saved native batch library unavailable · "+(e.message||e));}
  }
  function refreshForProject(){if(getModel()?.project_id!==projectBefore)refresh();}
  select.onchange=()=>{const name=select.value;select.value="";if(name)open(name,storage);};
  doc.defaultView?.addEventListener("storage",e=>{if(!e.key||e.key.startsWith(NATIVE_BATCH_RECORD_PREFIX))refresh();});
  doc.defaultView?.addEventListener("steelsections-native-batch-library-changed",refresh);
  refresh();
  return {refresh,refreshForProject,storage};
}
export function nativeTargetLabel(t){
  if(t.family==="physical-stub")return t.host_member_id+" / "+t.load_id+" / station "+t.station_mm+" mm";
  if(t.family==="joint-connection")return t.member_id+" / "+t.end+" / "+t.type;
  return t.target_id;
}
export function renderNativeBatchCustody(doc,record,model,review){
  const host=el(doc,"section");
  host.append(el(doc,"p","Saved revision "+record.model_revision+" → current revision "+model.revision+" · canonical model "+review.modelStatus+" · "+record.source+"."));
  if(review.modelStatus==="stale")host.append(el(doc,"p","REVIEW · Saved revision/hash is stale. Inspect the new exact before/proposed records; saved text is not approval for current engineering inputs."));
  if(record.portable)host.append(el(doc,"p","Original "+record.portable.format.toUpperCase()+" artifact SHA-256: "+record.portable.source_sha256+"."));
  const details=el(doc,"details"),summary=el(doc,"summary","Saved-to-current exact native target custody");
  details.append(summary,el(doc,"p","Source SHA-256: "+record.source_sha256+" · saved canonical model SHA-256: "+record.model_sha256+"."));
  const list=el(doc,"ul");
  for(const r of review.comparisons){
    const item=el(doc,"li",r.identity.family+" · "+nativeTargetLabel(r.identity)+" · exact IDs retained"+
      (r.ownerChanged?" · owner/context changed":" · owner/context unchanged")+
      (r.beforeChanged?" · prior value changed":" · prior value unchanged"));
    const d=el(doc,"details");d.append(el(doc,"summary","Saved/current owner and prior-value witnesses"));
    const pre=el(doc,"pre",JSON.stringify({saved_owner:r.saved.owner,current_owner:r.current.owner,saved_before:r.saved.before,current_before:r.current.before},null,2));
    pre.style.whiteSpace="pre-wrap";pre.style.overflowWrap="anywhere";d.append(pre);item.append(d);
    if(r.ownerChanged||r.beforeChanged)details.open=true;
    list.append(item);
  }
  details.append(list);host.append(details);return host;
}
