// Explicit tributary-width conversion to native force-per-length rows.
// No automatic panel tributaries, slab stiffness, overlap, mesh or load sharing.
import {validateLineLoads} from "./workbench-line-loads.mjs";
import {loadCaseName,mountLoadCaseSuggestions} from "./workbench-load-cases.mjs";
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
 const receipts=model.metadata?.tributary_area_receipts;
 return (Array.isArray(receipts)?receipts:[]).filter(r=>r&&typeof r==="object").map(receipt=>{
   const floor=receipt.schema==="steel-sections/oneway-floor-load/v1";
   const currentGeometry=!floor||Array.isArray(receipt.group_geometry)&&receipt.group_geometry.every(row=>
     row&&same(row,floorGeometry(model.members?.find(member=>member.id===row.id))));
   const currentLoads=Array.isArray(receipt.rows)&&receipt.rows.length>0&&receipt.rows.every(row=>{
     if(!row?.load?.id)return false;
     const member=model.members?.find(m=>m.id===row.member_id);
     const load=model.member_line_loads?.find(l=>l.id===row.load.id);
     return Boolean(member&&same(load,row.load)&&Math.abs(length(member)-row.length_m)<=1e-8&&Math.abs(member.yj_m-member.yi_m)<=1e-8);
   });
   const matched=(floor||receipt.schema==="steel-sections/tributary-area-load/v1")&&currentGeometry&&currentLoads;
   return {receipt,status:matched?"MATCHED_NATIVE_ROWS":"HISTORICAL_OR_STALE_SOURCE_RECEIPT"};
 });
}

function floorGeometry(member) {
  if (!member) return null;
  const {id,ni_port,nj_port,xi_m,yi_m,zi_m,xj_m,yj_m,zj_m,pinned}=member;
  return {id,ni_port,nj_port,a:[xi_m,yi_m,zi_m],b:[xj_m,yj_m,zj_m],pinned};
}
export function renderTributaryAreaLoads(host,{model,memberIds,getModel,onCommit,onStatus}){
 const d=host.ownerDocument,el=(tag,t)=>{const e=d.createElement(tag);if(t!==undefined)e.textContent=t;return e;};
 const box=el("details");box.className="wb-load-editor";box.dataset.areaLoadEditor="true";box.append(el("summary","Tributary area gravity load (kN/m2)"),el("p","Explicit common width assigned to each selected horizontal beam/girder; verify no area overlap. No slab stiffness or load sharing inferred."),el("p","Selected: "+memberIds.join(", ")));
 const field=(t,type)=>{const w=el("label",t),i=el("input");i.type=type;i.setAttribute("aria-label",t);if(type==="number")i.step="any";w.append(i);box.append(w);return i;};
 const pressure=field("Area pressure (kN/m2), downward","number"),width=field("Tributary width per selected member (m)","number"),caseName=field("Area load case","text"),source=field("Tributary area review/source","text");
 caseName.setAttribute("list",mountLoadCaseSuggestions(box,model));
 const preview=el("button","Preview area to native line loads"),apply=el("button","Apply reviewed area loads"),status=el("p");for(const b of [preview,apply])b.type="button";apply.disabled=true;status.setAttribute("role","status");let pending=null;
 const stamp=()=>JSON.stringify([pressure.value,width.value,caseName.value,source.value]);
 for(const f of [pressure,width,caseName,source])f.oninput=()=>{pending=null;apply.disabled=true;status.textContent="Inputs changed; preview again.";};
 preview.onclick=()=>{try{if(getModel()!==model)fail("Model changed; reopen load editor.");const p=planTributaryAreaLoads(model,{memberIds,pressureKPa:pressure.valueAsNumber,widthM:width.valueAsNumber,caseName:caseName.value,source:source.value});pending={...p,stamp:stamp()};apply.disabled=false;const r=p.receipt;status.textContent=r.rows.length+" native UDL(s), total area "+r.total_area_m2.toFixed(3)+" m2, signed FY "+r.total_force_y_kn.toFixed(3)+" kN; review width and case.";}catch(e){status.textContent=e.message;pending=null;apply.disabled=true;}};
 apply.onclick=()=>{try{if(!pending||pending.stamp!==stamp()||getModel()!==model)fail("Preview current inputs first.");onCommit(pending.model,"member_line_load_edit");onStatus("Applied reviewed tributary area loads; solve separately.");}catch(e){status.textContent=e.message;}};
 box.append(preview,apply,status);for(const r of areaLoadReceiptStatus(model).filter(r=>Array.isArray(r.receipt.rows)&&r.receipt.rows.some(x=>memberIds.includes(x?.member_id))))box.append(el("p",r.status+" - "+r.receipt.case_name+" - "+r.receipt.source));host.append(box);
}

