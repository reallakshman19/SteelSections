// Loadable source-specific member case controls; no model/capacity auto-binding.
export function mountUSExtraMemberPanel(host,call){
 const el=(tag,t)=>{const n=document.createElement(tag);if(t)n.textContent=t;return n;},panel=el("details");panel.dataset.usBenchmark="f3-f6-e4";
 panel.append(el("summary","AISC F3/F6/E4: local buckling, minor-axis bending and tee compression"));
 panel.append(el("p","Bounded source checks only: continuously braced noncompact-flange F3, compact-flange F6, or nonslender singly symmetric tee E4. Explicit scope confirmation; no other section or project code qualification."));
 const status=el("p");status.setAttribute("role","status");panel.append(status);
 const picker=el("select");picker.setAttribute("aria-label","AISC F3/F6/E4 published benchmark");const method=el("select");method.setAttribute("aria-label","F3/F6/E4 design method");method.append(new Option("LRFD","LRFD"),new Option("ASD","ASD"));
 const load=el("button","Load F3/F6/E4 benchmark");load.type="button";load.disabled=true;
 const kind=el("select");kind.setAttribute("aria-label","F3/F6/E4 scope");for(const [k,n]of [["F3","F3 · noncompact flange, continuously braced"],["F6","F6 · compact minor-axis"],["E4","E4 · nonslender tee"]])kind.append(new Option(n,k));
 panel.append(picker,method,load,kind);
 const defs={F3:[["fy_mpa","Fy (MPa)"],["e_mpa","E (MPa)"],["sx_mm3","Major elastic modulus Sx (mm³)"],["zx_mm3","Major plastic modulus Zx (mm³)"],["flange_ratio","Flange width/thickness ratio"],["demand_knm","Flexure demand (kN·m)"]],
 F6:[["fy_mpa","Fy (MPa)"],["sy_mm3","Minor elastic modulus Sy (mm³)"],["zy_mm3","Minor plastic modulus Zy (mm³)"],["demand_knm","Flexure demand (kN·m)"]],
 E4:[["fy_mpa","Fy (MPa)"],["e_mpa","E (MPa)"],["g_mpa","G (MPa)"],["ag_mm2","Area (mm²)"],["ix_mm4","Ix (mm⁴)"],["iy_mm4","Iy (mm⁴)"],["rx_mm","rx (mm)"],["ry_mm","ry (mm)"],["j_mm4","J (mm⁴)"],["cw_mm6","Cw (mm⁶)"],["y0_mm","Shear center offset y0 (mm)"],["lx_mm","Effective length X (mm)"],["ly_mm","Effective length Y (mm)"],["lz_mm","Effective torsional length (mm)"],["flange_ratio","Flange width/thickness ratio"],["stem_ratio","Stem depth/thickness ratio"],["demand_kn","Compression demand (kN)"]]};
 const grid=el("div");grid.className="wb-entity-fields";const confirm=el("label","Confirm stated section family, compactness and restraint/effective lengths as applicable"),verified=el("input");verified.type="checkbox";verified.setAttribute("aria-label","F3/F6/E4 scope confirmed");confirm.prepend(verified);
 const run=el("button","Check F3/F6/E4"),result=el("pre");run.type="button";panel.append(grid,confirm,run,result);host.append(panel);
 let fields={},catalogue=null,loaded=null,ref=null,rev=0;const kip=4.4482216152605,kipft=1.3558179483314,ksi=6.894757293168,inch=25.4;
 function invalidate(reconfirm=false){rev++;loaded=null;ref=null;if(reconfirm)verified.checked=false;result.textContent="Current inputs changed; source comparison cleared.";}
 function form(){fields={};grid.replaceChildren();for(const [k,n]of defs[kind.value]){const wrap=el("label",n),f=el("input");f.type="number";f.step="any";f.setAttribute("aria-label",n);wrap.append(f);grid.append(wrap);fields[k]=f;f.oninput=()=>invalidate(!k.startsWith("demand_"));}}
 form();kind.onchange=()=>{invalidate(true);form();};method.onchange=()=>invalidate(true);picker.onchange=()=>invalidate();verified.onchange=()=>invalidate();
 panel.addEventListener("toggle",async()=>{if(!panel.open||catalogue)return;try{catalogue=await call("design",{payload:{command:"us_f3_f6_e4_catalogue"}});picker.replaceChildren(...catalogue.cases.map(c=>new Option(c.id+" · "+c.section,c.id)));load.disabled=false;status.textContent=catalogue.source;}catch(e){status.textContent=e.message||String(e);}});
 load.onclick=()=>{const c=catalogue?.cases.find(x=>x.id===picker.value);if(!c)return;rev++;kind.value=c.kind;form();const m=method.value,d=c.expected[m].demand,common={fy_mpa:c.Fy*ksi,method:m,confirmed:true};
 if(c.kind==="F3")ref={...common,e_mpa:c.E*ksi,sx_mm3:c.S*inch**3,zx_mm3:c.Z*inch**3,flange_ratio:c.lambda,demand_knm:d*kipft};
 else if(c.kind==="F6")ref={...common,sy_mm3:c.S*inch**3,zy_mm3:c.Z*inch**3,demand_knm:d*kipft};
 else ref={...common,e_mpa:c.E*ksi,g_mpa:c.G*ksi,ag_mm2:c.Ag*inch**2,ix_mm4:c.Ix*inch**4,iy_mm4:c.Iy*inch**4,rx_mm:c.rx*inch,ry_mm:c.ry*inch,j_mm4:c.J*inch**4,cw_mm6:c.Cw*inch**6,y0_mm:c.y0*inch,lx_mm:c.Lx_ft*304.8,ly_mm:c.Ly_ft*304.8,lz_mm:c.Lz_ft*304.8,flange_ratio:c.flange_ratio,stem_ratio:c.stem_ratio,demand_kn:d*kip};
 loaded=c;verified.checked=true;for(const [k,f]of Object.entries(fields))f.value=String(ref[k]);result.textContent="Loaded published source data, run explicitly.";
 };
 run.onclick=async()=>{const token=++rev;try{const input={method:method.value,confirmed:verified.checked};for(const [k,f]of Object.entries(fields)){if(!f.value.trim()||!Number.isFinite(Number(f.value)))throw Error("Supply "+k);input[k]=Number(f.value);}
 const r=await call("design",{payload:{command:"us_f3_f6_e4_check",kind:kind.value,input}});if(token!==rev)return;let reference=null;if(loaded&&Object.entries(ref).every(([k,v])=>input[k]===v)){
 const unit=loaded.kind==="E4"?"kn":"knm",scale=unit==="kn"?kip:kipft,e=loaded.expected[input.method];reference={id:loaded.id,source:catalogue.source_url,expected_available:e.available*scale,unit,available_error_pct:100*Math.abs(r["available_"+unit]/(e.available*scale)-1)};}
 result.textContent=JSON.stringify({current:r,reference},null,2);status.textContent="Current bounded worker receipt · "+r.status;
 }catch(e){if(token===rev){result.textContent="";status.textContent=e.message||String(e);}}};
}
