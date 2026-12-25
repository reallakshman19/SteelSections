import {showASCEFactorMatrix} from "./us-asce-factor-preview.mjs";
// ASCE section 2.3.6 project-declared signed action factors. No hazard generator.
// Ordinary application requires explicit user click; overstrength/Ecl are preview/export only.
const TYPES=["D","F","L","Lr","S","R","W","WT"],SPECIAL=["H","Fa","Di","Wi","T","N","other_special"];
const activeOf=m=>[...new Set([...[...(m.interface_loads??[]),...(m.member_line_loads??[])].flatMap(x=>Object.keys(x.actions_by_case??{})),...(m.metadata?.include_self_weight!==false?["D"]:[])])].sort();
export function mountUSASCESeismicPanel(host,{model,call,getModel,commit,state}){
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
 const panel=el("details");panel.dataset.asceSeismic="true";panel.append(el("summary","ASCE 7-22 seismic LRFD combination preview"));
 panel.append(el("p","§2.3.6 with separate §12.4.2/3 effects. Use actual signed horizontal patterns, not inferred directions. Ordinary Eh can apply to ULS; overstrength and capacity-limited Ecl stay preview/export. Hazard magnitudes, orthogonal applicability, cantilever §12.4.4 and special loads require separate reviewed inputs."));
 const grid=el("div");grid.className="wb-entity-fields";const fields={};
 function field(key,label,options=null,type="text"){
  const wrap=el("label",label),input=el(options?"select":"input");input.setAttribute("aria-label",label);if(options)input.append(new Option("Select explicitly",""),...options.map(([v,l])=>new Option(l,v)));else{input.type=type;if(type==="number")input.step="any";}
  wrap.append(input);grid.append(wrap);fields[key]=input;input.oninput=()=>invalidate();input.onchange=()=>invalidate();return input;
 }
 const hb=field("horizontal_basis","Seismic horizontal input basis",[["RAW_QE_ORDINARY","Raw QE × rho (ordinary)"],["FACTORED_EH","Already-factored Eh (ordinary)"],["RAW_QE_OVERSTRENGTH","Raw QE × Omega0 (preview only)"],["FACTORED_EMH","Already-factored Emh (preview only)"],["CAPACITY_LIMITED_ECL","Capacity-limited Ecl (preview only)"]]);
 const vb=field("vertical_basis","Seismic vertical input basis",[["DERIVED_SDS_D","0.2 SDS × D"],["EXPLICIT_DOWNWARD_EV","Explicit downward Ev"],["DERIVED_SAV_D","0.3 Sav × D (vertical spectrum option)"],["SDC_B_ZERO","SDC B permitted zero Ev"]]);
 field("sdc","Seismic design category",["B","C","D","E","F"].map(x=>[x,x]));
 field("rho","Seismic redundancy rho",null,"number");field("omega0","Seismic overstrength Omega0",null,"number");field("sds","Seismic SDS",null,"number");field("sav","Seismic Sav",null,"number");
 field("capacity_limited_required","Capacity-limited requirement (overstrength only)",[["no","Not required; verified"],["yes","Required; explicit Ecl"]]);
 field("horizontal_reference","Seismic horizontal source reference");field("vertical_reference","Seismic vertical source reference");field("project_reference","Seismic project design basis");
 const live=field("live_reduction","Seismic combination 6 live load factor",[["full","1.0 (no exception)"],["reduced","0.5 (specific occupancy exception)"]]);
 field("live_lo_psf","Applicable original Lo (psf)",null,"number");field("garage_or_public_assembly","Garage or public assembly occupancy",[["yes","Yes"],["no","No"]]);field("live_reference","Live-load exception source");
 const table=el("table");table.className="wb-data-table";table.style.tableLayout="fixed";table.style.width="100%";table.style.minWidth="0";const th=table.createTHead().insertRow();for(const text of ["Existing action case","Explicit action/effect type","Concurrent pattern ID"]){const q=el("th",text);q.scope="col";q.style.whiteSpace="normal";q.style.overflowWrap="anywhere";th.append(q);}
 const tb=table.createTBody(),controls=new Map(),active=activeOf(model);
 const absent=el("p"),confirm=el("input");confirm.type="checkbox";confirm.setAttribute("aria-label","Confirm limited seismic source and scope");
 const confirmation=el("label","Confirm all signed patterns are supplied, directions and effects are separately qualified, other listed load types absent, Ev is downward, and all special requirements (including §12.4.4 where applicable) are separately reviewed. No full seismic design approval.");confirmation.prepend(confirm);confirmation.style.display="flex";confirmation.style.alignItems="flex-start";confirmation.style.gap="6px";confirm.style.width="auto";confirm.style.flex="0 0 auto";
 const preview=el("button","Preview ASCE seismic factors");preview.type="button";const apply=el("button","Apply ordinary seismic ULS only");apply.type="button";apply.disabled=true;
 const witness=el("button","Load FEMA coefficient witness (preview only)");witness.type="button";
 const save=el("button","Download seismic factor receipt");save.type="button";save.disabled=true;const status=el("p");status.setAttribute("role","status");const out=el("pre");const matrix=el("section");matrix.dataset.asceFactorMatrix="true";
 let receipt=null,referenceOnly=false,revision=0;
 function absentTypes(){return TYPES.filter(t=>![...controls.values()].some(x=>x.type.value===t));}
 function invalidate(){revision++;receipt=null;referenceOnly=false;apply.disabled=true;save.disabled=true;out.textContent="";matrix.replaceChildren();confirm.checked=false;absent.textContent="Explicitly absent if confirmed: "+absentTypes().join(", ")+"; ungenerated special types: "+SPECIAL.join(", ");}
 function modeFields(){
  fields.rho.disabled=hb.value!=="RAW_QE_ORDINARY";fields.omega0.disabled=hb.value!=="RAW_QE_OVERSTRENGTH";
  fields.capacity_limited_required.disabled=!["RAW_QE_OVERSTRENGTH","FACTORED_EMH","CAPACITY_LIMITED_ECL"].includes(hb.value);
  fields.sds.disabled=vb.value!=="DERIVED_SDS_D";fields.sav.disabled=vb.value!=="DERIVED_SAV_D";
  for(const k of ["live_lo_psf","garage_or_public_assembly","live_reference"])fields[k].disabled=live.value!=="reduced";
  for(const k of ["rho","omega0","capacity_limited_required","sds","sav","live_lo_psf","garage_or_public_assembly","live_reference"])if(fields[k].disabled)fields[k].value="";
  invalidate();
 }
 hb.onchange=modeFields;vb.onchange=modeFields;live.onchange=modeFields;
 for(const id of active){
  const type=el("select");type.setAttribute("aria-label","Seismic action type "+id);
  type.append(new Option("Select explicitly",""),...TYPES.map(t=>new Option(t,t)),new Option("Horizontal seismic effect","HORIZ"),new Option("Explicit downward Ev","EV_DOWN"),new Option("Other special","SPECIAL"));
  const pat=el("input");pat.type="text";pat.setAttribute("aria-label","Seismic pattern "+id);
  for(const input of [type,pat]){input.style.width="100%";input.style.minWidth="0";input.style.maxWidth="100%";input.style.boxSizing="border-box";}
  type.onchange=()=>{pat.value=["D","F","EV_DOWN"].includes(type.value)?"permanent":type.value&&type.value!=="SPECIAL"?id:"";invalidate();};pat.oninput=invalidate;
  const r=tb.insertRow();r.insertCell().textContent=id;r.insertCell().append(type);r.insertCell().append(pat);controls.set(id,{type,pat});
 }
 confirm.onchange=()=>{revision++;receipt=null;referenceOnly=false;apply.disabled=true;save.disabled=true;out.textContent="";matrix.replaceChildren();};
 const optionalNum=k=>fields[k].disabled||!fields[k].value.trim()?null:Number(fields[k].value);
 const optionalText=k=>fields[k].disabled||!fields[k].value.trim()?null:fields[k].value.trim();
 const optionalBool=k=>fields[k].disabled||!fields[k].value?null:fields[k].value==="yes";
 preview.onclick=async()=>{const ticket=++revision;receipt=null;referenceOnly=false;apply.disabled=true;save.disabled=true;matrix.replaceChildren();out.textContent="";try{
  if(getModel()!==model)throw Error("Model changed; reopen project settings.");
  if(!confirm.checked)throw Error("Confirm the actual seismic scope and source references.");
  if(!live.value)throw Error("Select the live factor explicitly.");
  const grouped=Object.fromEntries([...TYPES,"HORIZ","EV_DOWN"].map(t=>[t,new Map()]));
  for(const [id,c] of controls){const t=c.type.value,p=c.pat.value.trim();if(!Object.hasOwn(grouped,t)||!p)throw Error("Classify and group every action, including "+id);const a=grouped[t].get(p)??[];a.push(id);grouped[t].set(p,a);}
  if(grouped.EV_DOWN.size>1)throw Error("Explicit Ev cases must be concurrent downward effects, not alternatives.");
  const input={active_case_ids:active,basic_patterns:Object.fromEntries(TYPES.map(t=>[t,[...grouped[t].values()]])),absent_types:absentTypes(),special_absent:SPECIAL,confirmed:true,
   project_reference:fields.project_reference.value.trim(),horizontal_basis:hb.value,horizontal_patterns:[...grouped.HORIZ.values()],horizontal_reference:fields.horizontal_reference.value.trim(),vertical_basis:vb.value,vertical_cases:[...grouped.EV_DOWN.values()].flat(),vertical_reference:fields.vertical_reference.value.trim(),sdc:fields.sdc.value,
   rho:optionalNum("rho"),omega0:optionalNum("omega0"),sds:optionalNum("sds"),sav:optionalNum("sav"),live_reduction:live.value==="reduced",live_lo_psf:optionalNum("live_lo_psf"),garage_or_public_assembly:optionalBool("garage_or_public_assembly"),live_reference:optionalText("live_reference"),capacity_limited_required:optionalBool("capacity_limited_required")};
  const data=await call("design",{payload:{command:"us_asce_seismic_generate",input}});
  if(ticket!==revision)return;receipt=data;save.disabled=false;apply.disabled=!data.ordinary_apply_eligible;
  showASCEFactorMatrix(matrix,data.rows);out.textContent=JSON.stringify(data,null,2);status.textContent=data.rows.length+" basic/seismic combinations · "+(data.ordinary_apply_eligible?"ordinary preview, project unchanged.":"overstrength / capacity-limited preview only; no global ULS application.");
 }catch(e){if(ticket===revision){out.textContent="";status.textContent=String(e.message??e);}}};
 apply.onclick=()=>{try{
  if(referenceOnly||!receipt?.ordinary_apply_eligible||getModel()!==model)throw Error("Ordinary preview stale or not eligible.");
  const sls=model.load_combinations?.SLS??{},service=new Set(Object.values(sls).flatMap(x=>Object.keys(x).filter(k=>x[k]!==0)));
  if(!Object.keys(sls).length||active.some(k=>!service.has(k)))throw Error("Review service register; independent SLS combinations must cover declared actions before ULS application.");
  if(Object.keys(receipt.combinations).some(k=>Object.hasOwn(sls,k))||model.analysis?.combinations_json?.trim())throw Error("Review conflicting combination names or legacy factors.");
  const next=structuredClone(model);next.load_combinations={ULS:structuredClone(receipt.combinations),SLS:structuredClone(sls)};
  next.design_opts={...next.design_opts,us_asce_seismic_receipt:{input:structuredClone(receipt.input),factors_sha256:receipt.factors_sha256},us_code_basis:{...next.design_opts.us_code_basis,combination_reference:"ASCE 7-22 §2.3.1/2.3.6 ordinary LRFD; "+receipt.project_reference}};
  delete next.design_opts.us_asce_basic_receipt;
  commit(next,"apply_asce_ordinary_seismic_lrfd");state("Applied ordinary seismic ULS; existing SLS preserved. Re-solve; other seismic obligations remain unqualified.");
 }catch(e){status.textContent=String(e.message??e);}};
 witness.onclick=async()=>{const ticket=++revision;receipt=null;referenceOnly=true;apply.disabled=true;save.disabled=true;out.textContent="";matrix.replaceChildren();try{const r=await call("design",{payload:{command:"us_asce_seismic_witness"}});if(ticket!==revision)return;receipt=r;showASCEFactorMatrix(matrix,r.current?.rows);out.textContent=JSON.stringify(r,null,2);save.disabled=false;status.textContent="FEMA published coefficient witness · preview only, cannot apply to project."; }catch(e){if(ticket===revision)status.textContent=String(e.message??e);}};
 save.onclick=()=>{if(!receipt)return;const url=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"})),a=el("a");a.href=url;a.download="ASCE22-seismic-LRFD-factor-receipt.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 modeFields();panel.append(witness,grid,table,absent,confirmation,preview,apply,save,status,matrix,out);host.append(panel);
}
