// Bounded E3/G2/G6 numerical references. Explicit input and scope custody.
export function mountUSEGPanel(host,call){
 const el=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
 const panel=el("details");panel.dataset.usBenchmark="eg";panel.append(el("summary","AISC 360-22 compression and shear benchmarks (E3/G2/G6)"));
 panel.append(el("p","Flexural buckling only or identified yielding shear branch. No torsional buckling, slender section, connection or interaction design approval."));
 const status=el("p");status.setAttribute("role","status");panel.append(status);
 const picker=el("select");picker.setAttribute("aria-label","AISC published compression or shear benchmark");
 const method=el("select");method.setAttribute("aria-label","AISC compression/shear method");method.append(new Option("LRFD","LRFD"),new Option("ASD","ASD"));
 const load=el("button","Load AISC compression/shear benchmark");load.type="button";load.disabled=true;panel.append(picker,method,load);
 const kind=el("select");kind.setAttribute("aria-label","AISC compression/shear scope");kind.append(new Option("E3 flexural buckling","E3"),new Option("G2/G6 yielding shear","G"));panel.append(kind);
 const grid=el("div");grid.className="wb-entity-fields";panel.append(grid);
 const confirmed=el("input");confirmed.type="checkbox";confirmed.setAttribute("aria-label","E3/G scope confirmed");const confirm=el("label","Confirm applicable section family, non-slender or Cv=1 branch and effective lengths where relevant");confirm.prepend(confirmed);
 const result=el("pre"),run=el("button","Check AISC compression/shear");run.type="button";panel.append(confirm,run,result);host.append(panel);
 const common=[["fy_mpa","Yield stress (MPa)"],["e_mpa","Elastic modulus (MPa)"],["demand_kn","Compression/shear demand (kN)"]];
 const defs={E3:[["ag_mm2","Gross area (mm²)"],["rx_mm","Strong-axis radius (mm)"],["ry_mm","Weak-axis radius (mm)"],["lx_eff_mm","Effective x length (mm)"],["ly_eff_mm","Effective y length (mm)"],["flange_ratio","Flange width/thickness ratio"],["web_ratio","Clear web height/thickness ratio"]],G:[["depth_or_flange_width_mm","Depth or flange width (mm)"],["thickness_mm","Web or flange thickness (mm)"]]};
 let fields={},catalogue=null,loaded=null,ref=null,revision=0;const kip=4.4482216152605,ksi=6.894757293168,inch=25.4;
 function invalidate(reconfirm=false){revision++;loaded=null;ref=null;if(reconfirm)confirmed.checked=false;result.textContent="Current inputs changed; original source comparison cleared.";}
 function form(){grid.replaceChildren();fields={};for(const [key,label] of [...common,...defs[kind.value]]){
  const wrap=el("label",label),input=el("input");input.type="number";input.step="any";input.setAttribute("aria-label",label);wrap.append(input);grid.append(wrap);fields[key]=input;input.oninput=()=>invalidate(key!=="demand_kn");
 }
 if(kind.value==="G"){const mode=el("select");mode.setAttribute("aria-label","Shear branch");for(const [value,name] of [["W_MAJOR_G2_1A","W major-axis G2.1(a) verified clear web"],["CHANNEL_MAJOR_CV1","Channel major-axis Cv1=1"],["W_MINOR_G6","W minor-axis G6 Cv2=1"]])mode.append(new Option(name,value));grid.append(mode);fields.mode=mode;mode.onchange=()=>invalidate(true);}}
 form();kind.onchange=()=>{invalidate(true);form();};confirmed.onchange=()=>invalidate();method.onchange=()=>invalidate();picker.onchange=()=>invalidate();
 panel.addEventListener("toggle",async()=>{if(!panel.open||catalogue)return;try{catalogue=await call("design",{payload:{command:"us_eg_catalogue"}});picker.replaceChildren(...catalogue.cases.map(c=>new Option(c.id+" · "+c.section,c.id)));load.disabled=false;status.textContent=catalogue.source;}catch(e){status.textContent=e.message||String(e);}});
 load.onclick=()=>{const c=catalogue?.cases.find(x=>x.id===picker.value);if(!c)return;revision++;kind.value=c.kind;form();const m=method.value;
  const common={fy_mpa:c.Fy*ksi,e_mpa:c.E*ksi,demand_kn:c.expected[m].demand*kip,method:m,confirmed:true};
  ref=c.kind==="E3"?{...common,ag_mm2:c.Ag*inch**2,rx_mm:c.rx*inch,ry_mm:c.ry*inch,lx_eff_mm:c.Lx_ft*304.8,ly_eff_mm:c.Ly_ft*304.8,flange_ratio:c.flange_ratio,web_ratio:c.web_ratio}:{...common,depth_or_flange_width_mm:c.d*inch,thickness_mm:c.t*inch,mode:c.mode};
  loaded=c;confirmed.checked=true;for(const [key,f] of Object.entries(fields))f.value=String(ref[key]);result.textContent="Loaded published numerical input. Run explicitly.";
 };
 run.onclick=async()=>{const ticket=++revision;try{const input={method:method.value,confirmed:confirmed.checked};for(const [key,f] of Object.entries(fields)){if(key==="mode"){input[key]=f.value;continue;}if(!f.value.trim()||!Number.isFinite(Number(f.value)))throw Error("Supply "+key);input[key]=Number(f.value);}
  const x=await call("design",{payload:{command:"us_eg_check",kind:kind.value,input}});if(ticket!==revision)return;let reference=null;if(loaded&&Object.entries(ref).every(([k,v])=>input[k]===v)){const e=loaded.expected[method.value];reference={id:loaded.id,source:catalogue.source_url,printed_pages:loaded.printed_pages,expected_available_kn:e.available*kip,available_error_pct:100*Math.abs(x.available_kn/(e.available*kip)-1)};}
  result.textContent=JSON.stringify({current:x,reference},null,2);status.textContent="Current bounded worker receipt · "+x.status;
 }catch(e){if(ticket!==revision)return;result.textContent="";status.textContent=e.message||String(e);}};
}
