// Read-only, source-specific historical comparison. Downloads never mutate the
// current model or silently apply a different code, load case or solver.
export function mountBentleyBenchmarkPanel(host,{call,onLoad,captureProject=()=>null,projectUnchanged=()=>true}){
 const el=(tag,txt)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=String(txt);return n;};
 const link=(url,label)=>{const a=el("a",label);a.href=url;a.target="_blank";a.rel="noopener noreferrer";return a;};
 const panel=el("details");panel.dataset.bentleyRegister="true";panel.append(el("summary","Bentley · five source benchmark comparisons"));
 panel.append(el("p","Historical actual UI comparisons; not current project validation. Opening, reviewing or downloading does not change the current project. Load requires explicit confirmation; solve separately. Licensed STAAD.Pro execution: NOT RUN."));
 const select=el("select");select.setAttribute("aria-label","Bentley benchmark");select.style.maxWidth="100%";const status=el("p");status.setAttribute("role","status");const detail=el("div");detail.dataset.bentleyDetail="true";detail.style.overflowWrap="anywhere";
 panel.append(select,status,detail);host.append(panel);
 let cached=null,pending=null,focus=null;
 const fmt=v=>v===null||v===undefined?"—":typeof v==="number"?String(Number(v.toPrecision(8))):String(v);
 const render=()=>{
  detail.replaceChildren();const c=cached?.cases.find(x=>x.id===select.value);if(!c)return;
  detail.dataset.bentleyCase=c.id;
  detail.append(el("h4",c.id+" · "+c.title),el("p",c.edition+" · "+c.scope));
  const labels=el("p","Historical numerical comparison: "+c.historical_comparison_status+" | Scoped "+c.historical_scoped_status+" | Frame "+c.historical_frame_status+" | Steel "+c.historical_steel_status+" | Equilibrium "+c.historical_equilibrium);
  labels.dataset.bentleyStatus="true";detail.append(labels);
  const refs=el("p");refs.append(link(c.source_url,"Bentley source")," · ",c.historical_evidence.draft_pr," · Historical desktop evidence: ",c.historical_evidence.browser_run);detail.append(refs);
  detail.append(el("small","Historical actual UI input SHA-256: "+c.historical_evidence.historical_input_sha256));
  const scroll=el("div");scroll.style.overflowX="auto";const table=el("table"),head=table.createTHead().insertRow(),body=table.createTBody();
  for(const h of ["Quantity / method","Unit","Published vendor","Independent","Historical actual UI","Frozen acceptance"])head.append(el("th",h));
  for(const m of c.metrics){const r=body.insertRow();for(const v of [m.label+" · "+m.method,m.unit,m.vendor,m.independent,m.historical_ui,m.tolerance])r.append(el("td",fmt(v)));}
  scroll.append(table);detail.append(scroll);
  const ul=el("ul");for(const l of c.limitations)ul.append(el("li",l));detail.append(ul);
  detail.append(el("p","Published comparison is NOT engineering approval. No actual licensed STAAD result imported. Public reference model SHA-256: "+c.model_sha256));
  const download=el("button","Download "+c.id+" public model JSON");download.type="button";download.dataset.bentleyDownload=c.id;
  download.onclick=async()=>{download.disabled=true;try{
   const reply=await call("design",{payload:{command:"bentley_benchmark_model",case_id:c.id}});
   if(reply.case_id!==c.id||reply.sha256!==c.model_sha256||typeof reply.model_json!=="string")throw Error("Reference model identity mismatch");
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(reply.model_json))),b=>b.toString(16).padStart(2,"0")).join("");if(hash!==c.model_sha256)throw Error("Public model byte checksum mismatch");
   const blob=new Blob([reply.model_json],{type:"application/json"}),url=URL.createObjectURL(blob),a=el("a");a.href=url;a.download=reply.filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
   status.textContent=c.id+" public reference model downloaded. Open as a separate model; your current project is unchanged.";
  }catch(e){status.textContent=e.message||String(e);}finally{download.disabled=false;}};
  const actions=el("div");actions.className="wb-tools";actions.append(download);detail.insertBefore(actions,detail.children[2]??null);
  if(onLoad){
   const loadModel=el("button","Load "+c.id+" benchmark");loadModel.type="button";loadModel.dataset.bentleyLoad=c.id;
   loadModel.onclick=async()=>{const stamp=captureProject();loadModel.disabled=true;try{
    const reply=await call("design",{payload:{command:"bentley_benchmark_model",case_id:c.id}});
    if(reply.case_id!==c.id||reply.sha256!==c.model_sha256||typeof reply.model_json!=="string")throw Error("Reference model identity mismatch");
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(reply.model_json))),b=>b.toString(16).padStart(2,"0")).join("");
    if(hash!==c.model_sha256)throw Error("Public model byte checksum mismatch");
    const raw=JSON.parse(reply.model_json);if(raw.schema!=="steel-sections/workbench-v2")throw Error("Unsupported benchmark model");
    if(!projectUnchanged(stamp))throw Error("Project changed during reference loading; retry explicitly.");
    status.textContent=onLoad(raw,c)?"Public benchmark loaded; solve separately.":"Load cancelled; project unchanged.";
   }catch(e){status.textContent=e.message||String(e);}finally{loadModel.disabled=false;}};
   actions.prepend(loadModel);
  }
 };
 const load=async()=>{
  if(cached){if(focus&&cached.cases.some(c=>c.id===focus))select.value=focus;focus=null;render();return;}
  if(pending)return pending;
  status.textContent="Loading verified public reference catalogue…";
  pending=(async()=>{try{const result=await call("design",{payload:{command:"bentley_benchmark_catalogue"}});
   if(result.schema!=="steel-sections/bentley-benchmark-register/1"||!Array.isArray(result.cases)||result.cases.length!==5)throw Error("Invalid Bentley source catalogue");
   cached=result;select.replaceChildren(...cached.cases.map(c=>new Option(c.id+" · "+c.title,c.id)));if(focus)select.value=focus;focus=null;
   status.textContent="Five source cases; historical comparisons only.";render();
  }catch(e){status.textContent=e.message||String(e);}finally{pending=null;}})();return pending;
 };
 select.onchange=render;panel.ontoggle=()=>{if(panel.open)load();};
 // Navigation must target the actual control after asynchronous catalogue layout,
 // not the variable-height benchmark button rail. Repeated opens supersede prior
 // requests, and a hidden/detached panel must not steal scroll or focus.
 let navigationEpoch=0;
 panel.openBenchmark=(caseId)=>{const token=++navigationEpoch;focus=caseId;panel.open=true;const before=document.activeElement;
  return load().then(()=>{if(token!==navigationEpoch||!panel.isConnected||!panel.open||!select.getClientRects().length)return;
   if(document.activeElement!==before&&!panel.contains(document.activeElement))return;
   select.scrollIntoView({block:"nearest",inline:"nearest"});select.focus({preventScroll:true});});};
 return panel;
}
