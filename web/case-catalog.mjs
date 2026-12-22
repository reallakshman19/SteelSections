import {reservedPublishedName} from "./published-supplement.mjs";
// The single-support model owns its imported custom records. Browser library
// changes must not silently replace the properties bound to an imported case.
export function copyCaseSections(raw){
  if(raw==null)return [];
  if(!Array.isArray(raw))throw Error('Embedded custom_sections must be an array.');
  const names=new Set();
  return raw.map(record=>{
    if(!record||typeof record!=='object'||Array.isArray(record)||typeof record.name!=='string'||!record.name.trim())throw Error('Invalid embedded custom section record.');
    if(reservedPublishedName(record.name))throw Error("Published section keys cannot be imported as custom records.");
    if(names.has(record.name))throw Error(`Duplicate embedded custom section: ${record.name}`);
    names.add(record.name);return structuredClone(record);
  });
}
export function caseSectionRows(locked,local,embedded){
  return [...new Map([...locked,...local.map(c=>({...c,custom:true})),...embedded.map(c=>({...c,custom:true,case_custom:true}))].map(row=>[row.name,row])).values()];
}
export function caseSectionPayload(local,embedded,usedNames){
  const pinned=new Map(embedded.map(c=>[c.name,c]));
  const selected=local.filter(c=>usedNames.has(c.name)&&!pinned.has(c.name));
  // Preserve all embedded records including unused ones (portable case custody).
  return structuredClone([...embedded,...selected]);
}
