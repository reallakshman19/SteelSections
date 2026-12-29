// SI-04. Local-only source preview; no model mutation until explicit reviewed replace.
const NS="http://www.w3.org/2000/svg",MAX=16*1024*1024;
const node=(d,t,text)=>{const x=d.createElement(t);if(text!==undefined)x.textContent=text;return x};
const button=(d,text)=>{const b=node(d,"button",text);b.type="button";return b};
function download(d,name,value){const u=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:"application/json"}));const a=d.createElement("a");a.download=name;a.href=u;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000)}
export function mountStaadImport(host,{trigger,getModel,preview,solve,benchmark,onApply,rebuild,onRebuild}){
 const d=host.ownerDocument,dialog=node(d,"dialog");dialog.className="wb-staad-import-dialog";dialog.setAttribute("aria-label","Import STAAD source");
 const title=node(d,"h3","Import STAAD (.std)");const close=button(d,"Close"),choose=node(d,"input");choose.type="file";choose.accept=".std,.STD,text/plain";choose.setAttribute("aria-label","STAAD input file");
 const status=node(d,"p","Choose a local STAAD command file.");status.setAttribute("role","status");status.setAttribute("aria-live","polite");
 const benchmarkPick=node(d,"select");benchmarkPick.setAttribute("aria-label","STAAD import benchmark");for(const id of ["B5-01","B5-02","B5-03","B5-04","B5-05"]){const o=node(d,"option",id);o.value=id;benchmarkPick.append(o)}
 const loadBenchmark=button(d,"Load benchmark .std");loadBenchmark.title="Generated from public Bentley reference model; native STAAD not run";
 const benchBar=node(d,"div");benchBar.className="wb-staad-import-actions";benchBar.append(node(d,"span","Benchmarks"),benchmarkPick,loadBenchmark);
 const summary=node(d,"p"),info=node(d,"p","Source elastic analysis is separate from design. Unsupported commands stay visible. No automatic code, grade, section identity or default load factor.");
 const actions=node(d,"div");actions.className="wb-staad-import-actions";
 const parse=button(d,"Preview source"),run=button(d,"Run source elastic analysis"),apply=button(d,"Replace with draft (undoable)"),assemble=button(d,"Replace with editable EC3 assembly (undoable)"),receipt=button(d,"Download validation JSON"),resultFile=button(d,"Download source results");
 const confirm=node(d,"input");confirm.type="checkbox";const confLabel=node(d,"label");confLabel.className="wb-staad-import-confirm";confLabel.append(confirm," I reviewed the holds and accept the current project code/grade as provisional target values, not source material.");
 const svg=d.createElementNS(NS,"svg");svg.setAttribute("viewBox","0 0 640 280");svg.setAttribute("role","img");svg.setAttribute("aria-label","STAAD source geometry preview");svg.classList.add("wb-staad-import-geometry");
 const detail=node(d,"p","Select a source member in the preview.");detail.setAttribute("aria-live","polite");
 const issueList=node(d,"div"),sourceList=node(d,"div"),caseList=node(d,"div"),envelopeList=node(d,"div"),resList=node(d,"div");
 const resultCase=node(d,"select");resultCase.setAttribute("aria-label","Source elastic result case");const resultSelection=node(d,"p","Select a source member or support to inspect signed results.");
 const section=(label,content)=>{const box=node(d,"details");box.append(node(d,"summary",label),content);return box};
 const header=node(d,"div");header.className="wb-staad-import-head";header.append(title,close);
 actions.append(parse,run,apply,receipt,resultFile);
 if(rebuild&&onRebuild)apply.after(assemble);
 dialog.append(header,info,choose,benchBar,status,summary,svg,detail,section("Holds and source-line links",issueList),section("Source command coverage",sourceList),section("Load cases and result combinations",caseList),section("Design envelopes",envelopeList),section("Source elastic results (not code checks)",resList),confLabel,actions);
 host.append(dialog);
 let epoch=0,current=null,result=null,busy=false,selection=null;
 const reset=()=>{current=result=null;selection=null;resultCase.replaceChildren();resultSelection.textContent="Select a source member or support to inspect signed results.";summary.textContent="";svg.replaceChildren();detail.textContent="Select a source member in the preview.";issueList.replaceChildren();sourceList.replaceChildren();caseList.replaceChildren();envelopeList.replaceChildren();resList.replaceChildren();confirm.checked=false;buttons()};
 function buttons(){
  parse.disabled=busy||!choose.files?.length;loadBenchmark.disabled=busy;
  run.disabled=busy||!current?.reply?.mapped?.source_elastic_ready;
  apply.disabled=busy||!current?.reply?.draft||!confirm.checked||getModel()!==current?.model;
  assemble.hidden=current?.reply?.mapped?.source_elastic_method!=="LINEAR_3D_TIMOSHENKO"||
    !current?.reply?.source?.design?.parameter_sets?.length;
  assemble.disabled=run.disabled||getModel()!==current?.model;
  receipt.disabled=!current;resultFile.disabled=!result;
 }
 function updateResultSelection(){
  const r=result?.results?.[resultCase.value];if(!r||!selection){resultSelection.textContent="Select a source member or support to inspect signed results.";return}
  const fmt=a=>a.map(x=>Number(x).toPrecision(6)).join(" | ");
  if(selection.startsWith("N:")){const id=selection.slice(2),v=r.nodes[id];resultSelection.textContent=v?"Node "+id+" | signed global reactions FX/FY/FZ (kN), MX/MY/MZ (kNm): "+fmt(v.reactions_kn_knm)+" | displacements DX/DY/DZ (m), RX/RY/RZ (rad): "+fmt(v.displacements_m_rad):"No node result.";return}
  const v=r.member_local_end_actions[selection];resultSelection.textContent=v?"Member "+selection+" | local signed end actions i then j (Fx, Fy, Fz, Mx, My, Mz in kN/kNm): "+fmt(v):"No member result.";
 }
 resultCase.onchange=updateResultSelection;
 function selectMember(id){
  selection=String(id);for(const l of svg.querySelectorAll("[data-member]"))l.classList.toggle("selected",l.dataset.member===selection);
  updateResultSelection();const m=current?.reply?.mapped?.mechanics?.[selection];if(!m)return;
  const row=current.reply.mapped.geometry.members.find(x=>String(x.provenance.source_member_id)===selection);
  detail.textContent="Member "+selection+" | "+m.length_m.toFixed(4)+" m | record "+row.provenance.source_record_id+" | source property "+(m.source_property.kind??"unresolved")+" "+JSON.stringify(m.source_property.kind==="PRIS"?m.properties_si:m.source_property.tokens??[])+" | catalogue candidates: "+(row.provenance.section_candidates.map(x=>x.section).join(", ")||"unresolved");
 }
 function draw(mapped){
  svg.replaceChildren();const pts=new Map(mapped.geometry.joint_ports.map(p=>[p.id,p.xyz_m]));
  const projected=new Map([...pts].map(([id,[x,y,z]])=>[id,[x-.45*z,-y+.30*z]]));
  if(!projected.size)return;
  let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;for(const [x,y] of projected.values()){minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y)}
  const factor=Math.min(580/Math.max(maxX-minX,1e-9),228/Math.max(maxY-minY,1e-9));
  const xy=id=>{const p=projected.get(id);return [320-(maxX-minX)*factor/2+(p[0]-minX)*factor,140-(maxY-minY)*factor/2+(p[1]-minY)*factor]};
  // All source edges retained in data; preview intentionally bounds SVG DOM.
  for(const m of mapped.geometry.members.slice(0,10000)){
   const l=d.createElementNS(NS,"line"),a=xy(m.ni_port),b=xy(m.nj_port);
   l.setAttribute("x1",a[0]);l.setAttribute("y1",a[1]);l.setAttribute("x2",b[0]);l.setAttribute("y2",b[1]);l.dataset.member=String(m.provenance.source_member_id);
   l.setAttribute("tabindex","0");l.setAttribute("aria-label","Source member "+l.dataset.member);l.addEventListener("click",()=>selectMember(l.dataset.member));l.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selectMember(l.dataset.member)}});svg.append(l);
  }
  for(const s of mapped.geometry.supports.slice(0,1000)){const c=d.createElementNS(NS,"circle"),p=xy(s.port_id);c.setAttribute("cx",p[0]);c.setAttribute("cy",p[1]);c.setAttribute("r","3");c.classList.add("support");c.setAttribute("tabindex","0");c.setAttribute("aria-label","Source support at node "+s.source_node_id);const pick=()=>{selection="N:"+s.source_node_id;detail.textContent="Source support node "+s.source_node_id+" | restraint "+s.restraint_6dof.join(", ")+" | springs "+JSON.stringify(s.spring_stiffness_6dof);updateResultSelection()};c.onclick=pick;c.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();pick()}};svg.append(c)}
 }
 function render(reply){
  const {source,mapped}=reply;summary.textContent=source.parse_status+" | "+mapped.geometry.joint_ports.length+" nodes | "+mapped.geometry.members.length+" members | "+mapped.geometry.supports.length+" supports | "+Object.keys(mapped.source_cases).length+" primary/repeat cases | "+Object.keys(mapped.result_combinations).length+" combinations | design NOT EVALUATED";
  draw(mapped);const ul=node(d,"ul");
  for(const h of [...mapped.holds,...mapped.design_gaps].slice(0,100)){const li=node(d,"li");const b=button(d,(h.severity??"REVIEW")+" "+(h.record_id?"record "+h.record_id+": ":"")+h.reason);b.onclick=()=>{if(h.member!=null)selectMember(h.member);if(h.record_id){const r=source.records[h.record_id-1];if(r)detail.textContent="Line "+r.line_start+"–"+r.line_end+": "+r.text}};li.append(b);ul.append(li)}
  issueList.replaceChildren(node(d,"p",mapped.holds.length+" analysis holds; "+mapped.design_gaps.length+" design review items. First 100 shown; full receipt downloadable."),ul);
  if(reply.draft_error)issueList.append(node(d,"p",reply.draft_error));
  sourceList.replaceChildren(node(d,"p",JSON.stringify(source.coverage)));for(const r of source.records.slice(0,100))sourceList.append(node(d,"p","Line "+r.line_start+"–"+r.line_end+" | "+r.disposition+" | "+r.text));
  const envelopes=Object.entries(source.design?.envelopes??{});
  envelopeList.replaceChildren();
  if(!envelopes.length)envelopeList.append(node(d,"p","No design envelopes were resolved from the source."));
  for(const [id,envelope] of envelopes){
   const record=source.records[envelope.record_id-1];
   const line=record?" | line "+record.line_start:"";
   envelopeList.append(node(d,"p",id+" | "+envelope.type+" | cases "+envelope.case_ids.join(", ")+line));
  }
  caseList.replaceChildren();for(const [id,c] of Object.entries({...mapped.source_cases,...mapped.result_combinations}))caseList.append(node(d,"p",id+" | "+c.kind+" | "+c.title+" | "+JSON.stringify(c.action_factors)));
 }
 function dismiss(){epoch++;busy=false;reset();choose.value="";status.textContent="Choose a local STAAD command file.";dialog.close();trigger.focus()}
 close.onclick=dismiss;dialog.addEventListener("cancel",e=>{e.preventDefault();dismiss()});trigger.onclick=()=>{if(!dialog.open){dialog.showModal();choose.focus()}};
 loadBenchmark.onclick=async()=>{const token=++epoch;reset();busy=true;buttons();const id=benchmarkPick.value;try{status.textContent="Generating source benchmark locally…";const r=await benchmark(id);if(token!==epoch||!dialog.open)return;
  if(r?.schema!=="steel-sections/staad-import-benchmark/v1")throw Error("Invalid source benchmark receipt");
  const bytes=new TextEncoder().encode(r.std_text);const sha=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");if(sha!==r.std_sha256)throw Error("Benchmark digest mismatch");
  const transfer=new DataTransfer();transfer.items.add(new File([bytes],id+"-public-linear-export.std",{type:"text/plain"}));choose.files=transfer.files;busy=false;buttons();parse.click();
 }catch(e){if(token===epoch)status.textContent=e.message}finally{if(token===epoch){busy=false;buttons()}}};
 choose.onchange=()=>{epoch++;busy=false;reset();status.textContent=choose.files?.length?"Ready for local preview.":"Choose a local STAAD command file.";buttons()};confirm.onchange=buttons;
 parse.onclick=async()=>{const file=choose.files?.[0];if(!file)return;const token=++epoch;reset();busy=true;buttons();const model=getModel();try{
  if(file.size>MAX)throw Error("STAAD input exceeds 16 MiB");status.textContent="Reading local file…";
  const bytes=new Uint8Array(await file.arrayBuffer()),text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(bytes);
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");
  const reply=await preview(text,{code_basis:model.code_basis,grade:model.grade},p=>{if(token===epoch)status.textContent=p});
  if(token!==epoch||!dialog.open)return;
  if(reply?.schema!=="steel-sections/staad-import-preview/v1"||reply.source.source_sha256!==hash)throw Error("Source preview checksum mismatch");
  current={text,hash,reply,model,file:file.name};render(reply);
  status.textContent=getModel()!==model?"Target workbench changed; preview again.":reply.mapped.source_elastic_ready?"Source ready for separate linear elastic analysis. Design draft remains held.":"Source review required; unsupported or unresolved mechanics retained.";
 }catch(e){if(token===epoch)status.textContent=String(e.message??e)}finally{if(token===epoch){busy=false;buttons()}}};
 run.onclick=async()=>{if(!current)return;const token=epoch,c=current;busy=true;buttons();try{status.textContent="Running separate source linear elastic analysis…";
  const r=await solve(c.text,c.hash,p=>{if(token===epoch)status.textContent=p});
  if(token!==epoch||current!==c||!dialog.open)return;
  if(r?.source_sha256!==c.hash||r.method!==c.reply.mapped.source_elastic_method)throw Error("Source result custody mismatch");
  result=r;resultCase.replaceChildren();for(const id of Object.keys(r.results)){const o=node(d,"option",id);o.value=id;resultCase.append(o)};resList.replaceChildren(node(d,"p",r.method+" | "+r.external_validation+" | "+r.design_status),resultCase,resultSelection);updateResultSelection();
  for(const [id,v] of Object.entries(r.results))resList.append(node(d,"p","Case "+id+" | max signed equilibrium residual "+Math.max(...v.residual_kn_knm.map(Math.abs)).toExponential(3)));
  status.textContent="Source analysis complete. No design or licensed STAAD verification.";
 }catch(e){if(token===epoch)status.textContent=String(e.message??e)}finally{if(token===epoch){busy=false;buttons()}}};
 apply.onclick=()=>{if(!current?.reply.draft||!confirm.checked||getModel()!==current.model){status.textContent="Source or target changed; preview again.";buttons();return}try{onApply(current.reply.draft);status.textContent="Draft applied. Workbench design analysis is held; undo is available.";confirm.checked=false;buttons()}catch(e){status.textContent=e.message}};
 assemble.onclick=async()=>{
  if(!current||assemble.disabled||assemble.hidden)return;
  const c=current, token=epoch;
  busy=true;buttons();status.textContent="Building an editable assembly with the source EC3 grade and load schedule…";
  try {
   const model=await rebuild(c.text,c.hash);
   if(token!==epoch||current!==c||!dialog.open)return;
   if(getModel()!==c.model||model?.metadata?.staad_rebuild?.source_sha256!==c.hash)throw Error("Source or target changed; preview again.");
   onRebuild(model);
   dismiss();
  } catch(e) {if(token===epoch)status.textContent=String(e.message??e);}
  finally {if(token===epoch){busy=false;buttons();}}
 };
 receipt.onclick=()=>{if(current)download(d,"staad-import-validation.json",{file:current.file,source:current.reply.source,mapped:current.reply.mapped,draft_error:current.reply.draft_error})};
 resultFile.onclick=()=>{if(result)download(d,"staad-source-elastic-results.json",result)};
 buttons();return {dialog};
}
