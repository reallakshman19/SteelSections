// Explicit tributary-width conversion to native force-per-length rows.
// No automatic panel tributaries, slab stiffness, overlap, mesh or load sharing.
import {validateLineLoads} from "./workbench-line-loads.mjs";
const finite=x=>typeof x==="number"&&Number.isFinite(x);
const fail=m=>{throw Error(m);};
const length=m=>Math.hypot(...["x","y","z"].map(k=>m[k+"j_m"]-m[k+"i_m"]));
const canonical=v=>Array.isArray(v)?v.map(canonical):v&&typeof v==="object"?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v;
const same=(a,b)=>JSON.stringify(canonical(a))===JSON.stringify(canonical(b));
export function planTributaryAreaLoads(model,{memberIds,pressureKPa,widthM,caseName,source}){
 if(!Array.isArray(memberIds)||!memberIds.length||new Set(memberIds).size!==memberIds.length)fail("Select distinct actual members.");
 if(!finite(pressureKPa)||pressureKPa<=0||!finite(widthM)||widthM<=0||typeof caseName!=="string"||!caseName.trim()||typeof source!=="string"||!source.trim())fail("Enter positive pressure and tributary width, named case and explicit review/source.");
 const existing=validateLineLoads(model),used=new Set([...existing,...(model.interface_loads??[])].map(x=>x.id));
 const prior=Array.isArray(model.metadata?.tributary_area_receipts)?model.metadata.tributary_area_receipts:[];for(const r of prior)for(const row of Array.isArray(r?.rows)?r.rows:[])if(row?.load?.id)used.add(row.load.id);
 const q=pressureKPa*widthM;if(!finite(q))fail("Tributary line intensity out of range.");
 const rows=[];let n=1;
 for(const id of memberIds){
  const found=(model.members??[]).filter(m=>m.id===id);if(found.length!==1)fail("Missing or ambiguous member "+id);
  const m=found[0],L=length(m);if(!finite(L)||L<=0||Math.abs(m.yj_m-m.yi_m)>1e-8||!["beam","girder"].includes(m.role))fail("Tributary gravity applies to explicitly selected horizontal beam/girder: "+id);
  while(used.has("LL-AREA-"+n))n++;const loadId="LL-AREA-"+n++;used.add(loadId);
  const v=[0,-q,0],load={id:loadId,member_id:id,axes:"global",start_ratio:0,end_ratio:1,actions_by_case:{[caseName.trim()]:{start_kn_m:v,end_kn_m:[...v]}}};
  rows.push({member_id:id,length_m:L,width_m:widthM,tributary_area_m2:L*widthM,force_y_kn:-q*L,load});
 }
 const receipt={schema:"steel-sections/tributary-area-load/v1",source:source.trim(),pressure_kn_m2:pressureKPa,case_name:caseName.trim(),scope:"User-declared common tributary width per selected actual horizontal segment. No automatic slab geometry, load sharing or overlap checks.",total_area_m2:rows.reduce((n,r)=>n+r.tributary_area_m2,0),total_force_y_kn:rows.reduce((n,r)=>n+r.force_y_kn,0),rows};
 const draft=structuredClone(model);draft.member_line_loads=[...existing,...rows.map(r=>structuredClone(r.load))];draft.metadata={...draft.metadata,tributary_area_receipts:[...prior,receipt]};validateLineLoads(draft);return {model:draft,receipt};
}
export function areaLoadReceiptStatus(model){
 return (Array.isArray(model.metadata?.tributary_area_receipts)?model.metadata.tributary_area_receipts:[]).filter(r=>r&&typeof r==="object").map(receipt=>({receipt,status:receipt.schema==="steel-sections/tributary-area-load/v1"&&Array.isArray(receipt.rows)&&receipt.rows.length>0&&receipt.rows.every(row=>{if(!row?.load?.id)return false;const m=model.members?.find(m=>m.id===row.member_id),l=model.member_line_loads?.find(l=>l.id===row.load.id);return !!m&&same(l,row.load)&&Math.abs(length(m)-row.length_m)<=1e-8&&Math.abs(m.yj_m-m.yi_m)<=1e-8;})?"MATCHED_NATIVE_ROWS":"HISTORICAL_OR_STALE_SOURCE_RECEIPT"}));
}
export function renderTributaryAreaLoads(host,{model,memberIds,getModel,onCommit,onStatus}){
 const d=host.ownerDocument,el=(tag,t)=>{const e=d.createElement(tag);if(t!==undefined)e.textContent=t;return e;};
 const box=el("details");box.className="wb-load-editor";box.dataset.areaLoadEditor="true";box.append(el("summary","Tributary area gravity load (kN/m2)"),el("p","Explicit common width assigned to each selected horizontal beam/girder; verify no area overlap. No slab stiffness or load sharing inferred."),el("p","Selected: "+memberIds.join(", ")));
 const field=(t,type)=>{const w=el("label",t),i=el("input");i.type=type;i.setAttribute("aria-label",t);if(type==="number")i.step="any";w.append(i);box.append(w);return i;};
 const pressure=field("Area pressure (kN/m2), downward","number"),width=field("Tributary width per selected member (m)","number"),caseName=field("Area load case","text"),source=field("Tributary area review/source","text");
 const preview=el("button","Preview area to native line loads"),apply=el("button","Apply reviewed area loads"),status=el("p");for(const b of [preview,apply])b.type="button";apply.disabled=true;status.setAttribute("role","status");let pending=null;
 const stamp=()=>JSON.stringify([pressure.value,width.value,caseName.value,source.value]);
 for(const f of [pressure,width,caseName,source])f.oninput=()=>{pending=null;apply.disabled=true;status.textContent="Inputs changed; preview again.";};
 preview.onclick=()=>{try{if(getModel()!==model)fail("Model changed; reopen load editor.");const p=planTributaryAreaLoads(model,{memberIds,pressureKPa:pressure.valueAsNumber,widthM:width.valueAsNumber,caseName:caseName.value,source:source.value});pending={...p,stamp:stamp()};apply.disabled=false;const r=p.receipt;status.textContent=r.rows.length+" native UDL(s), total area "+r.total_area_m2.toFixed(3)+" m2, signed FY "+r.total_force_y_kn.toFixed(3)+" kN; review width and case.";}catch(e){status.textContent=e.message;pending=null;apply.disabled=true;}};
 apply.onclick=()=>{try{if(!pending||pending.stamp!==stamp()||getModel()!==model)fail("Preview current inputs first.");onCommit(pending.model,"member_line_load_edit");onStatus("Applied reviewed tributary area loads; solve separately.");}catch(e){status.textContent=e.message;}};
 box.append(preview,apply,status);for(const r of areaLoadReceiptStatus(model).filter(r=>Array.isArray(r.receipt.rows)&&r.receipt.rows.some(x=>memberIds.includes(x?.member_id))))box.append(el("p",r.status+" - "+r.receipt.case_name+" - "+r.receipt.source));host.append(box);
}
