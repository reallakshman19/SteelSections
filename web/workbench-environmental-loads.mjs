import {ENVIRONMENTAL_CONTRACT,ENVIRONMENTAL_REGISTRY_REVISION,ENVIRONMENTAL_META_KEY,ENVIRONMENTAL_PROFILES,STRUCTURAL_CLASSES,ENV_MODES,LOAD_LEVELS,getEnvironmentalProfile,parsePhysicalMagnitude,inspectEnvironmentalBasis,environmentalBasisState,recordEnvironmentalBasis} from "./environmental-code-profile.mjs";

const element=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
const option=(key,label)=>new Option(label,key);
function createField(parent,key,label,{choices=null,placeholder="",value=""}={}){
  const wrap=element("label",label+" "),input=choices?element("select"):element("input");
  wrap.dataset.envField=key;input.dataset.env=key;input.setAttribute("aria-label",label);
  if(choices)input.replaceChildren(option("","Choose explicitly"),...choices.map(([k,v])=>option(k,v)));
  else {input.type="text";input.placeholder=placeholder;}
  input.value=String(value??"");
  wrap.append(input);parent.append(wrap);return {input,wrap};
}
const hint=(text)=>{const p=element("p",text);p.className="muted";return p;};
const action=(name,key)=>{const b=element("button",name);b.type="button";b.dataset.env=key;b.className="secondary";return b;};
const textOrBlank=x=>typeof x==="string"?x:"";
const numericOrBlank=x=>typeof x==="number"&&Number.isFinite(x)?String(x):"";

