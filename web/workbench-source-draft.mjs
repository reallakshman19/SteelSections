import {mountSourceRecordActions} from "./workbench-source-records.mjs";
import {readSourceRows} from "./workbench-source-record-core.mjs";
// Source custody for existing engineering forms. Parsing and population are
// deliberately separate from canonical edits and from engineering validation.
const own=(o,k)=>Object.hasOwn(o,k);
const numeric=/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;

export function parseSourceDraft(text,target,schema){
  schema=resolveSourceFields(schema);
  const data=readSourceRows(text);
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
  return {control,kind,allowBlank,
    get choices(){return kind==="choice"?[...control.options].filter(o=>!o.disabled&&!o.closest?.("optgroup")?.disabled).map(o=>o.value):undefined;},
    get label(){return control.getAttribute?.("aria-label")||control.closest?.("label")?.firstChild?.textContent?.trim()||"";}};
}
export function resolveSourceFields(fields){return typeof fields==="function"?fields():fields;}
function assertEditableFields(staged,fields){
  for(const [key] of staged.entries){
    const control=fields[key].control;
    if(!control?.isConnected||control.disabled||control.readOnly)throw Error("Field no longer editable: "+key);
  }
}
export function liveSourceSchema(fields,target){
  const available=Object.entries(resolveSourceFields(fields)).filter(([,spec])=>spec.control?.isConnected&&!spec.control.disabled&&!spec.control.readOnly);
  return {
    template:"target\t"+target+"\nsource\t[optional document reference]\n"+available.map(([key])=>key+"\t").join("\n"),
    requirements:available.map(([key,spec])=>key+" · "+(spec.label?spec.label+" · ":"")+
      (spec.kind==="choice"?"Options: "+spec.choices.map(v=>v===""?"[blank]":v).join(" | "):spec.kind)+(spec.allowBlank?" · blank allowed":" · explicit value")).join("\n")
  };
}
export function populateSourceDraft(text,target,fields,isCurrent,validate=()=>{}){
  if(!isCurrent())throw Error("Model or target changed. Reopen the current editor and review the source again.");
  fields=resolveSourceFields(fields);
  const staged=parseSourceDraft(text,target,fields);
  validate(staged);
  assertEditableFields(staged,fields);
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
  const example=make("pre"),requirements=make("pre");
  example.className=requirements.className="wb-source-schema";
  const help=make("details");
  help.append(make("summary","Exact field keys / units in the form"),example,make("div","Live field requirements"),requirements);
  const refreshSchema=()=>{if(help.open&&box.isConnected){const schema=liveSourceSchema(fields,target);example.textContent=schema.template;requirements.textContent=schema.requirements;}};
  help.addEventListener("toggle",refreshSchema);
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
  // Delegate current controls, including rows created/removed after mounting.
  const changed=e=>{
    if(!box.isConnected){for(const type of ["input","change","click"])parent.removeEventListener(type,changed);return;}
    if(box.contains(e.target))return;
    if(e.type==="click"){if(help.open)queueMicrotask(refreshSchema);return;}
    if(Object.values(resolveSourceFields(fields)).some(v=>v.control===e.target)){
      if(result.textContent.includes("explicit fields populated"))result.textContent="Draft changed since source population; review current fields before applying.";
      refreshSchema();
    }
  };
  for(const type of ["input","change","click"])parent.addEventListener(type,changed);
  box.append(guidance,input,populate,result,help);
  if(recordContext)mountSourceRecordActions(box,{...recordContext,target,input,result,isCurrent,parse:tsv=>{const live=resolveSourceFields(fields),staged=parseSourceDraft(tsv,target,live);validate(staged);assertEditableFields(staged,live);return staged;}});
  parent.insertBefore(box,before);return box;
}
