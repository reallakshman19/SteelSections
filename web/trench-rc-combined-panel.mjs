// ACI tension-controlled directional N-M review; independent of pure flexure.
// No default rebar, material or code factors. Explicit source-bound layers.
const BASIS="ACI_318M_19_TC_DIRECTIONAL_PM",MATERIAL="NORMAL_WEIGHT_GRADE420_DEFORMED";
const fld=(n)=>Number.isFinite(n)?Number(n.toPrecision(7)).toString():"—";
const directions=["x","y"],faces=["positive","negative"];
export const COMBINED_RC_BENCHMARK=Object.freeze({
 design_basis:BASIS,material_basis:MATERIAL,fc_mpa:35,fy_mpa:420,Es_mpa:200000,
 reference:"Synthetic Grade 420, actual layer centroids and ACI 318M-19 directional section witness; not construction or project code compliance.",
 reinforcement:{
  x:{positive:{dia_mm:20,spacing_mm:200,centroid_depth_mm:45},negative:{dia_mm:16,spacing_mm:150,centroid_depth_mm:40}},
  y:{positive:{dia_mm:16,spacing_mm:150,centroid_depth_mm:70},negative:{dia_mm:12,spacing_mm:150,centroid_depth_mm:60}}
 }});
export function mountTrenchCombinedRCInput(host,{onChange=()=>{}}={}){
 const doc=host.ownerDocument,el=(tag,text)=>{const x=doc.createElement(tag);if(text!==undefined)x.textContent=text;return x;};
 const box=el("details"),form=el("div");box.dataset.trenchRcCombined="true";form.className="wb-entity-fields";
 const enabled=el("input");enabled.type="checkbox";enabled.setAttribute("aria-label","Enable ACI directional P-M screen");
 const lab=el("label","Enable explicit ACI directional P-M screen");lab.append(enabled);
 box.append(el("summary","Optional ACI axial + flexure (explicit four reinforcement layers)"),lab,
  el("p","One-metre directional sections at exact concurrent shell Gauss samples. Depth = actual bar centroid measured from its stated local +z/-z face. Local x is longitudinal; y is vertical on walls and crosswise on slab. +z is slab top, left wall outside and right wall inside. Same explicit layout on all panels. Separate from the pure-flexure screen. Only complete tension-controlled intervals; no twist, in-plane cross shear, transverse shear or full wall/slab approval."),form);
 host.append(box);
 const controls={},layerControls={x:{},y:{}};
 const field=(parent,group,k,label,choices=null)=>{
  const w=el("label",label),n=el(choices?"select":"input");
  if(choices)n.append(new Option("Select explicitly",""),...choices.map(v=>new Option(v,v)));else{n.type=k==="reference"?"text":"number";n.step="any";}
  n.setAttribute("aria-label",label);w.append(n);parent.append(w);group[k]=n;n.addEventListener("input",onChange);
 };
 field(form,controls,"design_basis","PM section basis",[BASIS]);field(form,controls,"material_basis","PM material basis",[MATERIAL]);
 field(form,controls,"fc_mpa","PM concrete f'c (MPa)");field(form,controls,"fy_mpa","PM reinforcement fy (MPa)");field(form,controls,"Es_mpa","PM reinforcement Es (MPa)");field(form,controls,"reference","PM material and reinforcement reference");
 for(const axis of directions)for(const face of faces){
  const sub=el("div");sub.className="wb-entity-fields";const sign=face==="positive"?"+z":"-z";form.append(el("strong",axis.toUpperCase()+" direction / "+sign+" face"),sub);
  const group=layerControls[axis][face]={};
  field(sub,group,"dia_mm",`PM ${axis} ${sign} bar diameter (mm)`);
  field(sub,group,"spacing_mm",`PM ${axis} ${sign} bar spacing (mm)`);
  field(sub,group,"centroid_depth_mm",`PM ${axis} ${sign} centroid depth (mm)`);
 }
 enabled.addEventListener("input",onChange);
 const val=n=>n.type==="number"?(n.value.trim()===""?null:n.valueAsNumber):n.value;
 const readGroup=g=>Object.fromEntries(Object.entries(g).map(([k,n])=>[k,val(n)]));
 const applyGroup=(g,o)=>{for(const [k,n] of Object.entries(g))n.value=o?.[k]==null?"":String(o[k]);};
 return {read(){if(!enabled.checked)return null;return {...readGroup(controls),reinforcement:Object.fromEntries(directions.map(a=>[a,Object.fromEntries(faces.map(f=>[f,readGroup(layerControls[a][f])]))]))};},
  apply(o){enabled.checked=!!o;box.open=enabled.checked;applyGroup(controls,o);for(const a of directions)for(const f of faces)applyGroup(layerControls[a][f],o?.reinforcement?.[a]?.[f]);}};
}
export function appendTrenchCombinedRCResults(host,regions){
 const doc=host.ownerDocument,el=(tag,text)=>{const x=doc.createElement(tag);if(text!==undefined)x.textContent=String(text);return x;};
 const rows=Object.entries(regions).filter(([,r])=>r.combined_rc);
 if(!rows.length)return;
 const title=el("h4","ACI directional P-M section review");
 host.append(title,el("p","Concurrent N/M only; never overall design PASS. Held samples are not replaced with extrema, assumed zero actions or pure-flexure capacity."));
 const table=el("table");table.className="wb-joint-geometry-grid";const h=table.createTHead().insertRow();
 for(const v of ["Region","Directional P-M section screen"])h.append(el("th",v));
 const body=table.createTBody();
 for(const [zone,r] of rows){const c=r.combined_rc,tr=body.insertRow();tr.insertCell().textContent=zone;const td=tr.insertCell(),label=c.status==="REVIEW_DIRECTIONAL_P_M_ONLY"?"REVIEW · P-M only":c.status.startsWith("FAIL")?"FAIL · bounded screen":"HELD · incomplete TC";td.append(el("strong",label),el("div",`Max numeric ratio ${fld(c.max_individual_PM_ratio)}`),el("small",`${c.reviewed_samples} reviewed / ${c.held_samples} held / ${c.failed_samples} failed samples`));}
 const wrap=el("div");wrap.className="wb-study-scroll";wrap.append(table);host.append(wrap);
 const detail=el("details");detail.append(el("summary","Exact governing Gauss actions, face-layer P-M intervals and source"));
 for(const [zone,r] of rows){
  const c=r.combined_rc,sec=c.section,g=c.governing_numeric_sample;detail.append(el("h5",zone),el("p",`${sec.source.edition} PDF pages ${sec.source.pdf_pages.join(", ")}; ${sec.source.clauses.join("; ")}`),
   el("p",`Concrete fc ${fld(sec.fc_mpa)} MPa, beta1 ${fld(sec.beta)}, phi ${fld(sec.phi)}; ${sec.reference}`));
  for(const a of directions)for(const face of faces){const l=sec.layers[a][face];detail.append(el("p",`${a} ${face} face: dia ${fld(l.dia_mm)}, spacing ${fld(l.spacing_mm)}, centroid depth ${fld(l.centroid_depth_mm)} mm; As ${fld(l.As_mm2_per_m)} mm²/m`));}
  if(c.first_failure_sample_id)detail.append(el("p","First failed sample: "+JSON.stringify(c.first_failure_sample_id)));
  if(c.first_held_sample_id)detail.append(el("p","First held sample: "+JSON.stringify(c.first_held_sample_id)));
  if(!g){detail.append(el("p","No complete numeric directional interval; see held sample records."));continue;}
  const n=g.concurrent_native;detail.append(el("p",`Gauss ${g.sample_id.quad} at (${g.sample_id.xyz_m.map(fld).join(", ")}) m`),el("p",`Concurrent native N x/y/xy ${n.membrane_tension_positive_kn_per_m.map(fld).join(" / ")} kN/m; M x/y/xy ${n.moments_knm_per_m.map(fld).join(" / ")} kNm/m; Q x/y ${n.shear_kn_per_m.map(fld).join(" / ")} kN/m`));
  for(const [a,v] of Object.entries(g.directions)){detail.append(el("p",`${a}: Pu (compression+) ${fld(v.Pu_compression_positive_kn_per_m)} kN/m; M ${fld(v.M_native_knm_per_m)} kNm/m; interval ${v.interval_knm_per_m?v.interval_knm_per_m.map(fld).join(" … "):"held"}; ${v.status}`));}
 }
 host.append(detail);
}