// Owns one panel. Preview and apply do not calculate or generate a load; they
// record a project-bound basis only. Stale drafts never overwrite a newer model.
export function mountEnvironmentalLoads(host,{getModel,onCommit,onStatus}){
  let base=getModel(),dirty=false,previewed=null;
  const h=element("p","Record the project load basis first. This card records basis only; use separate reviewed generation tools. It does not change design code or qualify any code profile.");
  h.className="muted";
  const status=element("p");status.dataset.env="state";status.setAttribute("role","status");
  const fields=element("div");fields.className="wb-entity-fields";
  const profile=createField(fields,"profile","Environmental profile",{choices:ENVIRONMENTAL_PROFILES.map(x=>[x.id,x.label])});
  const edition=createField(fields,"edition","Exact edition / project revision");
  const jurisdiction=createField(fields,"jurisdiction","Project jurisdiction");
  const amendments=createField(fields,"amendments","Amendments / National Annex",{placeholder:"explicitly state none or not applicable"});
  const authority=createField(fields,"authority","Approved authority / project reference");
  const classification=createField(fields,"classification","Structure classification",{choices:STRUCTURAL_CLASSES});
  const resistance=element("p");resistance.dataset.env="resistance";
  function hazard(title,key,units){
    const box=element("fieldset"),legend=element("legend",title);
    box.append(legend);const group=element("div");group.className="wb-entity-fields";box.append(group);
    const mode=createField(group,key+"-mode",title+" scope",{choices:ENV_MODES});
    const value=createField(group,key+"-value",key==="wind"?"Approved wind pressure":"Approved equivalent-static acceleration",{placeholder:"no assumed value"});
    value.input.inputMode="decimal";
    const unit=createField(group,key+"-unit",title+" original input unit",{choices:units.map(x=>[x,x])});
    const level=createField(group,key+"-level",title+" load level",{choices:LOAD_LEVELS});
    const source=createField(group,key+"-source",title+" source / basis reference");
    const sync=()=>{const m=mode.input.value;for(const f of [value,unit,level])f.wrap.hidden=m!=="APPROVED_INPUT";source.wrap.hidden=!["APPROVED_INPUT","CODE_REQUESTED"].includes(m);};
    mode.input.addEventListener("change",sync);return {box,mode,value,unit,level,source,sync};
  }
  const wind=hazard("Wind","wind",["kPa","Pa"]),seismic=hazard("Seismic","seismic",["m/s²","g"]);
  const reviewFields=element("div");reviewFields.className="wb-entity-fields";
  const review=createField(reviewFields,"review-note","Review reason / source decision");
  const previewButton=action("Preview environmental basis","preview"),apply=action("Apply reviewed basis (no loads)","apply"),reload=action("Reload saved basis / discard draft","reload");
  apply.disabled=true;
  const confirmation=element("label"),check=element("input");confirmation.className="wb-env-confirm";check.type="checkbox";check.dataset.env="confirm";check.setAttribute("aria-label","Confirm environmental basis review");
  confirmation.append(check,document.createTextNode(" I have reviewed the declared authority, units, classification and input load level."));
  const pre=element("pre");pre.dataset.env="preview-record";pre.hidden=true;pre.className="wb-env-preview";
  const controls=element("div");controls.className="actions";controls.append(previewButton,apply,reload);
  host.replaceChildren(h,status,resistance,fields,wind.box,seismic.box,reviewFields,confirmation,controls,pre,
    hint("A code intent remains HOLD until its edition and applicable method are independently qualified. Imported pipe reactions retain their existing case identities. No hazard is inferred from coordinates or loads."));
  function syncProfile(){
    const p=getEnvironmentalProfile(profile.input.value);
    edition.input.readOnly=!!p?.edition;
    if(p?.edition)edition.input.value=p.edition;
  }
  function invalidate(){previewed=null;pre.hidden=true;apply.disabled=true;check.checked=false;dirty=true;status.textContent=base===getModel()?"Draft changed; preview and review before applying.": "HOLD: model changed after this draft started. Reload saved basis before applying.";}
  host.addEventListener("input",e=>{if(e.target===check){apply.disabled=!previewed||!check.checked||getModel()!==base;return;}if(e.target.dataset.env)invalidate();});
  host.addEventListener("change",e=>{if(e.target===check){apply.disabled=!previewed||!check.checked||getModel()!==base;return;}if(e.target.dataset.env){if(e.target===profile.input){const p=getEnvironmentalProfile(profile.input.value);edition.input.value=p?.edition??"";syncProfile();}invalidate();}});
  function setHazard(h,raw){
    h.mode.input.value=textOrBlank(raw?.mode);
    h.value.input.value=numericOrBlank(raw?.value);
    h.unit.input.value=textOrBlank(raw?.unit);
    h.level.input.value=textOrBlank(raw?.load_level);
    h.source.input.value=textOrBlank(raw?.source_ref);
    h.sync();
  }
  function renderSaved(){
    base=getModel();dirty=false;previewed=null;pre.hidden=true;check.checked=false;apply.disabled=true;
    const raw=base?.metadata?.[ENVIRONMENTAL_META_KEY];
    profile.input.value=textOrBlank(raw?.profile_id);edition.input.value=textOrBlank(raw?.edition);syncProfile();
    jurisdiction.input.value=textOrBlank(raw?.jurisdiction);amendments.input.value=textOrBlank(raw?.amendments);
    authority.input.value=textOrBlank(raw?.authority_ref);classification.input.value=textOrBlank(raw?.structure_class);
    review.input.value=textOrBlank(raw?.review?.note);setHazard(wind,raw?.wind);setHazard(seismic,raw?.seismic);
    resistance.textContent="Existing resistance basis (unchanged): "+String(base?.code_basis??"unknown");
    const s=environmentalBasisState(base);
    status.textContent=s.status==="ABSENT"?"No environmental basis recorded. No loads generated.":s.status+(s.issues.length?": "+s.issues.map(i=>i.path+" — "+i.description).join("; "):" — basis only; see separate action register.");
  }
  function readHazard(h){
    const mode=h.mode.input.value;
    if(mode==="APPROVED_INPUT")return {mode,value:parsePhysicalMagnitude(h.value.input.value),unit:h.unit.input.value,load_level:h.level.input.value,source_ref:h.source.input.value.trim()};
    if(mode==="CODE_REQUESTED")return {mode,value:null,unit:null,load_level:null,source_ref:h.source.input.value.trim()};
    return {mode,value:null,unit:null,load_level:null,source_ref:null};
  }
  function draft(){
    return {schema:ENVIRONMENTAL_CONTRACT,registry_revision:ENVIRONMENTAL_REGISTRY_REVISION,
      profile_id:profile.input.value,edition:edition.input.value.trim(),jurisdiction:jurisdiction.input.value.trim(),
      amendments:amendments.input.value.trim(),authority_ref:authority.input.value.trim(),structure_class:classification.input.value,
      project_id:base.project_id,resistance_basis:base.code_basis,wind:readHazard(wind),seismic:readHazard(seismic),
      review:{confirmed:true,note:review.input.value.trim()}};
  }
  previewButton.onclick=()=>{
    try{
      if(getModel()!==base)throw Error("Model changed; reload saved basis before review.");
      const proposed=draft(),issues=inspectEnvironmentalBasis(proposed,base);
      if(issues.length)throw Error(issues.map(i=>i.path+": "+i.description).join("; "));
      previewed=proposed;pre.hidden=false;pre.textContent=JSON.stringify(proposed,null,2);
      check.checked=false;apply.disabled=true;
      const p=getEnvironmentalProfile(proposed.profile_id);
      status.textContent=p.qualification==="PROJECT_INPUT_ONLY"?"Preview only; no generated actions or code qualification. Confirm review to record the basis.":"Preview only; HOLD — code intent unqualified. Confirm to record intent, not calculated loads.";
    }catch(e){previewed=null;pre.hidden=true;apply.disabled=true;check.checked=false;status.textContent="HOLD: "+(e.message||String(e));}
  };
  apply.onclick=()=>{
    try{
      if(!previewed||!check.checked||getModel()!==base||JSON.stringify(draft())!==JSON.stringify(previewed))throw Error("Draft/model changed or review not confirmed; preview again.");
      const next=recordEnvironmentalBasis(base,previewed,{confirmed:true});dirty=false;
      onCommit(next,"environmental_basis_reviewed");renderSaved();onStatus?.("Environmental basis recorded; existing geometry, loads and solver settings unchanged. No load generation.");
    }catch(e){dirty=true;previewed=null;apply.disabled=true;status.textContent="HOLD: "+(e.message||String(e));}
  };
  reload.onclick=renderSaved;
  renderSaved();
  return {refresh(){if(getModel()===base)return;if(dirty){previewed=null;pre.hidden=true;check.checked=false;apply.disabled=true;status.textContent="HOLD: model changed; reload saved basis before reviewing this draft.";}else renderSaved();}};
}
