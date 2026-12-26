// Read-only projection of actual, versioned native clause receipts.
// No UI arithmetic or dependency inference from display labels.
import {loadInterimCsv, NOT_SUPPLIED} from "./us-section-intake.mjs";
const indices=new WeakMap();
export const entityKey=(kind,id)=>JSON.stringify([kind,id]);
export function clauseSelectionIndex(registry){
 if(registry&&indices.has(registry))return indices.get(registry);
 const inputs=new Map(Object.entries(registry?.inputs??{}));
 const receipts=new Map(),consumer=new Map(),byEntity=new Map();
 for(const r of registry?.receipts??[]){
  if(typeof r.receipt_id!=="string"||receipts.has(r.receipt_id))throw Error("Invalid or duplicate clause receipt identity");
  if(!Array.isArray(r.input_ids)||r.input_ids.some(id=>!inputs.has(id)))throw Error("Unresolved clause input reference");
  receipts.set(r.receipt_id,r);
  for(const id of r.input_ids){const list=consumer.get(id)??[];list.push(r.receipt_id);consumer.set(id,list);}
  if(typeof r.entity_kind!=="string"||typeof r.entity_id!=="string")throw Error("Missing typed clause entity identity");
  const key=entityKey(r.entity_kind,r.entity_id),members=byEntity.get(key)??[];members.push(r.receipt_id);byEntity.set(key,members);
 }
 const idx={inputs,receipts,consumer,byEntity};if(registry)indices.set(registry,idx);return idx;
}
export function clauseSelection(index,selection){
 const inputIds=new Set(),receiptIds=new Set(),entities=new Set();
 if(selection?.kind==="input"&&index.inputs.has(selection.id)){
  inputIds.add(selection.id);
  for(const rid of index.consumer.get(selection.id)??[]){receiptIds.add(rid);entities.add(entityKey(index.receipts.get(rid).entity_kind,index.receipts.get(rid).entity_id));}
 }else if(selection?.kind==="receipt"&&index.receipts.has(selection.id)){
  const r=index.receipts.get(selection.id);receiptIds.add(selection.id);entities.add(entityKey(r.entity_kind,r.entity_id));
  for(const id of r.input_ids)inputIds.add(id);
 }
 return {inputIds,receiptIds,entities};
}
// Diagnostics with an actual raw ratio are genuine result records, not empty
// placeholders. An explicitly linked receipt must remain visible even if the
// unresolved filter or pagination would otherwise conceal it.
export function visibleClauseRows(rows,linked,state){
 const keep=r=>linked.receiptIds.has(r.receipt_id)||r.evaluation==="EVALUATED"||r.status==="FAIL"||r.diagnostic_utilization!=null;
 let visible=state.includeUnresolved?rows.slice():rows.filter(keep);
 if(state.relatedOnly&&state.selection)visible=visible.filter(r=>linked.receiptIds.has(r.receipt_id));
 visible.sort((a,b)=>Number(linked.receiptIds.has(b.receipt_id))-Number(linked.receiptIds.has(a.receipt_id))||Number(b.status==="FAIL")-Number(a.status==="FAIL")||(b.utilization??b.diagnostic_utilization??-1)-(a.utilization??a.diagnostic_utilization??-1));
 return visible;
}
function node(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;}
const fmt=v=>{
 if(v===null||v===undefined)return "—";
 if(typeof v!=="number")return String(v);
 const n=Number(v.toPrecision(7));
 // Display rounding must never transform known failure into apparent unity.
 return (v>1&&n<=1)?String(v):String(n);
};
function button(label,selected,click){
 const b=node("button",label);b.type="button";b.className="secondary clause-ref"+(selected?" clause-linked":"");
 b.setAttribute("aria-pressed",String(!!selected));b.onclick=click;return b;
}
function mark(el,selected){el.classList.toggle("clause-linked",!!selected);el.dataset.clauseLinked=String(!!selected);}
function cell(label){return node("td",label);}
function sourceLink(url,label="Publisher"){const a=node("a",label);a.href=url;a.target="_blank";a.rel="noopener noreferrer";return a;}
function renderSourceIntake(registry,state){
 const intake=registry.source_intake;
 if(!intake?.sources?.length)return null;
 const box=node("details");box.dataset.sourceIntake="true";box.open=!!state.sourceOpen;box.ontoggle=()=>{state.sourceOpen=box.open;};
 const unresolved=intake.sources.filter(s=>s.custody==="MISSING_SOURCE"||s.custody==="PROJECT_INPUT_REQUIRED");
 box.append(node("summary","Source readiness · "+unresolved.length+" open placeholders"),
 node("p","Source custody, project adoption, clause evaluation and validation are independent. Available documents do not imply a passed check."));
 const table=node("table");table.className="wb-data-table";table.style.tableLayout="fixed";table.style.width="100%";
 const head=table.createTHead().insertRow(),body=table.createTBody();
 for(const h of ["Source / edition","Custody","Scope / remaining requirement"]){const th=node("th",h);th.scope="col";head.append(th);}
 for(const s of intake.sources){
  const tr=body.insertRow();tr.dataset.sourceId=s.source_id;tr.dataset.sourceCustody=s.custody;
  const title=cell(s.title);if(s.publisher_url)title.append(" ",sourceLink(s.publisher_url));
  const scope=cell(s.scope);if(s.remaining)scope.append(node("p","Required: "+s.remaining));
  if(s.sha256){const hash=node("small",s.sha256);hash.style.overflowWrap="anywhere";scope.append(hash);}
  for(const td of [title,scope]){td.style.textAlign="left";td.style.whiteSpace="normal";td.style.overflowWrap="anywhere";}tr.append(title,cell(s.custody),scope);
 }
 const holdings=node("details");holdings.append(node("summary","Inspect all source records and outstanding requirements"),table);
 const local=node("section");local.dataset.interimCatalogue="true";
 local.append(node("h5","Interim section reference (local CSV only)"),
 node("p","Load the reviewed third-party v16 CSV locally. Values are not copied to your model or submitted to any server. Missing J or design fields stay unavailable; no capacity is authorized."));
 const label=node("label","Load reviewed v16 CSV ");const file=node("input");file.type="file";file.accept=".csv,text/csv";file.setAttribute("aria-label","Load reviewed v16 CSV");label.append(file);local.append(label);
 const status=node("p");status.dataset.interimStatus="true";const find=node("input");find.type="search";find.placeholder="Exact shape, e.g. W44X408";find.setAttribute("aria-label","Interim shape label");const preview=node("div");preview.dataset.interimPreview="true";
 const show=()=>{
  preview.replaceChildren();
  if(!state.interimCatalog){status.textContent=state.interimError??"No local CSV loaded.";find.disabled=true;return;}
  const c=state.interimCatalog;status.textContent=c.catalogue.size+" shape records · SHA-256 matched · INTERIM_REFERENCE_ONLY";find.disabled=false;
  const raw=find.value.trim();const v=c.catalogue.get(raw);if(!v){preview.append(node("p",raw?"Exact shape not found.":"Enter the exact shape designation."));return;}
  preview.append(node("strong",v.label+" · "+v.family+" · "+v.eligibility),node("p","Missing or not supplied: "+[...v.missing_fields,...NOT_SUPPLIED].join(", ")));
  const t=node("table");t.className="wb-data-table";const h=t.createTHead().insertRow();for(const x of ["Source property","US supplied","Converted SI"]){const a=node("th",x);a.scope="col";h.append(a);}
  const b=t.createTBody();for(const [key,val] of Object.entries(v.properties)){const r=b.insertRow();r.dataset.interimField=key;r.append(cell(key),cell(val?.source_value??"NOT_SUPPLIED"),cell(val?fmt(val.si_value)+" "+val.si_unit:"NOT_SUPPLIED"));}
  preview.append(t);
 };
 find.value=state.interimQuery??"";find.oninput=()=>{state.interimQuery=find.value;show();};
 file.onchange=async()=>{if(!file.files?.length)return;const picked=file.files[0];const token=state.interimLoadToken=(state.interimLoadToken??0)+1;state.interimCatalog=null;state.interimError="Checking exact source bytes…";show();try{const data=await loadInterimCsv(await picked.arrayBuffer());if(state.interimLoadToken!==token)return;state.interimCatalog=data;state.interimError=null;}catch(e){if(state.interimLoadToken!==token)return;state.interimError=String(e.message??e);}show();};
 const clear=button("Clear local CSV",false,()=>{state.interimLoadToken=(state.interimLoadToken??0)+1;state.interimCatalog=null;state.interimError=null;state.interimQuery="";find.value="";file.value="";show();});
 local.append(status,find,clear,preview);box.append(local,holdings);show();return box;
}
function renderR23CaseLinks(info,asce,nativeResult,state){
 const rows=asce.rows??[],chosen=node("select");chosen.setAttribute("aria-label","R23 named result combination");
 for(const r of rows)chosen.append(new Option(r.case_id,r.case_id));const previous=rows.some(r=>r.case_id===state.r23Case)?state.r23Case:rows.find(r=>r.stage==="ORDINARY_SEISMIC")?.case_id??rows[0]?.case_id;chosen.value=previous??"";
 const box=node("div");box.dataset.r23CaseTrace="true";const read=node("div");
 function show(r){
  if(!r)return;state.r23Case=r.case_id;box.dataset.r23SelectedCase=r.case_id;box.replaceChildren(node("h5",r.case_id+" | exact source and actual solved actions"));
  const o=r.origins??[];for(const x of o)box.append(node("p",`${x.clause}${x.direction_clause?" / "+x.direction_clause:""}${x.accidental_clause?" / "+x.accidental_clause:""} | ${x.primary_direction??"basic"} ${x.secondary_direction?" + 30% "+x.secondary_direction:""} | accidental ${x.accidental_direction??"none"} ${x.accidental_variant??""}`));
  const labels=node("div");labels.className="wb-tools";const detail=node("div");detail.dataset.r23InputDetail="true";
  function input(c,b){
   for(const x of labels.querySelectorAll("button"))mark(x,x===b);const src=asce.input?.case_sources?.[c];detail.replaceChildren(node("p",`${c} × ${r.factors[c]} | ${src?.basis??"unreported"} | ${src?.reference??"unreported source"}`));detail.dataset.r23LinkedInput=c;
   for(const [direction,groups] of Object.entries(asce.input?.direction_patterns??{}))if(groups.includes(c))for(const [lev,w] of Object.entries(asce.directional_wrenches?.[direction]??{}))detail.append(node("p",`${direction}/${lev} actual force XYZ ${w.force.join(" / ")} kN, moment XYZ ${w.moment_about_level_origin.join(" / ")} kNm; load IDs ${w.load_ids.join(", ")}`));
   for(const a of asce.accidental_witnesses??[]){const ids=asce.input?.accidental_patterns?.[a.direction]?.[a.variant]??[];if(ids.includes(c))detail.append(node("p",`${a.direction}/${a.level}/${a.variant}, required My ${a.required_My_knm} kNm, actual My ${a.actual_wrench.moment_about_level_origin[1]} kNm, Ax ${a.amplification.Ax}; load IDs ${a.actual_wrench.load_ids.join(", ")}`));}
  }
  for(const c of Object.keys(r.factors)){const b=button(`Input ${c} × ${r.factors[c]}`,false,()=>input(c,b));b.dataset.r23Input=c;labels.append(b);}
  box.append(labels,detail);const first=labels.querySelector("button");if(first)input(first.dataset.r23Input,first);
  const reactions=Object.entries(nativeResult?.reactions??{}).flatMap(([id,v])=>v.ULS_combos?.[r.case_id]?[[id,v.ULS_combos[r.case_id]]]:[]);
  if(!reactions.length)box.append(node("p","Current native signed reactions unavailable for this exact named combination."));else{const t=node("table");t.className="wb-data-table";const h=t.createTHead().insertRow();for(const v of ["Support port","Fx kN","Fy kN","Fz kN","Mx kNm","My kNm","Mz kNm"]){const q=node("th",v);q.scope="col";h.append(q);}const body=t.createTBody();for(const [id,v] of reactions){const tr=body.insertRow();tr.dataset.r23ReactionCase=r.case_id;for(const value of [id,...["Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm"].map(k=>fmt(v[k]))])tr.insertCell().textContent=value;}box.append(node("p","Actual signed support-on-structure reactions; same named solved ULS, no envelope substitution."),t);}
 }
 chosen.onchange=()=>show(rows.find(r=>r.case_id===chosen.value));show(rows.find(r=>r.case_id===chosen.value));read.append(node("h5","R23 linked exact named-case sources and native reactions"),chosen,box);info.append(read);
}

