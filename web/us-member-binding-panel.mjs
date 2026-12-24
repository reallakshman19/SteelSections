// Additional independent source-bound member checks, not whole member design.
export function mountUSMemberBindingPanel(host,{model,call,getModel,commit,state,selectedId}){
 const el=(tag,t)=>{const n=document.createElement(tag);if(t)n.textContent=t;return n;};
 const panel=el("details");panel.dataset.usBenchmark="member-binding";panel.append(el("summary","Bind source-declared AISC E3 / F2 / F3 / F6 / G6 to a 3D member"));
 panel.append(el("p","Independent scoped checks: F3 continuous both-flange or twist restraint and end twist, noncompact flange; F6 compact minor yielding; E3 flexural compression only; F2 compact yielding only when reviewed Lb ≤ Lp; G6 minor shear only with negligible torsion; F2 LTB only actual linear unbraced intervals with each end explicitly braced, support twist restraint confirmed; no brace resistance check. Exact project custom W product, grade and source required. No whole-member approval."));
 const grid=el("div");grid.className="wb-entity-fields";const branch=el("div");branch.className="wb-entity-fields";let fields={},braceCoverage=[];
 const make=(parent,k,label,type="text",value="")=>{const w=el("label",label),i=el("input");i.type=type;if(type==="number")i.step="any";i.value=value;i.setAttribute("aria-label",label);w.append(i);parent.append(w);return i;};
 const member=make(grid,"member","Scoped member ID","text",selectedId&&model.members.some(m=>m.id===selectedId)?selectedId:"");
 const cs=el("select");cs.setAttribute("aria-label","Scoped member ULS combination");cs.append(new Option("Select exact ULS",""));for(const k of Object.keys(model.load_combinations?.ULS??{}))cs.append(new Option(k,k));grid.append(cs);
 const kind=el("select");kind.setAttribute("aria-label","Scoped member check");kind.append(new Option("Select check",""),new Option("G6 minor flange shear","G6"),new Option("E3 flexural compression","E3"),new Option("F2 major yielding","F2Y"),new Option("F2 explicit unbraced intervals","F2LTB"),new Option("F3 major flange local buckling (continuously braced)","F3"),new Option("F6 compact minor yielding","F6"));grid.append(kind);
 const geoKeys={G6:["bf_mm","tf_mm"],E3:["bf_mm","tf_mm","d_mm","tw_mm","ag_mm2","rx_mm","ry_mm"],F2Y:["bf_mm","tf_mm","d_mm","tw_mm","ry_mm","zx_mm3"],F2LTB:["bf_mm","tf_mm","d_mm","tw_mm","ry_mm","zx_mm3","sx_mm3","j_mm4"],F3:["bf_mm","tf_mm","d_mm","tw_mm","zx_mm3","sx_mm3"],F6:["bf_mm","tf_mm","sy_mm3","zy_mm3"]};
 const labels={bf_mm:"Source flange width (mm)",tf_mm:"Source flange thickness (mm)",d_mm:"Source section depth (mm)",tw_mm:"Source web thickness (mm)",ag_mm2:"Source gross area (mm²)",rx_mm:"Source major radius (mm)",ry_mm:"Source minor radius (mm)",zx_mm3:"Source major plastic modulus (mm³)",sx_mm3:"Source major elastic modulus (mm³)",j_mm4:"Source torsional constant J (mm⁴)",sy_mm3:"Source minor elastic modulus (mm³)",zy_mm3:"Source minor plastic modulus (mm³)"};
 const conf=el("input");conf.type="checkbox";conf.setAttribute("aria-label","Scoped member source confirmed");const confLabel=el("label","Confirm reviewed rolled W product, exact source geometry/material, selected limit state, and its applicable restraint/force assumptions.");confLabel.prepend(conf);
 const copy=el("button","Copy actual custom geometry and E");copy.type="button";const apply=el("button","Bind selected member clause");apply.type="button";const remove=el("button","Remove selected member clause");remove.type="button";const note=el("p");note.setAttribute("role","status");
 const redraw=()=>{fields={};braceCoverage=[];branch.replaceChildren();conf.checked=false;if(!kind.value)return;
  const add=(k,l,t)=>fields[k]=make(branch,k,l,t);
  add("fy_mpa","Source yield strength (MPa)","number");add("e_mpa","Source elastic modulus (MPa)","number");for(const k of geoKeys[kind.value])add(k,labels[k],"number");
  add("section_reference","Actual rolled member product reference");add("material_reference","Material grade / properties reference");
  if(!["G6","F6"].includes(kind.value)){add("clear_web_ratio","Clear h/tw (optional conservative gross bound)","number");add("clear_web_reference","Clear web source (if entered)");add("restraint_reference","Reviewed effective length / bracing reference");}
  if(kind.value==="E3"){add("lx_eff_mm","E3 major effective length (mm)","number");add("ly_eff_mm","E3 minor effective length (mm)","number");}
  if(kind.value==="F3"){const label="Reviewed continuous bracing coverage",w=el("label",label),i=el("select");i.setAttribute("aria-label",label);i.append(new Option("Select explicit coverage",""),new Option("Both flanges continuously restrained + end twist restrained","BOTH_FLANGES_AND_END_TWIST"),new Option("Continuous twist restraint + end twist restrained","CONTINUOUS_TWIST_AND_END_TWIST"));w.append(i);branch.append(w);fields.continuous_brace_coverage=i;i.onchange=()=>{conf.checked=false;};}
  if(kind.value==="F2Y")add("lb_mm","F2 maximum unbraced length (mm)","number");
  if(kind.value==="F2LTB"){add("brace_stations_m","Reviewed brace stations (m, comma-separated)");add("rts_mm","F2 source rts (mm)","number");add("ho_mm","F2 source ho (mm)","number");
   const cover=el("div");cover.className="wb-entity-fields";branch.append(cover);
   const rebuild=()=>{braceCoverage=[];cover.replaceChildren();const stations=fields.brace_stations_m.value.split(",").map(t=>t.trim());
    if(stations.length<2||stations.length>101||stations.some(t=>!t||!Number.isFinite(Number(t))))return;
    cover.append(el("p","Optional signed brace-side scope · section-local y, not global top/bottom; leave all unspecified for legacy source-declared screening only. F1 end supports require reviewed twist restraint."));
    for(const [j,x] of stations.entries()){const name="Brace coverage at "+x+" m",w=el("label",name),i=el("select");i.setAttribute("aria-label",name);i.append(new Option("Not evaluated",""),new Option("Reviewed twist restraint","TWIST_RESTRAINT"));
     if(j>0&&j<stations.length-1)i.append(new Option("Section +y flange","SECTION_PLUS_Y"),new Option("Section −y flange","SECTION_MINUS_Y"),new Option("Both section flanges","BOTH_FLANGES"));
     i.onchange=()=>{conf.checked=false;};w.append(i);cover.append(w);braceCoverage.push(i);
    }
   };fields.brace_stations_m.addEventListener("input",rebuild);
  }
  branch.addEventListener("input",()=>{conf.checked=false;},{once:true});for(const f of Object.values(fields))f.oninput=()=>{conf.checked=false;};
 };
 kind.onchange=redraw;member.oninput=()=>{conf.checked=false;};cs.onchange=()=>{conf.checked=false;};
 copy.onclick=()=>{try{if(getModel()!==model)throw Error("Model changed; reopen current project settings.");const m=model.members.find(x=>x.id===member.value.trim()),s=model.custom_sections?.find(x=>x.name===m?.section);if(!s||!kind.value)throw Error("Select current source-declared custom member and check.");const g={bf_mm:s.B*1000,tf_mm:s.T*1000,d_mm:s.D*1000,tw_mm:s.t*1000,ag_mm2:s.A*1e6,rx_mm:s.rxx*1000,ry_mm:s.ryy*1000,zx_mm3:s.Sxx*1e9,sx_mm3:s.Zxx*1e9,j_mm4:s.J*1e12,sy_mm3:s.Zyy*1e9,zy_mm3:s.Syy*1e9};
  for(const k of geoKeys[kind.value])fields[k].value=String(g[k]);fields.e_mpa.value=String(model.analysis.elastic_modulus_mpa);conf.checked=false;note.textContent="Actual geometry and E copied; source, grade and restraint confirmation still required.";
 }catch(e){note.textContent=e.message||String(e);}};
 apply.onclick=async()=>{try{if(getModel()!==model)throw Error("Model changed; reopen current project settings.");if(!kind.value||!member.value.trim()||!cs.value)throw Error("Select member, exact ULS and check");
  const input={kind:kind.value,confirmed:conf.checked,geometry:{}},optional=new Set(["clear_web_ratio","clear_web_reference"]);for(const [k,f]of Object.entries(fields)){const raw=f.value.trim();if(!raw&&!optional.has(k))throw Error("Supply "+k);
   let v=raw?(f.type==="number"?Number(raw):raw):null;if(k==="brace_stations_m"){const items=raw.split(",").map(t=>t.trim());if(items.some(t=>!t||!Number.isFinite(Number(t))))throw Error("Brace stations must be explicit finite comma-separated metres");v=items.map(Number);}if(typeof v==="number"&&!Number.isFinite(v))throw Error("Invalid "+k);
   if(geoKeys[kind.value].includes(k))input.geometry[k]=v;else input[k]=v;
  }
  if(kind.value==="F2LTB"&&braceCoverage.some(i=>i.value)){if(braceCoverage.some(i=>!i.value))throw Error("Select coverage at every brace station or leave all unspecified");input.brace_station_coverage=braceCoverage.map(i=>i.value);}
  apply.disabled=true;const b=await call("design",{payload:{command:"us_member_prepare_binding",model,member_id:member.value.trim(),case_id:cs.value,input}});
  if(getModel()!==model)throw Error("Model changed during binding; no record stored.");const next=structuredClone(model);next.design_opts??={};next.design_opts.us_member_bindings??={};next.design_opts.us_member_bindings[b.member_id]??={};next.design_opts.us_member_bindings[b.member_id][b.case_id]??={};next.design_opts.us_member_bindings[b.member_id][b.case_id][b.kind]=b;
  commit(next,"us_member_clause_bind");state("Stored source-declared "+b.kind+" binding; solve for actual result.");
 }catch(e){note.textContent=e.message||String(e);state(note.textContent);}finally{apply.disabled=false;}};
 remove.onclick=()=>{try{if(getModel()!==model)throw Error("Model changed; reopen current project settings.");const next=structuredClone(model),m=member.value.trim(),c=cs.value,k=kind.value,b=next.design_opts?.us_member_bindings;if(!b?.[m]?.[c]?.[k])throw Error("No selected member clause binding");delete b[m][c][k];if(!Object.keys(b[m][c]).length)delete b[m][c];if(!Object.keys(b[m]).length)delete b[m];commit(next,"us_member_clause_remove");state("Removed selected binding; re-solve.");}catch(e){note.textContent=e.message||String(e);}};
 panel.append(grid,branch,copy,confLabel,apply,remove,note);host.append(panel);
}
