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
export const WALL_SHEAR_BENCHMARK=Object.freeze({design_basis:"ACI_318M_19_WALL_ONE_WAY_NO_AV",strip_direction:"y",transverse_reinforcement:"NO_DEDICATED_AV_DECLARED",seismic_scope:"NONSEISMIC_DECLARED",axial_tension_basis:"VOLUME_CHANGE_TENSION_INCLUDED_OR_NOT_APPLICABLE",reference:"Synthetic solid wall one-way vertical cut; no dedicated shear reinforcement, nonseismic, no imposed volume changes. Not project shear/detailing approval."});
export function mountTrenchCombinedRCInput(host,{onChange=()=>{}}={}){
 const doc=host.ownerDocument,el=(tag,text)=>{const x=doc.createElement(tag);if(text!==undefined)x.textContent=text;return x;};
 const box=el("details"),form=el("div");box.dataset.trenchRcCombined="true";form.className="wb-entity-fields";
 const enabled=el("input");enabled.type="checkbox";enabled.setAttribute("aria-label","Enable ACI directional P-M screen");
 const lab=el("label","Enable explicit ACI directional P-M screen");lab.append(enabled);
 box.append(el("summary","Optional ACI axial + flexure (explicit four reinforcement layers)"),lab,
  el("p","One-metre directional sections at exact concurrent shell Gauss samples. Depth = actual bar centroid measured from its stated local +z/-z face. Local x is longitudinal; y is vertical on walls and crosswise on slab. +z is slab top, left wall outside and right wall inside. Same explicit layout on all panels. Separate from the pure-flexure screen. Only complete tension-controlled intervals. Optional independent one-way wall shear below; twist, in-plane cross shear and full wall/slab approval held."),form);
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
 const shBox=el("details"),shForm=el("div"),shControls={},shEnabled=el("input");shForm.className="wb-entity-fields";shEnabled.type="checkbox";shEnabled.setAttribute("aria-label","Enable one-way wall concrete shear screen");
 const shLab=el("label","Enable one-way wall concrete shear screen (no dedicated Av)");shLab.append(shEnabled);
 shBox.append(el("summary","Optional ACI out-of-plane one-way wall shear"),shLab,el("p","One explicitly selected wall cut direction only. Actual concurrent Q, N and M; no favorable axial compression credit. Base, twist, other cut, P-M-Q interaction, member/critical-section and detailing qualification held."),shForm);box.append(shBox);
 field(shForm,shControls,"design_basis","Wall shear basis",["ACI_318M_19_WALL_ONE_WAY_NO_AV"]);
 field(shForm,shControls,"strip_direction","Wall one-way strip direction",["x","y"]);
 field(shForm,shControls,"transverse_reinforcement","Wall shear reinforcement declaration",["NO_DEDICATED_AV_DECLARED"]);
 field(shForm,shControls,"seismic_scope","Wall seismic scope",["NONSEISMIC_DECLARED"]);
 field(shForm,shControls,"axial_tension_basis","Wall volume-change axial tension basis",["VOLUME_CHANGE_TENSION_INCLUDED_OR_NOT_APPLICABLE"]);
 field(shForm,shControls,"reference","Wall shear source and applicability reference");
 shEnabled.addEventListener("input",onChange);
 enabled.addEventListener("input",onChange);
 const val=n=>n.type==="number"?(n.value.trim()===""?null:n.valueAsNumber):n.value;
 const readGroup=g=>Object.fromEntries(Object.entries(g).map(([k,n])=>[k,val(n)]));
 const applyGroup=(g,o)=>{for(const [k,n] of Object.entries(g))n.value=o?.[k]==null?"":String(o[k]);};
 return {read(){if(!enabled.checked)return null;return {...readGroup(controls),reinforcement:Object.fromEntries(directions.map(a=>[a,Object.fromEntries(faces.map(f=>[f,readGroup(layerControls[a][f])]))])),...(shEnabled.checked?{wall_shear:readGroup(shControls)}:{})};},
  apply(o){enabled.checked=!!o;box.open=enabled.checked;applyGroup(controls,o);for(const a of directions)for(const f of faces)applyGroup(layerControls[a][f],o?.reinforcement?.[a]?.[f]);shEnabled.checked=!!o?.wall_shear;shBox.open=shEnabled.checked;applyGroup(shControls,o?.wall_shear);}};
}
function appendNativeVector(el,host,g){
 const n=g.concurrent_native,id=g.sample_id;
 host.append(el("p",`Exact Gauss ${id.quad} | region ${id.region} | xi ${fld(id.xi)}, eta ${fld(id.eta)} | XYZ (${id.xyz_m.map(fld).join(", ")}) m`),
  el("p",`Concurrent native N x/y/xy ${n.membrane_tension_positive_kn_per_m.map(fld).join(" / ")} kN/m; M x/y/xy ${n.moments_knm_per_m.map(fld).join(" / ")} kNm/m; Q x/y ${n.shear_kn_per_m.map(fld).join(" / ")} kN/m`));
}
function appendPMWitness(el,host,label,g){
 if(!g)return;
 const card=el("div");card.dataset.rcWitness=label;card.append(el("h5",label),el("p",g.status));appendNativeVector(el,card,g);
 if(!Object.keys(g.directions??{}).length)card.append(el("p","No directional calculation: held at declared action basis."));
 for(const [a,v] of Object.entries(g.directions??{})){
  const nr=v.individual_PM_ratio==null?"No conventional ratio":`Ratio ${fld(v.individual_PM_ratio)} (${v.ratio_basis})`;
  card.append(el("p",`${a}: Pu (compression+) ${fld(v.Pu_compression_positive_kn_per_m)} kN/m; M ${fld(v.M_native_knm_per_m)} kNm/m; interval ${v.interval_knm_per_m?"["+v.interval_knm_per_m.map(fld).join(", ")+"]":"held"} kNm/m; ${nr}; ${v.status}`));
  if(v.outside_interval_by_knm_per_m>0)card.append(el("p",`Outside qualified interval by ${fld(v.outside_interval_by_knm_per_m)} kNm/m.`));
  if(v.status.startsWith("NOT_EVALUATED"))for(const [face,b] of Object.entries(v.branches??{}))card.append(el("p",`${face} compression-face branch: ${b.status}`));
 }
 host.append(card);
}
function appendShearWitness(el,host,label,g){
 if(!g)return;
 const card=el("div");card.dataset.rcShearWitness=label;card.append(el("h5",label),el("p",g.status));appendNativeVector(el,card,g);
 card.append(el("p",`Declared cut ${g.strip_direction}; signed Q ${fld(g.Q_native_signed_kn_per_m)} kN/m; orthogonal Q ${fld(g.Q_orthogonal_signed_kn_per_m)} kN/m held. Tension face ${g.tension_face??"held"}.`));
 if(g.capacity){const c=g.capacity;card.append(el("p",`d ${fld(c.effective_depth_mm)} mm, As ${fld(c.As_tension_mm2_per_m)} mm²/m, rho ${fld(c.rho_w)}, size factor ${fld(c.lambda_size)}, phi ${fld(c.phi)}.`),
  el("p",`Actual Pu (compression+) ${fld(c.Pu_compression_positive_kn_per_m)} kN/m; raw axial term ${fld(c.axial_term_raw_mpa)} MPa; code capped ${fld(c.axial_term_code_capped_mpa)}; screen term ${fld(c.axial_term_screen_mpa)} MPa.`),
  el("p",`Code reference phiVc ${fld(c.phiVc_code_reference_kn_per_m)} kN/m; conservative phiVn screen (Vs=0) ${fld(c.phiVn_screen_kn_per_m)} kN/m; dimension limit ${fld(c.phi_diagonal_dimension_screen_kn_per_m)} kN/m.`));}
 card.append(el("p",g.individual_shear_ratio==null?"No conventional shear ratio":`Numeric shear ratio ${fld(g.individual_shear_ratio)}`),el("p",g.interaction_status));host.append(card);
}
export function appendTrenchCombinedRCResults(host,regions){
 const doc=host.ownerDocument,el=(tag,text)=>{const x=doc.createElement(tag);if(text!==undefined)x.textContent=String(text);return x;};
 const rows=Object.entries(regions).filter(([,r])=>r.combined_rc);if(!rows.length)return;
 host.append(el("h4","ACI directional P-M section review"),el("p","Concurrent N/M only; never overall design PASS. Highest numeric ratio is not a failure/hold witness; exact failed and held Gauss vectors are shown separately."));
 const table=el("table");table.className="wb-joint-geometry-grid";const h=table.createTHead().insertRow();for(const v of ["Region","Directional P-M section screen"])h.append(el("th",v));
 const body=table.createTBody();
 for(const [zone,r] of rows){const c=r.combined_rc,tr=body.insertRow();tr.insertCell().textContent=zone;const td=tr.insertCell(),label=c.status==="REVIEW_DIRECTIONAL_P_M_ONLY"?"REVIEW · P-M only":c.status.startsWith("FAIL")?"FAIL · bounded screen":"HELD · incomplete TC";td.append(el("strong",label),el("div",c.max_individual_PM_ratio==null?"No numeric ratio":`Highest numeric ratio ${fld(c.max_individual_PM_ratio)} (not the verdict)`),el("small",`${c.reviewed_samples} reviewed / ${c.held_samples} held / ${c.failed_samples} failed samples`));if(c.direction_counts)td.append(el("small",`Axes: ${c.direction_counts.reviewed} reviewed / ${c.direction_counts.held} held / ${c.direction_counts.failed} failed`));if(c.failure_witness&&c.failure_witness.max_individual_PM_ratio==null)td.append(el("div","Failed witness has no conventional ratio."));}
 h.cells[0].style.width="65px";table.style.minWidth="0";for(const cell of table.querySelectorAll("th,td")){cell.style.whiteSpace="normal";cell.style.overflowWrap="anywhere";}const wrap=el("div");wrap.style.cssText="max-height:43vh;overflow:auto;margin:8px 0";wrap.append(table);host.append(wrap);
 const detail=el("details");detail.append(el("summary","Exact governing Gauss actions, face-layer P-M intervals and source"));
 for(const [zone,r] of rows){
  const c=r.combined_rc,sec=c.section;const zoneBox=el("details");zoneBox.open=true;zoneBox.dataset.rcWitnessRegion=zone;zoneBox.append(el("summary",zone),el("p",`${sec.source.edition} PDF pages ${sec.source.pdf_pages.join(", ")}; ${sec.source.clauses.join("; ")}`),el("p",`Concrete fc ${fld(sec.fc_mpa)} MPa, beta1 ${fld(sec.beta)}, phi ${fld(sec.phi)}; ${sec.reference}`));
  for(const a of directions)for(const face of faces){const l=sec.layers[a][face];zoneBox.append(el("p",`${a} ${face} face: dia ${fld(l.dia_mm)}, spacing ${fld(l.spacing_mm)}, centroid depth ${fld(l.centroid_depth_mm)} mm; As ${fld(l.As_mm2_per_m)} mm²/m`));}
  appendPMWitness(el,zoneBox,"Failed action witness",c.failure_witness);
  appendPMWitness(el,zoneBox,"Held direction witness",c.held_witness);
  appendPMWitness(el,zoneBox,"Highest numeric ratio witness (not verdict)",c.governing_numeric_sample);
  if(!c.governing_numeric_sample)zoneBox.append(el("p","No numeric directional ratio available; failure/hold disposition retained."));
  detail.append(zoneBox);
 }
 host.append(detail);
 const sr=rows.filter(([,r])=>r.combined_rc.wall_shear);
 if(sr.length){
  host.append(el("h4","ACI out-of-plane one-way wall shear screen"),el("p","Independent local wall strip Q/N/M check, no dedicated Av and no beneficial axial compression credit. Other cut, twist, base and P-M-Q interaction held; no overall shear or RC PASS."));
  const t=el("table");t.className="wb-joint-geometry-grid";const h=t.createTHead().insertRow();h.append(el("th","Region"),el("th","Wall one-way concrete shear"));const b=t.createTBody(),sDetail=el("details");sDetail.append(el("summary","Exact one-way shear witnesses, source and terms"));
  for(const [zone,r] of sr){const s=r.combined_rc.wall_shear,tr=b.insertRow();tr.insertCell().textContent=zone;const td=tr.insertCell();td.append(el("strong",s.status.startsWith("FAIL")?"FAIL · wall Vc screen":s.status.startsWith("NOT_EVALUATED")?"HELD · partial scope":"REVIEW · wall Vc only"),el("div",s.max_numeric_ratio==null?"No numeric shear ratio":`Highest numeric shear ratio ${fld(s.max_numeric_ratio)}`),el("small",`${s.reviewed_samples} reviewed / ${s.held_samples} held / ${s.failed_samples} failed`));
   const z=el("details");z.open=true;z.append(el("summary",zone),el("p",s.declaration.source.edition+" PDF pages "+s.declaration.source.pdf_pages.join(", ")+"; "+s.declaration.source.clauses.join("; ")),el("p",s.declaration.reference));
   appendShearWitness(el,z,"Failed wall shear action witness",s.failure_witness);appendShearWitness(el,z,"Held wall shear action witness",s.held_witness);appendShearWitness(el,z,"Highest numeric wall shear witness",s.numeric_witness);sDetail.append(z);
  }
  h.cells[0].style.width="65px";t.style.minWidth="0";for(const cell of t.querySelectorAll("th,td")){cell.style.whiteSpace="normal";cell.style.overflowWrap="anywhere";}const w=el("div");w.style.cssText="max-height:43vh;overflow:auto;margin:8px 0";w.append(t);host.append(w,sDetail);
 }
}
export function mountTrenchRCWitnessPanel(host,{run}){
 const doc=host.ownerDocument,el=(tag,text)=>{const x=doc.createElement(tag);if(text!==undefined)x.textContent=String(text);return x;};
 const box=el("details");box.dataset.trenchRcWitness="true";box.append(el("summary","Native RC review witness benchmark (not a project model)"),el("p","Actual prescribed-kinematics Quad3D recovery and section calculations reproduce reviewed, failed nonnumeric and held-only actions. No current model/input change, equilibrium or design approval."));
 const btn=el("button","Run native P-M witness benchmark"),save=el("button","Download native witness JSON"),status=el("p"),out=el("div");btn.type=save.type="button";save.disabled=true;status.setAttribute("role","status");status.style.overflowWrap="anywhere";box.append(btn,save,status,out);host.append(box);
 let receipt=null;btn.onclick=async()=>{btn.disabled=true;save.disabled=true;receipt=null;out.replaceChildren();status.textContent="Recovering native element witness…";try{const r=await run(p=>{status.textContent=String(p);});if(r?.schema!=="steel-sections/trench-rc-review-witness/v1")throw Error("Unexpected native witness receipt");receipt=r;status.textContent=r.status;appendTrenchCombinedRCResults(out,r.response.regions);save.disabled=false;}catch(e){status.textContent=String(e.message||e).trim().split(/\r?\n/).at(-1);}finally{btn.disabled=false;}};
 save.onclick=()=>{if(!receipt)return;const a=el("a"),u=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"}));a.href=u;a.download="native-R17-PM-witness.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};
 return {getReceipt:()=>receipt};
}
