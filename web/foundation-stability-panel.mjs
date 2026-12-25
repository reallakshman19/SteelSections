import {trenchBasisSnapshot} from "./foundation-resistance-panel.mjs";
// Separate, explicitly opted-in static local friction-wrench review.
export const STABILITY_SCHEMA="steel-sections/foundation-stability-review/v1";
const clone=structuredClone;
const el=(d,t,v)=>{const n=d.createElement(t);if(v!==undefined)n.textContent=String(v);return n;};
const fmt=v=>Number.isFinite(v)?Number(v.toFixed(5)).toString():"-";
const vec=v=>Array.isArray(v)?v.map(fmt).join(" / "):"-";
function field(host,label,{type="number",value,choices}={}){
 const d=host.ownerDocument,wrap=el(d,"label",label),n=el(d,choices?"select":"input");
 if(choices)n.append(new Option("Select explicitly",""),...choices.map(v=>new Option(v,v)));else{n.type=type;if(type==="number")n.step="any";}
 n.setAttribute("aria-label",label);if(type==="checkbox")n.checked=value===true;else n.value=value??"";wrap.append(n);host.append(wrap);return n;
}
const num=n=>n.value.trim()===""?null:n.valueAsNumber;
function fields(host,{mode,prior={},onChange=()=>{}}){
 const x={};const f=(k,label,options={})=>x[k]=field(host,label,{...options,value:prior[k]});
 f("source","Stability project geotechnical and contact source",{type:"text"});f("action_reference","Stability concurrent action and datum source",{type:"text"});
 f("vertical_basis_confirmed","Confirm complete concurrent vertical pressure and contact action basis",{type:"checkbox"});
 f("horizontal_path_confirmed",mode==="sleeper"?"Confirm independent lateral action path, no frame restraint reallocation or added overturning":"Confirm model-plane horizontal reference-anchor replacement only, no omitted lateral path",{type:"checkbox"});
 f("mu","Stability friction coefficient");f("factor","Stability service FS or strength phi");f("resistance_level","Stability friction resistance level",{choices:["ALLOWABLE_SERVICE","FACTORED_STRENGTH"]});
 f("minimum_contact_fraction","Minimum discrete tributary contact fraction (optional 0-1)");f("contact_limit_reference","Discrete contact criterion source",{type:"text"});
 const w={};if(mode==="sleeper"){
  f("ground_y_m","Reviewed physical ground elevation Y (m)");
  const groups={xyz_m:["External action datum X (m)","External action datum Y (m)","External action datum Z (m)"],force_kn:["External concurrent Fx (kN)","External concurrent Fy (kN; must be zero)","External concurrent Fz (kN)"],moment_knm:["External concurrent Mx (kNm)","External concurrent My yaw (kNm)","External concurrent Mz (kNm)"]};
  for(const [k,labels] of Object.entries(groups))w[k]=labels.map((l,i)=>field(host,l,{value:prior.external_wrench?.[k]?.[i]}));
 }else host.append(el(host.ownerDocument,"p","Actual signed native shell applied wrench is transported to the shell midsurface model-contact centroid. Vertical equilibrium is checked from the contact nodes; physical underside offset and lateral deformation are not inferred."));
 host.oninput=onChange;host.onchange=onChange;
 return {read(){return {schema:STABILITY_SCHEMA,source:x.source.value,action_reference:x.action_reference.value,vertical_basis_confirmed:x.vertical_basis_confirmed.checked,horizontal_path_confirmed:x.horizontal_path_confirmed.checked,mu:num(x.mu),factor:num(x.factor),resistance_level:x.resistance_level.value,minimum_contact_fraction:num(x.minimum_contact_fraction),contact_limit_reference:x.contact_limit_reference.value,action_basis:mode==="sleeper"?"EXTERNAL_WRENCH_NO_FRAME_REALLOCATION":"SHELL_HORIZONTAL_ANCHOR_REPLACEMENT_ONLY",...(mode==="sleeper"?{ground_y_m:num(x.ground_y_m),external_wrench:Object.fromEntries(Object.entries(w).map(([k,v])=>[k,v.map(num)]))}:{})};}};
}
export function stabilityRows(host,receipt){
 if(!receipt)return;const d=host.ownerDocument,box=el(d,"details");box.open=true;box.dataset.foundationStabilityResults="true";box.append(el(d,"summary","Foundation stability / local friction witness"),el(d,"p",`${receipt.status} | ${receipt.reason??"Scoped review, not project qualification."}`));
 for(const [name,c] of Object.entries(receipt.cases??{[receipt.case_name??"Current shell"]:receipt})){
  box.append(el(d,"h5",`${name}: ${c.status}`));if(c.reason)box.append(el(d,"p",c.reason));if(c.warning)box.append(el(d,"p",c.warning));if(!c.meshes)continue;
  box.append(el(d,"p",`Global contact centre XYZ (m): ${vec(c.base_centroid_xyz_m)} | External same-case force XYZ (kN): ${vec(c.external_force_kn)} | Moment at centre XYZ (kNm): ${vec(c.external_moment_about_base_centroid_knm)}`));
  if(c.basis)box.append(el(d,"p",`Source: ${c.basis.source} | Friction effective coefficient ${fmt(c.basis.effective_mu)} | ${c.basis.resistance_level} | ${c.basis.action_reference}`));
  const table=el(d,"table");table.className="wb-joint-geometry-grid";const head=table.createTHead().insertRow();for(const h of ["Mesh","Compression kN","Contact fraction / lifted","Pressure centroid XZ m","Edge margins m","F upper ratio","Yaw upper ratio","Local trial UR","Status"])head.append(el(d,"th",h));
  const body=table.createTBody();for(const [m,v] of Object.entries(c.meshes)){
   const k=v.contact,f=v.friction,tr=body.insertRow();for(const t of [m,fmt(k.normal_kn),`${fmt(k.contact_fraction)} / ${k.lifted_or_touchdown_count}`,vec(k.pressure_centroid_xz_m),vec(k.centroid_to_footprint_edge_m),fmt(f.translation_upper_ratio),fmt(f.yaw_upper_ratio),fmt(f.witness?.max_trial_ur),f.status])tr.insertCell().textContent=t;
  }box.append(table);
  for(const [m,v] of Object.entries(c.meshes)){
   const k=v.contact,f=v.friction,details=el(d,"details");details.append(el(d,"summary",`${m}: concurrent overturning and local allocation evidence`),el(d,"p",`${k.overturning_scope}; ${k.geometry_scope}`),el(d,"p",`Actual contact reaction moment about centre XYZ (kNm): ${vec(k.reaction_moment_about_centroid_xyz_knm)}; signed balance residual: ${vec(k.vertical_balance_residual_kn_knm)}`),el(d,"p",`${f.status}: ${f.reason}`),el(d,"p",`Contact criterion: ${v.contact_criterion.status} ${v.contact_criterion.reason??""}`));
   if(f.exceeded_necessary_bounds?.length)details.append(el(d,"p",`Violated necessary bound(s): ${f.exceeded_necessary_bounds.join(", ")} | Scope: ${f.failure_scope??"discrete model only"}. Yaw/combined point-model infeasibility is not physical footprint traction failure.`));
   if(f.governing_sampled_virtual_work_bound){const q=f.governing_sampled_virtual_work_bound;details.append(el(d,"p",`Combined virtual-work upper-bound ratio ${fmt(q.ratio)}: demand ${fmt(q.demand_work_kn)} vs bound ${fmt(q.upper_work_kn)} kN at virtual twist ${vec(q.virtual_translation_xz)} / ${fmt(q.virtual_yaw_per_m)} 1/m.`));}
   if(f.witness?.governing_point){const p=f.witness.governing_point;details.append(el(d,"p",`Highest trial point ${p.id}, XZ ${fmt(p.x_m)} / ${fmt(p.z_m)} m; normal ${fmt(p.normal_kn)} kN; trial reaction ${vec(p.trial_reaction_xz_kn)} kN vs local limit ${fmt(p.friction_limit_kn)} kN. This is not a predicted traction.`));}
   box.append(details);
  }
 }host.append(box);
}
export function renderFoundationStability(host,{model,id,getModel,onCommit,onStatus,currentResult}){
 const d=host.ownerDocument,box=el(d,"details");box.dataset.foundationStability="true";box.append(el(d,"summary","Case-bound contact stability / local friction review"),el(d,"p","Native longitudinal compression-only strip contact plus a separately declared, same-case horizontal wrench. No automatic reallocation of structural restraints, no lateral soil stiffness, no physical slip or transverse overturning qualification."));host.append(box);
 const study=currentResult?.coupled_sleeper_studies?.[id],saved=model.metadata?.foundation_stability_reviews?.[id];
 if(study?.foundation_stability)stabilityRows(box,study.foundation_stability);
 const basis=study?.resistance_study_basis_sha256??saved?.study_basis_sha256,groups=study?.resistance_case_groups;
 if(saved&&study&&saved.study_basis_sha256!==basis)box.append(el(d,"p","STALE stability source basis; rebind exact named case."));
 if(!basis||!groups||!Object.keys(groups).length){box.append(el(d,"p","Run current coupled sleeper solve before binding a stability case."));return;}
 const select=field(box,"Stability named case",{choices:Object.keys(groups)});const form=el(d,"div");box.append(form);const apply=el(d,"button","Apply current stability case");apply.type="button";apply.disabled=true;box.append(apply);
 const status=el(d,"p");status.setAttribute("aria-live","polite");box.append(status);let controls,confirm;
 const retained=clone(saved?.study_basis_sha256===basis?saved.cases??{}:{});
 function redraw(){form.replaceChildren();const name=select.value;apply.disabled=!groups[name]||study.cases?.[name]?.status!=="REVIEW_MESH_CONVERGED";if(!name)return;
  controls=fields(form,{mode:"sleeper",prior:retained[name]??{}});confirm=field(form,"Confirm exact stability named case and source",{type:"checkbox"});}
 select.onchange=redraw;
 apply.onclick=()=>{try{if(getModel()!==model||apply.disabled||!confirm?.checked)throw Error("Review exact current stability named case first.");const rec=controls.read();if(!rec.source.trim()||!rec.action_reference.trim())throw Error("Explicit stability source and action datum required.");retained[select.value]={...rec,confirmed:true,case_name:select.value,level:groups[select.value]};const n=clone(model);n.metadata={...n.metadata,foundation_stability_reviews:{...(n.metadata?.foundation_stability_reviews??{}),[id]:{schema:STABILITY_SCHEMA,confirmed:true,study_basis_sha256:basis,cases:retained}}};onCommit(n,"foundation_stability_review");onStatus("Foundation stability source recorded; re-solve exact model.");}catch(e){status.textContent=e.message;}};
 if(saved){const remove=el(d,"button","Remove stability review");remove.type="button";remove.onclick=()=>{if(getModel()!==model)return;const n=clone(model);delete n.metadata.foundation_stability_reviews[id];onCommit(n,"foundation_stability_review");onStatus("Foundation stability review removed; frame unchanged.");};box.append(remove);}
}
export function mountTrenchStability(host,{getGeometry,getShell,onChange=()=>{}}){
 const d=host.ownerDocument,box=el(d,"details");box.dataset.trenchFoundationStability="true";box.append(el(d,"summary","Trench contact stability and local friction review"));const enabled=field(box,"Enable trench stability review",{type:"checkbox"});const form=el(d,"div");box.append(form);const confirm=field(box,"Confirm exact trench stability case and source",{type:"checkbox"});const bind=el(d,"button","Bind current trench stability source");bind.type="button";box.append(bind);const status=el(d,"p");status.setAttribute("aria-live","polite");box.append(status);host.append(box);
 let controls,bound=null,level=null,caseName=null;
 function redraw(prior={}){form.replaceChildren();controls=fields(form,{mode:"trench",prior,onChange:()=>{bound=null;confirm.checked=false;status.textContent="Stability declaration edited; rebind exact case.";onChange();}});}
 redraw();enabled.onchange=()=>{bound=null;confirm.checked=false;onChange();};
 bind.onclick=()=>{try{if(!enabled.checked||!confirm.checked)throw Error("Confirm exact stability case and source first.");const g=getGeometry(),s=getShell(),v=controls.read();if(!v.source.trim()||!v.action_reference.trim())throw Error("Explicit source and datum reference required.");level={SERVICE:"SLS",STRENGTH:"ULS"}[g.load_level];caseName=g.case_name;if(!level||!caseName)throw Error("Explicit service or strength case required.");bound=trenchBasisSnapshot(g,s);status.textContent=`Bound to ${caseName}; solve current shell.`;onChange();}catch(e){status.textContent=e.message;}};
 return {set(prior){enabled.checked=!!prior;bound=prior?.confirmed?clone(prior.basis_snapshot??null):null;level=prior?.level??null;caseName=prior?.case_name??null;redraw(prior??{});confirm.checked=false;box.open=!!prior;},read(){if(!enabled.checked)return null;return {...controls.read(),confirmed:!!bound,basis_snapshot:bound,level:level??"",case_name:caseName??""};}};
}
