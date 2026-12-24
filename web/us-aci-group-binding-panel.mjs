// Explicit independent concrete host declaration, not an FE anchor model.
export function mountUSACIGroupBindingPanel(host,{model,call,getModel,commit,state,selectedId}){
 const el=(tag,t)=>{const n=document.createElement(tag);if(t)n.textContent=t;return n;};
 const panel=el("details");panel.dataset.usBenchmark="aci-group-binding";panel.append(el("summary","Bind ACI static two-anchor breakout to actual support"));
 panel.append(el("p","Independent source-declared rectangular concrete host only, no automatic footing/pedestal substitution. Two actual anchors, explicit global plate dimensions, concrete cylinder strength and source references required. Static isolated uplift or edge-normal shear only; SI errata and complete anchorage not qualified."));
 const grid=el("div");grid.className="wb-entity-fields";const fields={};
 const field=(k,label,type="text",value="")=>{const w=el("label",label),i=el("input");i.type=type;if(type==="number")i.step="any";i.value=value;i.setAttribute("aria-label",label);w.append(i);grid.append(w);fields[k]=i;return i;};
 field("support","ACI support ID","text",selectedId&&model.supports.some(s=>s.id===selectedId)?selectedId:"");
 const cs=el("select");cs.setAttribute("aria-label","ACI support ULS combination");cs.append(new Option("Select exact ULS",""));for(const k of Object.keys(model.load_combinations?.ULS??{}))cs.append(new Option(k,k));grid.append(cs);
 const mode=el("select");mode.setAttribute("aria-label","ACI group breakout mode");mode.append(new Option("Select isolated mode",""),new Option("Tension / uplift","TENSION"),new Option("Shear toward edge","SHEAR"));grid.append(mode);
 const edge=el("select");edge.setAttribute("aria-label","ACI nearest free-edge direction");edge.append(new Option("Select free edge",""),...["+X","-X","+Z","-Z"].map(k=>new Option(k,k)));grid.append(edge);
 const product=el("select");product.setAttribute("aria-label","ACI source-specific anchor product");product.append(new Option("Select exact declared product",""),new Option("ESR-2691 FH II 12 S (M8)","ESR2691_FHII12S_M8"));grid.append(product);
 const hostKeys=["xmin_m","xmax_m","zmin_m","zmax_m","thickness_mm","surface_y_m"];
 for(const [k,l]of [["xmin_m","Host min X (m)"],["xmax_m","Host max X (m)"],["zmin_m","Host min Z (m)"],["zmax_m","Host max Z (m)"],["thickness_mm","Host concrete thickness (mm)"],["surface_y_m","Host top / group transfer plane Y (m)"],["ax","Anchor 1 X (m)"],["az","Anchor 1 Z (m)"],["bx","Anchor 2 X (m)"],["bz","Anchor 2 Z (m)"],["fc_mpa","ACI cylinder concrete strength (MPa)"],["hef_mm","Effective embedment (mm)"],["phi","ACI source resistance factor"],["lambda_a","ACI source concrete modifier"],["da_mm","Anchor diameter for shear (mm)"],["le_mm","Effective shear bearing length (mm)"]])field(k,l,"number");
 for(const [k,l]of [["host_reference","Independent concrete host geometry source"],["product_reference","Actual anchor product / qualification reference"],["source_reference","ACI breakout calculation / factor source"],["load_path_reference","Reviewed sole concentric load-path reference"]])field(k,l);
 const scopeBox=el("div");scopeBox.className="wb-entity-fields";scopeBox.dataset.aciActionScope="true";grid.append(scopeBox);
 const hasASCE=["us_asce_basic_receipt","us_asce_seismic_receipt"].some(k=>Object.hasOwn(model.design_opts??{},k));
 let scopeRoles=Object.create(null),scopeReference=null;
 function rebuildScope(){scopeBox.replaceChildren();scopeRoles=Object.create(null);scopeReference=null;
  if(!cs.value)return;
  if(hasASCE){scopeBox.append(el("p","Static-only load scope: the current ASCE typed factor receipt must replay exactly; seismic or stale scope is withheld."));return;}
  scopeBox.append(el("p","Static-only scope: classify every nonzero factored action in this ULS. A linear static solution does not establish nonseismic demand."));
  for(const [id,factor] of Object.entries(model.load_combinations?.ULS?.[cs.value]??{})){if(factor===0)continue;const name="ACI action scope: "+id,w=el("label",name+" ("+factor+")"),i=el("select");i.setAttribute("aria-label",name);i.append(new Option("Unknown / not evaluated","UNKNOWN"),new Option("Source-declared nonseismic","NONSEISMIC"),new Option("Seismic","SEISMIC"));i.onchange=changed;w.append(i);scopeBox.append(w);scopeRoles[id]=i;}
  const w=el("label","ACI nonseismic action source"),i=el("input");i.setAttribute("aria-label","ACI nonseismic action source");i.oninput=changed;w.append(i);scopeBox.append(w);scopeReference=i;
 }
 const sole=el("input");sole.type="checkbox";sole.setAttribute("aria-label","ACI sole concentric path confirmed");const soleLabel=el("label","Confirm this group is the sole reviewed concentric path for selected isolated static action; not a distributed or combined anchor force.");soleLabel.prepend(sole);
 const conf=el("input");conf.type="checkbox";conf.setAttribute("aria-label","ACI source scope confirmed");const confLabel=el("label","Confirm actual source geometry, product particulars, cracked normal-weight concrete, no supplementary reinforcement and source-specific breakout factors.");confLabel.prepend(conf);
 const limits=el("input");limits.type="checkbox";limits.setAttribute("aria-label","ACI additional product limit states confirmed");
 const limitsLabel=el("label","Separately confirm these two equal source-product anchors participate in the reviewed concentric load path; evaluate source-rated steel and applicable pryout as additional isolated checks.");limitsLabel.prepend(limits);
 field("product_limits_reference","Reviewed product limit states / equal participation source");
 const note=el("p");note.setAttribute("role","status");const graph=document.createElementNS("http://www.w3.org/2000/svg","svg");graph.setAttribute("viewBox","0 0 480 220");graph.setAttribute("aria-label","Declared concrete anchor host plan");graph.style.cssText="width:100%;max-width:480px;border:1px solid #cad5e3;background:#f8fafc";
 const draw=(tag,attr,t)=>{const n=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const [k,v]of Object.entries(attr))n.setAttribute(k,String(v));if(t!==undefined)n.textContent=t;graph.append(n);return n;};
 const val=k=>fields[k].value.trim()?Number(fields[k].value):NaN;
 function preview(){
  graph.replaceChildren();const v=hostKeys.slice(0,4).map(val),[xmin,xmax,zmin,zmax]=v;
  if(!v.every(Number.isFinite)||xmax<=xmin||zmax<=zmin){draw("text",{x:20,y:30,fill:"#345"},"Enter actual host rectangle and both anchor coordinates");return;}
  const scale=Math.min(350/(xmax-xmin),145/(zmax-zmin)),w=(xmax-xmin)*scale,h=(zmax-zmin)*scale,x0=(480-w)/2,y0=30+(145-h)/2;
  const x=x=>x0+(x-xmin)*scale,y=z=>y0+(zmax-z)*scale;
  draw("rect",{x:x0,y:y0,width:w,height:h,fill:"#e4e9ef",stroke:"#56616f","stroke-width":2});
  const ed={"+X":[x0+w,y0,x0+w,y0+h],"-X":[x0,y0,x0,y0+h],"+Z":[x0,y0,x0+w,y0],"-Z":[x0,y0+h,x0+w,y0+h]}[edge.value];
  if(ed)draw("line",{x1:ed[0],y1:ed[1],x2:ed[2],y2:ed[3],stroke:"#bb3030","stroke-width":4});
  const pts=[[val("ax"),val("az"),"ax"],[val("bx"),val("bz"),"bx"]];
  if(pts.every(p=>Number.isFinite(p[0])&&Number.isFinite(p[1]))){draw("line",{x1:x(pts[0][0]),y1:y(pts[0][1]),x2:x(pts[1][0]),y2:y(pts[1][1]),stroke:"#166aa0","stroke-dasharray":"4 3"});
   pts.forEach((p,j)=>{const g=draw("circle",{cx:x(p[0]),cy:y(p[1]),r:6,fill:"#166aa0",stroke:"white","stroke-width":1,tabindex:0,role:"button","aria-label":"Edit anchor "+(j+1)+" X coordinate"});g.addEventListener("click",()=>fields[p[2]].focus());g.addEventListener("keydown",e=>{if(e.key==="Enter")fields[p[2]].focus();});draw("text",{x:x(p[0])+9,y:y(p[1])-7,fill:"#122c43","font-size":12},"A"+(j+1));});
  }
  const sp=model.supports.find(s=>s.id===fields.support.value.trim());if(sp){draw("circle",{cx:x(sp.xyz_m[0]),cy:y(sp.xyz_m[2]),r:5,fill:"none",stroke:"#bc7417","stroke-width":2});}
  draw("text",{x:20,y:204,fill:"#435","font-size":12},"Plan X→ / Z↑ · red = declared free edge · orange = actual support point");
 }
 function changed(){conf.checked=false;sole.checked=false;limits.checked=false;preview();}
 for(const i of Object.values(fields))i.oninput=changed;cs.onchange=()=>{rebuildScope();changed();};edge.onchange=changed;product.onchange=changed;mode.onchange=()=>{fields.da_mm.disabled=mode.value!=="SHEAR";fields.le_mm.disabled=mode.value!=="SHEAR";changed();};
 fields.da_mm.disabled=true;fields.le_mm.disabled=true;
 const apply=el("button","Bind ACI support group");apply.type="button";const remove=el("button","Remove selected ACI support group");remove.type="button";
 panel.append(grid,graph,soleLabel,confLabel,limitsLabel,apply,remove,note);host.append(panel);preview();
 apply.onclick=async()=>{try{if(getModel()!==model)throw Error("Model changed; reopen current project settings.");if(!fields.support.value.trim()||!cs.value||!mode.value||!edge.value||!product.value)throw Error("Select exact support, case, source product, mode and free edge");
  const input={mode:mode.value,edge_direction:edge.value,product_id:product.value,confirmed:conf.checked,confirmed_sole_concentric_path:sole.checked,host_rect:{},anchor_points_xz_m:[]};
  for(const k of hostKeys){if(!Number.isFinite(val(k)))throw Error("Supply "+k);input.host_rect[k]=val(k);}
  for(const pair of [["ax","az"],["bx","bz"]]){if(pair.some(k=>!Number.isFinite(val(k))))throw Error("Supply both actual anchor centres");input.anchor_points_xz_m.push(pair.map(val));}
  for(const k of ["fc_mpa","hef_mm","phi","lambda_a","da_mm","le_mm"]){if(mode.value!=="SHEAR"&&["da_mm","le_mm"].includes(k)){input[k]=null;continue;}if(!Number.isFinite(val(k)))throw Error("Supply "+k);input[k]=val(k);}
  for(const k of ["host_reference","product_reference","source_reference","load_path_reference"]){if(!fields[k].value.trim())throw Error("Supply "+k);input[k]=fields[k].value.trim();}
  if(!hasASCE){input.manual_action_roles=Object.fromEntries(Object.entries(scopeRoles).map(([k,v])=>[k,v.value]));input.manual_nonseismic_reference=scopeReference?.value.trim()??"";}
  if(limits.checked){if(!fields.product_limits_reference.value.trim())throw Error("Supply separate product limits/equal participation source");input.product_limits_confirmed=true;input.product_limits_reference=fields.product_limits_reference.value.trim();}
  apply.disabled=true;const b=await call("design",{payload:{command:"us_aci_group_prepare_binding",model,support_id:fields.support.value.trim(),case_id:cs.value,input}});
  if(getModel()!==model)throw Error("Model changed during binding; no record stored.");const next=structuredClone(model);next.design_opts??={};next.design_opts.us_aci_breakout_bindings??={};next.design_opts.us_aci_breakout_bindings[b.support_id]??={};next.design_opts.us_aci_breakout_bindings[b.support_id][b.case_id]=b;commit(next,"us_aci_group_bind");state("Stored source-declared ACI support binding; solve for isolated breakout review.");
 }catch(e){note.textContent=e.message||String(e);state(note.textContent);}finally{apply.disabled=false;}};
 remove.onclick=()=>{try{if(getModel()!==model)throw Error("Model changed; reopen current project settings.");const next=structuredClone(model),sid=fields.support.value.trim(),name=cs.value,b=next.design_opts?.us_aci_breakout_bindings;if(!b?.[sid]?.[name])throw Error("No selected support group binding.");delete b[sid][name];if(!Object.keys(b[sid]).length)delete b[sid];commit(next,"us_aci_group_remove");state("Removed selected ACI support binding; re-solve.");}catch(e){note.textContent=e.message||String(e);}};
}