export function renderOneWayFloorLoads(host,{model,memberIds,getModel,onPreview,onCommit,onStatus}) {
  const doc=host.ownerDocument;
  function el(tag,text) {
    const node=doc.createElement(tag);
    if(text!==undefined)node.textContent=text;
    return node;
  }
  const box=el("details");
  box.className="wb-load-editor";
  box.dataset.onewayFloorEditor="true";
  box.append(el("summary","One-way floor group"),el("p","Select the crossing members and their boundaries for closed rectangular bays. The reference member establishes the receiving beam direction."));
  function field(label,type) {
    const wrapper=el("label",label),node=el(type==="select"?"select":"input");
    if(type!=="select")node.type=type;
    if(type==="number")node.step="any";
    node.setAttribute("aria-label",label);wrapper.append(node);box.append(wrapper);
    return node;
  }
  const group=field("Floor group name","text"),pressure=field("Floor pressure (kN/m²), downward","number");
  const cases=field("Floor load case","select");
  cases.append(new Option("Choose a named case",""),...Object.entries(model.load_cases??{}).filter(([,row])=>!row.zero).map(([id])=>new Option(loadCaseName(model,id),id)));
  const horizontal=(model.members??[]).filter(m=>m.role!=="sleeper"&&!m.pinned&&Math.abs(m.yj_m-m.yi_m)<=1e-7);
  const targets=field("Floor group members","select");targets.multiple=true;targets.size=Math.min(8,Math.max(2,horizontal.length));
  targets.append(...horizontal.map(m=>new Option(m.id,m.id,false,memberIds.includes(m.id))));
  const toward=field("Floor receiving direction member","select");
  toward.append(new Option("Choose a coplanar direction member",""),...horizontal.map(m=>new Option(m.id,m.id)));
  const preview=el("button","Preview one-way floor"),apply=el("button","Apply one-way floor loads"),status=el("p");
  preview.type=apply.type="button";apply.disabled=true;status.setAttribute("role","status");
  const output=el("pre");output.className="wb-env-preview";output.hidden=true;
  let receipt=null, generation=0;
  box.addEventListener("input",()=>{generation++;receipt=null;apply.disabled=true;output.hidden=true;});
  preview.onclick=async()=>{
    const version=++generation;receipt=null;apply.disabled=true;output.hidden=true;
    try {
      if(getModel()!==model)throw Error("Reopen the floor editor for the current model.");
      status.textContent="Calculating tributary widths…";
      const result=await onPreview(model,{name:group.value.trim(),pressure_kn_m2:pressure.valueAsNumber,case_id:cases.value,towards:toward.value,member_ids:[...targets.selectedOptions].map(o=>o.value)});
      if(version!==generation||getModel()!==model)return;
      receipt=result;apply.disabled=false;output.hidden=false;
      output.textContent=[`${result.total_area_m2.toFixed(4)} m² · signed FY ${result.total_force_y_kn.toFixed(4)} kN`,...result.rows.map(row=>`${row.member_id} · ${row.width_m.toFixed(4)} m tributary width · ${row.line_kn_m.toFixed(4)} kN/m`)].join("\n");
      status.textContent="Review the receiving members and signed line loads.";
    }catch(error){if(version===generation)status.textContent=error.message;}
  };
  apply.onclick=()=>{
    try {
      if(!receipt||getModel()!==model)throw Error("Preview the current group first.");
      const prior=model.metadata?.tributary_area_receipts??[];
      const existing=model.member_line_loads??[];
      if(prior.some(r=>r.group===receipt.group&&r.case_name===receipt.case_name&&r.rows.some(row=>existing.some(load=>load.id===row.load.id)))){
        throw Error("Review or remove the existing load rows for this group and case before applying a new profile.");
      }
      const used=new Set([...existing,...(model.interface_loads??[])].map(row=>row.id));
      for(const old of prior)for(const row of old.rows??[])if(row.load?.id)used.add(row.load.id);
      let index=1;
      const rows=receipt.rows.map(row=>{
        while(used.has(`LL-FLOOR-${index}`))index++;
        const intensity=[0,row.line_kn_m,0];
        const load={id:`LL-FLOOR-${index++}`,member_id:row.member_id,axes:"global",start_ratio:0,end_ratio:1,
          actions_by_case:{[receipt.case_name]:{start_kn_m:intensity,end_kn_m:intensity.slice()}}};
        return {...row,load};
      });
      const record={...receipt,rows,schema:"steel-sections/oneway-floor-load/v1",source:"One-way floor group",
        group_geometry:[...new Set([...receipt.member_ids,receipt.towards])].map(id=>floorGeometry(model.members.find(m=>m.id===id)))};
      const next={...model,member_line_loads:[...existing,...rows.map(row=>row.load)],metadata:{...model.metadata,tributary_area_receipts:[...prior,record]}};
      validateLineLoads(next);
      onCommit(next,"member_line_load_edit");onStatus(`Applied one-way floor group ${receipt.group}.`);
    }catch(error){status.textContent=error.message;}
  };
  box.append(preview,apply,status,output);host.append(box);
}
