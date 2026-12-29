import {isAiscReference} from "./aisc-benchmark-sections.mjs";
// View the same parsed, solver-selectable section identities as the Workbench;
// never interpret research overlays, infer dimensions, or change project grades.
import {readCataloguePart} from "./db-catalog.mjs";
import {readPublishedSupplement,readPublishedSupplementR02,publishedRevision} from "./published-supplement.mjs";

const europeanReference = row => row.name?.startsWith("STAAD European ");
export const catalogueRows = rows => rows.filter(r => r && ((!r.custom && !r.case_custom)||europeanReference(r)))
  .sort((a,b)=>a.section_type.localeCompare(b.section_type)||a.name.localeCompare(b.name,"en",{numeric:true}));

const el=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);return n};
const fmt=(v,scale=1)=>typeof v==="number"&&Number.isFinite(v)?String(Number((v*scale).toPrecision(6))):"—";
export const catalogueLabel=r=>isAiscReference(r.name)?r.nominal_designation+" · AISC v16 (elastic only)":r.published_supplement?r.nominal_designation+" · "+r.source+" [Published "+publishedRevision(r.name)+(r.elastic_reference_only?" · elastic only":"")+"]":r.name;
export const catalogueCells=r=>[
  r.elastic_reference_only?r.section_type+" carrier":r.section_type,fmt(r.mass_kg_m),fmt(r.D,1000),fmt(r.B,1000),fmt(r.t,1000),fmt(r.T,1000),
  fmt(r.A,1e4),fmt(r.Ixx,1e8),fmt(r.Iyy,1e8),fmt(r.J,1e8),
  europeanReference(r)?"European reference · "+r.source_line:isAiscReference(r.name)?"Project AISC v16 · ELASTIC ONLY":r.published_supplement?"Published "+publishedRevision(r.name)+" · "+r.source+(r.elastic_reference_only?" · ELASTIC ONLY":""):"Existing · "+r.source
];

export function catalogueEligibility(r){
  if(europeanReference(r))return "European source geometry and elastic shear areas for EC3 screening";
  return r.elastic_reference_only?"Workbench elastic reference only — no steel resistance, connection or Single Support qualification":r.published_supplement?"Published source-bound geometry — subject to existing solver scope":"Locked catalogue — subject to existing solver scope";
}
export function filterCatalogue(rows,query,family,eligibility=""){

  const q=String(query).trim().toLowerCase();
  return catalogueRows(rows).filter(r=>(!family||r.section_type===family)&&(!eligibility||(eligibility==="locked"?!r.published_supplement&&!isAiscReference(r.name)&&!europeanReference(r):eligibility==="elastic"?r.elastic_reference_only:europeanReference(r)||!!r.published_supplement&&!r.elastic_reference_only))&&(!q||[r.name,r.nominal_designation,r.section_type,r.source,r.source_line,r.grade_scope].some(v=>String(v??"").toLowerCase().includes(q))));
}

export async function loadBuiltInCatalogue(onRows,fetcher=fetch){
  const base=await readCataloguePart("sections",fetcher);
  onRows(base,"Loaded "+base.length+" existing sections; checking published additions…");
  try{
    const supplemental=await readPublishedSupplement(base,fetcher);
    const verified=[...base,...supplemental];
    onRows(verified,base.length+" existing + "+supplemental.length+" published sections loaded from repository.");
    try{
      const additions=await readPublishedSupplementR02(verified,fetcher);
      onRows([...verified,...additions],base.length+" existing + "+(supplemental.length+additions.length)+" published sections; HEA/UPN elastic references are Workbench-only.");
    }catch(e){onRows(verified,"R02 additions unavailable: "+e.message+". Existing and R01 retained.");}
  }catch(e){
    onRows(base,"Published additions unavailable: "+e.message+". Existing catalogue retained.");
  }
}

