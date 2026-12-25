// No implicit E substitution. Reference values loaded from the same static
// file as the native receipt; a user action is necessary to adopt one.
let pending;
export function loadStiffnessReferences(){
  if(!pending)pending=fetch("../data/material_stiffness_reference.json").then(r=>{if(!r.ok)throw Error("Material reference unavailable");return r.json()}).then(d=>{
    if(d.schema!=="steel-sections/material-stiffness-reference-v1"||Object.values(d.references??{}).some(r=>!Number.isFinite(r.E_mpa)||r.E_mpa<=0||!r.source))throw Error("Invalid material reference catalogue");return d.references;
  }).catch(e=>{pending=null;throw e});
  return pending;
}
export function declaredStiffnessBasis({code,E,previousCode,previousE,old,reference,accepted=false,reason=""}){
  if(typeof E!=="number"||!Number.isFinite(E)||E<=0)throw Error("Positive finite elastic modulus required.");
  if(accepted){
    if(!reference||Math.abs(E-reference.E_mpa)>1e-9)throw Error("Selected source reference changed; review again.");
    return {mode:"ACCEPTED_REFERENCE",code_basis:code,E_mpa:E,source:reference.source,reference_status:reference.reference_status};
  }
  if(E!==previousE||reason.trim())return {mode:"PROJECT_OVERRIDE",code_basis:code,E_mpa:E,source:reason.trim()||"Explicit project input; supporting source not declared"};
  if(code!==previousCode)return {mode:"RETAINED_EXISTING",code_basis:code,E_mpa:E,source:"Previous model value retained on code change; not an adopted nominal value"};
  return old??null;
}
