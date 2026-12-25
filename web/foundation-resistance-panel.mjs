// Project-specific foundation resistance declarations. Native solver binds
// every declaration to the exact current coupled mechanics receipt.
const SCHEMA="steel-sections/foundation-resistance-review/v1";
const clone=structuredClone, finite=Number.isFinite;
const fmt=(n,d=3)=>finite(n)?n.toFixed(d):"-";
function el(d,tag,text){const n=d.createElement(tag);if(text!==undefined)n.textContent=text;return n;}
function field(d,host,title,{type="number",choices,value}={}){
 const label=el(d,"label",title),n=el(d,choices?"select":"input");
 n.setAttribute("aria-label",title);
 if(choices){n.append(new Option("Select explicitly",""),...choices.map(v=>new Option(v,v)));}
 else{n.type=type;if(type==="number")n.step="any";}
 if(type==="checkbox")n.checked=value===true;else n.value=value??"";
 label.append(n);host.append(label);return n;
}
const num=n=>n.value.trim()===""?null:n.valueAsNumber;
function group(d,host,title,prior){
 const details=el(d,"details"),summary=el(d,"summary",title),enabled=field(d,details,"Enable "+title,{type:"checkbox",value:!!prior});
 details.prepend(summary);details.open=!!prior;host.append(details);return {details,enabled};
}
export function mountContactInputs(host,{mode="sleeper",level="SLS",prior={},onChange=()=>{}}={}){
 const d=host.ownerDocument,box=el(d,"div");box.className="wb-tools";host.append(box);
 let source=field(d,box,"Project soil/load-basis source",{type:"text",value:prior?.source}),
     vertical=field(d,box,"Confirm complete vertical pressure basis",{type:"checkbox",value:prior?.vertical_basis_confirmed});
 const bp=prior?.bearing,b=group(d,box,"Bearing resistance",bp);
 const bm=field(d,b.details,"Bearing pressure basis",{choices:["GROSS","NET_ADDITIONAL"],value:bp?.pressure_basis});
 const bl=field(d,b.details,"Bearing resistance level",{choices:["ALLOWABLE_SERVICE","FACTORED_STRENGTH"],value:bp?.resistance_level});
 const cap=field(d,b.details,"Bearing resistance (kPa)",{value:bp?.capacity_kpa});
 const off=field(d,b.details,"Removed overburden reference (kPa)",{value:bp?.removed_overburden_kpa});
 const bs=field(d,b.details,"Bearing source and matching load basis",{type:"text",value:bp?.source});
 const zp=prior?.settlement,z=group(d,box,"Settlement limit",zp);
 const zl=field(d,z.details,"Service settlement limit (mm)",{value:zp?.limit_mm});
 const zs=field(d,z.details,"Settlement limit source",{type:"text",value:zp?.source});
 const sp=prior?.sliding,s=group(d,box,"Sliding resultant",sp);
 const mu=field(d,s.details,"Project soil friction coefficient",{value:sp?.mu});
 const sl=field(d,s.details,"Sliding resistance level",{choices:["ALLOWABLE_SERVICE","FACTORED_STRENGTH"],value:sp?.resistance_level});
 const sf=field(d,s.details,"Service safety factor or strength phi",{value:sp?.factor});
 const ss=field(d,s.details,"Friction and factor source",{type:"text",value:sp?.source});
 let path=field(d,s.details,mode==="trench"?"Confirm shell reference-anchor replacement screen":"Confirm separate ground-plane action, no frame reallocation",{type:"checkbox",value:sp?.ground_plane_path_confirmed});
 let x,zf,y,ar;
 if(mode==="sleeper"){
  x=field(d,s.details,"Distinct ground-plane Fx (kN)",{value:sp?.Fx_kn});
  zf=field(d,s.details,"Distinct ground-plane Fz (kN)",{value:sp?.Fz_kn});
  y=field(d,s.details,"Ground-plane My torsion (kNm)",{value:sp?.My_knm});
  ar=field(d,s.details,"Same named case external action source",{type:"text",value:sp?.action_reference});
 }else s.details.append(el(d,"p","Uses actual shell net horizontal resultant at the base centroid; zero vertical-axis torsion required. Does not solve lateral soil/slip."));
 box.addEventListener("input",onChange);box.addEventListener("change",onChange);
 return {read(){return {source:source.value,vertical_basis_confirmed:vertical.checked,level,
   bearing:b.enabled.checked?{pressure_basis:bm.value,resistance_level:bl.value,capacity_kpa:num(cap),removed_overburden_kpa:num(off),source:bs.value}:null,
   settlement:z.enabled.checked?{limit_mm:num(zl),source:zs.value}:null,
   sliding:s.enabled.checked?{mu:num(mu),resistance_level:sl.value,factor:num(sf),source:ss.value,ground_plane_path_confirmed:path.checked,
     action_basis:mode==="trench"?"SHELL_REFERENCE_ANCHOR_REPLACEMENT_REVIEW":"EXTERNAL_GROUND_PLANE_ONLY_NO_FRAME_REALLOCATION",
     ...(mode==="sleeper"?{Fx_kn:num(x),Fz_kn:num(zf),My_knm:num(y),action_reference:ar.value}:{})}:null};}};
}
export function resistanceRows(host,receipt){
 const d=host.ownerDocument;if(!receipt)return;
 host.append(el(d,"p","Foundation resistance: "+(receipt.status??"NOT_EVALUATED")+" "+(receipt.reason??"")));
 if(receipt.warning)host.append(el(d,"p",receipt.warning));
 const t=el(d,"table");t.className="wb-joint-geometry-grid";const h=t.createTHead().insertRow();for(const x of ["Case","Check","Demand","Resistance","UR","Status / reason"])h.append(el(d,"th",x));const body=t.createTBody();
 const cases=receipt.cases??{[receipt.level??"Current shell"]:receipt};
 for(const [name,c] of Object.entries(cases)){
  let n=0;
  for(const [k,v] of [["bearing",c.bearing],["settlement",c.settlement],["sliding",c.sliding],...Object.entries(c.anchors??{}).map(([k,v])=>["Seat "+k,v])]){
   if(!v)continue;n++;const r=body.insertRow();
   for(const x of [name,k,fmt(v.demand??v.demand_kn)+(v.unit?" "+v.unit:""),fmt(v.resistance),fmt(v.ur),v.status+(v.reason?" / "+v.reason:"")])r.insertCell().textContent=x;
   if(v.limit_states)for(const [k,l] of Object.entries(v.limit_states)){const rr=body.insertRow();for(const x of [name,k,fmt(l.demand??l.demand_kn),fmt(l.resistance??l.available_kn),fmt(l.ur),l.status+(l.reason?" / "+l.reason:"")])rr.insertCell().textContent=x;}
  }
  if(!n){const r=body.insertRow();for(const x of [name,"Current case","-","-","-",c.status+" / "+(c.reason??"")])r.insertCell().textContent=x;}
 }
 host.append(t);if(receipt.code_note)host.append(el(d,"p",receipt.code_note));
}
function mountSeatInputs(host,seats,prior={}){
 const d=host.ownerDocument,out={};
 for(const id of seats){
  const a=prior[id]??{},g=group(d,host,"Anchor seat "+id,prior[id]);
  const method=field(d,g.details,"Seat "+id+" resistance method",{choices:["DECLARED_GROUP_DESIGN_RESISTANCE","ACI_ESR2691_TWO_ANCHOR_DIAGNOSTIC"],value:a.method});
  const source=field(d,g.details,"Seat "+id+" exact group source",{type:"text",value:a.source});
  const cap=field(d,g.details,"Seat "+id+" factored tension resistance (kN)",{value:a.design_tension_kn});
  const spacing=field(d,g.details,"Seat "+id+" transverse anchor spacing (mm)",{value:a.spacing_mm});
  const fc=field(d,g.details,"Seat "+id+" concrete strength (MPa)",{value:a.fc_mpa});
  const phi=field(d,g.details,"Seat "+id+" concrete breakout phi",{value:a.concrete_phi});
  const pair=field(d,g.details,"Seat "+id+" actual two equal centred FH II 12 S M8 anchors, cracked normal-weight concrete, no supplementary steel",{type:"checkbox",value:a.confirm_equal_centered_transverse_pair});
  const confirmed=field(d,g.details,"Seat "+id+" reviewed tension-only path",{type:"checkbox",value:a.tension_only_path_confirmed});
  out[id]=()=>g.enabled.checked?{seat_id:id,method:method.value,source:source.value,design_tension_kn:num(cap),spacing_mm:num(spacing),fc_mpa:num(fc),concrete_phi:num(phi),confirm_equal_centered_transverse_pair:pair.checked,tension_only_path_confirmed:confirmed.checked}:null;
 }
 return ()=>Object.fromEntries(Object.entries(out).map(([id,f])=>[id,f()]).filter(([,v])=>v!==null));
}
export function renderFoundationResistance(host,{model,id,getModel,onCommit,onStatus,currentResult}){
 const d=host.ownerDocument,box=el(d,"details");box.dataset.foundationResistance="true";box.append(el(d,"summary","Project foundation resistance (case-bound review)"));
 host.append(box);
 const study=currentResult?.coupled_sleeper_studies?.[id],saved=model.metadata?.foundation_resistance_reviews?.[id];
 const basis=study?.resistance_study_basis_sha256??saved?.study_basis_sha256,groups=study?.resistance_case_groups??saved?.case_groups;
 box.append(el(d,"p","No geotechnical capacity is inferred from Winkler stiffness. Existing frame lateral restraints stay separate; only a distinct ground-plane action may enter sliding."));
 if(study?.foundation_resistance)resistanceRows(box,study.foundation_resistance);
 if(!basis||!groups||!Object.keys(groups).length){box.append(el(d,"p","Run a current coupled sleeper solve to bind exact named cases before entering resistance."));return;}
 if(saved&&saved.study_basis_sha256!==basis)box.append(el(d,"p","STALE resistance declarations. Review source and current exact case again."));
 const select=field(d,box,"Foundation named case",{choices:Object.keys(groups)}),form=el(d,"div");box.append(form);
 const retained=clone(saved?.study_basis_sha256===basis?saved.cases??{}:{});
 const save=el(d,"button","Apply current foundation resistance case");save.type="button";save.disabled=true;box.append(save);
 const remove=el(d,"button","Remove foundation resistance review");remove.type="button";box.append(remove);
 remove.disabled=!saved;remove.onclick=()=>{if(getModel()!==model)return;const n=clone(model);delete n.metadata.foundation_resistance_reviews[id];onCommit(n,"foundation_resistance_review");onStatus("Foundation resistance review removed.");};
 const status=el(d,"p");status.setAttribute("role","status");box.append(status);
 let read,readSeats,confirm,readActionClassification;
 function redraw(){form.replaceChildren();const name=select.value,level=groups[name];save.disabled=!level;if(!level)return;
  const prior=retained[name]??{};if(!study)form.append(el(d,"p","Stored study identity: after saving, re-solve before relying on results."));
  if(study&&study.cases?.[name]?.status!=="REVIEW_MESH_CONVERGED"){form.append(el(d,"p","Current named case is not mesh-converged; refine before binding capacity."));save.disabled=true;}
  read=mountContactInputs(form,{mode:"sleeper",level,prior}).read;
  const seats=(model.supports??[]).filter(sp=>sp.sleeper_id===id).map(sp=>sp.id);
  readSeats=level==="ULS"?mountSeatInputs(form,seats,prior.anchors??{}):()=>({});
  readActionClassification=()=>({});
  if(level==="ULS"&&model.code_basis==="AISC360_ASCE7_ACI318"&&!model.design_opts?.us_asce_basic_receipt&&!model.design_opts?.us_asce_seismic_receipt){
   const a=el(d,"details");a.append(el(d,"summary","Manual nonseismic action classification (ACI product diagnostic only)"));form.append(a);const roles={};for(const [k,v] of Object.entries(model.load_combinations?.ULS?.[name]??{}))if(v!==0)roles[k]=field(d,a,"Action "+k+" classification",{choices:["NONSEISMIC","SEISMIC","UNKNOWN"],value:prior.manual_nonseismic_roles?.[k]});const ar=field(d,a,"Nonseismic action classification source",{type:"text",value:prior.manual_nonseismic_reference});readActionClassification=()=>({manual_nonseismic_roles:Object.fromEntries(Object.entries(roles).map(([k,v])=>[k,v.value])),manual_nonseismic_reference:ar.value});
  }
  confirm=field(d,form,"Confirm current exact case and all project sources",{type:"checkbox"});
 }
 select.onchange=redraw;
 save.onclick=()=>{try{
   if(getModel()!==model||!select.value||!confirm?.checked)throw Error("Review current model, exact case and source declarations first.");
   const rec=read();if(!rec.source.trim())throw Error("Explicit project soil and load basis source required.");
   retained[select.value]={...rec,anchors:readSeats(),...readActionClassification()};
   const n=clone(model);n.metadata={...n.metadata,foundation_resistance_reviews:{...(n.metadata?.foundation_resistance_reviews??{}),[id]:{schema:SCHEMA,confirmed:true,study_basis_sha256:basis,case_groups:clone(groups),cases:retained}}};
   onCommit(n,"foundation_resistance_review");onStatus("Foundation resistance source recorded; re-solve current coupled model.");
 }catch(e){status.textContent=e.message;}};
}


