import {environmentalBasisState,ENVIRONMENTAL_META_KEY,parsePhysicalMagnitude} from "./environmental-code-profile.mjs";
import {planProjectWind,applyProjectWind,removeProjectWind,environmentalWindIssues,WIND_RECEIPT_KEY} from "./environmental-wind.mjs";
import {mountBandedWind} from "./workbench-banded-wind.mjs";
const el=(tag,text)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;return e;};
function field(parent,key,label,placeholder=""){const l=el("label",label+" "),i=el("input");i.type="text";i.placeholder=placeholder;i.dataset.wind=key;i.setAttribute("aria-label",label);l.append(i);parent.append(l);return i;}
function button(key,label){const b=el("button",label);b.type="button";b.className="secondary";b.dataset.wind=key;return b;}
function checkbox(parent,key,label){const l=el("label");l.className="wb-env-confirm";const i=el("input");i.type="checkbox";i.dataset.wind=key;i.setAttribute("aria-label",label);l.append(i,document.createTextNode(label));parent.append(l);return i;}
export function mountEnvironmentalWind(host,{getModel,getSections,getSelectedMemberIds,onCommit,onStatus,onReviewCombinations,onShowCase,onPreviewProfile,onOpenCases}){
 let base=getModel(),selected=[],preview=null,dirty=false;
 const title=el("h4","Direct steel wind · reviewed side pressure");
 const scope=el("p","Project-approved pressure only. Side wind on steel centreline, no end-face pressure, eccentric aerodynamic torque, pipe inertia or code calculation. Open rolled UB/UC use a reviewed bounding envelope. Composite Gauss member point actions approximate continuous distributed wind; signed force and global moment preserved. Local diagram is discrete.");
 scope.className="muted";
 const state=el("p");state.dataset.wind="state";state.setAttribute("role","status");const source=el("p");source.dataset.wind="source";
 const actions=el("div");actions.className="actions";
 const pick=button("use-canvas","Use selected canvas members"),all=button("all","Use all frame members (review exposed set)"),clear=button("clear-members","Clear chosen set");
 actions.append(pick,all,clear);
 const member=el("select");member.setAttribute("aria-label","Exact wind member");member.dataset.wind="member";
 const add=button("add-member","Add exact member"),remove=button("remove-member","Remove selected member");const pickRow=el("div");pickRow.className="actions";pickRow.append(member,add,remove);
 const chosen=el("p");chosen.dataset.wind="chosen";chosen.style.overflowWrap="anywhere";
 const fields=el("div");fields.className="wb-entity-fields";
 const batch=field(fields,"batch","Wind batch / case ID"),azimuth=field(fields,"azimuth","Azimuth (° +X toward +Z)"),coef=field(fields,"coefficient","Reviewed force coefficient"),exp=field(fields,"exposure","Reviewed pressure multiplier"),shield=field(fields,"shielding","Reviewed shielding multiplier (0–1)"),panels=field(fields,"panels","Gauss panels (1–8, two stations per panel)"),note=field(fields,"review","Review reason / pressure, exposure, coefficient source");
 const overridesLabel=el("label","Optional per-member pressure-zone override (TSV: exact member ID, multiplier, source; one row each)"),overrides=el("textarea");overrides.rows=3;overrides.dataset.wind="zone-overrides";overrides.setAttribute("aria-label","Member pressure-zone overrides");overrides.placeholder="M1\t1.1\tReviewed zone B";overridesLabel.append(overrides);fields.append(overridesLabel);
 const approvals=el("div"),envelope=checkbox(approvals,"envelope","Use reviewed UB/UC bounding envelope (not actual aerodynamic silhouette)."),side=checkbox(approvals,"side","I confirm centreline side-only wind, end-face and aerodynamic torsion excluded.");
 const previewButton=button("preview","Preview signed wind resultants"),apply=button("apply","Apply reviewed wind batch"),reload=button("reload","Discard draft and reload basis"),confirm=checkbox(approvals,"confirm","I reviewed projected areas, force and moment; point-action representation is explicit.");
 const pre=el("pre");pre.dataset.wind="preview-record";pre.className="wb-env-preview";pre.hidden=true;
 const review=button("combinations","Review explicit load combinations"),batches=el("div");batches.dataset.wind="batches";
 const controls=el("div");controls.className="actions";controls.append(previewButton,apply,reload,review);
 const bandedHost=el("div");
 host.replaceChildren(bandedHost,title,scope,source,state,actions,pickRow,chosen,fields,approvals,controls,pre,batches);
 const banded=mountBandedWind(bandedHost,{getModel,getSelectedMemberIds,onCommit,onStatus,onShowCase,onPreviewProfile,onOpenCases});
 function invalidate(){dirty=true;preview=null;pre.hidden=true;confirm.checked=false;apply.disabled=true;state.textContent=base===getModel()?"Draft changed; preview before Apply.":"HOLD: model changed; reload before applying.";}
 function showSelected(){chosen.textContent=selected.length?selected.length+" chosen: "+selected.join(", "):"No members chosen; nothing inferred.";}
 function refreshBatches(){
   const current=getModel(),issues=environmentalWindIssues(current,{requireCombinations:true});batches.replaceChildren(el("h5","Recorded wind batches"));
   const receipts=current.metadata?.[WIND_RECEIPT_KEY]??[];
   if(issues.length)batches.append(el("p",issues.map(i=>i.detail).join("; ")));
   if(!Array.isArray(receipts)||!receipts.length){batches.append(el("p","No applied wind batches."));return;}
   for(const r of receipts){const line=el("div");line.className="actions";line.append(el("span",r.case_name+" · "+(r.members?.length??0)+" member(s)"));const show=button("show-case","Show case arrows");show.onclick=()=>onShowCase?.(r.case_name);const del=button("remove-batch","Remove batch");del.onclick=()=>{try{if(!window.confirm("Remove this generated batch? Review/delete any combination references first."))return;const reason=window.prompt("Reason for reviewed batch removal");if(reason===null)return;onCommit(removeProjectWind(getModel(),r.batch_id,{confirmed:true,reason}),"environmental_wind_remove");onStatus?.("Reviewed wind batch removed.");}catch(e){state.textContent=e.message||String(e);}};line.append(show,del);batches.append(line);}
 }
 function renderSaved(){
   base=getModel();selected=[];dirty=false;preview=null;confirm.checked=false;pre.hidden=true;apply.disabled=true;
   for(const i of [batch,azimuth,coef,exp,shield,panels,note,overrides])i.value="";
   envelope.checked=side.checked=false;
   member.replaceChildren(new Option("Choose exact frame member",""),...(base.members??[]).filter(m=>m.role!=="sleeper").map(m=>new Option(m.id+" · "+m.section,m.id)));
   showSelected();
   const s=environmentalBasisState(base),wind=base.metadata?.[ENVIRONMENTAL_META_KEY]?.wind;
   source.textContent=s.status==="RECORDED_PROJECT_INPUT_ONLY"&&wind?.mode==="APPROVED_INPUT"?("Reviewed project pressure: "+wind.value+" "+wind.unit+" · "+wind.load_level+" · "+wind.source_ref):"HOLD: record a valid project-approved wind pressure above; code intents are not qualified.";
   state.textContent="No generated draft. Select actual exposed steel members; pipe/equipment transfer is separate.";
   refreshBatches();
 }
 host.addEventListener("input",e=>{if(e.target===confirm){apply.disabled=!preview||!confirm.checked||getModel()!==base;return;}if(e.target.dataset.wind)invalidate();});
 host.addEventListener("change",e=>{if(e.target===confirm){apply.disabled=!preview||!confirm.checked||getModel()!==base;return;}if(e.target.dataset.wind)invalidate();});
 pick.onclick=()=>{selected=[...new Set([...selected,...(getSelectedMemberIds?.()??[])])];showSelected();invalidate();};
 all.onclick=()=>{selected=(base.members??[]).filter(m=>m.role!=="sleeper").map(m=>m.id);showSelected();invalidate();};
 clear.onclick=()=>{selected=[];showSelected();invalidate();};
 add.onclick=()=>{if(member.value&&!selected.includes(member.value))selected.push(member.value);showSelected();invalidate();};
 remove.onclick=()=>{selected=selected.filter(x=>x!==member.value);showSelected();invalidate();};
 function getPlan(){
   const sectionRows=(getSections()??[]).filter(r=>!r.custom&&!r.case_custom&&!r.published_supplement&&!r.conflict);
   const n=parsePhysicalMagnitude(panels.value);
   if(selected.length*n*2>10000)throw Error("Batch exceeds the bounded 10,000 point actions; divide the study and avoid summing independent direction cases.");
   const memberExposureOverrides=Object.create(null);for(const line of overrides.value.split(/\r?\n/).filter(x=>x.trim())){const cells=line.split("\t").map(x=>x.trim());if(cells.length!==3||!cells[0]||!cells[2]||Object.hasOwn(memberExposureOverrides,cells[0]))throw Error("Enter distinct member ID, explicit multiplier and source separated by tabs.");memberExposureOverrides[cells[0]]={multiplier:parsePhysicalMagnitude(cells[1]),source_ref:cells[2]};}
   return planProjectWind(base,{memberExposureOverrides,batchId:batch.value.trim(),memberIds:selected,sectionRows,azimuthDeg:parsePhysicalMagnitude(azimuth.value),forceCoefficient:parsePhysicalMagnitude(coef.value),exposureMultiplier:parsePhysicalMagnitude(exp.value),shieldingMultiplier:parsePhysicalMagnitude(shield.value),panelCount:n,openEnvelopeReviewed:envelope.checked,sideOnlyConfirmed:side.checked,reviewNote:note.value});
 }
 previewButton.onclick=()=>{try{if(base!==getModel())throw Error("Stale model; reload draft.");preview=getPlan();confirm.checked=false;apply.disabled=true;pre.hidden=false;
  pre.textContent=JSON.stringify({case:preview.case_name,projected_members:preview.members.map(m=>({id:m.snapshot.id,method:m.method,area_m2:m.projected_area_m2,exposure_multiplier:m.applied_exposure_multiplier,exposure_source:m.exposure_source,force_kN:m.total_force_kN,moment_origin_kNm:m.total_moment_origin_kNm,stations:m.load_ids.length})),total_force_kN:preview.total_force_kN,total_moment_origin_kNm:preview.total_moment_origin_kNm,point_actions:preview.generated_rows.length,scope:preview.analysis_scope},null,2);
  state.textContent="Preview only; no new loads yet. Review signed resultants, side-only approximation and point stations.";
 }catch(e){preview=null;apply.disabled=true;pre.hidden=true;state.textContent="HOLD: "+e.message;}};
 apply.onclick=()=>{try{if(!preview||!confirm.checked||base!==getModel()||JSON.stringify(getPlan())!==JSON.stringify(preview))throw Error("Stale or unreviewed wind preview.");const c=preview.case_name,next=applyProjectWind(base,preview,{confirmed:true});dirty=false;onCommit(next,"environmental_wind_apply");renderSaved();onStatus?.("Direct wind batch "+c+" applied; review explicit load combinations before solving.");onShowCase?.(c);}catch(e){dirty=true;preview=null;apply.disabled=true;state.textContent="HOLD: "+e.message;}};
 reload.onclick=renderSaved;review.onclick=()=>onReviewCombinations?.();renderSaved();
 return {refresh(){banded.refresh();if(base===getModel())return;if(dirty){preview=null;confirm.checked=false;apply.disabled=true;pre.hidden=true;state.textContent="HOLD: model changed; reload before applying this draft.";refreshBatches();}else renderSaved();}};
}
