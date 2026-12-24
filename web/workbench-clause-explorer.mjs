// Read-only projection of actual, versioned native clause receipts.
// No UI arithmetic or dependency inference from display labels.
export function clauseSelectionIndex(registry){
 const inputs=new Map(Object.entries(registry?.inputs??{}));
 const receipts=new Map(),consumer=new Map(),byEntity=new Map();
 for(const r of registry?.receipts??[]){
  if(typeof r.receipt_id!=="string"||receipts.has(r.receipt_id))throw Error("Invalid or duplicate clause receipt identity");
  if(!Array.isArray(r.input_ids)||r.input_ids.some(id=>!inputs.has(id)))throw Error("Unresolved clause input reference");
  receipts.set(r.receipt_id,r);
  for(const id of r.input_ids){const list=consumer.get(id)??[];list.push(r.receipt_id);consumer.set(id,list);}
  const members=byEntity.get(r.entity_id)??[];members.push(r.receipt_id);byEntity.set(r.entity_id,members);
 }
 return {inputs,receipts,consumer,byEntity};
}
export function clauseSelection(index,selection){
 const inputIds=new Set(),receiptIds=new Set(),entities=new Set();
 if(selection?.kind==="input"&&index.inputs.has(selection.id)){
  inputIds.add(selection.id);
  for(const rid of index.consumer.get(selection.id)??[]){receiptIds.add(rid);entities.add(index.receipts.get(rid).entity_id);}
 }else if(selection?.kind==="receipt"&&index.receipts.has(selection.id)){
  const r=index.receipts.get(selection.id);receiptIds.add(selection.id);entities.add(r.entity_id);
  for(const id of r.input_ids)inputIds.add(id);
 }
 return {inputIds,receiptIds,entities};
}
function node(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;}
const fmt=v=>v===null||v===undefined?"—":typeof v==="number"?String(v):String(v);
function button(label,selected,click){
 const b=node("button",label);b.type="button";b.className="secondary clause-ref"+(selected?" clause-linked":"");
 b.setAttribute("aria-pressed",String(!!selected));b.onclick=click;return b;
}
function mark(el,selected){el.classList.toggle("clause-linked",!!selected);el.dataset.clauseLinked=String(!!selected);}
function cell(label){return node("td",label);}
export function renderClauseExplorer(host,{registry,identity,selectedId=null,state={},onSelect=()=>{},onSelection=()=>{},onInputSelect=()=>{}}={}){
 host.replaceChildren(node("h4","Clause calculations and input links"));
 if(!registry||registry.schema!=="steel-sections/clauses/1"||registry.input_sha256!==identity){
  host.append(node("p","No current verified clause register. Solve or load the complete result; stale links withheld."));return;
 }
 if(state.identity!==identity){state.identity=identity;state.selection=null;state.relatedOnly=false;state.includeUnresolved=false;state.limit=60;}
 const index=clauseSelectionIndex(registry);
 if(state.selectedEntity!==selectedId){state.selectedEntity=selectedId;state.limit=60;if(state.selection){
  const id=state.selection.kind==="receipt"?index.receipts.get(state.selection.id)?.entity_id:index.inputs.get(state.selection.id)?.owner_id;
  if(selectedId&&id!==selectedId)state.selection=null;
 }}
 const matches=index.byEntity.get(selectedId);
 let rows=(selectedId?(matches??[]):Array.from(index.receipts.keys())).map(id=>index.receipts.get(id));
 const linked=clauseSelection(index,state.selection);
 onSelection(Array.from(linked.inputIds,id=>index.inputs.get(id)),identity);
 // Preserve unresolved rows in coverage accounting, never present a bounded result as complete.
 const total=rows.length,missing=rows.filter(r=>r.evaluation!=="EVALUATED").length,failed=rows.filter(r=>r.status==="FAIL").length;
 host.append(node("p",registry.profile?.id+" · "+(selectedId||"all members")+" · "+failed+" failure(s), "+missing+"/"+total+" unresolved prototype obligations. "+registry.reason));
 const redraw=()=>renderClauseExplorer(host,{registry,identity,selectedId,state,onSelect,onSelection,onInputSelect});
 const ctl=node("div");ctl.className="wb-tools";
 const related=button("Related only",state.relatedOnly,()=>{state.relatedOnly=!state.relatedOnly;redraw();});
 const gaps=button("Show unresolved",state.includeUnresolved,()=>{state.includeUnresolved=!state.includeUnresolved;redraw();});
 const clear=button("Clear highlights",false,()=>{state.selection=null;state.relatedOnly=false;redraw();});
 ctl.append(related,gaps,clear);host.append(ctl);
 host.onkeydown=e=>{if(e.key==="Escape"){state.selection=null;state.relatedOnly=false;redraw();}};
 if(!state.includeUnresolved)rows=rows.filter(r=>r.evaluation==="EVALUATED"||r.status==="FAIL");
 if(state.relatedOnly&&state.selection)rows=rows.filter(r=>linked.receiptIds.has(r.receipt_id));
 rows.sort((a,b)=>Number(b.status==="FAIL")-Number(a.status==="FAIL")||(b.utilization??-1)-(a.utilization??-1));
 const chosen=state.selection?.kind==="receipt"?index.receipts.get(state.selection.id):rows.find(r=>linked.receiptIds.has(r.receipt_id))??rows[0];
 const inputIds=new Set();
 // Scope input labels to the selected member (or exact visible slice if no member).
 const entityRows=selectedId?(matches??[]).map(id=>index.receipts.get(id)):rows.slice(0,state.limit);
 for(const r of entityRows)for(const id of r.input_ids)inputIds.add(id);
 const grid=node("div");grid.className="clause-workbench-grid";
 const ip=node("section");ip.append(node("h5","Input labels · actual source values"));
 if(!inputIds.size)ip.append(node("p","No verified dependency in this scope."));
 for(const id of inputIds){
  const x=index.inputs.get(id);
  const row=node("div");row.className="clause-input-row";
  const b=button(x.label,linked.inputIds.has(id),()=>{
    state.selection={kind:"input",id};onInputSelect(x);
    if(x.owner_id!==selectedId)onSelect(x.owner_id,"members");else redraw();
  });
  b.dataset.clauseInput=id;b.dataset.clauseInputField=x.field;
  mark(b,linked.inputIds.has(id));
  const val=node("span",fmt(x.value)+" "+x.unit);row.append(b,val,node("small",x.source_class+(x.case_id?" · "+x.case_id:"")));
  if(x.source_ref) row.title=x.source_ref;
  ip.append(row);
 }
 const rp=node("section");rp.className="clause-results";rp.append(node("h5","Clause results"));
 const table=node("table");table.className="wb-data-table";const head=node("tr");for(const h of ["Member / case","Clause","UR","Status"])head.append(node("th",h));table.append(head);
 for(const r of rows.slice(0,state.limit)){
  const tr=node("tr");tr.dataset.clauseReceipt=r.receipt_id;tr.dataset.clauseCheck=r.check_id;tr.dataset.clauseCase=r.combo_id;mark(tr,linked.receiptIds.has(r.receipt_id));
  const td=node("td");const b=button(r.entity_id+" · "+r.combo_id+" · "+(r.clause??r.mechanism_id),linked.receiptIds.has(r.receipt_id),()=>{
   state.selection={kind:"receipt",id:r.receipt_id};
   onSelection(r.input_ids.map(id=>index.inputs.get(id)),identity);
   if(r.entity_id!==selectedId)onSelect(r.entity_id,r.entity_kind);else redraw();
  });b.dataset.clauseReceiptSelect=r.receipt_id;td.append(b);tr.append(td,cell(r.clause??"Unmapped"),cell((r.ratio_kind==="SAMPLED_LOWER_BOUND"?"≥ ":"")+fmt(r.utilization)),cell(r.status));table.append(tr);
 }
 rp.append(table);
 if(rows.length>state.limit)rp.append(button("Show more ("+(rows.length-state.limit)+")",false,()=>{state.limit+=60;redraw();}));
 grid.append(ip,rp);host.append(grid);
 const trace=node("section");trace.className="clause-trace";trace.append(node("h5","Selected calculation"));
 if(chosen){
  trace.dataset.clauseTrace=chosen.receipt_id;trace.append(node("p",chosen.entity_id+" · "+chosen.combo_id+" · "+(chosen.clause??chosen.mechanism_id)+" · "+chosen.status+" · "+chosen.validation));
  if(chosen.station)trace.append(node("p","Actual sampled station "+chosen.station.x_m+" m ("+chosen.station.side+")"));
  if(chosen.reason)trace.append(node("p",chosen.reason));
  for(const s of chosen.steps??[]){
   const div=node("div");div.className="clause-trace-step";div.dataset.clauseStep=s.id;mark(div,s.input_ids.some(id=>linked.inputIds.has(id)));
   div.append(node("strong",s.label+" = "+fmt(s.value)+" "+s.unit));
   for(const id of s.input_ids){const input=index.inputs.get(id);const b=button(input.label+" "+fmt(input.value),linked.inputIds.has(id),()=>{state.selection={kind:"input",id};onInputSelect(input);redraw();});b.dataset.clauseTerm=id;b.dataset.clauseInputField=input.field;div.append(b);}
   trace.append(div);
  }
  if(chosen.source){const src=node("p",chosen.source.class??"Source");if(chosen.source.url){const a=node("a","Open reference");a.href=chosen.source.url;a.target="_blank";a.rel="noopener noreferrer";src.append(" ",a);}if(chosen.source.reference)src.append(" · "+chosen.source.reference);trace.append(src);}
 }else trace.append(node("p","No assessed result in selected scope."));
 host.append(trace);
}