// Reusable shell-side control. Unlike an ordinary capacity setting, the
// stored declaration retains the geometry/load/support snapshot it reviewed.
export function trenchBasisSnapshot(geometry,shell){
 const keys=["nu","E_factor","base_down_kpa","support_mode","soil_k_kn_m3","horizontal_restraint","mesh_longitudinal","mesh_transverse","mesh_height","source"];
 return {geometry:clone(geometry),shell_support_basis:Object.fromEntries(keys.map(k=>[k,shell[k]??null]))};
}
export function mountTrenchResistance(host,{getGeometry,getShell,onChange=()=>{}}){
 const d=host.ownerDocument,box=el(d,"details");box.dataset.trenchFoundationResistance="true";box.append(el(d,"summary","Project soil bearing, settlement and sliding review"));
 const enabled=field(d,box,"Enable trench foundation resistance",{type:"checkbox"});
 const form=el(d,"div");box.append(form);const bind=el(d,"button","Bind current trench soil resistance source");bind.type="button";box.append(bind);
 const confirm=field(d,box,"Confirm current trench geometry, support and pressure source",{type:"checkbox"});
 const status=el(d,"p");status.setAttribute("aria-live","polite");box.append(status);host.append(box);
 let controls,bound=null,level=null,caseName=null;
 function redraw(prior={}){
  form.replaceChildren();controls=mountContactInputs(form,{mode:"trench",level:prior.level??"SLS",prior,
   onChange:()=>{bound=null;confirm.checked=false;status.textContent="Resistance declaration edited; bind exact current source again.";onChange();}});
 }
 redraw();
 enabled.onchange=()=>{bound=null;confirm.checked=false;onChange();};
 bind.onclick=()=>{try{
   if(!enabled.checked||!confirm.checked)throw Error("Confirm current trench physical and load basis before binding.");
   const g=getGeometry(),s=getShell(),v=controls.read();if(!v.source.trim())throw Error("Explicit project soil/load source required.");
   level={SERVICE:"SLS",STRENGTH:"ULS"}[g.load_level];caseName=g.case_name;
   if(!level||!caseName)throw Error("Explicit named service or strength pressure case required.");
   bound=trenchBasisSnapshot(g,s);status.textContent="Bound to "+caseName+" / "+level+". Solve to evaluate; input changes require rebind.";onChange();
 }catch(e){status.textContent=e.message;}};
 return {set(prior){enabled.checked=!!prior;bound=prior?.confirmed?clone(prior.basis_snapshot??null):null;level=prior?.level??null;caseName=prior?.case_name??null;redraw(prior??{});confirm.checked=false;box.open=!!prior;status.textContent=bound?"Stored named case source; re-solve or explicitly bind again.":"";},
   read(){if(!enabled.checked)return null;return {...controls.read(),confirmed:!!bound,basis_snapshot:bound,level:level??"",case_name:caseName??""};}};
}
