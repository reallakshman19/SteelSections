// View the same parsed, solver-selectable section identities as the Workbench;
// never interpret research overlays, infer dimensions, or change project grades.
import {readCataloguePart} from "./db-catalog.mjs";
import {readPublishedSupplement,readPublishedSupplementR02,publishedRevision} from "./published-supplement.mjs";

export const catalogueRows = rows => rows.filter(r => r && !r.custom && !r.case_custom)
  .sort((a,b)=>a.section_type.localeCompare(b.section_type)||a.name.localeCompare(b.name,"en",{numeric:true}));

const el=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);return n};
const fmt=(v,scale=1)=>typeof v==="number"&&Number.isFinite(v)?String(Number((v*scale).toPrecision(6))):"—";
export const catalogueLabel=r=>r.published_supplement?r.nominal_designation+" · "+r.source+" [Published "+publishedRevision(r.name)+(r.elastic_reference_only?" · elastic only":"")+"]":r.name;
export const catalogueCells=r=>[
  r.section_type,fmt(r.mass_kg_m),fmt(r.D,1000),fmt(r.B,1000),fmt(r.t,1000),fmt(r.T,1000),
  fmt(r.A,1e4),fmt(r.Ixx,1e8),fmt(r.Iyy,1e8),fmt(r.J,1e8),
  r.published_supplement?"Published "+publishedRevision(r.name)+" · "+r.source+(r.elastic_reference_only?" · ELASTIC ONLY":""):"Existing · "+r.source
];

export function filterCatalogue(rows,query,family){
  const q=String(query).trim().toLowerCase();
  return catalogueRows(rows).filter(r=>(!family||r.section_type===family)&&(!q||[r.name,r.nominal_designation,r.section_type,r.source,r.source_line,r.grade_scope].some(v=>String(v??"").toLowerCase().includes(q))));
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
    <label>Search sections <input data-cat="search" type="search" placeholder="Size, family or source"></label></div>
    <p data-cat="state" role="status" class="muted">Loading repository catalogue…</p>
    <p data-cat="count" aria-live="polite"></p>
    <div class="catalogue-scroll"><table class="section-catalogue-table"><thead><tr><th>Section</th><th>Family</th><th>kg/m</th><th>D (mm)</th><th>B (mm)</th><th>t (mm)</th><th>T (mm)</th><th>A (cm²)</th><th>Ixx (cm⁴)</th><th>Iyy (cm⁴)</th><th>J (cm⁴)</th><th>Source / eligibility</th></tr></thead><tbody data-cat="body"></tbody></table></div>
    <p data-cat="detail" class="muted">Select a section to inspect its identity and source. Blank = not supplied/applicable, not zero.</p>
    <div data-cat="actions" class="actions"></div><p data-cat="feedback" role="status"></p>`;
  const q=k=>host.querySelector(`[data-cat="${k}"]`);
  let rows=[],selected=null;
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
      [catalogueLabel(r),r.published_supplement?"Source-bound published geometry; project grade unchanged.":"Existing catalogue geometry; project grade unchanged.",r.source,r.source_line,r.product_standard,r.forming_process,r.axis_convention,r.grade_scope,r.root_radius_source].filter(Boolean).join(" · ")
      :"Select a section to inspect its identity and source. Blank = not supplied/applicable, not zero.";
    updateTarget();
  }
  function render(){
    const filtered=filterCatalogue(rows,q("search").value,q("family").value);
    if(!filtered.some(r=>r.name===selected)) selected=null;
    q("count").textContent=filtered.length+" of "+rows.length+" sections ("+rows.filter(r=>!r.published_supplement).length+" existing, "+rows.filter(r=>r.published_supplement).length+" published)";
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
    rows=catalogueRows(next);
    if(!rows.some(r=>r.name===selected))selected=null;
    const f=q("family"),prior=f.value,families=[...new Set(rows.map(r=>r.section_type))];
    f.replaceChildren(new Option("All families",""),...families.map(s=>new Option(s,s)));
    f.value=families.includes(prior)?prior:"";
    q("state").textContent=status||"Loaded from repository; selection does not change project material grade.";
    q("feedback").textContent="";
    render();
  }
  q("family").onchange=render;q("search").oninput=render;
  return {setRows,updateTarget};
}
