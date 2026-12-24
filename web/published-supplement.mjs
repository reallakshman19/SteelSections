import {parseSectionCatalogue} from "./db-catalog.mjs";
export const PUBLISHED_SHA256_R01="7a3a97fac2078080d7d0fd007b7827c469b7e30b8cc78fa34b48b0911ff79605";
const prefix="SUP-R01 | ";
export const PUBLISHED_SHA256_R02="e1d91999b3bc637bff665b56f11d29e79edbc4e8a9b03f0f2dd99f84b23ec6a2";
const r02Types=new Map([
 ["SUP-R02 | EA 80x80x10 | AM/SCI",["EA","EA 80x80x10","BS EN 10056-1","principal u-u major, v-v minor",false]],
 ["SUP-R02 | HEA 160 | AM (elastic reference)",["UC","HEA 160","EN 10365","centroidal y-y major, z-z minor",true]],
 ["SUP-R02 | UPN 100 | AM (elastic reference)",["PFC","UPN 100","EN 10365","centroidal y-y major, z-z minor",true]],
]);
export const PUBLISHED_SHA256_US01="01363d8ae5a937aa803eaed88758c331c0a36ecffd8386e3973d7e34aac9d753";
const usNames=new Set(["W24x62","W21x48","W18x50","W14x132","W14x90","W14x82","W12x58","W10x33"].map(n=>"SUP-US01 | "+n+" | Nucor Skyline (elastic reference)"));
export const usReferenceName=name=>usNames.has(name);
export const publishedDigestForName=name=>typeof name==="string"&&name.startsWith(prefix)?PUBLISHED_SHA256_R01:r02Types.has(name)?PUBLISHED_SHA256_R02:usReferenceName(name)?PUBLISHED_SHA256_US01:null;
export const publishedRevision=name=>usReferenceName(name)?"US01":publishedDigestForName(name)===PUBLISHED_SHA256_R02?"R02":"R01";
export const elasticReferenceName=name=>r02Types.get(name)?.[4]===true||usReferenceName(name);
const nominal=name=>String(name).trim().toLowerCase().replaceAll("×","x").replace(/(\d+)\.0+(?=x|$)/g,"$1");
export const reservedPublishedName=name=>typeof name==="string"&&name.startsWith("SUP-");
const fields=["name","section_type","mass_kg_m","D","B","t","T","A","Ixx","Iyy","Zxx","Zyy","Sxx","Syy","rxx","ryy","J","u","x","source","source_line","root_radius_m","root_radius_source","forming_process"];
const csvValue=x=>x==null?"":'"'+String(x).replaceAll('"','""')+'"';
export function validatePublishedSupplement(doc,locked) {
  if(doc?.schema!=="steel-sections/published-supplement-v1"||doc.revision!=="R01"||!Array.isArray(doc.records)||!doc.records.length||!Array.isArray(locked)||!locked.length)throw Error("Invalid published supplement or absent locked catalogue");
  const used=new Set(locked.map(r=>nominal(r.name))),names=new Set(locked.map(r=>r.name));
  const rows=[];
  for(const r of doc.records){
    const f=r.section_type,ear=f==="EA",supplier=ear?"SCI":"Celsius 355";
    if(typeof r.nominal_designation!=="string"||r.name!==prefix+r.nominal_designation+" | "+supplier||r.nominal_designation.split(" ")[0]!==f||names.has(r.name)||used.has(nominal(r.nominal_designation)))throw Error("Duplicate published or protected section identity");
    const valid=ear?r.forming_process==="hot-rolled"&&r.product_standard==="BS EN 10056-1"&&r.axis_convention==="principal u-u major, v-v minor":
      ["CHS","RHS","SHS"].includes(f)&&r.forming_process==="hot-finished"&&r.product_standard==="EN 10210"&&r.axis_convention==="symmetric centroidal principal axes; xx major";
    if(!valid||!r.grade_scope||!r.source||!r.source_line||!Array.isArray(r.source_urls)||!r.source_urls.length||r.root_radius_m!==null||r.root_radius_source!==""||fields.some(k=>!Object.hasOwn(r,k)))throw Error("Unestablished process, axes, or provenance");
    for(const k of fields.slice(2,19)){
      const n=r[k],na=(["u","x"].includes(k)||ear&&["Sxx","Syy"].includes(k));
      if(n===null&&na)continue;if(typeof n!=="number"||!Number.isFinite(n)||n<=0)throw Error("Invalid published property "+k);
    }
    const parsed=parseSectionCatalogue(fields.join(",")+"\n"+fields.map(k=>csvValue(r[k])).join(",")+"\n")[0];
    names.add(r.name);used.add(nominal(r.nominal_designation));
    rows.push({...r,...parsed,published_supplement:true,supplement_sha256:PUBLISHED_SHA256_R01});
  }
  return rows;
}
export function validatePublishedSupplementR02(doc,locked){
 if(doc?.schema!=="steel-sections/published-supplement-v1"||doc.revision!=="R02"||!Array.isArray(doc.records)||!Array.isArray(locked)||!locked.length)throw Error("Invalid R02 catalogue");
 const names=new Set(locked.map(r=>r.name)),used=new Set(locked.map(r=>nominal(r.nominal_designation??r.name))),rows=[];
 const positive=x=>typeof x==="number"&&Number.isFinite(x)&&x>0;
 const close=(a,b)=>Math.abs(a-b)<=.02*Math.max(a,b);
 for(const r of doc.records){
  const spec=r02Types.get(r.name);
  if(!spec||names.has(r.name)||used.has(nominal(r.nominal_designation))||JSON.stringify([r.section_type,r.nominal_designation,r.product_standard,r.axis_convention,r.elastic_reference_only])!==JSON.stringify(spec))throw Error("Unknown or duplicate R02 identity/basis");
  if(r.forming_process!=="hot-rolled"||!r.grade_scope||!r.source||!r.source_line||!r.source_urls?.length||!r.source_unit_values||r.root_radius_m!==null||r.root_radius_source!==""||r.u!==null||r.x!==null||fields.some(k=>!Object.hasOwn(r,k)))throw Error("Invalid R02 provenance or inferred section properties");
  for(const k of fields.slice(2,17))if(!(positive(r[k])||(spec[0]==="EA"&&["Sxx","Syy"].includes(k)&&r[k]===null)))throw Error("Invalid R02 property "+k);
  if(!close(r.mass_kg_m,7850*r.A)||!close(r.rxx,Math.sqrt(r.Ixx/r.A))||!close(r.ryy,Math.sqrt(r.Iyy/r.A)))throw Error("R02 mass/radius inconsistency");
  names.add(r.name);used.add(nominal(r.nominal_designation));rows.push({...r,published_supplement:true,supplement_sha256:PUBLISHED_SHA256_R02});
 }
 if(rows.length!==r02Types.size)throw Error("Incomplete R02 batch");
 return rows;
}
// Source geometry supplement, deliberately not an AISC database or capacity.
export function validateUSReference(doc,locked){
 if(doc?.schema!=="steel-sections/published-supplement-v1"||doc.revision!=="US01"||!Array.isArray(doc.records)||!Array.isArray(locked)||!locked.length)throw Error("Invalid US reference catalogue");
 const names=new Set(locked.map(r=>r.name)),rows=[];
 const positive=x=>typeof x==="number"&&Number.isFinite(x)&&x>0;
 const close=(a,b,tol=.02)=>Math.abs(a-b)<=tol*Math.max(a,b);
 const inch=.0254;
 const units={mass_kg_m:["weight_lb_ft",.45359237/.3048,"weight_kg_m",1],D:["d_in",inch,"d_mm",1e-3],B:["bf_in",inch,"bf_mm",1e-3],t:["tw_in",inch,"tw_mm",1e-3],T:["tf_in",inch,"tf_mm",1e-3],
 A:["A_in2",inch**2,"A_mm2",1e-6],Ixx:["Ix_in4",inch**4,"Ix_million_mm4",1e-6],Iyy:["Iy_in4",inch**4,"Iy_million_mm4",1e-6],
 Zxx:["Sx_in3",inch**3,"Sx_thousand_mm3",1e-6],Zyy:["Sy_in3",inch**3,"Sy_thousand_mm3",1e-6],Sxx:["Zx_in3",inch**3,"Zx_thousand_mm3",1e-6],Syy:["Zy_in3",inch**3,"Zy_thousand_mm3",1e-6],
 rxx:["rx_in",inch,"rx_mm",1e-3],ryy:["ry_in",inch,"ry_mm",1e-3],J:["J_in4",inch**4,"J_thousand_mm4",1e-9]};
 for(const r of doc.records){
   if(!usReferenceName(r.name)||names.has(r.name)||r.name!=="SUP-US01 | "+r.nominal_designation+" | Nucor Skyline (elastic reference)"||r.section_type!=="UB"||r.elastic_reference_only!==true||r.forming_process!=="hot-rolled"||
      r.axis_convention!=="centroidal x-x major, y-y minor"||r.u!==null||r.x!==null||r.root_radius_m!==null||r.root_radius_source!==""||!r.source||!r.source_line||!r.source_urls?.length||!r.source_pdf_sha256||!r.grade_scope||!r.product_standard||fields.some(k=>!Object.hasOwn(r,k)))throw Error("US source identity or provenance invalid");
   const im=r.source_unit_values?.imperial,si=r.source_unit_values?.metric_printed;
   for(const [key,[ik,a,mk,b]] of Object.entries(units)){
     if(!positive(r[key])||!positive(im?.[ik])||!positive(si?.[mk])||!close(r[key],im[ik]*a,1e-12)||!close(r[key],si[mk]*b))throw Error("US source unit/property mismatch: "+key);
   }
   if(!close(r.mass_kg_m,7850*r.A)||!close(r.rxx,Math.sqrt(r.Ixx/r.A))||!close(r.ryy,Math.sqrt(r.Iyy/r.A))||!close(r.Zxx,2*r.Ixx/r.D)||!close(r.Zyy,2*r.Iyy/r.B))throw Error("US source section consistency check failed");
   names.add(r.name);rows.push({...r,published_supplement:true,supplement_sha256:PUBLISHED_SHA256_US01});
 }
 if(rows.length!==usNames.size)throw Error("Incomplete US reference batch");
 return rows;
}
export async function readUSReference(locked,fetcher=fetch){
 const response=await fetcher(new URL("../data/published_us_reference_r01.json",import.meta.url));
 if(!response.ok)throw Error("US reference catalogue HTTP "+response.status);
 const bytes=await response.arrayBuffer();
 if(!globalThis.crypto?.subtle)throw Error("Catalogue hash verification unavailable");
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
 if(digest!==PUBLISHED_SHA256_US01)throw Error("US reference hash mismatch");
 return validateUSReference(JSON.parse(new TextDecoder().decode(bytes)),locked);
}
export async function readPublishedSupplementR02(locked,fetcher=fetch) {
  const response=await fetcher(new URL("../data/published_supplement_r02.json",import.meta.url));
  if(!response.ok)throw Error("Published R02 catalogue HTTP "+response.status);
  const bytes=await response.arrayBuffer();if(!globalThis.crypto?.subtle)throw Error("Catalogue hash verification unavailable");
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
  if(digest!==PUBLISHED_SHA256_R02)throw Error("Published R02 hash mismatch");
  return validatePublishedSupplementR02(JSON.parse(new TextDecoder().decode(bytes)),locked);
}
export async function readPublishedSupplement(locked,fetcher=fetch) {
  const response=await fetcher(new URL("../data/published_supplement_r01.json",import.meta.url));
  if(!response.ok)throw Error("Published catalogue HTTP "+response.status);
  const bytes=await response.arrayBuffer();
  if(!globalThis.crypto?.subtle)throw Error("Catalogue hash verification unavailable");
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
  if(digest!==PUBLISHED_SHA256_R01)throw Error("Published section catalogue hash mismatch");
  return validatePublishedSupplement(JSON.parse(new TextDecoder().decode(bytes)),locked);
}

