// Explicit source-bound project G2 screen; never promotes an elastic reference.
export function mountUSG2BindingPanel(host,{model,call,getModel,commit,state,selectedId}){
 const el=(tag,t)=>{const n=document.createElement(tag);if(t)n.textContent=t;return n;};
 const panel=el("details");panel.dataset.usBenchmark="g2-binding";panel.append(el("summary","Bind AISC G2 major-web shear to a 3D member"));
 panel.append(el("p","Use a source-declared project custom W or C/MC channel section, exact ULS case and verified rolled-product/grade reference. Energy/stability/combined strength and minor-axis shear remain outside this check."));
 const grid=el("div");grid.className="wb-entity-fields";const fields={};
 const field=(k,label,type="text",value="")=>{const wrap=el("label",label),i=el("input");i.type=type;if(type==="number")i.step="any";i.value=value;i.setAttribute("aria-label",label);wrap.append(i);grid.append(wrap);fields[k]=i;};
 field("member","G2 model member ID","text",selectedId&&model.members.some(m=>m.id===selectedId)?selectedId:"");
 const cs=el("select");cs.setAttribute("aria-label","G2 current ULS combination");cs.append(new Option("Select exact ULS",""));for(const k of Object.keys(model.load_combinations?.ULS??{}))cs.append(new Option(k,k));grid.append(cs);
 const mode=el("select");mode.setAttribute("aria-label","G2 source branch");mode.append(new Option("Select exact G2 branch",""),new Option("G2.1(a) rolled I, qualified h/tw","W_MAJOR_G2_1A"),new Option("G2.1(b) unstiffened Cv1=1","W_MAJOR_G2_1B_CV1"),new Option("Rolled C/MC channel G2.1(b) Cv1=1","CHANNEL_MAJOR_CV1"),new Option("Rolled channel G2.1(b), exact clear web for Cv1<1","CHANNEL_MAJOR_G2_1B"));grid.append(mode);
 for(const [k,label]of [["fy_mpa","G2 source yield strength (MPa)"],["e_mpa","G2 source elastic modulus (MPa)"],["depth_mm","G2 source depth (mm)"],["web_mm","G2 source web thickness (mm)"],["clear_web_ratio","G2 clear h/tw (optional G2.1a)"]])field(k,label,"number");
 for(const [k,label]of [["clear_web_reference","G2 clear web source (if declared)"],["section_reference","G2 actual rolled section product reference"],["material_reference","G2 material grade / properties reference"]])field(k,label);
 const confirmed=el("input");confirmed.type="checkbox";confirmed.setAttribute("aria-label","G2 project scope and source confirmed");const confirm=el("label","I confirm actual rolled W or C/MC product and material; channel shearing through shear centre with no torsion or cross-axis shear, reviewed branch/slenderness, no openings or stiffener effects, and relevant source geometry.");confirm.prepend(confirmed);
 const geometry=el("button","Use current custom section geometry and analysis E");geometry.type="button";
 const apply=el("button","Bind G2 shear record");apply.type="button";const remove=el("button","Remove selected G2 record");remove.type="button";const note=el("p");note.setAttribute("role","status");
 const bindings=model.design_opts?.us_g2_bindings??{};note.textContent=Object.values(bindings).reduce((a,b)=>a+Object.keys(b??{}).length,0)+" project G2 binding(s) stored.";
 panel.append(grid,geometry,confirm,apply,remove,note);host.append(panel);
 geometry.onclick=()=>{try{if(getModel()!==model)throw Error("Model changed; reopen current project settings.");const selected=model.members.find(m=>m.id===fields.member.value.trim()),sec=model.custom_sections?.find(c=>c.name===selected?.section);if(!sec)throw Error("Current member has no explicit custom section.");fields.depth_mm.value=String(sec.D*1000);fields.web_mm.value=String(sec.t*1000);fields.e_mpa.value=String(model.analysis.elastic_modulus_mpa);confirmed.checked=false;note.textContent="Actual model geometry and E copied; confirm source and material separately.";}catch(e){note.textContent=e.message||String(e);}};
 apply.onclick=async()=>{try{
  if(getModel()!==model)throw Error("Model changed; reopen current project settings.");if(!cs.value||!mode.value||!fields.member.value.trim())throw Error("Enter exact member ID, ULS and source branch");
  const input={confirmed:confirmed.checked,mode:mode.value};for(const [k,f]of Object.entries(fields)){if(k==="member")continue;if(!f.value.trim()){if(k==="clear_web_ratio"||k==="clear_web_reference"){input[k]=null;continue;}throw Error("Supply "+k);}input[k]=f.type==="number"?Number(f.value):f.value.trim();}
  apply.disabled=true;const b=await call("design",{payload:{command:"us_g2_prepare_binding",model,member_id:fields.member.value.trim(),case_id:cs.value,input}});
  if(getModel()!==model)throw Error("Model changed during binding; no record stored.");
  const next=structuredClone(model);next.design_opts??={};next.design_opts.us_g2_bindings??={};next.design_opts.us_g2_bindings[b.member_id]??={};next.design_opts.us_g2_bindings[b.member_id][b.case_id]=b;
  commit(next,"us_g2_shear_bind");state("Stored project-declared G2 binding; re-solve current model for actual major shear review.");
 }catch(e){note.textContent=e.message||String(e);state(note.textContent);}finally{apply.disabled=false;}};
 remove.onclick=()=>{try{if(getModel()!==model)throw Error("Model changed; reopen project settings.");const mid=fields.member.value.trim(),name=cs.value,next=structuredClone(model),b=next.design_opts?.us_g2_bindings;if(!b?.[mid]?.[name])throw Error("No selected G2 binding.");delete b[mid][name];if(!Object.keys(b[mid]).length)delete b[mid];commit(next,"us_g2_shear_remove");state("Removed selected G2 record; re-solve.");}catch(e){note.textContent=e.message||String(e);}};
}
