// Source-declared diagnostic; never applies project loads.
export function mountUSASCEWindPanel(host,call){
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
 const panel=el("details");panel.dataset.usBenchmark="asce-wind";panel.append(el("summary","ASCE 7-22 wind / tornado velocity pressure & rooftop diagnostic"));
 panel.append(el("p","Source-declared coefficients only. No site hazard lookup, pipe-rack coefficients, automatic loads, or whole-design qualification. Wind and tornado are separate events."));
 const status=el("p");status.setAttribute("role","status");const picker=el("select");picker.setAttribute("aria-label","ASCE wind reference benchmark");
 const load=el("button","Load wind reference");load.type="button";load.disabled=true;
 const run=el("button","Check wind diagnostic");run.type="button";run.disabled=true;const save=el("button","Download wind receipt");save.type="button";save.disabled=true;
 const unit=el("select");unit.setAttribute("aria-label","Wind diagnostic units");unit.replaceChildren(new Option("US (mph, psf, ft²)","US"),new Option("SI (m/s, Pa, m²)","SI"));unit.disabled=true;const grid=el("div");grid.className="wb-entity-fields";const scope=el("label","Confirm source, speed, exposure, coefficients and diagnostic applicability");const confirm=el("input");confirm.type="checkbox";confirm.setAttribute("aria-label","Wind diagnostic scope confirmed");scope.prepend(confirm);
 const note=el("p"),out=el("pre");panel.append(status,picker,load,note,unit,grid,scope,run,save,out);host.append(panel);
 let data=null,loaded=null,fields={},fixed={},rev=0,receipt=null;
 function invalidate(){rev++;receipt=null;save.disabled=true;out.textContent="Input changed; prior result invalidated.";confirm.checked=false;}
 panel.addEventListener("toggle",async()=>{if(!panel.open||data)return;try{data=await call("design",{payload:{command:"us_asce_wind_catalogue"}});picker.replaceChildren(...data.cases.map(c=>new Option(c.id,c.id)));load.disabled=false;status.textContent=data.source;}catch(e){status.textContent=String(e.message??e);}});
 picker.onchange=()=>{invalidate();run.disabled=true;note.textContent="Load the selected reference explicitly.";};
 load.onclick=()=>{const c=data?.cases.find(x=>x.id===picker.value);if(!c)return;rev++;loaded=c;receipt=null;save.disabled=true;grid.replaceChildren();fields={};fixed={};
  unit.value=c.input.units;unit.disabled=false;const us=c.input.units==="US",t=c.input.hazard==="TORNADO",v=c.input.purpose==="VELOCITY";
  const labels={speed:us?"Wind speed (mph)":"Wind speed (m/s)",kz:t?"Tornado exposure KzTor":"Wind exposure Kz / Kh",ke:"Elevation Ke",kzt:"Topographic Kzt",kd:t?"Tornado directionality KdT":"Wind directionality Kd",gc:"Combined rooftop coefficient GCr",kvt:"Tornado vertical factor KvT",area:us?"Optional declared area (ft²)":"Optional declared area (m²)",source_reference:"Input source reference"};
  for(const [k,x] of Object.entries(c.input)){if(k==="confirmed")continue;if(["hazard","purpose","units"].includes(k)){fixed[k]=x;continue;}if(x===null&&(k!=="area"||v)){fixed[k]=null;continue;}const w=el("label",labels[k]??k),i=el("input");i.type=k==="source_reference"?"text":"number";if(i.type==="number")i.step="any";i.value=x===null?"":String(x);i.setAttribute("aria-label",labels[k]??k);i.oninput=invalidate;w.append(i);grid.append(w);fields[k]=i;}
  confirm.checked=true;run.disabled=false;note.textContent=c.source_note+" · "+c.input.hazard+" · "+c.input.purpose+" · "+c.input.units;out.textContent="Reference loaded. Run explicitly; project unchanged.";
 };
 unit.onchange=()=>{invalidate();fixed.units=unit.value;for(const k of ["speed","area"]){if(!fields[k])continue;fields[k].value="";const label=k==="speed"?(unit.value==="SI"?"Wind speed (m/s)":"Wind speed (mph)"):(unit.value==="SI"?"Optional declared area (m²)":"Optional declared area (ft²)");fields[k].setAttribute("aria-label",label);fields[k].parentNode.firstChild.textContent=label;}note.textContent="Unit basis changed; enter speed and area in the selected units. No automatic conversion.";};
 confirm.onchange=()=>{rev++;receipt=null;save.disabled=true;out.textContent="Run again with current confirmation.";};
 run.onclick=async()=>{const ticket=++rev;receipt=null;save.disabled=true;try{const input={...fixed,confirmed:confirm.checked};for(const [k,i] of Object.entries(fields)){if(!i.value.trim()){if(k==="area"){input[k]=null;continue;}throw Error("Supply "+k);}input[k]=i.type==="number"?Number(i.value):i.value;if(i.type==="number"&&!Number.isFinite(input[k]))throw Error("Invalid "+k);}
  const current=await call("design",{payload:{command:"us_asce_wind_check",input}});if(ticket!==rev)return;
  const reference=loaded&&Object.entries(loaded.input).every(([k,v])=>input[k]===v)?{id:loaded.id,page:loaded.page,source:data.source_url,source_pdf_sha256:data.source_pdf_sha256,quantity:loaded.quantity,expected_psf:loaded.expected_psf,independent_psf:loaded.independent_psf,error_pct:100*Math.abs(current.steps[loaded.quantity]/loaded.expected_psf-1)}:null;
  receipt={schema:"steel-sections/asce-wind-diagnostic-receipt/1",input,current,reference};out.textContent=JSON.stringify(receipt,null,2);save.disabled=false;status.textContent="Current diagnostic only · "+current.status;
 }catch(e){if(ticket!==rev)return;out.textContent="";status.textContent=String(e.message??e);}};
 save.onclick=()=>{if(!receipt)return;const url=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"})),a=el("a");a.href=url;a.download="ASCE-wind-diagnostic.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
}