export function renderClauseExplorer(host,{registry,identity,asceResult=null,selectedId=null,selectedKind="members",state={},onSelect=()=>{},onSelection=()=>{},onInputSelect=()=>{},onBenchmark=()=>{}}={}){
 const active=host.contains(document.activeElement)?document.activeElement:null;
 const focusKey=active?.dataset?.clauseInput?["clauseInput",active.dataset.clauseInput]:active?.dataset?.clauseReceiptSelect?["clauseReceiptSelect",active.dataset.clauseReceiptSelect]:active?.dataset?.clauseTerm?["clauseTerm",active.dataset.clauseTerm]:null;
 const restore=state.pendingFocus??focusKey;
 host.replaceChildren(node("h4","Clause calculations and input links"));
 if(!registry||registry.schema!=="steel-sections/clauses/1"||registry.input_sha256!==identity){
  onSelection([],null);host.append(node("p","No current verified clause register. Solve or load the complete result; stale links withheld."));return;
 }
 if(registry.profile?.id!=="US_DEVELOPMENT"){state.interimLoadToken=(state.interimLoadToken??0)+1;state.interimCatalog=null;state.interimQuery="";state.interimError=null;state.sourceOpen=false;}
 if(state.identity!==identity){state.identity=identity;state.selection=null;state.relatedOnly=false;state.includeUnresolved=false;state.limit=60;state.r23Case=null;}
 const index=clauseSelectionIndex(registry);
 if(state.selectedEntity!==selectedId||state.selectedKind!==selectedKind){state.selectedEntity=selectedId;state.selectedKind=selectedKind;state.limit=60;if(state.selection){
  const x=state.selection.kind==="receipt"?index.receipts.get(state.selection.id):index.inputs.get(state.selection.id);
  const id=x?.entity_id??x?.owner_id;if(selectedId&&(id!==selectedId||x?.entity_kind!==selectedKind))state.selection=null;
 }}
 const matches=index.byEntity.get(entityKey(selectedKind,selectedId));
 let rows=(selectedId?(matches??[]):Array.from(index.receipts.keys())).map(id=>index.receipts.get(id));
 const linked=clauseSelection(index,state.selection);
 onSelection(Array.from(linked.inputIds,id=>index.inputs.get(id)),identity);
 // Preserve unresolved rows in coverage accounting, never present a bounded result as complete.
 const total=rows.length,missing=rows.filter(r=>r.evaluation!=="EVALUATED").length,failed=rows.filter(r=>r.status==="FAIL").length;
 host.append(node("p",registry.profile?.id+" · "+(selectedId||"all members")+" · "+failed+" failure(s), "+missing+"/"+total+" unresolved prototype obligations. "+registry.reason));
 const redraw=()=>renderClauseExplorer(host,{registry,identity,selectedId,selectedKind,state,onSelect,onSelection,onInputSelect,onBenchmark,asceResult});
 const ctl=node("div");ctl.className="wb-tools";
 const related=button("Related only",state.relatedOnly,()=>{state.relatedOnly=!state.relatedOnly;redraw();});
 const gaps=button("Show unresolved",state.includeUnresolved,()=>{state.includeUnresolved=!state.includeUnresolved;redraw();});
 const clear=button("Clear highlights",false,()=>{state.selection=null;state.relatedOnly=false;redraw();});
 ctl.append(related,gaps,clear);host.append(ctl);
 host.onkeydown=e=>{if(e.key==="Escape"){state.selection=null;state.relatedOnly=false;redraw();}};
 rows=visibleClauseRows(rows,linked,state);
 const chosen=state.selection?.kind==="receipt"?index.receipts.get(state.selection.id):rows.find(r=>linked.receiptIds.has(r.receipt_id))??rows[0];
 const inputIds=new Set();
 // Scope input labels to the selected member (or exact visible slice if no member).
 const entityRows=selectedId?(matches??[]).map(id=>index.receipts.get(id)):rows.slice(0,state.limit);
 for(const r of entityRows)for(const id of r.input_ids)inputIds.add(id);
 const grid=node("div");grid.className="clause-workbench-grid";
 const ip=node("section");ip.append(node("h5","Input labels · actual source values"));
 if(!inputIds.size)ip.append(node("p","No verified dependency in this scope."));
 for(const id of [...inputIds].sort((a,b)=>Number(linked.inputIds.has(b))-Number(linked.inputIds.has(a)))){
  const x=index.inputs.get(id);
  const row=node("div");row.className="clause-input-row";
  const b=button(x.label,linked.inputIds.has(id),()=>{
    state.selection={kind:"input",id};state.pendingFocus=["clauseInput",id];onInputSelect(x);
    if(x.owner_id!==selectedId||x.entity_kind!==selectedKind)onSelect(x.owner_id,x.entity_kind);else redraw();
  });
  b.dataset.clauseInput=id;b.dataset.clauseInputField=x.field;
  mark(b,linked.inputIds.has(id));
  const val=node("span",fmt(x.value)+" "+x.unit);val.title=String(x.value)+" "+x.unit;row.append(b,val,node("small",x.source_class+(x.case_id?" · "+x.case_id:"")));
  if(x.source_ref) row.title=x.source_ref;
  ip.append(row);
 }
 const rp=node("section");rp.className="clause-results";rp.append(node("h5","Clause results"));
 const table=node("table");table.className="wb-data-table";const head=table.createTHead().insertRow(),body=table.createTBody();for(const h of [selectedKind==="supports"?"Support / case":selectedKind==="members"?"Member / case":"Entity / case","Clause","UR","Status"]){const th=node("th",h);th.scope="col";head.append(th);}
 for(const r of rows.slice(0,state.limit)){
  const tr=node("tr");tr.dataset.clauseReceipt=r.receipt_id;tr.dataset.clauseCheck=r.check_id;tr.dataset.clauseCase=r.combo_id;mark(tr,linked.receiptIds.has(r.receipt_id));
  const td=node("td");const b=button(r.entity_id+" · "+r.combo_id,linked.receiptIds.has(r.receipt_id),()=>{
   state.selection={kind:"receipt",id:r.receipt_id};state.pendingFocus=["clauseReceiptSelect",r.receipt_id];
   onSelection(r.input_ids.map(id=>index.inputs.get(id)),identity);
   if(r.entity_id!==selectedId||r.entity_kind!==selectedKind)onSelect(r.entity_id,r.entity_kind);else redraw();
  });b.dataset.clauseReceiptSelect=r.receipt_id;b.setAttribute("aria-label",r.entity_id+" "+r.combo_id+" "+(r.clause??r.mechanism_id));td.append(b);tr.append(td,cell(r.clause??"Unmapped"),cell(r.diagnostic_utilization!=null?"DIAG "+fmt(r.diagnostic_utilization):(r.ratio_kind==="SAMPLED_LOWER_BOUND"?"≥ ":"")+fmt(r.utilization)),cell(r.status));body.append(tr);
 }
 rp.append(table);
 if(rows.length>state.limit)rp.append(button("Show more ("+(rows.length-state.limit)+")",false,()=>{state.limit+=60;redraw();}));
 grid.append(ip,rp);host.append(grid);
 const trace=node("section");trace.className="clause-trace";trace.append(node("h5","Selected calculation"));
 if(chosen){
  trace.dataset.clauseTrace=chosen.receipt_id;trace.append(node("p",chosen.entity_id+" · "+chosen.combo_id+" · "+(chosen.clause??chosen.mechanism_id)+" · "+chosen.status+" · "+chosen.validation));
  if(chosen.station)trace.append(node("p",(chosen.station.kind==="NATIVE_EXACT_EXTREMUM"?"Actual exact native extremum ":"Actual sampled station ")+chosen.station.x_m+" m ("+chosen.station.side+")"));
  if(chosen.reason)trace.append(node("p",chosen.reason));
  if(chosen.diagnostic_utilization!=null)trace.append(node("p",(chosen.demand_integrity?.status==="FAIL"?"UNBALANCED NATIVE DEMAND":"UNVERIFIED NATIVE DEMAND")+" — diagnostic UR "+fmt(chosen.diagnostic_utilization)+"; assessed ratio unavailable."));
  if(["US.WCOMP","US.WCOMP16"].includes(chosen.check_id)&&chosen.source?.classification){
   const w=node("section");w.dataset.wCompressionSummary="true";w.append(node("h5",chosen.check_id==="US.WCOMP16"?"AISC 360-16 · nonslender W axial buckling":"W-section classification and axial buckling"));
   const table=node("table"),body=table.createTBody();
   const head=table.createTHead().insertRow();for(const title of ["Element / action","Width / thickness","Class"])head.append(node("th",title));
   for(const [k,v] of Object.entries(chosen.source.classification)){const row=body.insertRow();row.append(cell(k.replaceAll("_"," ")),cell(fmt(v.ratio)),cell(v.class));}
   const modes=node("table"),mb=modes.createTBody(),mh=modes.createTHead().insertRow();for(const title of (chosen.check_id==="US.WCOMP16"?["Mode","Gross area (mm²)","LRFD (kN)","Axial UR"]:["Mode","Effective area (mm²)","LRFD (kN)","ASD (kN), isolated"]))mh.append(node("th",title));
   for(const [k,v] of Object.entries(chosen.source.compression_modes??{})){const row=mb.insertRow();row.append(cell(k+(k===chosen.source.governing_mode?" · governing":"")),cell(fmt(v.effective_area_mm2)),cell(fmt(v.lrfd_kn)),cell(chosen.check_id==="US.WCOMP16"?fmt(v.ur)+(v.ur>1?" · FAIL":" · below unity"):fmt(v.asd_kn)));}
   w.append(table,modes,node("p","Axial UR "+fmt(chosen.utilization)+(chosen.check_id==="US.WCOMP16"?" · "+chosen.status:" · Pure axial H1 illustration "+fmt(chosen.source.pure_axial_h1_ratio)+" (not governing UR).")),
            node("p","Material: "+chosen.source.material_status+" · code G "+fmt(chosen.source.code_calculation_g_mpa)+" MPa; analysis G "+fmt(chosen.source.analysis_g_mpa)+" MPa. No whole-member design approval."));
   if(chosen.check_id==="US.WCOMP16")w.append(node("p","Physical length "+fmt(chosen.source.physical_length_mm)+" mm; declared effective lengths X / Y / Z "+Object.values(chosen.source.declared_effective_lengths_mm??{}).map(fmt).join(" / ")+" mm. They do not create physical braces. Separate frame stability remains authoritative."));trace.append(w);
  }
  for(const s of chosen.steps??[]){
   const div=node("div");div.className="clause-trace-step";div.dataset.clauseStep=s.id;mark(div,s.input_ids.some(id=>linked.inputIds.has(id)));
   div.append(node("strong",s.label+" = "+fmt(s.value)+" "+s.unit));
   for(const id of s.input_ids){const input=index.inputs.get(id);const b=button(input.label+" "+fmt(input.value),linked.inputIds.has(id),()=>{state.selection={kind:"input",id};state.pendingFocus=["clauseTerm",id];onInputSelect(input);redraw();});b.dataset.clauseTerm=id;b.dataset.clauseInputField=input.field;div.append(b);}
   trace.append(div);
  }
  const groups=(registry.benchmark_groups??[]).filter(g=>g.linked_check_ids.includes(chosen.check_id));
  if(groups.length)for(const g of groups){const exact=g.controls.filter(c=>c.linked_check_ids?.includes(chosen.check_id));if(exact.length)trace.append(node("p","Related exact reference cases: "+exact.map(c=>c.case_id).join(", ")));if(g.validation_status==="HISTORICAL_PUBLIC_COMPARISON_NOT_CURRENT_RUN"){trace.append(node("p","Historical benchmark "+g.source+" · "+g.historical_scoped_status+"; not a current-run result."));trace.append(button("Open "+g.controls[0].case_id+" Bentley source comparison",false,()=>onBenchmark(g.group_id)));}else trace.append(button("Open "+g.group_id+" loadable benchmarks",false,()=>onBenchmark(g.group_id)));}
  else trace.append(node("p","No source-linked published benchmark registered for this check yet."));
  const normative=registry.source_intake?.reviewed_formulae?.[chosen.check_id];
  if(normative){const n=node("p","Normative formula: "+normative.clause+" · "+normative.locator+" · "+normative.status+" (not full qualification)");n.dataset.normativeFormula=chosen.check_id;trace.append(n);}
  if(chosen.source?.continuous_enclosure){
   const r=chosen.source.continuous_enclosure,d=node("details");d.open=true;d.dataset.h1Continuous="true";d.append(node("summary","Native continuous "+(chosen.check_id==="US.H3C"?"H3":"H1")+" enclosure · "+r.status));
   if(r.upper_bound_ur!=null)d.append(node("p","Actual concurrent lower bound "+fmt(r.lower_bound_ur)+" · conservative upper bound "+fmt(r.upper_bound_ur)+" · "+r.threshold_status),node("p",r.leaves+" interval leaves · "+r.native_intervals+" native load intervals · physical equilibrium "+r.physical_equilibrium_status+" · "+r.scope));
   else d.append(node("p",r.reason??"No continuous bound established."));trace.append(d);
  }
  if(chosen.source?.anchor_layout){
   const a=chosen.source.anchor_layout,h=a.host_rect,pts=a.anchor_points_xz_m;
   const xy=[h?.xmin_m,h?.xmax_m,h?.zmin_m,h?.zmax_m],valid=xy.every(Number.isFinite)&&xy[1]>xy[0]&&xy[3]>xy[2]&&Array.isArray(pts)&&pts.length===2&&pts.every(p=>p.length===2&&p.every(Number.isFinite))&&Array.isArray(a.support_xz_m)&&a.support_xz_m.length===2&&a.support_xz_m.every(Number.isFinite);
   if(valid){
    const detail=node("details");detail.open=true;detail.dataset.aciGroupGeometry="true";detail.append(node("summary","Declared anchor group and concrete edge (plan)"));
    const g=document.createElementNS("http://www.w3.org/2000/svg","svg");g.setAttribute("viewBox","0 0 440 220");g.setAttribute("aria-label","Actual declared anchor geometry and source terms");g.style.cssText="width:100%;max-width:440px;background:#f8fafc;border:1px solid #cbd5e1";
    const [xmin,xmax,zmin,zmax]=xy,k=Math.min(260/(xmax-xmin),135/(zmax-zmin)),w=(xmax-xmin)*k,hg=(zmax-zmin)*k,xx=(440-w)/2,yy=24+(135-hg)/2;
    const x=v=>xx+(v-xmin)*k,y=v=>yy+(zmax-v)*k;
    const svg=(tag,attrs,t)=>{const e=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const [n,v]of Object.entries(attrs))e.setAttribute(n,String(v));if(t!==undefined)e.textContent=String(t);g.append(e);return e;};
    svg("rect",{x:xx,y:yy,width:w,height:hg,fill:"#e8edf3",stroke:"#667085","stroke-width":1.5});
    const e={"+X":[xx+w,yy,xx+w,yy+hg],"-X":[xx,yy,xx,yy+hg],"+Z":[xx,yy,xx+w,yy],"-Z":[xx,yy+hg,xx+w,yy+hg]}[a.edge_direction];
    if(e)svg("line",{x1:e[0],y1:e[1],x2:e[2],y2:e[3],stroke:"#b42318","stroke-width":4});
    svg("line",{x1:x(pts[0][0]),y1:y(pts[0][1]),x2:x(pts[1][0]),y2:y(pts[1][1]),stroke:"#1768a6","stroke-dasharray":"4 2"});
    pts.forEach((p,i)=>{svg("circle",{cx:x(p[0]),cy:y(p[1]),r:6,fill:"#1768a6",stroke:"white"});svg("text",{x:x(p[0])+9,y:y(p[1])-7,"font-size":11,fill:"#24364b"},"A"+(i+1));});
    svg("circle",{cx:x(a.support_xz_m[0]),cy:y(a.support_xz_m[1]),r:5,fill:"none",stroke:"#d97706","stroke-width":2});
    for(const [i,field,label]of [[0,"ACI.edge_mm","Near edge"],[1,"ACI.spacing_mm","Spacing"],[2,"ACI.side_edge_mm","Remote side"],[3,"ACI.opposite_edge_mm","Opposite edge"]]){
     const id=chosen.input_ids.find(id=>index.inputs.get(id)?.field===field),input=index.inputs.get(id);if(!input)continue;
     const bg=svg("rect",{x:12+(i%2)*212,y:169+Math.floor(i/2)*23,width:203,height:20,rx:3,fill:linked.inputIds.has(id)?"#d6e8fa":"#fff",stroke:"#7d9bb7"});
     const tx=svg("text",{x:18+(i%2)*212,y:183+Math.floor(i/2)*23,fill:"#183250","font-size":12,tabindex:0,role:"button","data-aci-geometry-term":field,"aria-pressed":String(linked.inputIds.has(id))},label+": "+fmt(input.value)+" mm");
     const choose=()=>{state.selection={kind:"input",id};onInputSelect(input);redraw();};tx.addEventListener("click",choose);bg.addEventListener("click",choose);tx.addEventListener("keydown",ev=>{if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();choose();}});
    }
    detail.append(g,node("p","Red: reviewed free edge; orange: actual support resultant point. Click a geometry term to link its calculation."));trace.append(detail);
   }
  }
  if(chosen.check_id==="US.H1B16"&&chosen.source?.paired_method_comparisons){
   const h=node("section");h.dataset.h1b16Summary="true";
   h.append(node("h5","AISC 360-16 H1.B · independent LRFD and ASD source comparison"),node("p","First-order review only. Separate actual source actions; declared Cb=1.0 comparison; actual gradient is diagnostic only. No Chapter C or physical twist restraint qualification."));
   const t=node("table"),header=t.createTHead().insertRow(),body=t.createTBody();
   for(const l of ["Method / actual case","Pc (kN)","Mc major (kN·m)","Mc minor (kN·m)","Signed P / Mmajor / Mminor","Station (m)","Clause","UR / status","Actual gradient Cb (diagnostic)"])header.append(node("th",l));
   for(const [method,r] of Object.entries(chosen.source.paired_method_comparisons)){
    const a=r.resistance,s=r.governing_station,check=s.check,row=body.insertRow();
    row.append(cell(method+" · "+r.case_id),cell(fmt(a.axial.available_kn)),cell(fmt(a.major_available_knm)),cell(fmt(a.minor_available_knm)),cell([s.section.N_compression_kn,s.section.M_major_knm,s.section.M_minor_knm].map(fmt).join(" / ")),cell(fmt(s.x_m)),cell(check.clause),cell(fmt(r.ur)+" · "+r.status),cell(fmt(a.cb_gradient_diagnostic)+" · UR "+fmt(r.gradient_diagnostic_governing_station.gradient_diagnostic.ur)));
   }
   h.append(t);trace.append(h);
  }
  if(chosen.check_id==="US.F2LTB16"&&chosen.source?.unbraced_intervals?.length){
   const d=chosen.source.declared_cb_comparison,section=node("section");section.dataset.f2Comparison="true";
   section.append(node("h5","AISC 360-16 · isolated F2 comparison"),node("p","Actual signed moment-derived Cb governs. Brace positions are declared design stations, not physical supports. ASD resistance in isolation: "+fmt(chosen.source.actual_cb_asd_available_knm)+" kN·m."));
   if(d)section.append(node("p","Declared vendor Cb "+fmt(d.cb)+" · LRFD "+fmt(d.lrfd.available_knm)+" kN·m · isolated ASD "+fmt(d.asd_available_knm)+" kN·m · comparison only, not governing."));
   trace.append(section);
  }
  if(chosen.source?.unbraced_intervals?.length){
   const detail=node("details");detail.open=true;detail.dataset.ltbIntervals="true";detail.append(node("summary","Actual unbraced intervals · "+chosen.source.unbraced_intervals.length));
   const t=node("table");t.className="wb-data-table";const h=t.createTHead().insertRow();for(const label of ["Start–end (m)","Peak x (m)","Cb","Demand (kN·m)","Available (kN·m)","UR","Status","Native signed min/max (kN·m)","Compression flange / brace scope"]){const th=node("th",label);th.scope="col";h.append(th);}
   const b=t.createTBody();for(const r of chosen.source.unbraced_intervals){const row=b.insertRow();row.dataset.ltbGoverning=String(r.governing);row.append(cell(fmt(r.start_m)+"–"+fmt(r.end_m)),cell(fmt(r.peak_x_m)),cell(fmt(r.cb)),cell(fmt(r.demand_knm)),cell(fmt(r.capacity_knm)),cell(fmt(r.ur)),cell(r.status+(r.governing?" · governing":"")),cell(r.native_major_axis? r.native_major_axis+" "+fmt(r.signed_min_knm)+" / "+fmt(r.signed_max_knm):"Not evaluated"),cell((r.compression_flange_sides??[]).join(", ")+(r.brace_side_status==="SOURCE_DECLARED_SIDE_COMPATIBLE"?" · "+r.brace_start_coverage+" → "+r.brace_end_coverage:r.brace_side_status?" · BRACE SIDE NOT EVALUATED":"")));}detail.append(t);trace.append(detail);
  }
  if(chosen.source){const src=node("p",chosen.source.class??"Source");if(chosen.source.url){const a=node("a","Open reference");a.href=chosen.source.url;a.target="_blank";a.rel="noopener noreferrer";src.append(" ",a);}if(chosen.source.reference)src.append(" · "+chosen.source.reference);trace.append(src);}
 }else trace.append(node("p","No assessed result in selected scope."));
 grid.append(trace);
 const catalogue=node("details");catalogue.append(node("summary","Independent source benchmark catalogue"));
 const groups=registry.benchmark_groups??[];
 if(!groups.length)catalogue.append(node("p","No linked published reference catalogue for this profile; no evidence borrowed from another code."));
 else {
  catalogue.append(node("p",groups.filter(g=>g.validation_status==="LOADABLE_REFERENCE_CONTROL_NOT_CURRENT_RUN").reduce((n,g)=>n+g.method_control_count,0)+" loadable method controls; plus historical Bentley source comparisons. Neither represents a current-run validation result."));
  for(const g of groups){const section=node("section");section.append(node("strong",g.group_id+" · "+g.method_control_count+" source controls"),node("p",g.source+" · "+g.scope),node("small","Source dataset SHA-256 "+g.dataset_sha256),node("p",g.controls.map(c=>c.case_id+" ("+c.methods.join("/")+(c.source_class==="SOURCE_GEOMETRY_HAND_CHECK"?"; hand check":"")+")").join(", ")),button(g.validation_status==="HISTORICAL_PUBLIC_COMPARISON_NOT_CURRENT_RUN"?"Open "+g.controls[0].case_id+" Bentley source comparison":"Open "+g.group_id+" benchmark workspace",false,()=>onBenchmark(g.group_id)));catalogue.append(section);}
 }
 host.append(catalogue);
 const sourceIntake=renderSourceIntake(registry,state);if(sourceIntake)host.append(sourceIntake);
 const chapter=registry.chapter_c_review;
 if(chapter){
  const d=node("details");d.open=true;d.dataset.chapterCScope="true";d.append(node("summary","AISC Chapter C source diagnostic · "+chapter.status),node("p",chapter.reason??chapter.scope));
  if(chapter.source)d.append(node("p",chapter.source));
  if(chapter.notional_check){d.append(node("p","C2.2b notional · "+chapter.notional_check+" · gravity "+fmt(chapter.gravity_kn)+" kN · expected "+fmt(chapter.notional_expected_kn)+" kN · actual "+fmt(chapter.notional_actual_kn)+" kN"),node("p","C2.3 stiffness fraction · "+chapter.stiffness_check+" · "+fmt(chapter.stiffness_factor)+" · "+chapter.analysis_scope));
   const eq=chapter.equilibrium;if(eq)d.append(node("p","Native physical equilibrium · "+eq.status+" · moment residual "+String(eq.moment_norm_knm)+" kN·m"+(eq.moment_tolerance_knm!=null?" / tolerance "+String(eq.moment_tolerance_knm)+" kN·m":"")));
   if(chapter.reference_comparison){const r=chapter.reference_comparison;d.append(node("p","Published drift comparison (not qualification): actual "+fmt(r.actual_drift_mm)+" mm / source "+fmt(r.expected_drift_mm)+" mm · "+fmt(r.error_pct)+"% discrepancy"));}
   const t=node("table");t.className="wb-data-table";const h=t.createTHead().insertRow();for(const l of ["Member","Actual Pr (kN)","Pns (kN)","Pr/Pns","τb","Scoped result"]){const th=node("th",l);th.scope="col";h.append(th);}
   const body=t.createTBody();for(const r of chapter.member_tau??[]){const tr=body.insertRow();tr.append(cell(r.member_id),cell(fmt(r.pr_kn)),cell(r.pns_kn==null?"N/E":fmt(r.pns_kn)),cell(r.ratio==null?"N/E":fmt(r.ratio)),cell(r.tau==null?"N/E":fmt(r.tau)),cell(r.status+" · "+r.reason));}d.append(t);
  }host.append(d);
 }
 const asce=registry.asce_seismic_factor_receipt??registry.asce_basic_factor_receipt;
 if(asce){
  const info=node("details");info.dataset.asceFactorReceipt="true";info.append(node("summary","Project ASCE LRFD factor receipt · "+asce.status),node("p",asce.scope??asce.reason??"Basic scope only; no code qualification."));
  if(["EXACT_BASIC_LRFD_FACTOR_REPLAY","EXACT_ORDINARY_SEISMIC_FACTOR_REPLAY"].includes(asce.status)){const tbl=node("table");tbl.className="wb-data-table";const head=tbl.createTHead().insertRow();for(const h of ["Load combination","Source variants","Actual applied factors"]){const th=node("th",h);th.scope="col";head.append(th);}
   const body=tbl.createTBody();for(const r of asce.rows??[]){const tr=body.insertRow();tr.append(cell(r.case_id),cell([...new Set(r.origins.map(x=>x.clause))].join(", ")),cell(Object.entries(r.factors).map(([k,v])=>k+" × "+v).join(", ")));}info.append(tbl,node("small",asce.source_locator+" · "+asce.factors_sha256));for(const w of asce.warnings??[])info.append(node("p",w));}
  if(asce.directional_status==="EXACT_SOURCE_BOUND_ORTHOGONAL_FACTOR_REPLAY")renderR23CaseLinks(info,asce,asceResult,state);
  host.append(info);
 }

 const coverage=node("details");const obligations=(registry.scope_obligations??[]).filter(o=>!selectedId||o.entity_kind===selectedKind&&o.entity_id===selectedId||o.entity_kind==="project");
 const scopeCount=obligations.reduce((n,o)=>n+(o.mechanism_ids?.length??0),0);
 coverage.append(node("summary","Other code obligations ("+scopeCount+" unresolved in selection)"));
 coverage.append(node("p","Unknown applicability and unimplemented mappings are not passes. Existing component screening is separate."));
 const ot=node("table");const oh=ot.createTHead().insertRow();for(const h of ["Entity","Mechanism","Clause state","Existing screen","Reported screen UR","Source / required inputs"]){const x=node("th",h);x.scope="col";oh.append(x);}
 const ob=ot.createTBody();
 let shown=0;for(const o of obligations){for(const mechanism of o.mechanism_ids??[]){if(shown>=100)break;const tr=ob.insertRow();tr.append(cell(o.entity_id),cell(mechanism),cell(o.status),cell(o.existing_screen?.status??"NOT_REPORTED"),cell(fmt(o.existing_screen?.reported_gov_ur)+(o.existing_screen?.reported_gov_combo?" · "+o.existing_screen.reported_gov_combo:"")));const req=registry.source_intake?.obligation_requirements?.[mechanism];const td=cell(req?req.standard+" · "+req.clause_locator+" · "+req.validation:"Unmapped");if(req){td.append(node("p",req.required_inputs));const open=req.source_ids.filter(id=>registry.source_intake.sources.some(s=>s.source_id===id&&(s.custody==="MISSING_SOURCE"||s.custody==="PROJECT_INPUT_REQUIRED")));if(open.length)td.append(node("small","Open: "+open.join(", ")));}tr.append(td);shown++;}if(shown>=100)break;}
 coverage.append(ot);
 if(scopeCount>100)coverage.append(node("p","First 100 shown; full obligations retained in analysis JSON."));
 host.append(coverage);
 if(restore){
  const [attr,id]=restore;
  const target=Array.from(host.querySelectorAll("button")).find(b=>b.dataset[attr]===id);
  state.pendingFocus=null;
  if(target)target.focus({preventScroll:true});
 }
}
