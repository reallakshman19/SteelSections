// Explicit one-way elastic strip, identical bending primitive to core/plate_strip_reference.py.
// No automatic effective width, lever, force direction, allowable or host capacity.
const finite=n=>typeof n==="number"&&Number.isFinite(n);
const missing=n=>n==null||n==="";
const result=(status,message,more={})=>({status,message,...more});
export function stripForceKey(id,caseName,component){return JSON.stringify([id,caseName,component]);}
export function validStripForceKey(key){
 if(typeof key!=="string"||key.length>360)return false;
 try{const v=JSON.parse(key);return Array.isArray(v)&&v.length===3&&v.slice(0,2).every(x=>typeof x==="string"&&x.length>0&&x.length<=120)&&["FX","FY","FZ"].includes(v[2])&&JSON.stringify(v)===key;}catch{return false;}
}
export function supportStripContext(model,recipe,sectionRows){
 const sectionByRole=Object.create(null),forceOptions=[];
 for(const [role,name] of Object.entries(recipe?.sections??{})){
  if(!["post","beam","brace"].includes(role))continue;
  const embedded=(model?.custom_sections??[]).filter(r=>r.name===name),catalogue=(sectionRows??[]).filter(r=>r.name===name&&!r.custom&&!r.case_custom);
  if(embedded.length===1&&!catalogue.length)sectionByRole[role]=embedded[0];
  else if(!embedded.length&&catalogue.length===1)sectionByRole[role]=catalogue[0];
 }
 const memberIds=recipe?.ids?.members??[],portIds=recipe?.ids?.joint_ports??[];
 for(const l of model?.interface_loads??[]){
  if(!(l.target_type==="member"&&memberIds.includes(l.target_id)||l.target_type==="port"&&portIds.includes(l.target_id)))continue;
  for(const [caseName,action] of Object.entries(l.actions_by_case??{}))for(const component of ["FX","FY","FZ"]){
   const key=stripForceKey(l.id,caseName,component),value=action[component];
   if(validStripForceKey(key)&&finite(value))forceOptions.push({key,value,label:l.id+" · raw case "+caseName+" · "+component+" = "+value+" kN",target:l.target_id});
  }
 }
 return {sectionByRole,forceOptions};
}
export function evaluateLocalStrip(input={},context={}){
 let t=input.strip_thickness_mm,f=input.strip_force_kn;
 let thicknessBasis="Explicit actual thickness",forceBasis="Explicit signed normal force";
 if(input.thickness_role){
  const role=input.thickness_role,property=input.thickness_property,section=context.sectionByRole?.[role];
  if(!section||!["t","T"].includes(property)||!finite(section[property])||section[property]<=0)return result("NOT_EVALUATED","Mapped section or web/flange property unavailable; choose the actual thickness. No manual fallback.");
  t=section[property]*1000;thicknessBasis=role+" · "+section.name+" · "+property;
 }
 if(input.force_ref){
  const hit=(context.forceOptions??[]).filter(x=>x.key===input.force_ref);
  if(hit.length!==1||!finite(hit[0].value))return result("NOT_EVALUATED","Mapped actual load component unavailable or ambiguous. No manual fallback.");
  f=hit[0].value;forceBasis=hit[0].label+" · "+hit[0].target;
 }
 const b=input.strip_width_mm,L=input.strip_lever_mm;
 if([t,f,b,L].some(missing))return result("NOT_EVALUATED","Choose actual thickness and force, and enter the effective strip width and load lever.");
 if(![t,f,b,L].every(finite)||t<=0||b<=0||L<=0)return result("INVALID","Strip dimensions must be positive; signed force may be zero.");
 const sigma=6*f*1000*L/(b*t*t),Z=b*t*t/6;
 if(!finite(sigma)||!finite(Z)||Z<=0)return result("INVALID","Strip inputs exceed numeric range.");
 const stress=Math.abs(sigma),base={stress_mpa:stress,signed_stress_mpa:Object.is(sigma,-0)?0:sigma,section_modulus_mm3:Z,thickness_mm:t,force_kn:f,thickness_basis:thicknessBasis,force_basis:forceBasis};
 if(missing(input.strip_allowable_mpa)||missing(input.source))return result("CALCULATED","Elastic one-way bending stress only. Supply a positive applicable allowable and its source to compare.",base);
 const allow=input.strip_allowable_mpa;
 if(!finite(allow)||allow<=0||typeof input.source!=="string"||!input.source.trim())return result("INVALID","Supply positive allowable stress and explicit source.",base);
 const ur=stress/allow;if(!finite(ur))return result("INVALID","Utilisation exceeds numeric range.",base);
 const extra={...base,allowable_mpa:allow,ur,source:input.source.trim()};
 return result(ur<=1?"MEETS_ENTERED_LIMIT":"ABOVE_ENTERED_MAXIMUM",ur<=1?"Meets entered one-way bending limit only.":"Exceeds entered one-way bending limit.",extra);
}
