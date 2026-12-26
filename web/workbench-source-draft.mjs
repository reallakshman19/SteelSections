import {mountSourceRecordActions} from "./workbench-source-records.mjs";
// Source custody for existing engineering forms. Parsing and population are
// deliberately separate from canonical edits and from engineering validation.
const own=(o,k)=>Object.hasOwn(o,k);
const numeric=/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;

export function parseSourceDraft(text,target,schema){
  if(typeof text!=="string"||!text.trim())throw Error("Paste explicit source fields.");
  let data;
  if(text.trimStart().startsWith("{")){
    // JSON is deliberately not accepted: duplicate JSON properties are
    // indistinguishable after parsing. TSV keeps every source cell auditable.
    throw Error("Use two-column TSV (field, value), one field per line.");
  }
  data=Object.create(null);
  for(const row of text.replace(/\r?\n$/, "").split(/\r?\n/)){
    if(!row.trim())continue;
    const cells=row.split("\t");
    if(cells.length!==2)throw Error("Each source row requires exactly two tab-separated cells.");
    const [key,value]=cells;
    if(!key||own(data,key))throw Error("Duplicate or blank source field: "+key);
    data[key]=value;
  }
  if(data.target!==target)throw Error("Source target does not match "+target+".");
  const entries=[];
  for(const [key,raw] of Object.entries(data)){
    if(["target","source"].includes(key))continue;
    if(!own(schema,key))throw Error("Unknown source field: "+key);
    const spec=schema[key];
    if(raw===""&&!spec.allowBlank)throw Error("Explicit value required: "+key);
    let value=raw;
    if(spec.kind==="number"&&raw!==""){
      if(!numeric.test(raw)||!Number.isFinite(Number(raw))||(Number(raw)===0&&/[1-9]/.test(raw.split(/[Ee]/)[0])))
        throw Error("Explicit finite number required: "+key);
      value=String(Number(raw));
    }else if(spec.kind==="boolean"){
      if(!["true","false"].includes(raw))throw Error("Use true or false for "+key+".");
      value=raw==="true";
    }else if(spec.kind==="choice"&&!spec.choices.includes(raw))throw Error("Unknown option for "+key+": "+raw);
    else if(spec.kind==="lines")value=raw.split(";").join("\n");
    entries.push([key,value]);
  }
  if(!entries.length)throw Error("Supply at least one engineering field.");
  return {target,source:data.source||"",entries};
}

// A descriptor only exposes controls explicitly registered by a feature.
export function sourceField(control,{allowBlank=false,kind=null}={}){
  kind??=control.type==="checkbox"?"boolean":control.tagName==="SELECT"?"choice":control.type==="number"?"number":"text";
  return {control,kind,allowBlank,choices:kind==="choice"?[...control.options].filter(o=>!o.disabled).map(o=>o.value):undefined};
}
export function populateSourceDraft(text,target,fields,isCurrent,validate=()=>{}){
  if(!isCurrent())throw Error("Model or target changed. Reopen the current editor and review the source again.");
  const staged=parseSourceDraft(text,target,fields);
  validate(staged);
  for(const [key] of staged.entries){
    const control=fields[key].control;
    if(!control.isConnected||control.disabled||control.readOnly)throw Error("Field no longer editable: "+key);
  }
  if(!isCurrent())throw Error("Model or target changed before population.");
  for(const [key,value] of staged.entries){
    const control=fields[key].control;
    if(control.type==="checkbox")control.checked=value;else control.value=value;
  }
  return staged;
}
export function mountSourceDraft(parent,{target,fields,isCurrent,onPopulate=()=>{},before=null,recordContext=null,validate=()=>{},description=null}){
  const doc=parent.ownerDocument,make=(tag,text)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
  const box=make("details");box.className="wb-source-draft";box.dataset.sourceDraft=target;
  box.append(make("summary","Paste source fields"));
  const guidance=make("p",description||"Paste two Excel columns (field and value). Target must match exactly. Omitted fields are unchanged; semicolons separate geometry rows. Review the existing draft before Apply.");
  const input=make("textarea");input.rows=4;input.setAttribute("aria-label","Source fields TSV");input.spellcheck=false;
  const example=make("pre","target\t"+target+"\nsource\t[optional document reference]\n"+Object.keys(fields).map(k=>k+"\t").join("\n"));
  example.className="wb-source-schema";const help=make("details");help.append(make("summary","Exact field keys / units in the form"),example);
  const result=make("output");result.setAttribute("aria-live","polite");
  const populate=make("button","Populate source draft");populate.type="button";populate.className="secondary";
  const clear=()=>{result.textContent="";};input.addEventListener("input",clear);
  populate.onclick=()=>{
    try{
      const staged=populateSourceDraft(input.value,target,fields,isCurrent,validate);
      onPopulate(staged);
      result.textContent=staged.entries.length+" explicit fields populated for "+target+(staged.source?" · "+staged.source:"")+". Draft only; review before applying.";
    }catch(e){result.textContent="REVIEW · "+(e.message||e);}
  };
  for(const {control} of Object.values(fields)){
    const changed=()=>{
      if(!box.isConnected){control.removeEventListener("input",changed);control.removeEventListener("change",changed);return;}
      if(result.textContent.includes("explicit fields populated"))result.textContent="Draft changed since source population; review current fields before applying.";
    };
    control.addEventListener("input",changed);control.addEventListener("change",changed);
  }
  box.append(guidance,input,populate,result,help);
  if(recordContext)mountSourceRecordActions(box,{...recordContext,target,input,result,isCurrent,parse:tsv=>{const staged=parseSourceDraft(tsv,target,fields);validate(staged);return staged;}});
  parent.insertBefore(box,before);return box;
}
