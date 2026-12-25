// Explicit H1 interaction benchmark panel. No geometry/model mutation.
export function mountUSHPanel(host,call){
 const el=(tag,t)=>{const n=document.createElement(tag);if(t)n.textContent=t;return n;},panel=el("details");panel.dataset.usBenchmark="h";
 panel.append(el("summary","AISC 360-22 combined axial and biaxial bending (H1)"));
 panel.append(el("p","Enter already assessed concurrent second-order demands and method-matched available strengths. H1 does not amplify moments again or qualify Chapter C, shear, torsion, connections or other checks."));
 const status=el("p");status.setAttribute("role","status");panel.append(status);
 const picker=el("select");picker.setAttribute("aria-label","AISC published H1 benchmark");
 const method=el("select");method.setAttribute("aria-label","H1 design method");method.append(new Option("LRFD","LRFD"),new Option("ASD","ASD"));
 const load=el("button","Load H1 benchmark");load.type="button";load.disabled=true;panel.append(picker,method,load);
 const axial=el("select");axial.setAttribute("aria-label","H1 axial action type");axial.append(new Option("Compression","compression"),new Option("Tension","tension"));panel.append(axial);
 const defs=[["axial_kn","Axial demand magnitude (kN)"],["m_major_knm","Major moment (kN·m)"],["m_minor_knm","Minor moment (kN·m)"],["axial_available_kn","Available axial strength (kN)"],["major_available_knm","Available major flexural strength (kN·m)"],["minor_available_knm","Available minor flexural strength (kN·m)"]];
 const grid=el("div");grid.className="wb-entity-fields";const fields={};
 for(const [k,name] of defs){const wrap=el("label",name),input=el("input");input.type="number";input.step="any";input.setAttribute("aria-label",name);wrap.append(input);grid.append(wrap);fields[k]=input;}
 const confirmed=el("input");confirmed.type="checkbox";confirmed.setAttribute("aria-label","H1 capacity and second-order basis confirmed");const confirm=el("label","Confirm H1 applicability, appropriate axial capacity, same design method and concurrent second-order actions");confirm.prepend(confirmed);
 const run=el("button","Check H1 interaction");run.type="button";const result=el("pre");panel.append(grid,confirm,run,result);host.append(panel);
 let catalogue=null,loaded=null,ref=null,revision=0;const kip=4.4482216152605,kipft=1.3558179483314;
 const invalidate=()=>{revision++;loaded=null;ref=null;result.textContent="Inputs changed; source comparison cleared.";};
 for(const f of Object.values(fields))f.oninput=()=>{confirmed.checked=false;invalidate();};method.onchange=axial.onchange=()=>{confirmed.checked=false;invalidate();};picker.onchange=()=>invalidate();confirmed.onchange=()=>invalidate();
 panel.addEventListener("toggle",async()=>{if(!panel.open||catalogue)return;try{catalogue=await call("design",{payload:{command:"us_h_catalogue"}});picker.replaceChildren(...catalogue.cases.map(c=>new Option(c.id+" · "+c.axial_kind,c.id)));load.disabled=false;status.textContent=catalogue.source;}catch(e){status.textContent=e.message||String(e);}});
 load.onclick=()=>{const c=catalogue?.cases.find(x=>x.id===picker.value);if(!c)return;revision++;let m=method.value,v=c.expected[m];axial.value=c.axial_kind;
 ref={axial_kn:v.P*kip,m_major_knm:v.Mx*kipft,m_minor_knm:v.My*kipft,axial_available_kn:v.Pc*kip,major_available_knm:v.Mcx*kipft,minor_available_knm:v.Mcy*kipft,axial_kind:c.axial_kind,method:m,confirmed:true};
 loaded=c;confirmed.checked=true;for(const [k,f] of Object.entries(fields))f.value=String(ref[k]);result.textContent="Loaded published available capacities and final concurrent actions. Run explicitly.";};
 run.onclick=async()=>{const token=++revision;try{const input={method:method.value,axial_kind:axial.value,confirmed:confirmed.checked};for(const [k,f] of Object.entries(fields)){if(!f.value.trim()||!Number.isFinite(Number(f.value)))throw Error("Supply "+k);input[k]=Number(f.value);}
 const r=await call("design",{payload:{command:"us_h_check",input}});if(token!==revision)return;let reference=null;if(loaded&&Object.entries(ref).every(([k,v])=>input[k]===v)){const v=loaded.expected[input.method];reference={id:loaded.id,source:catalogue.source_url,expected_ur:v.ur,expected_clause:loaded.clause,ur_error_pct:100*Math.abs(r.ur/v.ur-1)};}
 result.textContent=JSON.stringify({current:r,reference},null,2);status.textContent="Current H1 worker receipt · "+r.clause+" · "+r.status;
 }catch(e){if(token===revision){status.textContent=e.message||String(e);result.textContent="";}}};
}
