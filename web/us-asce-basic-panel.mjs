import {showASCEFactorMatrix} from "./us-asce-factor-preview.mjs";
// Preview source-based factors from explicitly classified existing signed action cases.
// Applying replaces only ULS by explicit user action; SLS and solver defaults are preserved.
const TYPES=["D","F","L","Lr","S","R","W","WT"];
const SPECIAL=["H","Fa","Di","Wi","T","E","N","other_special"];
const activeOf=model=>[...new Set([...[...(model.interface_loads??[]),...(model.member_line_loads??[])].flatMap(x=>Object.keys(x.actions_by_case??{})),...(model.metadata?.include_self_weight!==false?["D"]:[])])].sort();
export function mountUSASCEBasicPanel(host,{model,call,getModel,commit,state}){
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
 const panel=el("details");panel.dataset.asceBasic="true";panel.append(el("summary","ASCE 7-22 basic LRFD combination preview"));
 panel.append(el("p","§2.3.1 only. Classify every existing signed action. Same variable type and pattern ID act concurrently; different patterns are alternatives. No sign is inferred. No reduced live-load exception; special hazards, seismic, flood, earth pressure, thermal, integrity and service combinations are not generated."));
 const table=el("table");table.className="wb-data-table";table.style.tableLayout="fixed";table.style.width="100%";table.style.minWidth="0";const th=table.createTHead().insertRow();for(const text of ["Existing signed case","Explicit action type","Concurrent pattern ID"]){const t=el("th",text);t.scope="col";t.style.whiteSpace="normal";t.style.overflowWrap="anywhere";th.append(t);}
 const tb=table.createTBody(),controls=new Map(),active=activeOf(model),status=el("p");status.setAttribute("role","status");
 const reference=el("input");reference.type="text";reference.setAttribute("aria-label","ASCE basic project reference");const rl=el("label","Project loading reference");rl.append(reference);
 const confirm=el("input");confirm.type="checkbox";confirm.setAttribute("aria-label","Confirm basic ASCE scope and absent actions");
 const absent=el("p"),confirmation=el("label","Confirm all shown absent basic load types and special types are not applicable to this limited preview, all relevant signed patterns are represented, and no reduced live-load exception is used.");confirmation.prepend(confirm);confirmation.style.display="flex";confirmation.style.alignItems="flex-start";confirmation.style.gap="6px";confirm.style.width="auto";confirm.style.flex="0 0 auto";
 const preview=el("button","Preview ASCE basic ULS");preview.type="button";const apply=el("button","Apply preview to ULS only");apply.type="button";apply.disabled=true;
 const save=el("button","Download factor receipt");save.type="button";save.disabled=true;const out=el("pre");const matrix=el("section");matrix.dataset.asceFactorMatrix="true";let receipt=null,revision=0;
 function absentTypes(){return TYPES.filter(t=>![...controls.values()].some(x=>x.type.value===t));}
 function invalidate(){revision++;receipt=null;apply.disabled=true;save.disabled=true;out.textContent="";matrix.replaceChildren();confirm.checked=false;absent.textContent="Explicitly absent if confirmed: "+absentTypes().join(", ")+"; special: "+SPECIAL.join(", ");}
 for(const id of active){
  const type=el("select");type.setAttribute("aria-label","ASCE action type "+id);type.append(new Option("Select explicitly",""),...TYPES.map(t=>new Option(t,t)),new Option("Special / unsupported","SPECIAL"));
  const pat=el("input");pat.type="text";pat.setAttribute("aria-label","ASCE pattern "+id);pat.placeholder="Pattern ID";
  for(const input of [type,pat]){input.style.width="100%";input.style.minWidth="0";input.style.maxWidth="100%";input.style.boxSizing="border-box";}
  type.onchange=()=>{pat.value=type.value==="D"||type.value==="F"?"permanent":type.value&&type.value!=="SPECIAL"?id:"";invalidate();};
  pat.oninput=invalidate;const r=tb.insertRow();const a=r.insertCell();a.textContent=id;r.insertCell().append(type);r.insertCell().append(pat);controls.set(id,{type,pat});
 }
 reference.oninput=invalidate;confirm.onchange=()=>{revision++;receipt=null;apply.disabled=true;save.disabled=true;out.textContent="";matrix.replaceChildren();};invalidate();
 preview.onclick=async()=>{const ticket=++revision;receipt=null;apply.disabled=true;save.disabled=true;out.textContent="";matrix.replaceChildren();try{
  if(getModel()!==model)throw Error("Model changed; reopen project settings.");
  if(!confirm.checked)throw Error("Confirm the actual basic-only scope and the explicitly absent actions.");
  const grouped=Object.fromEntries(TYPES.map(t=>[t,new Map()]));
  for(const [id,c] of controls){const t=c.type.value,p=c.pat.value.trim();if(!TYPES.includes(t)||!p)throw Error("Classify and group action "+id+"; special types are not generated.");const arr=grouped[t].get(p)??[];arr.push(id);grouped[t].set(p,arr);}
  const patterns=Object.fromEntries(TYPES.map(t=>[t,[...grouped[t].values()]]));
  const input={active_case_ids:active,patterns,absent_types:absentTypes(),special_absent:SPECIAL,confirmed:true,project_reference:reference.value.trim()};
  const data=await call("design",{payload:{command:"us_asce_basic_generate",input}});
  if(ticket!==revision)return;receipt=data;save.disabled=false;apply.disabled=false;
  showASCEFactorMatrix(matrix,data.rows);out.textContent=JSON.stringify(data,null,2);status.textContent=data.rows.length+" distinct basic LRFD combinations · preview only; project unchanged.";
 }catch(e){if(ticket===revision)status.textContent=String(e.message??e);}};
 apply.onclick=()=>{try{
  if(!receipt||getModel()!==model)throw Error("Preview stale: review the current model first.");
  const sls=model.load_combinations?.SLS??{};
  if(!Object.keys(sls).length)throw Error("Retain or supply project-declared SLS combinations before applying ULS.");
  const service=new Set(Object.values(sls).flatMap(x=>Object.keys(x).filter(k=>x[k]!==0)));
  if(active.some(k=>!service.has(k)))throw Error("Existing SLS register omits active load cases; review service combinations separately.");
  if(Object.keys(receipt.combinations).some(k=>Object.hasOwn(sls,k)))throw Error("Generated ULS name conflicts with an existing service combination.");
  if(model.analysis?.combinations_json?.trim())throw Error("Clear conflicting legacy combinations explicitly.");
  const next=structuredClone(model);next.load_combinations={ULS:structuredClone(receipt.combinations),SLS:structuredClone(sls)};
  next.design_opts={...next.design_opts,us_asce_basic_receipt:{input:structuredClone(receipt.input),factors_sha256:receipt.factors_sha256},us_code_basis:{...next.design_opts.us_code_basis,combination_reference:"ASCE/SEI 7-22 §2.3.1 basic LRFD; explicit project scope "+receipt.project_reference}};
  delete next.design_opts.us_asce_seismic_receipt;
  commit(next,"apply_asce_basic_lrfd");state("Applied preview to ULS only; existing SLS preserved. Re-solve; basic factor receipt is not full code qualification.");
 }catch(e){status.textContent=String(e.message??e);}};
 save.onclick=()=>{if(!receipt)return;const url=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"})),a=el("a");a.href=url;a.download="ASCE22-basic-LRFD-factor-receipt.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 panel.append(table,rl,absent,confirmation,preview,apply,save,status,matrix,out);host.append(panel);
}
