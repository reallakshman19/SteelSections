// Source-declared independent ACI support limit states (not whole baseplate).
export function mountUSACIBasePanel(host,{model,call,getModel,commit,state,selectedId}){
 const n=(tag,t)=>{const e=document.createElement(tag);if(t)e.textContent=t;return e;},panel=n("details");panel.dataset.usBenchmark="aci-base-limits";
 panel.append(n("summary","Bind ACI concrete bearing or anchor interaction"),n("p","Use an independently reviewed concrete host and exact named ULS. Bearing requires a square fully contacting plate. Interaction uses project-reviewed governing available strengths of the same declared anchor group, not inferred capacities. No eccentric moments or whole baseplate design."));
 const grid=n("div");grid.className="wb-entity-fields";const fields={};
 const field=(k,label,type="text")=>{const w=n("label",label),i=n("input");i.type=type;if(type==="number")i.step="any";i.setAttribute("aria-label",label);w.append(i);grid.append(w);fields[k]=i;return i;};
 const select=(label,options)=>{const x=n("select");x.setAttribute("aria-label",label);x.append(new Option("Select…",""),...options.map(([v,t])=>new Option(t,v)));grid.append(x);return x;};
 const sup=select("Base limit support",model.supports.map(s=>[s.id,s.id])),cs=select("Base limit named ULS",Object.keys(model.load_combinations?.ULS??{}).map(k=>[k,k])),kind=select("Base limit kind",[["BEARING","ACI 22.8 bearing"],["INTERACTION","ACI 17.8 interaction"]]);
 if(selectedId&&model.supports.some(s=>s.id===selectedId))sup.value=selectedId;
 const hostKeys=[["xmin_m","Base host min X (m)"],["xmax_m","Base host max X (m)"],["zmin_m","Base host min Z (m)"],["zmax_m","Base host max Z (m)"],["thickness_mm","Base host depth (mm)"],["surface_y_m","Base host top Y (m)"]];
 for(const [k,l] of hostKeys)field(k,l,"number");
 field("fc_mpa","Concrete cylinder strength MPa","number");field("tension_available_kn","Governing group tension strength kN","number");field("shear_available_kn","Governing group directional shear strength kN","number");
 field("anchor_points","Global anchor X,Z centres (m); semicolon-separated");field("product_reference","Reviewed governing group capacities / product reference");const edge=select("Base anchor shear direction",["+X","-X","+Z","-Z"].map(v=>[v,v]));
 field("source_reference","Base host / clause source reference");field("load_path_reference","Base sole concentric load path reference");
 const scope=n("div");grid.append(scope);let roles={},roleRef=null;const typed=["us_asce_basic_receipt","us_asce_seismic_receipt"].some(k=>Object.hasOwn(model.design_opts??{},k));
 const confirm=n("input");confirm.type="checkbox";confirm.setAttribute("aria-label","Base isolated scope confirmed");const label=n("label","Confirm exact source geometry and sole concentric path; for interaction, the same group governing strengths cover all applicable limit states for this directional case.");label.prepend(confirm);
 function refreshScope(){scope.replaceChildren();roles={};roleRef=null;if(!cs.value)return;if(typed){scope.append(n("p","Current typed ASCE receipt determines nonseismic scope."));return;}
  for(const [k,v] of Object.entries(model.load_combinations?.ULS?.[cs.value]??{})){if(!v)continue;const l=n("label","Action "+k),s=n("select");s.setAttribute("aria-label","Base action scope "+k);s.append(new Option("Unknown","UNKNOWN"),new Option("Nonseismic","NONSEISMIC"),new Option("Seismic","SEISMIC"));s.onchange=()=>confirm.checked=false;l.append(s);scope.append(l);roles[k]=s;}
  roleRef=n("input");roleRef.setAttribute("aria-label","Base nonseismic source reference");roleRef.oninput=()=>confirm.checked=false;scope.append(roleRef);
 }
 function update(){confirm.checked=false;fields.fc_mpa.disabled=kind.value!=="BEARING";for(const k of ["tension_available_kn","shear_available_kn","anchor_points","product_reference"])fields[k].disabled=kind.value!=="INTERACTION";edge.disabled=kind.value!=="INTERACTION";}
 for(const f of Object.values(fields))f.oninput=()=>confirm.checked=false;sup.onchange=kind.onchange=edge.onchange=update;cs.onchange=()=>{refreshScope();update();};update();
 const number=k=>{const s=fields[k].value.trim();if(!s||!Number.isFinite(Number(s)))throw Error("Supply "+k);return Number(s);};
 const note=n("p");note.setAttribute("role","status");const apply=n("button","Bind isolated base limit");apply.type="button";const remove=n("button","Remove isolated base limit");remove.type="button";
 panel.append(grid,label,apply,remove,note);host.append(panel);
 apply.onclick=async()=>{try{if(getModel()!==model)throw Error("Current model changed; reopen settings.");if(!sup.value||!cs.value||!kind.value)throw Error("Choose exact support, named ULS and scope.");
  const input={kind:kind.value,host_rect:Object.fromEntries(hostKeys.map(([k])=>[k,number(k)])),source_reference:fields.source_reference.value.trim(),load_path_reference:fields.load_path_reference.value.trim(),confirmed:confirm.checked};
  if(kind.value==="BEARING")input.fc_mpa=number("fc_mpa");
  else{const pts=fields.anchor_points.value.trim().split(";").map(row=>row.split(",").map(v=>v.trim()===""?NaN:Number(v)));if(pts.some(p=>p.length!==2||!p.every(Number.isFinite)))throw Error("Enter actual X,Z anchor centres.");Object.assign(input,{anchor_points_xz_m:pts,edge_direction:edge.value,tension_available_kn:number("tension_available_kn"),shear_available_kn:number("shear_available_kn"),product_reference:fields.product_reference.value.trim()});}
  if(!typed){input.manual_action_roles=Object.fromEntries(Object.entries(roles).map(([k,v])=>[k,v.value]));input.manual_nonseismic_reference=roleRef?.value.trim()??"";}
  apply.disabled=true;const b=await call("design",{payload:{command:"us_aci_base_prepare_binding",model,support_id:sup.value,case_id:cs.value,input}});
  if(getModel()!==model)throw Error("Model changed; no declaration stored.");const next=structuredClone(model);next.design_opts??={};next.design_opts.us_aci_base_bindings??={};next.design_opts.us_aci_base_bindings[b.support_id]??={};next.design_opts.us_aci_base_bindings[b.support_id][b.case_id]=b;commit(next,"us_aci_base_bind");state("Stored source-declared ACI base limit; solve separately.");
 }catch(e){note.textContent=e.message||String(e);state(note.textContent);}finally{apply.disabled=false;}};
 remove.onclick=()=>{try{if(getModel()!==model)throw Error("Model changed; reopen settings.");const next=structuredClone(model),b=next.design_opts?.us_aci_base_bindings;if(!b?.[sup.value]?.[cs.value])throw Error("No selected source declaration.");delete b[sup.value][cs.value];if(!Object.keys(b[sup.value]).length)delete b[sup.value];commit(next,"us_aci_base_remove");state("Removed isolated ACI base limit; re-solve.");}catch(e){note.textContent=e.message||String(e);}};
}
