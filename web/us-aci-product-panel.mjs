// Source-specific product diagnostic, independent of active model.
export function mountUSACIProductPanel(host,call){
 const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=String(t);return n;};
 const panel=el("details");panel.dataset.usBenchmark="aci-product";panel.append(el("summary","ACI source-specific anchor steel / pryout benchmark diagnostics"));
 panel.append(el("p","ESR-2691 FH II 12 S (M8) source-only static product subresults. No installed product, whole anchor or SI errata qualification."));
 const picker=el("select");picker.setAttribute("aria-label","ACI product benchmark");const load=el("button","Load ACI product benchmark");load.type="button";load.disabled=true;const run=el("button","Check ACI product diagnostic");run.type="button";run.disabled=true;
 const field=el("input");field.type="number";field.step="any";field.value="0";field.setAttribute("aria-label","Declared independent static group demand (kN)");const label=el("label","Optional declared group demand (kN)");label.append(field);
 const save=el("button","Download ACI product receipt");save.type="button";save.disabled=true;const note=el("p");note.setAttribute("role","status");const out=el("pre");panel.append(picker,load,label,run,save,note,out);host.append(panel);
 let data=null,loaded=null,receipt=null,n=0;
 function invalidate(){n++;receipt=null;save.disabled=true;out.textContent="Run current inputs explicitly.";}
 panel.addEventListener("toggle",async()=>{if(!panel.open||data)return;try{data=await call("design",{payload:{command:"us_aci_product_catalogue"}});picker.replaceChildren(...data.cases.map(c=>new Option(c.id,c.id)));load.disabled=false;note.textContent=data.source;}catch(e){note.textContent=String(e.message??e);}});
 picker.onchange=()=>{loaded=null;run.disabled=true;invalidate();};field.oninput=invalidate;
 load.onclick=()=>{loaded=data?.cases.find(c=>c.id===picker.value);if(!loaded)return;field.value="0";invalidate();run.disabled=false;note.textContent=loaded.source_note;};
 run.onclick=async()=>{const seq=++n;receipt=null;save.disabled=true;try{if(!loaded||!field.value.trim()||!Number.isFinite(Number(field.value)))throw Error("Load source and supply finite demand");
  const input={...structuredClone(data.input),mode:loaded.mode,demand_kn:Number(field.value)};const checks=await call("design",{payload:{command:"us_aci_product_check",input}});if(seq!==n)return;
  const current=checks[loaded.kind];if(!Number.isFinite(current?.available_kn))throw Error("Reference subresult outside evaluated scope");
  receipt={schema:"steel-sections/aci-product-source-receipt/1",input,current,reference:{id:loaded.id,expected_factored_kn:loaded.expected_factored_kn,source_note:loaded.source_note,page:loaded.page,source_pdf_sha256:data.source_pdf_sha256,error_pct:100*Math.abs(current.available_kn/loaded.expected_factored_kn-1)}};out.textContent=JSON.stringify(receipt,null,2);save.disabled=false;note.textContent="Independent source subresult, not model or whole-design approval.";
 }catch(e){if(seq===n){out.textContent="";note.textContent=String(e.message??e);}}};
 save.onclick=()=>{if(!receipt)return;const u=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"})),a=el("a");a.href=u;a.download="ACI-product-diagnostic.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};
 mountESRGroupPanel(host,call);
}
function mountESRGroupPanel(host,call){
 const el=(tag,t)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=String(t);return n;};
 const panel=el("details");panel.dataset.usBenchmark="aci-esr-group";panel.append(el("summary","ACI ESR2691 combined anchor source benchmarks"),el("p","Eight distinct independent source/hand controls, exact pinned table factors, static concentric pair. Does not change the current model."));
 const picker=el("select");picker.setAttribute("aria-label","ESR group benchmark");const load=el("button","Load ESR group benchmark"),check=el("button","Check ESR group benchmark"),save=el("button","Download ESR group receipt");for(const b of [load,check,save]){b.type="button";b.disabled=true;}const note=el("p");note.setAttribute("role","status");const out=el("pre");panel.append(picker,load,check,save,note,out);host.append(panel);
 let data=null,loaded=null,receipt=null,seq=0;
 function invalidate(){seq++;receipt=null;save.disabled=true;out.textContent="Select, load and check a source witness.";}
 panel.addEventListener("toggle",async()=>{if(!panel.open||data)return;try{data=await call("design",{payload:{command:"us_aci_esr_group_catalogue"}});picker.replaceChildren(...data.cases.map(c=>new Option(c.id,c.id)));load.disabled=false;note.textContent=data.scope;}catch(e){note.textContent=String(e.message??e);}});
 picker.onchange=()=>{loaded=null;check.disabled=true;invalidate();};load.onclick=()=>{loaded=data?.cases.find(c=>c.id===picker.value);if(!loaded)return;invalidate();check.disabled=false;note.textContent=loaded.source_note;};
 check.onclick=async()=>{if(!loaded)return;const n=++seq;receipt=null;save.disabled=true;try{const r=await call("design",{payload:{command:"us_aci_esr_group_check",case_id:loaded.id}});if(n!==seq)return;receipt=r;out.textContent=JSON.stringify(r,null,2);save.disabled=false;note.textContent="Current ESR source comparison; no project approval.";}catch(e){if(n===seq)note.textContent=String(e.message??e);}};
 save.onclick=()=>{if(!receipt)return;const u=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"})),a=el("a");a.href=u;a.download="R18-ESR-source-receipt.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};
}
