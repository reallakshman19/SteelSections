// R25A: source-owned engineering metadata, not a new solver or load generator.
// Every reported native result field is either exactly represented or explicitly
// accounted for, without changing original names, signs, nulls or verdicts.
import {canonicalWorkbenchJSON} from '../workbench-report-schedule.mjs';
export const ENGINEERING_METADATA_VERSION='steel-sections/engineering-result-metadata-v1';
const own=(x,k)=>x!=null&&Object.hasOwn(x,k);
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const same=(a,b)=>canonicalWorkbenchJSON(a)===canonicalWorkbenchJSON(b);
const digestPattern=/^[a-f0-9]{64}$/i;
const bytes=v=>new TextEncoder().encode(canonicalWorkbenchJSON(v));
export async function engineeringDigest(v){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes(v))),x=>x.toString(16).padStart(2,'0')).join('');}
const copy=structuredClone;
// Identifies the actual native envelope contract (not a signature). A string
// input ID alone is not proof of producer authority or complete result coverage.
export function nativeResultContract(payload){return !!(payload?.schema==='steel-sections/workbench-v2'&&payload.solver?.name==='PyNiteFEA'&&typeof payload.solver?.version==='string'&&digestPattern.test(payload.input_sha256??'')&&payload.hashes?.canonical_sha256===payload.input_sha256&&['canonical_sha256','geometry_sha256','stiffness_sha256','load_sha256'].every(k=>digestPattern.test(payload.hashes?.[k]??''))&&payload.result?.action_contract_version==='WORKBENCH-V2');}