export function mountSectionCatalogue(host,{actions=[],getTarget=()=>"",onUse=()=>{}}={}){
  host.innerHTML=`<div class="catalogue-controls"><label>Section family <select data-cat="family"><option value="">All families</option></select></label>
    <label>Search sections <input data-cat="search" type="search" placeholder="Size, family or source"></label>
    <label>Source / eligibility <select data-cat="eligibility"><option value="">All identities</option><option value="locked">Locked catalogue</option><option value="published">Published geometry</option><option value="elastic">Workbench elastic only</option></select></label></div>
    <p data-cat="state" role="status" class="muted">Loading repository catalogue…</p>
    <p data-cat="count" aria-live="polite"></p>
    <div class="catalogue-scroll"><table class="section-catalogue-table"><thead><tr><th>Section</th><th>Family</th><th>kg/m</th><th>D (mm)</th><th>B (mm)</th><th>t (mm)</th><th>T (mm)</th><th>A (cm²)</th><th>Ixx (cm⁴)</th><th>Iyy (cm⁴)</th><th>J (cm⁴)</th><th>Source / eligibility</th></tr></thead><tbody data-cat="body"></tbody></table></div>
    <p data-cat="detail" class="muted">Select a section to inspect its identity and source. Blank = not supplied/applicable, not zero.</p>
    <div data-cat="actions" class="actions"></div>
    <div class="actions"><button type="button" data-cat="compare-add" class="secondary" disabled>Add selected to comparison</button><button type="button" data-cat="compare-clear" class="secondary">Clear comparison</button></div>
    <div data-cat="comparison" class="catalogue-scroll" aria-label="Section comparison"></div><p data-cat="feedback" role="status"></p>`;
  const q=k=>host.querySelector(`[data-cat="${k}"]`);
  let rows=[],selected=null,compared=[];
  const buttons=actions.map(a=>{
    const b=el("button",a.label);b.type="button";b.disabled=true;
    b.onclick=()=>{try{
      const record=rows.find(r=>r.name===selected);
      if(!record)throw Error("Select an available repository section.");
      const msg=onUse(a.id,record);
      q("feedback").textContent=msg||"Section selected.";
    }catch(e){q("feedback").textContent=e.message||String(e);}};
    q("actions").append(b);return [a,b];
  });
  function updateTarget(){
    const record=rows.find(r=>r.name===selected);
    for(const [a,b] of buttons){
      b.disabled=!record||(a.id==="member"&&!getTarget());
      if(a.id==="member")b.textContent=getTarget()?"Apply section to "+getTarget():a.label;
    }
  }
  function detail(){
    const r=rows.find(r=>r.name===selected);
    q("detail").textContent=r?
      [catalogueLabel(r),r.published_supplement?"Source-bound published geometry; project grade unchanged.":"Existing catalogue geometry; project grade unchanged.",catalogueEligibility(r),r.source,r.source_line,r.product_standard,r.forming_process,r.axis_convention,r.grade_scope,r.root_radius_source].filter(Boolean).join(" · ")
      :"Select a section to inspect its identity and source. Blank = not supplied/applicable, not zero.";
    updateTarget();
    q("compare-add").disabled=!r||compared.includes(r.name)||compared.length>=3;
  }
  function comparison(){
    const target=q("comparison"),records=compared.map(name=>rows.find(r=>r.name===name)).filter(Boolean);
    target.replaceChildren();
    if(!records.length){target.append(el("p","Compare up to three exact repository sections without changing the model."));return;}
    const table=el("table");table.className="section-catalogue-table";
    const head=table.createTHead().insertRow();head.append(el("th","Property"));
    for(const r of records){const th=el("th",catalogueLabel(r));const b=el("button","Remove");b.type="button";b.setAttribute("aria-label","Remove "+catalogueLabel(r)+" from comparison");b.onclick=()=>{compared=compared.filter(n=>n!==r.name);comparison();detail();};th.append(el("br"),b);head.append(th);}
    const labels=["Analysis family / carrier","kg/m","D (mm)","B (mm)","t (mm)","T (mm)","A (cm²)","Ixx (cm⁴)","Iyy (cm⁴)","J (cm⁴)","Source"];
    const body=table.createTBody();for(const [i,label] of labels.entries()){const tr=body.insertRow();tr.append(el("th",label));for(const r of records)tr.append(el("td",catalogueCells(r)[i]));}
    for(const [label,get] of [["Exact identity",r=>r.name],["Eligibility",catalogueEligibility],["Source locator",r=>r.source_line??"—"],["Product standard",r=>r.product_standard??"—"],["Grade scope",r=>r.grade_scope??"—"]]){const tr=body.insertRow();tr.append(el("th",label));for(const r of records)tr.append(el("td",get(r)));}
    target.append(table);
  }
  q("compare-add").onclick=()=>{if(selected&&!compared.includes(selected)&&compared.length<3){compared.push(selected);comparison();detail();}};
  q("compare-clear").onclick=()=>{compared=[];comparison();detail();};
  comparison();
  function render(){
    const filtered=filterCatalogue(rows,q("search").value,q("family").value,q("eligibility").value);
    if(!filtered.some(r=>r.name===selected)) selected=null;
    q("count").textContent=filtered.length+" of "+rows.length+" sections ("+rows.filter(r=>!r.published_supplement&&!isAiscReference(r.name)).length+" existing, "+rows.filter(r=>r.published_supplement).length+" published"+(rows.some(r=>isAiscReference(r.name)?true:false)?", "+rows.filter(r=>isAiscReference(r.name)).length+" project AISC":"")+")";
    const body=q("body");body.replaceChildren();
    for(const r of filtered){
      const tr=el("tr"),first=el("td"),b=el("button",catalogueLabel(r));b.type="button";
      b.setAttribute("aria-pressed",String(r.name===selected));
      b.onclick=()=>{selected=r.name;for(const button of body.querySelectorAll("button"))button.setAttribute("aria-pressed",String(button===b));detail();};
      first.append(b);tr.append(first);
      for(const value of catalogueCells(r))tr.append(el("td",value));
      body.append(tr);
    }
    detail();
  }
  function setRows(next,status){
    rows=catalogueRows(next);compared=compared.filter(n=>rows.some(r=>r.name===n));comparison();
    if(!rows.some(r=>r.name===selected))selected=null;
    const f=q("family"),prior=f.value,families=[...new Set(rows.map(r=>r.section_type))];
    f.replaceChildren(new Option("All families",""),...families.map(s=>new Option(s,s)));
    f.value=families.includes(prior)?prior:"";
    q("state").textContent=status||"Loaded from repository; selection does not change project material grade.";
    q("feedback").textContent="";
    render();
  }
  q("eligibility").onchange=render;q("family").onchange=render;q("search").oninput=render;
  return {setRows,updateTarget};
}
