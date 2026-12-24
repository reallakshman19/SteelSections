// Case-specific project capacity binding. Worker validates exact semantic model.
export function mountUSHBindingPanel(host,{model,call,getModel,commit,state,selectedId}){
 const el=(tag,t)=>{const n=document.createElement(tag);if(t)n.textContent=t;return n;};
 const panel=el("details");panel.dataset.usBenchmark="h-binding";panel.append(el("summary","Bind project-reviewed H1 capacities to a 3D member"));
 panel.append(el("p","Only explicit case-specific project source strengths. Requires second-order solve mode, declared US material, member ID and reviewed capacity/Chapter C basis. No automatic W-shape aliasing or independent design approval. Any semantic model edit invalidates prior capacity receipt."));
 const grid=el("div");grid.className="wb-entity-fields";const fields={};
 const field=(k,label,type="text",value="")=>{const wrap=el("label",label),i=el("input");i.type=type;if(type==="number")i.step="any";i.value=value;i.setAttribute("aria-label",label);wrap.append(i);grid.append(wrap);fields[k]=i;};
 field("member","H1 model member ID","text",selectedId&&model.members.some(m=>m.id===selectedId)?selectedId:"");
 const cs=el("select");cs.setAttribute("aria-label","H1 current ULS combination");cs.append(new Option("Select exact ULS",""));for(const k of Object.keys(model.load_combinations?.ULS??{}))cs.append(new Option(k,k));grid.append(cs);
 for(const [k,label]of [["axial_compression_kn","H1 available compression (kN)"],["axial_tension_kn","H1 available tension (kN)"],["major_available_knm","H1 available major bending (kN·m)"],["minor_available_knm","H1 available minor bending (kN·m)"]])field(k,label,"number");
 for(const [k,label]of [["section_reference","H1 section and material reference"],["capacity_reference","H1 available capacity reference"],["chapter_c_reference","H1 project Chapter C basis reference"]])field(k,label);
 const confirmed=el("input");confirmed.type="checkbox";confirmed.setAttribute("aria-label","H1 project scope and source confirmed");const confirm=el("label","I confirm the actual section/material, capacity values for this exact ULS case and the project second-order basis.");confirm.prepend(confirmed);
 const apply=el("button","Bind H1 capacity record");apply.type="button";
 const remove=el("button","Remove selected H1 record");remove.type="button";
 const note=el("p");note.setAttribute("role","status");
 const bindings=model.design_opts?.us_h_bindings??{};note.textContent=Object.values(bindings).reduce((a,b)=>a+Object.keys(b??{}).length,0)+" project H1 binding(s) stored.";
 panel.append(grid,confirm,apply,remove,note);host.append(panel);
 apply.onclick=async()=>{try{
  if(getModel()!==model)throw Error("Model changed; reopen current project settings.");if(!cs.value||!fields.member.value.trim())throw Error("Enter exact member ID and ULS combination");
  const input={confirmed:confirmed.checked};for(const [k,f]of Object.entries(fields)){if(k==="member")continue;if(!f.value.trim())throw Error("Supply "+k);input[k]=f.type==="number"?Number(f.value):f.value.trim();}
  apply.disabled=true;const b=await call("design",{payload:{command:"us_h_prepare_binding",model,member_id:fields.member.value.trim(),case_id:cs.value,input}});
  if(getModel()!==model)throw Error("Model changed during binding; no record stored.");
  const next=structuredClone(model);next.design_opts??={};next.design_opts.us_h_bindings??={};next.design_opts.us_h_bindings[b.member_id]??={};next.design_opts.us_h_bindings[b.member_id][b.case_id]=b;
  commit(next,"us_h_capacity_bind");state("Stored project-declared H1 binding; re-solve current model for sampled review.");
 }catch(e){note.textContent=e.message||String(e);state(note.textContent);}finally{apply.disabled=false;}};
 remove.onclick=()=>{try{if(getModel()!==model)throw Error("Model changed; reopen project settings.");const mid=fields.member.value.trim(),name=cs.value,next=structuredClone(model),b=next.design_opts?.us_h_bindings;if(!b?.[mid]?.[name])throw Error("No selected H1 capacity binding.");delete b[mid][name];if(!Object.keys(b[mid]).length)delete b[mid];commit(next,"us_h_capacity_remove");state("Removed selected H1 capacity record; re-solve.");}catch(e){note.textContent=e.message||String(e);}};
}