// Existing D06 aliases are preserved to avoid a format break. Exact member
// records reconstruct the three large raw result dictionaries where possible.
export const RUN_FIELDS=Object.freeze({analysis_method:'method',analysis_settings:'settings',frame_analysis_status:'frameStatus',analysis_status:'designStatus',equilibrium_by_combo:'equilibrium',load_case_coverage:'caseCoverage',combination_factors:'combinationFactors',member_end_action_basis:'endActionBasis',material_stiffness_basis:'materialStiffnessBasis',deflection_status:'deflectionStatus',coupled_sleeper_studies:'coupledSleeperStudies',component_design:'componentDesign',physical_span_serviceability:'physicalSpanServiceability',node_displacements_all:'nodeDisplacements'});
const memberRows=doc=>doc.Components.flatMap(c=>c.derived?.steelSectionsPhysicalMember?.memberResults??[]);
function represented(doc,run,field,keys){
 const rows=memberRows(doc);
 if(field==='members')return Object.fromEntries(rows.filter(x=>x.member!==null&&x.member!==undefined).map(x=>[x.id,x.member]));
 if(field==='member_local_end_actions')return Object.fromEntries(keys.map(k=>[k,Object.fromEntries(rows.filter(r=>own(r.endActions,k)).map(r=>[r.id,r.endActions[k]]))]));
 if(field==='steel_design'&&own(run.engineeringRecords,'steel_design_rollup'))return {...run.engineeringRecords.steel_design_rollup,members:Object.fromEntries(rows.filter(x=>x.steelCheck!==null&&x.steelCheck!==undefined).map(x=>[x.id,x.steelCheck]))};
 return undefined;
}
const fieldPriority=['engineering_status','us_code_receipt','analysis_warnings','model_gaps','p_delta_convergence_by_combo','elastic_stability','coupled_member_ltb','reactions','member_diagram_fields','fe_compiled_edges','node_coords','physical_stubs','member_line_loads','member_line_load_basis','absolute_translation_screen','deflection_peak'];
const studySchema=Object.freeze({
 'steel-sections/modal-spectrum-candidate/v1':{id:'modal-spectrum',methodClass:'FINITE_ELEMENT_MODAL_EIGENVALUE_RESPONSE_SPECTRUM',actionSemantics:'UNSIGNED_INDEPENDENT_PEAKS_NOT_CONCURRENT_ACTIONS',scope:'Never map spectra, CQC/SRSS or directional peaks to signed static member/connection/support load vectors.'},
 'steel-sections/trench-shell/v1':{id:'trench-shell',methodClass:'FINITE_ELEMENT_QUADRILATERAL_SHELL',actionSemantics:'SIGNED_SAME_GAUSS_AND_CASE_SEPARATE_DOMAIN',scope:'Independent shell domain; no frame load transfer, full RC approval, inferred reinforcement or soil capacity.'},
 'steel-sections/trench-rc-review-witness/v1':{id:'rc-validation-witness',methodClass:'FINITE_ELEMENT_PRESCRIBED_KINEMATICS_VALIDATION',actionSemantics:'INDEPENDENT_BENCHMARK_ONLY_NOT_PROJECT_ACTIONS',scope:'Actual prescribed-kinematics Quad3D validation witness, not a project load, equilibrium solve, or construction approval.',benchmarkOnly:true},
 'steel-sections/trench-review/v1':{id:'trench-strip',methodClass:'ANALYTICAL_EULER_BERNOULLI_WALL_STRIP',actionSemantics:'SIGNED_WALL_STRIP_ONLY',scope:'Analytical wall-strip hypothesis; no shell, combined RC or soil-contact qualification.'},
 'steel-sections/spatial-stability-preflight/v1':{id:'initial-stability',methodClass:'FINITE_ELEMENT_INITIAL_STABILITY_DIAGNOSTIC',actionSemantics:'NO_SOLVED_ACTION_VECTOR',scope:'Initial stiffness/load-factor diagnostic; no solved displacement, design capacity or static action vector.'},
 'steel-sections/shear-frame-candidate/v1':{id:'candidate-frame',methodClass:'FINITE_ELEMENT_ELASTIC_CANDIDATE_FRAME',actionSemantics:'REVIEW_ONLY_CANDIDATE_NOT_PRODUCTION_STATIC',scope:'Separate reviewed candidate comparison; does not replace legacy static frame result.'},
 'steel-sections/shear-frame-candidate/v2':{id:'candidate-frame',methodClass:'FINITE_ELEMENT_CANDIDATE_FRAME',actionSemantics:'REVIEW_ONLY_CANDIDATE_NOT_PRODUCTION_STATIC',scope:'Separate review-only spatial comparison; does not replace legacy static frame result.'},
});
function modalPeaksUnsigned(r){const all=[...Object.values(r.spectrum_directions??{}),r.directional_peak??{}];for(const d of all)for(const key of ['support_peak_kn_knm','member_end_peak_local_kn_knm','node_peak_m_rad'])if(own(d,key))for(const v of Object.values(d[key]))if(!Array.isArray(v)||v.some(x=>!Number.isFinite(x)||x<0))return false;return true;}
// Model and source-option identity are checked by the live UI before capture;
// this adapter independently refuses mismatched snapshots and schemas.
function studyInvalid(study,model){const r=study?.receipt,def=studySchema[r?.schema];if(!def||!obj(r)||!obj(study.model)||!same(study.model,model))return 'STALE_OR_UNKNOWN_STUDY_SOURCE';
 if(r.schema!=='steel-sections/trench-review/v1'&&!digestPattern.test(r.input_sha256??''))return 'STUDY_SOURCE_DIGEST_MISSING';
 if(r.schema==='steel-sections/trench-shell/v1'&&(!obj(r.inputs)||r.equilibrium?.status!=='PASS'||!same(r.inputs,study.options)))return 'SHELL_INPUT_OR_EQUILIBRIUM_MISMATCH';
 if(['steel-sections/trench-review/v1','steel-sections/trench-rc-review-witness/v1'].includes(r.schema)&&!same(r.inputs,study.options))return 'ANALYTICAL_INPUT_MISMATCH';
 if(r.schema==='steel-sections/modal-spectrum-candidate/v1'&&(!digestPattern.test(r.analysis_input_sha256??'')||!same(r.options,study.options)||!modalPeaksUnsigned(r)))return 'MODAL_INPUT_OR_UNSIGNED_PEAK_MISMATCH';
 if(r.schema.startsWith('steel-sections/shear-frame-')||r.schema==='steel-sections/spatial-stability-preflight/v1')if(!obj(study.options))return 'CANDIDATE_OPTIONS_MISSING';
 return null;}
