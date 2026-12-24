// Read-only model-independent diagnostic. The licensed code is not distributed.
export function mountUSACIBreakoutPanel(host,call){
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
 const panel=el("details");panel.dataset.usBenchmark="aci-breakout";panel.append(el("summary","ACI 318M-19 static two-anchor breakout diagnostic"));
 panel.append(el("p","Product-specific benchmark subresults only. SI errata outstanding. No complete anchorage, installation, product, seismic or interaction approval."));
 const status=el("p");status.setAttribute("role","status");const picker=el("select");picker.setAttribute("aria-label","ACI static breakout benchmark");
 const load=el("button","Load ACI breakout benchmark");load.type="button";load.disabled=true;const run=el("button","Check ACI breakout diagnostic");run.type="button";run.disabled=true;
 const save=el("button","Download ACI diagnostic receipt");save.type="button";save.disabled=true;
 const grid=el("div");grid.className="wb-entity-fields";const scope=el("label","Confirm scoped static concentric two-anchor, cracked normal-weight geometry, no supplementary reinforcement, remote other edges and source-specific factors");
 const confirm=el("input");confirm.type="checkbox";confirm.setAttribute("aria-label","ACI diagnostic scope confirmed");scope.prepend(confirm);
 const note=el("p"),out=el("pre");panel.append(status,picker,load,note,grid,scope,run,save,out);host.append(panel);
 let data=null,loaded=null,fields={},mode=null,revision=0,receipt=null;
 const labels={fc_mpa:"Concrete strength (MPa)",hef_mm:"Effective embedment (mm)",spacing_mm:"Anchor spacing (mm)",edge_mm:"Edge distance (mm)",thickness_mm:"Concrete thickness (mm)",side_edge_mm:"Remote side edge or minimum witness (mm)",phi:"Explicit resistance factor",lambda_a:"Concrete modification factor",da_mm:"Anchor diameter (mm)",le_mm:"Shear bearing length (mm)",source_reference:"Input source reference"};
 const invalidate=(unconfirm=false)=>{revision++;loaded=null;receipt=null;save.disabled=true;out.textContent="Inputs changed; original benchmark comparison cleared.";if(unconfirm)confirm.checked=false;};
 panel.addEventListener("toggle",async()=>{if(!panel.open||data)return;try{data=await call("design",{payload:{command:"us_aci_breakout_catalogue"}});picker.replaceChildren(...data.cases.map(c=>new Option(c.id,c.id)));load.disabled=false;status.textContent=data.source;}catch(e){status.textContent=String(e.message??e);}});
 picker.onchange=()=>{invalidate(true);run.disabled=true;note.textContent="Load selected case explicitly.";};
 load.onclick=()=>{const c=data?.cases.find(x=>x.id===picker.value);if(!c)return;revision++;loaded=c;mode=c.input.mode;receipt=null;save.disabled=true;grid.replaceChildren();fields={};
  for(const [k,v] of Object.entries(c.input)){if(k==="mode"||k==="confirmed")continue;const w=el("label",labels[k]??k),i=el("input");i.type=typeof v==="number"?"number":"text";if(i.type==="number")i.step="any";i.value=String(v);i.setAttribute("aria-label",labels[k]??k);i.oninput=()=>invalidate(true);w.append(i);grid.append(w);fields[k]=i;}
  confirm.checked=true;run.disabled=false;note.textContent=c.source_note;out.textContent="Loaded "+c.id+"; run explicitly. No project model change.";};
 confirm.onchange=()=>{invalidate();};
 run.onclick=async()=>{const ticket=++revision;receipt=null;save.disabled=true;try{const input={mode,confirmed:confirm.checked};for(const [k,i] of Object.entries(fields)){if(!i.value.trim())throw Error("Supply "+k);input[k]=i.type==="number"?Number(i.value):i.value;if(i.type==="number"&&!Number.isFinite(input[k]))throw Error("Invalid "+k);}
  const current=await call("design",{payload:{command:"us_aci_breakout_check",input}});if(ticket!==revision)return;
  const reference=loaded&&Object.entries(loaded.input).every(([k,v])=>input[k]===v)?{id:loaded.id,page:loaded.page,source:data.source_url,source_pdf_sha256:data.source_pdf_sha256,source_note:loaded.source_note,expected_factored_kn:loaded.expected_factored_kn,independent_factored_kn:loaded.independent_factored_kn,error_pct:100*Math.abs(current.steps.factored_kn/loaded.expected_factored_kn-1)}:null;
  receipt={schema:"steel-sections/aci-breakout-diagnostic-receipt/1",input,current,reference};out.textContent=JSON.stringify(receipt,null,2);save.disabled=false;status.textContent="Current diagnostic only · "+current.status+" · "+current.source_correction_status;
 }catch(e){if(ticket!==revision)return;out.textContent="";status.textContent=String(e.message??e);}};
 save.onclick=()=>{if(!receipt)return;const url=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"})),a=el("a");a.href=url;a.download="ACI-static-breakout-diagnostic.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
}
