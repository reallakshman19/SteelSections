import {renderFoundationStability} from "./foundation-stability-panel.mjs";
import {renderFoundationResistance} from "./foundation-resistance-panel.mjs";
// Source-custodied one-way reaction transfer review; not a coupled FE soil model.
const fail=m=>{throw Error(m);};const finite=Number.isFinite;const vec=v=>Array.isArray(v)&&v.length===3&&v.every(finite);
const sub=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a.reduce((n,v,i)=>n+v*b[i],0),norm=v=>Math.hypot(...v);
const same=(a,b)=>{if(a===b)return true;if(!a||!b||typeof a!=="object"||typeof b!=="object"||Array.isArray(a)!==Array.isArray(b))return false;const k=Object.keys(a);return k.length===Object.keys(b).length&&k.every(x=>Object.hasOwn(b,x)&&same(a[x],b[x]));};
export function sleeperDirectLoadSnapshot(model,id){
 const rows=(model.interface_loads??[]).filter(l=>l.target_type==="sleeper"&&l.target_id===id).map(l=>({id:l.id,label:l.label??l.id,target_type:l.target_type,target_id:l.target_id,xyz_m:[...l.xyz_m],station_ratio:l.station_ratio??null,interface_kind:(l.interface_kind??"shoe").toLowerCase(),friction_mu:l.friction_mu??null,eccentricity_xyz_m:[...(l.eccentricity_xyz_m??[0,0,0])],actions_by_case:structuredClone(l.actions_by_case??{}),action_reference:l.action_reference??null})).sort((x,y)=>x.id<y.id?-1:x.id>y.id?1:0);
 if(new Set(rows.map(r=>r.id)).size!==rows.length)fail("Ambiguous direct sleeper load IDs.");return rows;
}
export function sleeperTransferSnapshot(model,id){
 const sleepers=(model.sleepers??[]).filter(s=>s.id===id);if(sleepers.length!==1)fail("Select one exact sleeper.");const s=sleepers[0];
 if(s.sleeper_type!=="ground_winkler_rc"||(s.coupled_tie_ids??[]).length||(s.foundation_ids??[]).length)fail("Only separately seated ground Winkler RC sleeper is within this one-way review; coupled ties/other foundations withheld.");
 const a=s.p1_xyz_m,b=s.p2_xyz_m;if(!vec(a)||!vec(b))fail("Explicit XYZ sleeper datum required.");const d=sub(b,a),L=norm(d);
 if(!(L>0)||Math.abs(d[1])>1e-6||!finite(s.width_m)||!finite(s.depth_m)||s.width_m<=0||s.depth_m<=0)fail("Explicit horizontal sleeper geometry required.");
 const linked=(model.supports??[]).filter(sp=>sp.sleeper_id===id).sort((x,y)=>x.id<y.id?-1:x.id>y.id?1:0);if(!linked.length)fail("No exact support ID linked to this sleeper.");
 const supports=linked.map(sp=>{if(sp.foundation_id!=null||sp.orientation!=="floor_post")fail("Competing foundation or non-floor support path unqualified.");if(model.supports.filter(x=>x.port_id===sp.port_id).length!==1)fail("Support port has ambiguous aggregated frame reaction.");const ports=model.joint_ports.filter(p=>p.id===sp.port_id),xyz=sp.xyz_m;if(!vec(xyz)||ports.length!==1||!vec(ports[0].xyz_m)||norm(sub(xyz,ports[0].xyz_m))>1e-6)fail("Support and exact frame port datums differ.");const station=dot(sub(xyz,a),d)/(L*L),seat=a.map((v,i)=>v+station*d[i]),offset=sub(xyz,seat);if(station<0||station>1||Math.hypot(offset[0],offset[2])>s.width_m/2+1e-6||Math.abs(offset[1])>s.depth_m+1e-6)fail("Support "+sp.id+" is outside the declared physical sleeper seat envelope.");return {support_id:sp.id,port_id:sp.port_id,source_xyz_m:[...xyz],station_ratio:station,target_xyz_m:seat,offset_xyz_m:offset,restraint_6dof:[...sp.restraint_6dof],spring_stiffness_6dof:Object.keys(sp.spring_stiffness_6dof??{}).length?structuredClone(sp.spring_stiffness_6dof):null};});
 return {sleeper_id:id,p1_xyz_m:[...a],p2_xyz_m:[...b],width_m:s.width_m,depth_m:s.depth_m,supports,direct_loads:sleeperDirectLoadSnapshot(model,id)};
}
export function reviewSleeperTransfer(model,id,{source,directLoadsDistinct,confirmed}){
 if(confirmed!==true||directLoadsDistinct!==true||typeof source!=="string"||!source.trim())fail("Explicitly review seat datums, distinct direct sleeper loads and transfer source.");const snapshot=sleeperTransferSnapshot(model,id),draft=structuredClone(model);draft.metadata={...draft.metadata,sleeper_reaction_transfer_reviews:{...(draft.metadata?.sleeper_reaction_transfer_reviews??{}),[id]:{schema:"steel-sections/sleeper-reaction-transfer/v2",source:source.trim(),direct_loads_distinct:true,confirmed:true,snapshot}}};return draft;
}
export function renderSleeperTransfer(host,{model,id,getModel,onCommit,onStatus,currentResult}){
 const d=host.ownerDocument,e=(tag,t)=>{const x=d.createElement(tag);if(t!==undefined)x.textContent=t;return x;};host.replaceChildren();if(!id)return;
 const box=e("details");box.dataset.sleeperTransfer="true";box.append(e("summary","Linked frame reactions - one-way sleeper review"),e("p","Transfers already factored named support reactions, opposite sign with exact moment offset. No feedback of soil deformation into frame, no construction approval. Direct sleeper loads must be distinct."));host.append(box);
 renderCoupledSleeper(host,{model,id,getModel,onCommit,onStatus,currentResult});
 renderFoundationResistance(host,{model,id,getModel,onCommit,onStatus,currentResult});
 renderFoundationStability(host,{model,id,getModel,onCommit,onStatus,currentResult});
 let snapshot;try{snapshot=sleeperTransferSnapshot(model,id);}catch(err){box.append(e("p",err.message));return;}
 const recorded=model.metadata?.sleeper_reaction_transfer_reviews?.[id];const current=recorded?.schema==="steel-sections/sleeper-reaction-transfer/v2"&&same(snapshot,recorded.snapshot);const status=e("p",current?"Review recorded; current solve validates exact link and direct loads":recorded?"STALE review: direct loads, geometry or record changed; re-confirm before transfer.":"Preview and explicitly confirm transfer geometry and direct loads before solving.");status.setAttribute("role","status");box.append(status);
 const table=e("table");table.className="wb-joint-geometry-grid";const hr=table.createTHead().insertRow();for(const t of ["Support","Station m", "Offset XYZ m"])hr.append(e("th",t));const body=table.createTBody(),L=norm(sub(snapshot.p2_xyz_m,snapshot.p1_xyz_m));for(const r of snapshot.supports){const row=body.insertRow();for(const t of [r.support_id,(r.station_ratio*L).toFixed(4),r.offset_xyz_m.map(v=>v.toFixed(4)).join(" / ")])row.insertCell().textContent=t;}box.append(table);
 box.append(e("h5","Direct sleeper loads reviewed as distinct sources"));if(!snapshot.direct_loads.length)box.append(e("p","No direct sleeper loads in current model."));for(const l of snapshot.direct_loads)box.append(e("p",`${l.id} | ${l.label} | station ${l.station_ratio} | ${l.interface_kind} / ${l.action_reference??"unspecified"} | ${JSON.stringify(l.actions_by_case)}`));
 const sourceLabel=e("label","Transfer datum/source review"),source=e("input");source.setAttribute("aria-label","Transfer datum/source review");source.value=model.metadata?.sleeper_reaction_transfer_reviews?.[id]?.source??"";sourceLabel.append(source);const reviewLabel=e("label","I confirm linked support seats and distinct direct sleeper loads"),confirm=e("input");confirm.type="checkbox";confirm.setAttribute("aria-label","Confirm linked support seats and distinct direct sleeper loads");reviewLabel.prepend(confirm);box.append(sourceLabel,reviewLabel);
 const apply=e("button","Apply reviewed one-way transfer");apply.type="button";apply.onclick=()=>{try{if(getModel()!==model)fail("Model changed; reopen sleeper inputs.");onCommit(reviewSleeperTransfer(model,id,{source:source.value,directLoadsDistinct:confirm.checked,confirmed:confirm.checked}),"sleeper_reaction_transfer_review");onStatus("Reviewed one-way sleeper reaction transfer; solve separately.");}catch(err){status.textContent=err.message;}};box.append(apply);
 if(model.metadata?.sleeper_reaction_transfer_reviews?.[id]){const remove=e("button","Remove linked reaction transfer review");remove.type="button";remove.onclick=()=>{try{if(getModel()!==model)fail("Model changed; reopen sleeper inputs.");if(!d.defaultView.confirm("Remove this transfer review? The linked geometry and frame inputs remain unchanged."))return;const next=structuredClone(model);delete next.metadata.sleeper_reaction_transfer_reviews[id];onCommit(next,"sleeper_reaction_transfer_review");onStatus("Transfer review removed. Frame geometry retained.");}catch(err){status.textContent=err.message;}};box.append(remove);}
 const receipt=currentResult?.component_design?.sleepers?.[id]?.reaction_transfer;if(receipt){box.append(e("p",receipt.status+" - "+(receipt.cases?.length??0)+" same-case support vectors; "+(receipt.warning??currentResult.component_design.sleepers[id].reason??"")));const save=e("button","Download current transfer receipt JSON");save.type="button";save.onclick=()=>{if(getModel()!==model){status.textContent="Stale source model; solve again.";return;}const a=e("a"),url=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"}));a.href=url;a.download="sleeper-one-way-transfer-DRAFT.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};box.append(save);}
}
// Explicit opt-in study; do not reinterpret rigid-frame result or one-way receipt.
const COUPLED_SCHEMA="steel-sections/coupled-sleeper-study/v1";
export function coupledSleeperSnapshot(model,id){
 const snap=sleeperTransferSnapshot(model,id),s=model.sleepers.find(x=>x.id===id);
 return {...snap,soil:Object.fromEntries(["concrete_E_mpa","soil_k_kn_m3","unit_weight_kn_m3"].map(k=>[k,s[k]??null]))};
}
export function reviewCoupledSleeper(model,id,opts){
 const {source,effectiveEiFactor,meshSegments,bilateralSeats,otherDofSeparate,directLoadsDistinct}=opts;
 if(!source?.trim()||!(effectiveEiFactor>0&&effectiveEiFactor<=1)||![16,32,64].includes(meshSegments)||!bilateralSeats||!otherDofSeparate||!directLoadsDistinct)fail("Confirm source, effective EI, mesh, bilateral seat tension/compression, separate remaining restraints and distinct direct loads.");
 const snapshot=coupledSleeperSnapshot(model,id);
 if(Object.values(snapshot.soil).some(x=>!finite(x)||x<=0))fail("Explicit positive soil modulus, concrete E and unit weight required.");
 if(snapshot.supports.some(r=>!r.restraint_6dof[1]||Math.hypot(r.offset_xyz_m[0],r.offset_xyz_m[2])>1e-7))fail("Each seat must replace a fixed DY on the sleeper centreline.");
 const draft=structuredClone(model);
 draft.metadata={...draft.metadata,coupled_sleeper_studies:{...(draft.metadata?.coupled_sleeper_studies??{}),[id]:{schema:COUPLED_SCHEMA,source:source.trim(),effective_ei_factor:effectiveEiFactor,mesh_segments:meshSegments,confirmed:true,bilateral_seats:true,other_dof_separate:true,direct_loads_distinct:true,snapshot}}};
 return draft;
}
function renderCoupledSleeper(host,{model,id,getModel,onCommit,onStatus,currentResult}){
 const d=host.ownerDocument,e=(tag,t)=>{const x=d.createElement(tag);if(t!==undefined)x.textContent=t;return x;};
 const box=e("details");box.dataset.coupledSleeper="true";box.append(e("summary","Coupled soil–structure FEA (vertical study)"),e("p","3D linear frame + Euler–Bernoulli sleepers + compression-only Winkler soil. All linked sleepers solve together and require individual source reviews. Bilateral vertical seat displacement compatibility; lateral/rotational restraints remain separate. The ordinary rigid frame and one-way RC check are not coupled results."));
 host.append(box);
 let snapshot;try{snapshot=coupledSleeperSnapshot(model,id);}catch(err){box.append(e("p",err.message));return;}
 const rec=model.metadata?.coupled_sleeper_studies?.[id],current=rec?.schema===COUPLED_SCHEMA&&same(snapshot,rec.snapshot);
 const status=e("p",current?"Reviewed independent coupled study; run frame Solve to evaluate.":rec?"STALE coupled review; re-confirm current inputs.":"Explicit review required; not active.");status.setAttribute("role","status");box.append(status);
 function input(title,type,value){const lab=e("label",title),el=e("input");el.type=type;el.setAttribute("aria-label",title);if(value!==undefined)el.value=value;lab.append(el);box.append(lab);return el;}
 const source=input("Coupled soil and seat source", "text",rec?.source??"");
 const factor=input("Effective sleeper EI factor", "number",rec?.effective_ei_factor??"");factor.min=".01";factor.max="1";factor.step=".01";
 const meshLabel=e("label","Coupled mesh intervals"),mesh=e("select");mesh.setAttribute("aria-label","Coupled mesh intervals");for(const n of [16,32,64]){const o=e("option",String(n));o.value=n;mesh.append(o);}mesh.value=rec?.mesh_segments??32;meshLabel.append(mesh);box.append(meshLabel);
 const seat=input("I confirm bilateral vertical seats including tension capacity review", "checkbox");
 const other=input("I confirm independent paths for remaining restraints", "checkbox");
 const direct=input("I confirm distinct direct sleeper loads", "checkbox");
 const apply=e("button","Apply coupled study");apply.type="button";apply.onclick=()=>{try{if(getModel()!==model)fail("Model changed; reopen.");onCommit(reviewCoupledSleeper(model,id,{source:source.value,effectiveEiFactor:Number(factor.value),meshSegments:Number(mesh.value),bilateralSeats:seat.checked,otherDofSeparate:other.checked,directLoadsDistinct:direct.checked}),"coupled_sleeper_review");onStatus("Coupled study reviewed; run Solve.");}catch(err){status.textContent=err.message;}};box.append(apply);
 if(rec){const remove=e("button","Remove coupled study");remove.type="button";remove.onclick=()=>{if(getModel()!==model)return;const next=structuredClone(model);delete next.metadata.coupled_sleeper_studies[id];onCommit(next,"coupled_sleeper_review");onStatus("Coupled study removed; rigid frame unchanged.");};box.append(remove);}
 const result=currentResult?.coupled_sleeper_studies?.[id];if(!result)return;
 box.append(e("p",result.status+" | "+(result.reason??result.warning??"") ));
 const tbl=e("table"),head=tbl.createTHead().insertRow();for(const t of ["Case","Seat","Rigid kN","Coupled kN","Settlement mm","Mesh"])head.append(e("th",t));const body=tbl.createTBody();
 for(const [name,c] of Object.entries(result.cases??{})){if(!c.fine){box.append(e("p",name+": "+c.reason));continue;}c.seat_ids.forEach((id,i)=>{const row=body.insertRow();for(const v of [name,id,c.rigid_frame_seat_force_down_kn[i].toFixed(3),c.fine.seat_force_down_kn[i].toFixed(3),(c.fine.seat_settlement_m[i]*1000).toFixed(3),c.status])row.insertCell().textContent=v;});for(const v of c.seat_mesh_direction??[])if(v.status==="MESH_SENSITIVE")box.append(e("p",name+" / "+v.seat_id+": MESH SENSITIVE: coarse "+v.coarse_kn.toFixed(4)+" kN ("+v.coarse_direction+"), fine "+v.fine_kn.toFixed(4)+" kN ("+v.fine_direction+"). Refine before interpreting seat direction."));if(c.tension_seat_ids.length)box.append(e("p","Tension at "+c.tension_seat_ids.join(", ")+"; anchorage design unqualified."));}
 box.append(tbl);
 // Native nodal quantities only: the polyline is a visual interpolation,
 // not a new pressure or displacement result.
 const solved=Object.entries(result.cases??{}).filter(([,v])=>v.fine);
 if(solved.length){
  const chooser=e("select");chooser.setAttribute("aria-label","Coupled soil plot case");for(const [name] of solved){const o=e("option",name);o.value=name;chooser.append(o);}
  const lab=e("label","Soil pressure / settlement case");lab.append(chooser);box.append(lab);
  const svg=d.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox","0 0 440 188");svg.setAttribute("role","img");svg.setAttribute("aria-label","Native soil pressure and settlement plots");svg.style.width="100%";svg.style.maxHeight="235px";box.append(svg);
  function draw(){svg.replaceChildren();const c=result.cases[chooser.value].fine,xs=c.station_m,span=xs.at(-1);const x=v=>35+390*v/span;
   const mk=(tag,a,t)=>{const n=d.createElementNS(svg.namespaceURI,tag);for(const [k,v] of Object.entries(a))n.setAttribute(k,v);if(t!==undefined)n.textContent=t;svg.append(n);return n;};
   const q=c.pressure_kpa,mm=c.settlement_m.map(v=>v*1000),qmax=Math.max(1e-9,...q),umax=Math.max(1e-9,...mm.map(Math.abs));
   mk("text",{x:8,y:13,fill:"currentColor","font-size":10},"Pressure (kPa) · max "+qmax.toFixed(3));mk("line",{x1:35,x2:425,y1:69,y2:69,stroke:"currentColor","stroke-opacity":.5});
   mk("polyline",{points:xs.map((s,i)=>x(s)+","+(69-45*q[i]/qmax)).join(" "),fill:"none",stroke:"#0d9488","stroke-width":2});
   mk("text",{x:8,y:90,fill:"currentColor","font-size":10},"Settlement (mm), positive ↓ · max |"+umax.toFixed(3)+"|");mk("line",{x1:35,x2:425,y1:127,y2:127,stroke:"currentColor","stroke-opacity":.5});
   mk("polyline",{points:xs.map((s,i)=>x(s)+","+(127+35*mm[i]/umax)).join(" "),fill:"none",stroke:"#2563eb","stroke-width":2});
   for(let i=0;i<xs.length;i++)if(q[i]<=1e-9)mk("circle",{cx:x(xs[i]),cy:69,r:2,fill:"#d97706"});
   for(const r of result.snapshot?.supports??[]){const xc=x(r.station_ratio*span);mk("line",{x1:xc,x2:xc,y1:20,y2:168,stroke:"currentColor","stroke-dasharray":"3 3","stroke-opacity":.4});mk("text",{x:xc,y:181,fill:"currentColor","font-size":9,"text-anchor":"middle"},r.support_id);}
  }chooser.onchange=draw;draw();box.append(e("p","Orange points: zero ground pressure; seat markers refer to exact support IDs. Scales are independent; plot values are not code utilization."));
 }

 const save=e("button","Download coupled FEA receipt JSON");save.type="button";save.onclick=()=>{if(getModel()!==model){status.textContent="Stale source model; solve again.";return;}const a=e("a"),url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:"application/json"}));a.href=url;a.download="coupled-sleeper-study-DRAFT.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};box.append(save);
}