export async function appendEngineeringMetadata({doc,extension,model,payload,attach,studies=[]}){
 const run=extension.run,source=payload?.result,ledger=[],studyLedger=[];
 run.engineeringRecords={};run.independentStudies={};
 const m={version:ENGINEERING_METADATA_VERSION,inputModelDigest:extension.inputModelDigest,geometryDigest:extension.geometryDigest,quantityScheduleDigest:await engineeringDigest(extension.quantitySchedule),sectionDefinitionsDigest:await engineeringDigest(extension.sectionDefinitions),
   modelDigestBasis:'SHA-256 of sorted canonical JavaScript JSON, distinct from native Python input/hash receipts',quantityAuthority:'Analytical workpoints and declared source kg/m; not fabrication/procurement quantities',historyPolicy:'All imported result values, statuses and verdicts are historical. No solver or design approval is imported. Re-solve locally.',
   frame:{state:source?(nativeResultContract(payload)?'NATIVE_CONTRACT_IDENTIFIED_AT_EXPORT':'BOUND_MODEL_ONLY_UNVERIFIED_RESULT_CONTRACT'):'NOT_RUN_OR_STALE',methodClass:source?(nativeResultContract(payload)?'FINITE_ELEMENT_FRAME':'UNCLASSIFIED_NATIVE_RESULT'):'NOT_RUN',method:source?.analysis_method??null,inputSha256:payload?.input_sha256??null,hashes:payload?.hashes??null,solver:payload?.solver??null,sourceResultDigest:source?await engineeringDigest(source):null,sourceClauseDigest:payload?.clause_registry?await engineeringDigest(payload.clause_registry):null,clauseBindingStatus:payload?.clause_registry?payload.clause_registry.input_sha256===payload.input_sha256?'EXACT_NATIVE_INPUT_ID_MATCH':'UNVERIFIED_OR_MISMATCHED_CLAUSE_SOURCE':'NOT_REPORTED',actionSemantics:'Named signed concurrent native actions only; sampled cuts, nodal end actions and global support reactions have distinct axes/datums. Magnitude envelopes and lower-bound utilization witnesses are not concurrent vectors.',memberCoverage:{sourceDeclaredMembers:model.members.length,included:extension.coverage.includedMemberDetails,withheld:extension.coverage.withheldMemberDetails,unavailable:extension.coverage.unavailableMemberDetails,sourceComplete:extension.coverage.sourceCompleteMemberDetails,includedComplete:extension.coverage.includedCompleteMemberDetails},sourceFields:ledger},studies:studyLedger};
 if(source){
  // Envelope source custody and original solver identity are independent of field coverage.
  m.frame.envelopeFields=[];for(const [k,value] of Object.entries(payload)){if(['result','clause_registry'].includes(k))continue;const row={field:k,sourceDigest:await engineeringDigest(value),sourceBytes:bytes(value).length};if(attach(value)){run.engineeringRecords['$envelope.'+k]=value;m.frame.envelopeFields.push({...row,state:'INCLUDED',key:'$envelope.'+k});}else m.frame.envelopeFields.push({...row,state:'DETAIL_BUDGET_WITHHELD'});}
  // Missing source fields are not synthesized. A ledger includes every actual
  // native field, including future additions, independent of a hard-coded list.
  const keys=[...new Set([...fieldPriority.filter(k=>own(source,k)),...Object.keys(source)])];
  if(obj(source.steel_design)&&own(source.steel_design,'members')){const rollup=Object.fromEntries(Object.entries(source.steel_design).filter(([k])=>k!=='members'));if(attach(rollup))run.engineeringRecords.steel_design_rollup=rollup;}
  for(const k of keys){const value=source[k],row={field:k,sourceDigest:await engineeringDigest(value),sourceBytes:bytes(value).length};
   if(own(RUN_FIELDS,k)&&own(run,RUN_FIELDS[k])&&same(run[RUN_FIELDS[k]],value)){ledger.push({...row,state:'INCLUDED',storage:'RUN_FIELD',key:RUN_FIELDS[k]});continue;}
   if(['members','member_local_end_actions','steel_design'].includes(k)){
    const sourceKeys=k==='member_local_end_actions'?Object.keys(value):[];const reconstructed=represented(doc,run,k,sourceKeys);
    if(reconstructed!==undefined&&same(reconstructed,value)){ledger.push({...row,state:'INCLUDED',storage:'MEMBER_RECORDS',caseIds:sourceKeys});continue;}
   }
   if(attach(value)){run.engineeringRecords[k]=value;ledger.push({...row,state:'INCLUDED',storage:'ENGINEERING_RECORD',key:k});}
   else ledger.push({...row,state:'DETAIL_BUDGET_WITHHELD',storage:null,reason:'Complete native field could not fit bounded result metadata; retain original solver receipt.'});
  }
  if(payload.clause_registry){const value=payload.clause_registry,ok=own(run,'clauseRegistry')&&same(run.clauseRegistry,value);ledger.push({field:'$clause_registry',sourceDigest:await engineeringDigest(value),sourceBytes:bytes(value).length,state:ok?'INCLUDED':'DETAIL_BUDGET_WITHHELD',storage:ok?'RUN_FIELD':null,key:ok?'clauseRegistry':null});}
 }
 for(const input of studies){const r=input?.receipt,def=studySchema[r?.schema],failure=studyInvalid(input,model);const id=def?.id??'unknown-study';
  if(studyLedger.some(x=>x.id===id)){studyLedger.push({id,schema:r?.schema??null,state:'DUPLICATE_STUDY_ID_HELD'});continue;}
  if(failure){studyLedger.push({id,schema:r?.schema??null,state:failure});continue;}
  const row={id,schema:r.schema,methodClass:def.methodClass,method:r.method??null,actionSemantics:def.actionSemantics,scope:def.scope,status:r.status??null,sourceModelDigest:extension.inputModelDigest,inputSha256:r.input_sha256??null,analysisInputSha256:r.analysis_input_sha256??null,optionsDigest:await engineeringDigest(input.options),receiptDigest:await engineeringDigest(r),receiptBytes:bytes(r).length};
  const record={options:copy(input.options),receipt:copy(r)};
  if(attach(record)){run.independentStudies[id]=record;studyLedger.push({...row,state:def.benchmarkOnly?'INCLUDED_INDEPENDENT_BENCHMARK_AT_EXPORT':'INCLUDED_CURRENT_SEPARATE_STUDY_AT_EXPORT'});}else studyLedger.push({...row,state:'DETAIL_BUDGET_WITHHELD'});
 }
 for(const [id,key,cls] of [['trench-shell','trench_shell_review','FINITE_ELEMENT_QUADRILATERAL_SHELL'],['trench-strip','trench_review','ANALYTICAL_EULER_BERNOULLI_WALL_STRIP']])if(model.metadata?.[key]&&!studyLedger.some(x=>x.id===id))studyLedger.push({id,methodClass:cls,state:'SAVED_INPUT_ONLY_LOCAL_SOLVE_REQUIRED',sourceModelDigest:extension.inputModelDigest,optionsDigest:await engineeringDigest(model.metadata[key])});
 // No empty numerical maps in geometry-only export. Absence remains explicit.
 if(!Object.keys(run.engineeringRecords).length)delete run.engineeringRecords;if(!Object.keys(run.independentStudies).length)delete run.independentStudies;
 run.engineeringMetadata=m;extension.coverage.engineeringMetadata={includedFields:ledger.filter(x=>x.state==='INCLUDED').length,withheldFields:ledger.filter(x=>x.state!=='INCLUDED').length,includedStudies:studyLedger.filter(x=>x.state.startsWith('INCLUDED_')).length,heldStudies:studyLedger.filter(x=>!x.state.startsWith('INCLUDED_')).length};
 return m;
}
// Imported historical metadata is only self-consistency checked. Digests are
// not signatures, authority, source approval or a licence to consume loads.
export async function inspectEngineeringMetadata(doc,extension){
 const run=extension.run??{},m=run.engineeringMetadata;if(!m)return {state:'UNVERIFIED_LEGACY_HISTORICAL',issues:[],localSolveRequired:true};
 const issues=[],deferred=[],withheld=[];const issue=x=>issues.push(x);
 if(run.engineeringMetadataDigest!==await engineeringDigest(m))issue('Historical engineering metadata index digest mismatch');
 if(m.version!==ENGINEERING_METADATA_VERSION||m.inputModelDigest!==extension.inputModelDigest||m.geometryDigest!==extension.geometryDigest||m.quantityScheduleDigest!==await engineeringDigest(extension.quantitySchedule)||m.sectionDefinitionsDigest!==await engineeringDigest(extension.sectionDefinitions)||m.frame?.inputSha256!==(run.inputSha256??null)||!same(m.frame?.hashes??null,run.hashes??null))issue('Result metadata model, quantity, section or native hash identity mismatch');
 const memberCoverage=m.frame?.memberCoverage;if(memberCoverage){if(memberCoverage.unavailable)withheld.push('member-details-unavailable:'+memberCoverage.unavailable);if(memberCoverage.withheld)withheld.push('member-details-budget-withheld:'+memberCoverage.withheld);if(run.state!=='NOT_RUN_OR_STALE'&&memberCoverage.sourceComplete<memberCoverage.sourceDeclaredMembers)withheld.push('member-source-incomplete:'+String(memberCoverage.sourceDeclaredMembers-memberCoverage.sourceComplete));}
 const packageIndex=extension.packageResults,detached=k=>packageIndex?.fields?.some(x=>x.field===k)||packageIndex?.withheldEntries?.some(x=>x.role==='analysis'&&x.field===k);
 const digestMatches=async (value,expected)=>value!==undefined&&await engineeringDigest(value)===expected;
 for(const row of m.frame?.sourceFields??[]){if(row.state!=='INCLUDED'){withheld.push(row.field);continue;}
  let value;if(row.storage==='RUN_FIELD'){if(detached(row.key)){deferred.push(row.field);continue;}value=run[row.key];}
  else if(row.storage==='ENGINEERING_RECORD'){if(detached('engineeringRecords')){deferred.push(row.field);continue;}value=run.engineeringRecords?.[row.key];}
  else if(row.storage==='MEMBER_RECORDS'){if(packageIndex?.memberBlocks?.length||packageIndex?.withheldEntries?.some(x=>x.path?.startsWith('analysis/member-results/'))||row.field==='steel_design'&&detached('engineeringRecords')){deferred.push(row.field);continue;}value=represented(doc,run,row.field,row.caseIds??[]);}
  if(!await digestMatches(value,row.sourceDigest))issue('Historical source field mismatch: '+row.field);
 }
 for(const row of m.frame?.envelopeFields??[]){if(row.state!=='INCLUDED'){withheld.push('$envelope.'+row.field);continue;}if(detached('engineeringRecords')){deferred.push('$envelope.'+row.field);continue;}if(!await digestMatches(run.engineeringRecords?.[row.key],row.sourceDigest))issue('Historical envelope field mismatch: '+row.field);}
 for(const row of m.handover??[]){if(row.state!=='INCLUDED'){if(row.state?.includes('WITHHELD'))withheld.push(row.key);continue;}if(detached(row.key)){deferred.push(row.key);continue;}if(!await digestMatches(run[row.key],row.semanticSha256))issue('Historical handover digest mismatch: '+row.key);}
 for(const row of m.studies??[]){if(!['INCLUDED_CURRENT_SEPARATE_STUDY_AT_EXPORT','INCLUDED_INDEPENDENT_BENCHMARK_AT_EXPORT'].includes(row.state)){withheld.push(row.id);continue;}if(detached('independentStudies')){deferred.push(row.id);continue;}
  const rec=run.independentStudies?.[row.id];if(row.sourceModelDigest!==extension.inputModelDigest||!rec||!await digestMatches(rec.options,row.optionsDigest)||!await digestMatches(rec.receipt,row.receiptDigest)||rec.receipt.schema!==row.schema||studySchema[row.schema]?.actionSemantics!==row.actionSemantics)issue('Historical independent study metadata mismatch: '+row.id);
 }
 return {state:issues.length?'HISTORICAL_METADATA_INCONSISTENT':deferred.length?'HISTORICAL_ATTACHMENTS_DEFERRED':withheld.length?'HISTORICAL_CONTENT_CONSISTENT_PARTIAL':'HISTORICAL_CONTENT_CONSISTENT',issues,deferred,withheld,localSolveRequired:true,authentication:'SELF_CONSISTENCY_ONLY_NOT_AUTHENTICATED'};
}
