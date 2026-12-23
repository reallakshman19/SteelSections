// Local, owner-supplied support template snapshots and declared applicability details.
// No network, no solver or resistance claim. Documentary details never grant restraint credit.
export const SUPPORT_TEMPLATE_SCHEMA="steel-sections/support-template-catalogue-v1";
const KEY="steel-sections:support-templates:v1", MAX=4_000_000, LIMIT=400;
const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const str=(x,n=3000)=>typeof x==="string"&&x.length>0&&x.length<=n;
const finite=Number.isFinite;
const arrayFields=["members","joint_ports","supports","interface_loads","array_defs","array_instances","foundations","sleepers","custom_sections"];
function checkCriterion(r){
  if(!obj(r)||!str(r.id,80)||!(/^[A-Za-z][A-Za-z0-9_-]*$/).test(r.id)||["constructor","prototype"].includes(r.id)||!str(r.label,300)||!str(r.requirement)||!["number","choice","text"].includes(r.kind))throw Error("Invalid support criterion.");
  if(r.reference!==undefined&&!(typeof r.reference==="number"&&finite(r.reference))&&!str(r.reference,500))throw Error("Invalid mapped reference.");
  if(r.kind==="number"&&(!str(r.unit,40)||(!finite(r.min)&&!finite(r.max))||
     (r.min!==undefined&&!finite(r.min))||(r.max!==undefined&&!finite(r.max))||
     (finite(r.min)&&finite(r.max)&&r.min>r.max)))throw Error("Invalid numerical criterion limits.");
  if(r.kind==="choice"&&(!Array.isArray(r.options)||!r.options.length||r.options.length>12||r.options.some(x=>!str(x,100))||
    new Set(r.options).size!==r.options.length||!Array.isArray(r.allowed)||!r.allowed.length||r.allowed.some(x=>!r.options.includes(x))))throw Error("Invalid criterion choices.");
}
export function validateSupportCatalogue(raw){
  if(!obj(raw)||raw.schema!==SUPPORT_TEMPLATE_SCHEMA||!Array.isArray(raw.templates)||!raw.templates.length||raw.templates.length>LIMIT||
    new TextEncoder().encode(JSON.stringify(raw)).byteLength>MAX)throw Error("Expected a local support template catalogue (1–400 templates, ≤4 MB).");
  const ids=new Set();
  for(const t of raw.templates){
    if(!obj(t)||!str(t.id,160)||ids.has(t.id)||!str(t.label,300)||!str(t.family,120)||!str(t.source,300)||!str(t.basis)||
      !obj(t.model)||t.model.schema!=="steel-sections/workbench-v2"||!obj(t.model.metadata)||!str(t.model.project_id,160)||
      arrayFields.some(k=>!Array.isArray(t.model[k]))||!t.model.members.length||t.model.members.length>128||
      !Array.isArray(t.criteria)||!t.criteria.length||t.criteria.length>50)throw Error("Invalid, duplicate or unsupported template "+(t?.id??"")+".");
    ids.add(t.id);
    const keys=new Set();
    for(const r of t.criteria){checkCriterion(r);if(keys.has(r.id))throw Error("Duplicate criterion "+r.id);keys.add(r.id);}
    if(t.model.metadata.support_template_detail)throw Error("Catalogue models must not contain prior actual-detail entries.");
  }
  return structuredClone(raw);
}
export function readSupportCatalogue(storage){
  try{const s=storage.getItem(KEY);return s?validateSupportCatalogue(JSON.parse(s)):null;}catch{return null;}
}
export function saveSupportCatalogue(raw,storage){
  const valid=validateSupportCatalogue(raw);
  storage.setItem(KEY,JSON.stringify(valid)); // atomic replacement; on quota failure prior copy remains
  return valid;
}
export function removeSupportCatalogue(storage){storage.removeItem(KEY);}
export function instantiateSupportTemplate(t){
  const model=structuredClone(t.model);
  model.metadata.support_template_detail={id:t.id,label:t.label,family:t.family,source:t.source,basis:t.basis,criteria:structuredClone(t.criteria),actual:{}};
  return model;
}
export function criterionResult(r,value){
  if(value===undefined||value===null||value==="")return "NOT ENTERED";
  if(r.kind==="number"){
    if(typeof value!=="number"||!finite(value))return "INVALID";
    return (finite(r.min)&&value<r.min)||(finite(r.max)&&value>r.max)?"OUTSIDE DECLARED LIMIT":"WITHIN DECLARED LIMIT";
  }
  if(r.kind==="choice")return !r.options.includes(value)?"INVALID":r.allowed.includes(value)?"DECLARED CONDITION MET":"DECLARED CONDITION NOT MET";
  return typeof value==="string"&&value.trim()?"RECORDED · NOT EVALUATED":"NOT ENTERED";
}
export function applySupportDetails(model,values){
  const next=structuredClone(model),d=next.metadata?.support_template_detail;
  if(!obj(d)||!Array.isArray(d.criteria)||!obj(values))throw Error("No current template details.");
  const actual={};
  for(const r of d.criteria){checkCriterion(r);const v=Object.hasOwn(values,r.id)?values[r.id]:undefined;
    if(v===undefined||v===null||v==="")continue;
    if(criterionResult(r,v)==="INVALID"||(r.kind==="text"&&!str(v,1500)))throw Error("Invalid entry: "+r.label);
    actual[r.id]=v;
  }
  d.actual=actual;return next;
}
const el=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
const button=(text,fn)=>{const e=el("button",text);e.type="button";e.onclick=fn;return e;};
export function createSupportTemplatePanel(host,{getModel,onLoad,onCommit,onStatus,storage=()=>window.localStorage}){
  let catalogue=null,storageNote="";
  try{catalogue=readSupportCatalogue(storage());}catch{storageNote="Local browser storage unavailable.";}
  let selection="";
  const picker=el("div"),details=el("div"),notice=el("p"),file=el("input"),manage=el("details");
  manage.append(el("summary","Manage local catalogue"));manage.open=!catalogue;
  file.type="file";file.accept=".json,application/json";file.setAttribute("aria-label","Import private support template catalogue");
  const inputLabel=el("label","Import local catalogue once ");inputLabel.append(file);
  const templatePick=el("select");templatePick.setAttribute("aria-label","Support template");
  const preview=el("p"),loadBtn=button("Load editable model",()=>{try{
    const t=catalogue?.templates.find(t=>t.id===selection);if(!t)throw Error("Select a template.");
    onLoad(instantiateSupportTemplate(t));onStatus("Template loaded. Actual source details are not yet verified; solve independently.");
  }catch(e){onStatus(e.message);}});
  function populate(){
    const families=[...new Set((catalogue?.templates??[]).map(t=>t.family))].sort();
    const list=catalogue?.templates??[];
    const groups=families.map(f=>{const g=el("optgroup");g.label=f;g.append(...list.filter(t=>t.family===f).map(t=>new Option(t.label,t.id)));return g;});
    templatePick.replaceChildren(new Option("Select support template",""),...groups);
    templatePick.value=list.some(t=>t.id===selection)?selection:"";selection=templatePick.value;
    const t=list.find(t=>t.id===selection);preview.textContent=t?t.source+" · "+t.model.members.length+" analytical members.":"";
    loadBtn.disabled=!t;
    notice.textContent=(catalogue?catalogue.templates.length+" local templates. ":"No catalogue loaded. ")+storageNote;
  }
  templatePick.onchange=()=>{selection=templatePick.value;populate();};
  file.onchange=async()=>{try{
    const f=file.files[0];if(!f)return;if(f.size>MAX)throw Error("Catalogue exceeds 4 MB.");
    const candidate=validateSupportCatalogue(JSON.parse(await f.text()));
    try{catalogue=saveSupportCatalogue(candidate,storage());storageNote="Saved in this browser."; }
    catch{catalogue=candidate;storageNote="TEMPORARY ONLY — storage unavailable/full. Reimport next time.";}
    selection="";populate();manage.open=false;onStatus("Local catalogue imported. Select a template; current model unchanged.");
  }catch(e){onStatus(e.message);}finally{file.value="";}};
  const clear=button("Clear local catalogue",()=>{try{removeSupportCatalogue(storage());catalogue=null;selection="";storageNote="";populate();manage.open=true;onStatus("Catalogue cleared; current model unchanged.");}catch(e){onStatus("Cannot clear saved catalogue: "+e.message);}});
  manage.append(el("p","Private catalogue stays in this browser."),inputLabel,clear);
  const choiceRow=el("div");choiceRow.className="wb-support-template-choice";choiceRow.append(templatePick,loadBtn);
  picker.append(choiceRow,preview,notice,manage);
  host.replaceChildren(picker,details);populate();
  function refresh(){
    const model=getModel(),d=model.metadata?.support_template_detail;
    details.replaceChildren(el("h4","Current model · additional criteria"));
    if(!d){
      const legacy=model.metadata?.source_guidance_conditions;
      if(Array.isArray(legacy?.criteria)){details.append(el("p","Original source notes (reference only)"),...legacy.criteria.filter(x=>typeof x==="string").map(x=>el("p",x)));}
      else details.append(el("p","No source details associated with this model."));
      return;
    }
    try{
      if(!Array.isArray(d.criteria)||!obj(d.actual))throw Error("Malformed detail metadata.");
      const sourceBasis=el("details");sourceBasis.append(el("summary","Source and analytical boundaries"),el("p",d.label+" · "+d.source),el("p",d.basis));
      details.append(el("p","Mapped references require no actual entry to solve. Actual entries are declarations; recheck after model edits. Plate, weld and host resistance are not established."),sourceBasis);
      const table=el("table");table.className="wb-detail-table";
      const head=el("tr");for(const x of ["Criterion / mapped reference","Actual (optional)","Declared comparison"])head.append(el("th",x));table.append(head);
      const read={};
      for(const r of [...d.criteria].sort((a,b)=>(a.kind==="text")-(b.kind==="text"))){
        checkCriterion(r);
        const row=el("tr"),a=el("td"),b=el("td"),c=el("td");
        a.append(el("strong",r.label),el("p",r.requirement));
        if(r.reference!==undefined)a.append(el("p","Mapped reference: "+r.reference+(r.kind==="number"?" "+r.unit:"")));
        const input=el(r.kind==="choice"?"select":"input");
        if(r.kind==="choice")input.append(new Option("Not entered",""),...r.options.map(x=>new Option(x,x)));
        else {input.type=r.kind==="number"?"number":"text";if(r.kind==="number"){input.step="any";input.placeholder=r.unit;}else input.maxLength=1500;}
        input.setAttribute("aria-label",r.label);input.value=Object.hasOwn(d.actual,r.id)?d.actual[r.id]:"";
        const v=()=>input.value===""?"":r.kind==="number"?input.valueAsNumber:input.value;
        c.textContent=criterionResult(r,v());input.oninput=()=>{c.textContent=criterionResult(r,v());};
        read[r.id]=v;b.append(input);row.append(a,b,c);table.append(row);
      }
      const save=button("Save declared details (no solver change)",()=>{try{
        if(getModel()!==model)throw Error("Model changed; reopen criteria and review actual entries.");
        onCommit(applySupportDetails(model,Object.fromEntries(Object.entries(read).map(([k,f])=>[k,f()]))),"support_detail_edit");
        onStatus("Declared source details saved. No capacity or restraint credit applied.");
      }catch(e){onStatus(e.message);}});
      details.append(table,save);
    }catch(e){details.append(el("p","Cannot display source details: "+e.message));}
  }
  refresh();return {refresh};
}
