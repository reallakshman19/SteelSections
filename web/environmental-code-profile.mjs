// P1: immutable registry of supported project-input mode and *unqualified*
// code intents. No environmental calculation, hazard lookup or code coefficients here.
export const ENVIRONMENTAL_CONTRACT = "steel-sections/environmental-load-basis/v1";
export const ENVIRONMENTAL_REGISTRY_REVISION = "WS01-R1";
export const ENVIRONMENTAL_META_KEY = "environmental_load_basis";
const profile = (id,label,edition,qualification) => Object.freeze({id,label,edition,qualification});
export const ENVIRONMENTAL_PROFILES = Object.freeze([
  profile("PROJECT_INPUT","Project-approved explicit inputs (not a code calculation)",null,"PROJECT_INPUT_ONLY"),
  profile("ASCE_7_10","ASCE/SEI 7-10 (intent only)","ASCE/SEI 7-10","UNQUALIFIED"),
  profile("ASCE_7_16","ASCE/SEI 7-16 (intent only)","ASCE/SEI 7-16","UNQUALIFIED"),
  profile("ASCE_7_22","ASCE/SEI 7-22 (intent only)","ASCE/SEI 7-22","UNQUALIFIED"),
  profile("EUROCODE_PROJECT","Eurocode (adopted edition/annex, intent only)",null,"UNQUALIFIED"),
  profile("IS_INDUSTRIAL_PROJECT","Indian industrial provisions (intent only)",null,"UNQUALIFIED"),
  profile("LEGACY_PROJECT","Legacy/project-specific standard (intent only)",null,"UNQUALIFIED"),
]);
export const STRUCTURAL_CLASSES = Object.freeze([
  ["SELF_FOUNDED_RACK","Self-founded pipe rack / support"],
  ["BUILDING_SUPPORTED","Building-supported component / pipe support"],
  ["EQUIPMENT_FRAME","Equipment frame / support (classification to be verified)"],
  ["OTHER_UNVERIFIED","Other / classification not established"],
].map(Object.freeze));
export const ENV_MODES=Object.freeze([["NOT_IN_SCOPE","Not in scope (explicit)"],["APPROVED_INPUT","Project-approved physical input"],["CODE_REQUESTED","Code calculation requested (not qualified)"]].map(Object.freeze));
export const LOAD_LEVELS=Object.freeze([["SERVICE","Service-level"],["CHARACTERISTIC","Characteristic / nominal"],["STRENGTH","Strength-level"],["PROJECT_DEFINED","Project-defined (explain source basis)"]].map(Object.freeze));
const HAZARD_UNITS = Object.freeze({wind:Object.freeze(["kPa","Pa"]),seismic:Object.freeze(["m/s²","g"])});
const isObject=x=>!!x&&typeof x==="object"&&!Array.isArray(x);
const nonblank=x=>typeof x==="string"&&x.trim().length>0;
const option=(options,x)=>options.some(([k])=>k===x);
const message=(path,description)=>({path,description});
const exactKeys=(obj,keys,path,issues)=>{for(const k of Object.keys(obj))if(!keys.includes(k))issues.push(message(path+"."+k,"Unknown field in this schema version; no silent interpretation."));};
export const getEnvironmentalProfile=id=>ENVIRONMENTAL_PROFILES.find(x=>x.id===id)??null;

// Text from a visible numeric input is parsed exactly once at the UI boundary.
// A serialized basis must already contain finite numbers, never strings/booleans.
// Reject underflow and explicit negative magnitudes; direction is separate later.
export function parsePhysicalMagnitude(text) {
  if(typeof text!=="string"||!text.trim()||!/^\+?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(text.trim()))
    throw Error("Enter an explicit non-negative finite number; blank, negative and non-numeric input are not values.");
  const n=Number(text);
  if(!Number.isFinite(n)||n<0||(n===0&&/[1-9]/.test(text.trim().split(/[eE]/)[0])))throw Error("Magnitude is non-finite or outside the representable range.");
  return n;
}

