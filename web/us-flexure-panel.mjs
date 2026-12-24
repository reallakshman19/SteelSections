// Source-specific F2 diagnostic; no geometry mutation or project-code approval.
export function mountUSFlexurePanel(host,call){
 const el=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
 const div=el("details");div.dataset.usBenchmark="flexure";div.append(el("summary","AISC 360-22 compact I-shape flexure benchmarks (F2)"));
 div.append(el("p","Compare source-defined continuous, third-point and midpoint bracing. Major-axis flexure only. No inferred brace, shear, interaction, connection, or section catalogue approval."));
 const status=el("p");status.setAttribute("role","status");div.append(status);
 const picker=el("select");picker.setAttribute("aria-label","AISC published flexure benchmark");
 const method=el("select");method.setAttribute("aria-label","AISC flexure design method");method.append(new Option("LRFD","LRFD"),new Option("ASD","ASD"));
 const load=el("button","Load AISC flexure benchmark");load.type="button";load.disabled=true;div.append(picker,method,load);
 const defs=[["fy_mpa","Yield stress (MPa)"],["e_mpa","Elastic modulus (MPa)"],["ry_mm","Weak-axis radius ry (mm)"],["sx_mm3","Elastic modulus Sx (mm³)"],["zx_mm3","Plastic modulus Zx (mm³)"],["j_mm4","Torsion constant J (mm⁴)"],["rts_mm","LTB radius rts (mm)"],["ho_mm","Flange centroid gap ho (mm)"],["lb_mm","Unbraced length Lb (mm)"],["ma_ratio","Quarter moment |MA| / Mmax"],["mb_ratio","Midpoint moment |MB| / Mmax"],["mc_ratio","Three-quarter moment |MC| / Mmax"],["demand_knm","Flexural demand (kN·m)"]];
 const grid=el("div");grid.className="wb-entity-fields";const fields={};
 for(const [key,label] of defs){const wrap=el("label",label),f=el("input");f.type="number";f.step="any";f.setAttribute("aria-label",label);wrap.append(f);grid.append(wrap);fields[key]=f;}
 const verified=el("input");verified.type="checkbox";verified.setAttribute("aria-label","Compact doubly symmetric I-shape and brace basis confirmed");const confirm=el("label","Confirm compact doubly symmetric I-shape, major-axis flexure and stated unbraced length");confirm.prepend(verified);
 const run=el("button","Check AISC flexure");run.type="button";const result=el("pre");div.append(grid,confirm,run,result);host.append(div);
 let catalogue=null,loaded=null,ref=null,revision=0;const ksi=6.894757293168,inch=25.4,foot=304.8,kipft=1.3558179483314;
 function invalidate(){revision++;loaded=null;ref=null;result.textContent="Current inputs changed; original source comparison cleared.";}
 for(const f of Object.values(fields))f.addEventListener("input",invalidate);verified.addEventListener("change",invalidate);method.addEventListener("change",invalidate);picker.addEventListener("change",invalidate);
 div.addEventListener("toggle",async()=>{if(!div.open||catalogue)return;try{catalogue=await call("design",{payload:{command:"us_flexure_catalogue"}});picker.replaceChildren(...catalogue.cases.map(c=>new Option(c.id+" · "+c.regime,c.id)));load.disabled=false;status.textContent=catalogue.source;}catch(e){status.textContent=e.message||String(e);}});
 load.onclick=()=>{const c=catalogue?.cases.find(x=>x.id===picker.value);if(!c)return;revision++;const s=catalogue.section,[a,b,d]=c.quarter_ratios;
  ref={fy_mpa:s.Fy_ksi*ksi,e_mpa:s.E_ksi*ksi,ry_mm:s.ry_in*inch,sx_mm3:s.Sx_in3*inch**3,zx_mm3:s.Zx_in3*inch**3,j_mm4:s.J_in4*inch**4,rts_mm:s.rts_in*inch,ho_mm:s.ho_in*inch,lb_mm:c.lb_ft*foot,ma_ratio:a,mb_ratio:b,mc_ratio:d,demand_knm:c.expected[method.value].demand_kipft*kipft,method:method.value,compact_doubly_symmetric_verified:true};
  loaded=c;verified.checked=true;for(const [k,f] of Object.entries(fields))f.value=String(ref[k]);result.textContent="Loaded published W18x50 source data; run explicitly.";
 };
 run.onclick=async()=>{const ticket=++revision;try{const input={method:method.value,compact_doubly_symmetric_verified:verified.checked};for(const [k,f] of Object.entries(fields)){if(!f.value.trim()||!Number.isFinite(Number(f.value)))throw Error("Supply "+k);input[k]=Number(f.value);}
  const r=await call("design",{payload:{command:"us_flexure_check",input}});if(ticket!==revision)return;let reference=null;
  if(loaded&&Object.entries(ref).every(([k,v])=>input[k]===v)){const e=loaded.expected[input.method];reference={id:loaded.id,source:catalogue.source_url+"#page="+loaded.page,expected_knm:e.available_kipft*kipft,expected_regime:loaded.regime,available_error_pct:100*Math.abs(r.available_knm/(e.available_kipft*kipft)-1)};}
  result.textContent=JSON.stringify({current:r,reference},null,2);status.textContent="Current F2 worker receipt · "+r.regime+" · "+r.status;
 }catch(e){if(ticket!==revision)return;status.textContent=e.message||String(e);result.textContent="";}};
}
