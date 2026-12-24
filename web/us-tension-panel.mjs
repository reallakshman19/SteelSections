// Independent loadable AISC D2/D3 controls; no model mutation or code approval.
export function mountUSTensionPanel(host,call){
  const el=(tag,text)=>{const e=document.createElement(tag);if(text)e.textContent=text;return e;};
  const div=el("details");div.dataset.usBenchmark="tension";div.append(el("summary","AISC 360-22 tension benchmarks (D2/D3)"));
  const notice=el("p","Load a published numerical case and run the actual analysis worker. This is a bounded axial capacity check, not an AISC shape database or connection qualification.");
  div.append(notice);
  const status=el("p");status.setAttribute("role","status");div.append(status);
  const picker=el("select");picker.setAttribute("aria-label","AISC published tension benchmark");const load=el("button","Load AISC benchmark");load.type="button";load.disabled=true;
  const method=el("select");method.setAttribute("aria-label","AISC tension design method");method.append(new Option("LRFD","LRFD"),new Option("ASD","ASD"));
  div.append(picker,method,load);
  const fields={};
  const defs=[["ag_mm2","Gross area (mm²)"],["an_mm2","Net area (mm²)"],["shear_lag","Shear lag U"],["fy_mpa","Yield stress (MPa)"],["fu_mpa","Ultimate stress (MPa)"],["demand_kn","Tension demand (kN)"]];
  const grid=el("div");grid.className="wb-entity-fields";
  for(const [key,label] of defs){const wrap=el("label",label),input=el("input");input.type="number";input.step="any";input.setAttribute("aria-label",label);wrap.append(input);grid.append(wrap);fields[key]=input;}
  div.append(grid);const run=el("button","Check AISC tension");run.type="button";const result=el("pre");div.append(run,result);host.append(div);
  let catalogue=null,loaded=null,referenceInputs=null;const kip=4.4482216152605,ksi=6.894757293168,in2=645.16;
  const invalidate=()=>{loaded=null;referenceInputs=null;result.textContent="Inputs changed. Run for current engineering values; no source comparison on modified inputs.";};
  for(const input of Object.values(fields))input.addEventListener("input",invalidate);method.addEventListener("change",invalidate);
  div.addEventListener("toggle",async()=>{if(!div.open||catalogue)return;try{catalogue=await call("design",{payload:{command:"us_tension_catalogue"}});picker.replaceChildren(...catalogue.cases.map(c=>new Option(c.id+" · "+c.section,c.id)));load.disabled=false;status.textContent=catalogue.source;}catch(e){status.textContent=e.message||String(e);}});
  load.onclick=()=>{const c=catalogue?.cases.find(x=>x.id===picker.value);if(!c)return;const demand=method.value==="LRFD"?1.2*c.D+1.6*c.L:c.D+c.L;referenceInputs={ag_mm2:c.Ag*in2,an_mm2:c.An*in2,shear_lag:c.U,fy_mpa:c.Fy*ksi,fu_mpa:c.Fu*ksi,demand_kn:demand*kip,method:method.value};loaded=c;for(const [key,input] of Object.entries(fields))input.value=referenceInputs[key];result.textContent="Loaded source inputs. Run explicitly.";};
  run.onclick=async()=>{try{const input={method:method.value};for(const [key,f] of Object.entries(fields)){if(f.value.trim()===""||!Number.isFinite(Number(f.value)))throw Error("Supply "+key);input[key]=Number(f.value);}const r=await call("design",{payload:{command:"us_tension_check",input}});const same=loaded&&Object.entries(referenceInputs).every(([k,v])=>input[k]===v);let reference=null;if(same){const e=loaded.expected[method.value];reference={id:loaded.id,source:catalogue.source_url,expected_kn:{demand:e.demand*kip,yielding:e.yielding*kip,rupture:e.rupture*kip},error_pct:{yielding:100*Math.abs(r.yielding_available_kn/(e.yielding*kip)-1),rupture:100*Math.abs(r.rupture_available_kn/(e.rupture*kip)-1)}};}result.textContent=JSON.stringify({current:r,reference},null,2);status.textContent="Current worker receipt · "+r.status;}catch(e){status.textContent=e.message||String(e);result.textContent="";}};
}
