// Isolated benchmark recipes. Do not overwrite project on review/download/run.
export function mountIndustrialBenchmarkPanel(host,{call,onLoad,captureProject=()=>null,projectUnchanged=()=>true,canRun=()=>true,runReference}){
 const el=(tag,txt)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=String(txt);return n;};
 const panel=el("details");panel.dataset.industrialRegister="true";
 panel.append(el("summary","Industrial · stability and modal/spectrum reference fixtures"),
  el("p","Source-derived frame-only examples; no plant or code qualification. Run isolated reference recipes without replacing your current project. Load the editable model only if explicitly confirmed."));
 const cs=el("select"),rs=el("select"),status=el("p"),detail=el("div"),result=el("pre");
 cs.setAttribute("aria-label","Industrial benchmark");rs.setAttribute("aria-label","Industrial benchmark recipe");status.setAttribute("role","status");
 detail.style.overflowWrap="anywhere";result.style.whiteSpace="pre-wrap";result.dataset.industrialReceipt="true";
 panel.append(cs,rs,status,detail,result);host.append(panel);
 const actions=el("div");actions.className="wb-tools";
 const load=el("button","Load editable frame"),download=el("button","Download frame JSON"),run=el("button","Run isolated reference recipe"),save=el("button","Download validation receipt");
 for(const b of [load,download,run,save])b.type="button";
 load.dataset.industrialLoad="true";download.dataset.industrialDownload="true";run.dataset.industrialRun="true";save.dataset.industrialSave="true";
 save.disabled=true;actions.append(load,download,run,save);panel.insertBefore(actions,result);
 let cached=null,request=null,epoch=0,receipt=null,busy=false;
 const current=()=>cached?.cases.find(c=>c.id===cs.value);
 const recipe=()=>current()?.recipes.find(r=>r.id===rs.value);
 const downloadJSON=(v,filename)=>{const a=el("a"),url=URL.createObjectURL(new Blob([typeof v==="string"?v:JSON.stringify(v,null,2)],{type:"application/json"}));a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);};
 const verify=async c=>{
  const r=await call("design",{payload:{command:"industrial_benchmark_model",case_id:c.id}});
  if(r.case_id!==c.id||r.sha256!==c.model_sha256||typeof r.model_json!=="string")throw Error("Industrial model identity mismatch");
  const h=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(r.model_json))),b=>b.toString(16).padStart(2,"0")).join("");
  if(h!==c.model_sha256)throw Error("Industrial model byte checksum mismatch");
  const m=JSON.parse(r.model_json);if(m.schema!=="steel-sections/workbench-v2")throw Error("Unsupported benchmark model");
  return {m,r};
 };
 const repaint=()=>{
  epoch++;receipt=null;save.disabled=true;result.textContent="";detail.replaceChildren();
  const c=current(),p=recipe();if(!c||!p)return;
  detail.append(el("p",c.scope),el("p","Direct foundation exclusions: "+c.excluded_foundations.join(", ")),
   el("p","Independent nonlinear scope: "+c.validation.external_status),
   el("p","Licensed STAAD: "+c.validation.staad),el("p","Reference model SHA-256: "+c.model_sha256),
   el("h4",p.label),el("p","Expected historical comparison (not a design result): "),el("pre",JSON.stringify(p.expected,null,2)));
  const refs=el("p","Historical stability evidence: "+c.validation.stability_run+" · Modal evidence: "+c.validation.modal_run);detail.append(refs);
 };
 const selectCase=()=>{rs.replaceChildren(...(current()?.recipes||[]).map(r=>new Option(r.label,r.id)));repaint();};
 cs.onchange=selectCase;rs.onchange=repaint;
 const fetchCatalogue=async()=>{
  if(cached)return;if(request)return request;
  status.textContent="Loading source-derived industrial catalogue…";
  request=(async()=>{try{
   const r=await call("design",{payload:{command:"industrial_benchmark_catalogue"}});
   if(r.schema!=="steel-sections/industrial-benchmark-register/1"||!Array.isArray(r.cases)||!r.cases.length)throw Error("Invalid industrial register");
   cached=r;cs.replaceChildren(...r.cases.map(c=>new Option(c.id+" · "+c.title,c.id)));selectCase();status.textContent="Choose fixture and analysis recipe.";
  }catch(e){status.textContent=e.message||String(e);}finally{request=null;}})();return request;
 };
 panel.ontoggle=()=>{if(panel.open)fetchCatalogue();};panel.openBenchmark=()=>{panel.open=true;fetchCatalogue();};
 const execute=async action=>{
  const c=current(),p=recipe(),token=epoch,stamp=captureProject();if(!c||!p||busy)return;
  if(action==="run"&&!canRun()){status.textContent="Finish the other analysis/export first.";return;}
  busy=true;for(const b of [load,download,run])b.disabled=true;
  try{
   const {m,r}=await verify(c);if(epoch!==token)return;
   if(action==="load"){if(!projectUnchanged(stamp))throw Error("Project changed during reference loading; retry explicitly.");status.textContent=onLoad?.(m,c)?"Frame loaded. Select a review method explicitly; no analysis was run.":"Load cancelled.";return;}
   if(action==="download"){downloadJSON(r.model_json,r.filename);status.textContent="Verified frame downloaded; current model unchanged.";return;}
   status.textContent="Running isolated reference; current project unchanged…";
   const payload={command:p.command,workbench:m,options:p.options};
   const response=await (runReference?runReference(payload):call("design",{payload}));
   if(epoch!==token)return;
   const exp=p.expected,near=(a,b)=>Number.isFinite(a)&&Math.abs(a-b)<=Math.max(1e-8,exp.tolerance_relative*Math.abs(b));
   let checks;
   if(p.command==="workbench_spatial_stability_preflight"){
    checks={schema:response.schema==="steel-sections/spatial-stability-preflight/v1",status:response.status===exp.status,
     factor:near(response.initial_screen?.elastic_load_factor,exp.initial_load_factor),not_solved:response.solved===false&&response.engineering_qualified===false};
   }else{
    checks={schema:response.schema==="steel-sections/modal-spectrum-candidate/v1",status:response.spectrum_qualification===exp.status,
     total_mass:near(response.mass?.total_kg,exp.mass_kg),first_frequency:near(response.modes?.[0]?.frequency_hz,exp.first_frequency_hz),
     participation:Object.entries(exp.participation_fraction).every(([k,v])=>near(response.participation?.[k]?.cumulative_fraction,v))};
   }
   const comparison=Object.values(checks).every(Boolean)?"MATCH_HISTORICAL_REFERENCE":"HOLD_DISCREPANCY";
   receipt={schema:"steel-sections/industrial-benchmark-replay/1",case_id:c.id,recipe_id:p.id,model_sha256:c.model_sha256,expected:exp,checks,comparison,result:response,engineering_qualified:false};
   status.textContent=comparison+" · review only; current project unchanged.";result.textContent=JSON.stringify({comparison,checks,input_sha256:response.input_sha256,analysis_input_sha256:response.analysis_input_sha256},null,2);save.disabled=false;
  }catch(e){if(epoch===token)status.textContent=e.message||String(e);}finally{busy=false;for(const b of [load,download,run])b.disabled=false;}
 };
 load.onclick=()=>execute("load");download.onclick=()=>execute("download");run.onclick=()=>execute("run");
 save.onclick=()=>{if(receipt)downloadJSON(receipt,receipt.case_id+"-"+receipt.recipe_id+"-validation.json");};
 return panel;
}