// Model saves carry the published digest only when a namespaced choice is used.
export function publishedBindings(names,rows,previous=null){
 const available=new Map(rows.filter(r=>r.published_supplement).map(r=>[r.name,r.supplement_sha256]));
 const result={};
 for(const name of [...new Set(names.filter(reservedPublishedName))].sort()){
  const expected=available.get(name);
  if(previous&&Object.hasOwn(previous,name)&&previous[name]!==publishedDigestForName(name))throw Error("Stale published section binding: "+name);
  if(!expected||expected!==publishedDigestForName(name))throw Error("Published section data unavailable: "+name);
  if(previous&&Object.hasOwn(previous,name)&&previous[name]!==expected)throw Error("Published section binding mismatch: "+name);
  result[name]=expected;
 }
 return result;
}
export function validateSavedBindings(names,declared){
 if(declared==null)return;
 if(typeof declared!=="object"||Array.isArray(declared))throw Error("Invalid saved published section bindings");
 const keys=[...new Set(names.filter(reservedPublishedName))].sort();
 if(JSON.stringify(Object.keys(declared).sort())!==JSON.stringify(keys)||keys.some(k=>!publishedDigestForName(k)||declared[k]!==publishedDigestForName(k)))throw Error("Stale or inconsistent saved published section binding");
}
