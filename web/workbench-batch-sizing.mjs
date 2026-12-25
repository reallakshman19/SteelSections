// Bounded 3D batch sizing is a candidate comparison, never fixed-demand
// capacity optimization. The only model edit is the existing exact span-level
// section reassignment path, including array override and connection custody.
import {planSectionReassignment} from "./workbench-canvas-geometry.mjs";
import {canvasSectionRows,resolveCanvasSection} from "./workbench-canvas-authoring.mjs";
import {canonicalWorkbenchJSON as canon,buildWorkbenchSchedules,matchingWorkbenchResult} from "./workbench-report-schedule.mjs";
import {equilibriumReceipt,deflectionReceipt} from "./engineering-status.mjs";
import {resultReviewRows,utilizationFor} from "./workbench-results-explorer.mjs";
import {markStaleConnections} from "./workbench-connection-freshness.mjs";
import {isAiscReference} from "./aisc-benchmark-sections.mjs";
export const MAX_BATCH_VARIANTS=4;
const clone=structuredClone;
const good=x=>typeof x==="number"&&Number.isFinite(x)&&x>0;
const span=m=>m.physical_span_id||m.id;
export function sizingOptions(model,sectionRows){
  return canvasSectionRows(sectionRows,model).filter(r=>!r.custom&&!r.case_custom&&!r.conflict&&good(r.mass_kg_m)&&good(r.A)&&good(r.Ixx)&&good(r.Iyy)&&typeof r.source==="string"&&r.source.trim()&&r.source_line);
}
export function selectedSpans(model,memberIds){
  const ids=new Set(memberIds),selected=model.members.filter(m=>ids.has(m.id));
  if(!ids.size||selected.length!==ids.size)throw Error("Select one or more exact model member IDs.");
  return [...new Set(selected.map(span))];
}
function verifyCustody(before,after){
  // Reassignment may modify section/provenance, per-instance override
  // ownership, section source mappings and connection reconfirmation only.
  const memberShape=m=>{const {section,provenance,...fixed}=m;return fixed;};
  for(const key of Object.keys(before)){
    if(["members","array_instances","metadata","design_opts"].includes(key))continue;
    if(canon(before[key])!==canon(after[key]))throw Error("Candidate changed protected model field "+key);
  }
  if(canon(before.members.map(memberShape))!==canon(after.members.map(memberShape)))throw Error("Candidate changed member geometry or releases.");
  const ar=x=>(x.array_instances??[]).map(a=>{const {override_ownership,...r}=a;return r;});
  if(canon(ar(before))!==canon(ar(after)))throw Error("Candidate changed array geometry or ownership outside explicit overrides.");
}
export function planBatchSizing(model,{memberIds,alternatives,sectionRows,targetUr=.75,revision}){
  if(!good(targetUr)||targetUr>1)throw Error("Enter target UR > 0 and ≤ 1.");
  if(!Array.isArray(alternatives)||alternatives.length<1||alternatives.length>=MAX_BATCH_VARIANTS||new Set(alternatives).size!==alternatives.length)throw Error("Choose one to three distinct exact catalogue alternatives.");
  const spans=selectedSpans(model,memberIds),affected=model.members.filter(m=>spans.includes(span(m)));
  // Keep study resource bounded without imposing a new solver limit.
  if(affected.length>100||model.members.length>500)throw Error("Batch sizing limit is 100 affected / 500 total member segments; use a smaller study.");
  const options=sizingOptions(model,sectionRows),all=canvasSectionRows(sectionRows,model);
  for(const name of alternatives)if(!options.some(r=>r.name===name))throw Error("Source-qualified catalogue alternative unavailable: "+name);
  const baseline=clone(model),snapshot=canon(model),sourceSnapshot=canon(sectionRows);
  const rows=[{id:"Baseline",model:baseline,alternative:null,baseline:true,status:"QUEUED",warnings:[],modelSnapshot:canon(baseline)}];
  for(const [i,name] of alternatives.entries()){
    if(affected.every(m=>m.section===name))throw Error("Alternative "+name+" is identical to baseline.");
    const row={id:"Variant "+(i+1),alternative:name,baseline:false,status:"QUEUED",warnings:[]};
    try{
      const chosen=resolveCanvasSection(sectionRows,model,name);
      const r=planSectionReassignment(model,{memberIds:affected.map(m=>m.id),section:chosen.section,sectionBinding:chosen.sectionBinding,sections:all,instanceOverride:true});
      markStaleConnections(model,r.model,"batch_section_candidate");
      verifyCustody(model,r.model);
      row.model=r.model;row.modelSnapshot=canon(r.model);row.warnings=r.warnings;
    }catch(e){row.status="HELD";row.error=e.message||String(e);}
    rows.push(row);
  }
  return {schema:"steel-sections/batch-sizing-v1",revision,snapshot,sourceSnapshot,targetUr,spanIds:spans,memberIds:affected.map(m=>m.id),rows};
}
function resultScope(model,sectionRows,memberIds,raw,targetUr){
  const bound=matchingWorkbenchResult(model,{model,payload:raw});
  if(!bound||bound.hashes?.canonical_sha256!==bound.input_sha256)throw Error("Exact native result receipt unavailable.");
  const r=bound.result,eq=equilibriumReceipt(r),df=deflectionReceipt(r),schedule=buildWorkbenchSchedules(model,sectionRows);
  const selected=memberIds.map(id=>{
    const m=model.members.find(x=>x.id===id),s=utilizationFor(r,id);
    const row=canvasSectionRows(sectionRows,model).find(x=>x.name===m.section);
    // An elastic-only W row cannot enter a numeric resistance ranking even
    // if a malformed historical record reports a positive result.
    const elastic=!!row?.elastic_reference_only||isAiscReference(m.section);
    return {id,span:span(m),section:m.section,...s,...(elastic?{status:"ELASTIC_ONLY_NOT_QUALIFIED",ur:null,lowerBound:false}:{}),source:row?.source??null,sourceLine:row?.source_line??null,elastic};
  });
  const finite=selected.filter(x=>typeof x.ur==="number"&&Number.isFinite(x.ur)&&!x.lowerBound);
  const selectedMax=finite.length?Math.max(...finite.map(x=>x.ur)):null;
  const components=resultReviewRows(model,r).filter(x=>x.scope!=="Steel member").map(x=>({id:x.id,scope:x.scope,status:x.status,ur:x.ur,combo:x.combo,warning:x.warning}));
  const statuses=[r.frame_analysis_status??r.analysis_status,r.steel_design?.status,r.component_design?.status,eq.status,df.status,r.load_case_coverage?.status,...selected.map(x=>x.status),...components.map(x=>x.status)];
  const holds=[];
  if(finite.length!==selected.length)holds.push("Selected member resistance incomplete, elastic-only or lower-bound.");
  if(statuses.some(x=>x!=="PASS"))holds.push("At least one whole-model, member, component, equilibrium, serviceability or load-coverage screen is not PASS.");
  if(!eq.coverage_complete||!df.coverage_complete)holds.push("Signed physical balance or continuous displacement coverage incomplete.");
  if(r.load_case_coverage?.design_basis_status!=="REVIEW_EXPLICIT_PROJECT_FACTORS")holds.push("Declared load combination transport/basis incomplete or legacy.");
  if(r.model_gaps?.length)holds.push("Native model gaps remain.");
  const failed=statuses.includes("FAIL")||selected.some(x=>(x.ur??0)>1);
  const status=failed?"FAILED_SCREEN":holds.length?"DIAGNOSTIC_INCOMPLETE":selectedMax>targetUr?"ABOVE_TARGET":"MEETS_DECLARED_SCREEN_NOT_APPROVAL";
  return {status,selectedMaxUr:selectedMax,targetUr,targetScreen:finite.length!==selected.length?"NOT_EVALUATED":selectedMax>targetUr?"ABOVE_TARGET_NUMERIC":"WITHIN_TARGET_NUMERIC_ONLY",selected,method:r.analysis_method,codeBasis:model.code_basis,inputSha256:bound.input_sha256,hashes:clone(bound.hashes),
    frameStatus:statuses[0]??"NOT_EVALUATED",steelStatus:r.steel_design?.status??"NOT_EVALUATED",componentStatus:r.component_design?.status??"NOT_EVALUATED",
    wholeModelMaxUr:r.steel_design?.max_ur??null,components,deflection:df,physicalSpanServiceability:clone(r.physical_span_serviceability??null),
    equilibrium:eq,signedEquilibriumByCombo:clone(r.equilibrium_by_combo??{}),combinationFactors:clone(r.combination_factors??{}),
    loadCaseCoverage:clone(r.load_case_coverage??null),modelGaps:clone(r.model_gaps??[]),holds,
    knownMassKg:schedule.totals.completeMass?schedule.totals.knownMass:null,
    scope:"Complete native solve of candidate against declared project actions. No claim of normative code-combination completeness, optimization optimality or fabrication/design approval."};
}
export function finishSizingCandidate(plan,row,sectionRows,raw){
  if(!plan.rows.includes(row)||!row.model||canon(row.model)!==row.modelSnapshot||row.status!=="RUNNING"||canon(sectionRows)!==plan.sourceSnapshot)throw Error("Candidate/source no longer current.");
  row.receipt=resultScope(row.model,sectionRows,plan.memberIds,raw,plan.targetUr);row.status="SOLVED";return row;
}
export function applySizingCandidate(plan,id,{model,revision,sectionRows}){
  if(plan.revision!==revision||canon(model)!==plan.snapshot||canon(sectionRows)!==plan.sourceSnapshot)throw Error("Batch sizing is stale; rerun before applying.");
  const row=plan.rows.find(r=>r.id===id);
  if(!row||row.baseline||row.status!=="SOLVED"||!row.receipt||canon(row.model)!==row.modelSnapshot)throw Error("Only an explicitly selected, solved variant can be applied.");
  verifyCustody(model,row.model);return clone(row.model);
}
export function sizingReceipt(plan){
  return {...plan,sourceSnapshot:JSON.parse(plan.sourceSnapshot),snapshot:JSON.parse(plan.snapshot),rows:plan.rows.map(({modelSnapshot,...r})=>({...r,model:r.model?clone(r.model):null}))};
}
