// Isolated source controls, no mutation of the workbench model.
export function mountUSJointLimitPanel(host,call){
 const n=(tag,text)=>{const e=document.createElement(tag);if(text)e.textContent=text;return e;};
 const panel=n("details");panel.dataset.usBenchmark="joint-limits";panel.append(n("summary","AISC Chapter J isolated weld and bolt benchmarks"));
 const status=n("p");status.setAttribute("role","status");panel.append(status,n("p","Published source inputs and available strengths, LRFD and ASD. The current project is unchanged. For signed FEA transfer, load the separate LRFD workbench example."));
 const pick=n("select");pick.setAttribute("aria-label","Chapter J source case");const method=n("select");method.setAttribute("aria-label","Chapter J method");method.append(new Option("LRFD","LRFD"),new Option("ASD","ASD"));const load=n("button","Load Chapter J benchmark");load.type="button";load.disabled=true;const run=n("button","Check Chapter J benchmark");run.type="button";run.disabled=true;const pre=n("pre");panel.append(pick,method,load,run,pre);host.append(panel);
 let catalogue=null,ref=null,epoch=0;
 panel.addEventListener("toggle",async()=>{if(!panel.open||catalogue)return;try{catalogue=await call("design",{payload:{command:"us_joint_limits_catalogue"}});pick.replaceChildren(...catalogue.cases.map(x=>new Option(x.id+" · "+x.kind,x.id)));status.textContent=catalogue.source;load.disabled=false;}catch(e){status.textContent=e.message||String(e);}});
 const invalidate=()=>{epoch++;ref=null;run.disabled=true;pre.textContent="Select and load a source case."};pick.onchange=method.onchange=invalidate;
 load.onclick=()=>{epoch++;const c=catalogue?.cases.find(x=>x.id===pick.value);if(!c)return;ref={case_id:c.id,method:method.value};pre.textContent=JSON.stringify({source_inputs:c.input,source_expected:c.expected[method.value]},null,2);status.textContent="Source loaded. Run actual formula comparison.";run.disabled=false;};
 run.onclick=async()=>{if(!ref)return;const token=++epoch;try{const r=await call("design",{payload:{command:"us_joint_limits_source",...ref}});if(token!==epoch)return;pre.textContent=JSON.stringify(r,null,2);status.textContent="Current Chapter J source comparison · "+r.case_id+" · "+r.method;}catch(e){if(token===epoch)status.textContent=e.message||String(e);}};
}