function inspectHazard(name,h,profileId) {
  const issues=[],path=name;
  if(!isObject(h))return [message(path,"Explicit hazard scope is required.")];
  exactKeys(h,["mode","value","unit","load_level","source_ref"],path,issues);
  if(!option(ENV_MODES,h.mode))issues.push(message(path+".mode","Choose explicit scope; omission is not zero."));
  if(h.mode==="APPROVED_INPUT"){
    if(typeof h.value!=="number"||!Number.isFinite(h.value)||h.value<0)issues.push(message(path+".value","Explicit non-negative finite physical input required."));
    if(!HAZARD_UNITS[name].includes(h.unit))issues.push(message(path+".unit","Choose the original physical input unit."));
    if(!option(LOAD_LEVELS,h.load_level))issues.push(message(path+".load_level","Declare input load level; do not factor twice."));
    if(!nonblank(h.source_ref))issues.push(message(path+".source_ref","Reference the approved source or calculation."));
  }else if(h.mode==="CODE_REQUESTED"){
    if(profileId==="PROJECT_INPUT")issues.push(message(path+".mode","Project-input profile has no code calculation. Select a code intent or explicit approved input."));
    if(h.value!==null||h.unit!==null||h.load_level!==null)issues.push(message(path,"Code intent must not contain a guessed physical value or load level."));
    if(!nonblank(h.source_ref))issues.push(message(path+".source_ref","Record intended project/code authority; no hazard is inferred."));
  }else if(h.mode==="NOT_IN_SCOPE"){
    if(h.value!==null||h.unit!==null||h.load_level!==null||h.source_ref!==null)issues.push(message(path,"Out-of-scope hazard must not carry active numerical values."));
  }
  return issues;
}
export function inspectEnvironmentalBasis(raw,model) {
  if(!isObject(raw))return [message("environmental_load_basis","A versioned basis record is required.")];
  const p=getEnvironmentalProfile(raw.profile_id),issues=[];
  exactKeys(raw,["schema","registry_revision","profile_id","edition","jurisdiction","authority_ref","amendments","structure_class","project_id","resistance_basis","wind","seismic","review"],"basis",issues);
  if(isObject(raw.review))exactKeys(raw.review,["confirmed","note"],"review",issues);
  if(raw.schema!==ENVIRONMENTAL_CONTRACT)issues.push(message("schema","Unknown environmental basis schema; do not migrate automatically."));
  if(raw.registry_revision!==ENVIRONMENTAL_REGISTRY_REVISION)issues.push(message("registry_revision","Unknown registry version; review separately."));
  if(!p)issues.push(message("profile_id","Unknown profile; no fallback."));
  if(!nonblank(raw.edition)||p?.edition&&p.edition!==raw.edition)issues.push(message("edition","Declare matching exact code edition or project-specific revision."));
  if(!nonblank(raw.jurisdiction))issues.push(message("jurisdiction","Declare project jurisdiction; no geographic inference."));
  if(!nonblank(raw.authority_ref))issues.push(message("authority_ref","Declare approved local/project authority and source reference."));
  if(!nonblank(raw.amendments))issues.push(message("amendments","Record amendments, National Annex or explicitly state none/not applicable."));
  if(!option(STRUCTURAL_CLASSES,raw.structure_class))issues.push(message("structure_class","Choose explicit structural classification."));
  if(!nonblank(raw.project_id)||raw.project_id!==model?.project_id)issues.push(message("project_id","Record is bound to a different or unspecified project; review again."));
  if(!nonblank(raw.resistance_basis)||raw.resistance_basis!==model?.code_basis)issues.push(message("resistance_basis","Model resistance basis changed; record must be explicitly reviewed again."));
  issues.push(...inspectHazard("wind",raw.wind,raw.profile_id),...inspectHazard("seismic",raw.seismic,raw.profile_id));
  if(!isObject(raw.review)||raw.review.confirmed!==true||!nonblank(raw.review.note))issues.push(message("review","Explicit review confirmation and reason required."));
  return issues;
}
export function environmentalBasisState(model) {
  const saved=model?.metadata?.[ENVIRONMENTAL_META_KEY];
  if(saved===undefined)return {status:"ABSENT",issues:[],profile:null};
  const issues=inspectEnvironmentalBasis(saved,model),p=getEnvironmentalProfile(saved?.profile_id);
  if(issues.length)return {status:"HOLD_INVALID_OR_STALE",issues,profile:p};
  if(p?.qualification!=="PROJECT_INPUT_ONLY")return {status:"HOLD_UNQUALIFIED_PROFILE",issues:[],profile:p};
  if(saved.structure_class==="OTHER_UNVERIFIED")return {status:"HOLD_UNVERIFIED_CLASSIFICATION",issues:[],profile:p};
  return {status:"RECORDED_PROJECT_INPUT_ONLY",issues:[],profile:p};
}
export function recordEnvironmentalBasis(model,basis,{confirmed=false}={}) {
  if(confirmed!==true)throw Error("Explicit confirmation required; no change applied.");
  const issues=inspectEnvironmentalBasis(basis,model);
  if(issues.length)throw Error(issues.map(i=>i.path+": "+i.description).join("\n"));
  // Only metadata changes; load actions, combinations, material basis, solver
  // settings, defaults and all physical geometry are exactly preserved.
  return {...model,metadata:{...model.metadata,[ENVIRONMENTAL_META_KEY]:structuredClone(basis)}};
}
