import {parseSectionCatalogue} from "./db-catalog.mjs";
export const PUBLISHED_SHA256_R01="7a3a97fac2078080d7d0fd007b7827c469b7e30b8cc78fa34b48b0911ff79605";
const prefix="SUP-R01 | ";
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
  if(previous&&Object.hasOwn(previous,name)&&previous[name]!==PUBLISHED_SHA256_R01)throw Error("Stale published section binding: "+name);
  if(!expected)throw Error("Published section data unavailable: "+name);
  if(previous&&Object.hasOwn(previous,name)&&previous[name]!==expected)throw Error("Published section binding mismatch: "+name);
  result[name]=expected;
 }
 return result;
}
export function validateSavedBindings(names,declared){
 if(declared==null)return;
 if(typeof declared!=="object"||Array.isArray(declared))throw Error("Invalid saved published section bindings");
 const keys=[...new Set(names.filter(reservedPublishedName))].sort();
 if(JSON.stringify(Object.keys(declared).sort())!==JSON.stringify(keys)||keys.some(k=>declared[k]!==PUBLISHED_SHA256_R01))throw Error("Stale or inconsistent saved published section binding");
}
