// Current canonical workbench -> editable legacy-compatible structural UXML,
// with explicit typed analysis input and result carriers. No fabricated native
// v2.1 fabrication fields. Physical spans and FE segments are separate.
import {V1,V21} from './structural-xml.mjs';
import {inspectStructuralDocument,workbenchMToStoredMm,structuralScope} from './structural-contract.mjs';
import {buildWorkbenchSchedules,canonicalWorkbenchJSON,matchingWorkbenchResult} from '../workbench-report-schedule.mjs';
import {jointMemberAxes} from '../workbench-joint-editor.mjs';
import {inspectRawWorkbench} from '../workbench-raw-contract.mjs';
import {v21ToV1Rich} from './structural-compat.mjs';
import {buildCivilHandover} from './structural-civil.mjs';
import {appendEngineeringMetadata,inspectEngineeringMetadata,engineeringDigest,nativeResultContract} from './engineering-result-metadata.mjs';
import {buildSteelHandover} from './structural-steel.mjs';
const carrier='steelSectionsAnalysisExchange',memberCarrier='steelSectionsPhysicalMember';
const finite=Number.isFinite,vec=x=>Array.isArray(x)&&x.length===3&&x.every(finite);
const sub=(a,b)=>a.map((x,i)=>x-b[i]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),norm=a=>Math.hypot(...a);
const unit=a=>{const l=norm(a);return l>0?a.map(v=>v/l):null};
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const direction=a=>[a[0],-a[2],a[1]].map(v=>v===0?0:v);
const point=a=>({x:a[0],y:a[1],z:a[2]});
const raw=(c,k)=>c.rawAttributes?.[k]??c.derived?.engineeringAttributes?.[k]??null;
const sha=async v=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(canonicalWorkbenchJSON(v)))),x=>x.toString(16).padStart(2,'0')).join('');
const omit=(o,keys)=>Object.fromEntries(Object.entries(o).filter(([k])=>!keys.includes(k)));
const fail=m=>{throw Error('Workbench UXML: '+m)};
const bytes=o=>new TextEncoder().encode(JSON.stringify(o)).byteLength;
function geometrySignature(doc,version=1){
 const a=new Map(doc.Anchors.map(r=>[r.id,r]));
 return {coordinates:doc.Units.coordinates,axes:doc.Header.axes.stored,steel:doc.Components.filter(c=>structuralScope(c)==='STEEL').map(c=>({id:c.id,mark:raw(c,'STEEL-MARK'),section:raw(c,'STEEL-SECTION'),grade:raw(c,'MATERIAL'),roll:raw(c,'STEEL-ROLL-DEG'),insertion:raw(c,'STEEL-INSERTION-POINT'),...(version===2?{sourceFrame:c.derived?.[memberCarrier]?.localFrame??null,declaredFrame:c.localFrame??null,declaredSection:c.sectionRef??null,declaredMaterial:c.material??null,derivedEngineeringIdentity:Object.fromEntries(['STEEL-MARK','STEEL-SECTION','MATERIAL','STEEL-ROLL-DEG','STEEL-INSERTION-POINT'].map(k=>[k,c.derived?.engineeringAttributes?.[k]??null]))}:{}),anchors:c.anchorIds.map(id=>({id,role:a.get(id)?.role,point:a.get(id)?.point}))})).sort((a,b)=>a.id.localeCompare(b.id))};
}
function consumerRoll(axis,desiredUp){
 // Exact pinned GLB-PCF steelFrame zero-reference convention, right-handed
 // stored coordinates +Z up, plumb threshold 1e-3. Check independent vector parity.
 const ref=Math.hypot(axis[0],axis[1])<1e-3?[0,1,0]:[0,0,1],up0=unit(sub(ref,axis.map(v=>v*dot(ref,axis)))),right0=up0&&cross(axis,up0);
 if(!up0||!right0)return null;
 const angle=Math.atan2(dot(desiredUp,right0),dot(desiredUp,up0));
 const u=up0.map((v,i)=>Math.cos(angle)*v+Math.sin(angle)*right0[i]);
 return Math.hypot(...sub(u,desiredUp))<=1e-8?angle*180/Math.PI:null;
}
function groups(model,schedule,diagnostics){
 const byId=new Map(model.members.map(m=>[m.id,m])),rows=new Map(schedule.members.map(m=>[m.id,m])),out=[];
 for(const span of schedule.physicalSpans){
   const rowsIn=span.segments.map(id=>rows.get(id)),ms=span.segments.map(id=>byId.get(id));
   if(rowsIn.some(r=>!r||r.length===null||!vec(r.a)||!vec(r.b)))fail('invalid member geometry; atomic export withheld for '+span.id);
   const first=rowsIn[0],axis=unit(sub(first.b,first.a));
   const compatible=span.length!==null&&ms.every((m,i)=>m.section===ms[0].section&&m.rotation_deg===ms[0].rotation_deg&&Boolean(m.rotated_90)===Boolean(ms[0].rotated_90)&&dot(unit(sub(rowsIn[i].b,rowsIn[i].a)),axis)>1-1e-9);
   if(compatible){
     const sorted=[...rowsIn].sort((a,b)=>dot(sub(a.a,first.a),axis)-dot(sub(b.a,first.a),axis));
     out.push({id:span.id,rows:sorted,segments:sorted.map(r=>byId.get(r.id)),a:sorted[0].a,b:sorted.at(-1).b});
   }else{
     diagnostics.push({code:'PHYSICAL_GROUP_UNRESOLVED',id:span.id,message:'Disconnected/mixed geometry or orientation; exported separate segments, not a fabricated physical piece'});
     for(const r of rowsIn)out.push({id:r.id,rows:[r],segments:[byId.get(r.id)],a:r.a,b:r.b});
   }
 }
 return out;
}
async function resolvedBound(model,bound){return matchingWorkbenchResult(model,bound)}
export async function buildWorkbenchRichUxml(model,sectionRows=[],bound=null,{includeResults=true,detailBudgetBytes=8*1024*1024,studies=[]}={}){
 if(!Array.isArray(model?.members)||!model.members.length)fail('no structural members');
 if(inspectRawWorkbench(model).length)fail('raw canonical model invalid; retain native draft JSON');
 if(!finite(detailBudgetBytes)||detailBudgetBytes<0||detailBudgetBytes>32*1024*1024)fail('result coverage budget invalid');
 const schedule=buildWorkbenchSchedules(model,sectionRows),diagnostics=[],pieces=groups(model,schedule,diagnostics),payload=includeResults?await resolvedBound(model,bound):null;
 const result=payload?.result,authority=nativeResultContract(payload)?'CURRENT_SOURCE_BOUND':result?'SOURCE_RESULT_CONTRACT_UNVERIFIED':'NOT_RUN_OR_STALE',bySection=new Map(sectionRows.map(r=>[r.name,r])),custom=new Map((model.custom_sections??[]).map(r=>[r.name,r]));
 const doc={schemaVersion:V1,profile:'UXML-TOPOLOGY-FULL',Header:{projectId:model.project_id,modelId:model.project_id,createdBy:'SteelSections',purpose:'structural-geometry-and-analysis-exchange',axes:{version:'uxml-axes/1',stored:{id:'PSI116_XYZ_MM',up:'+Z',unit:'mm'},source:{format:'SteelSections workbench-v2',up:'+Y',map:'X,-Z,Y'}}},Units:{coordinates:'MM',bore:'MM',length:'MM',weight:'KG',pressure:'kPa',temperature:'C',rotation:'DEGREES',force:'kN',moment:'kN-m'},Adapter:{schema:'piping-adapter/v1',idNamespace:'SteelSections'},Sources:[],Mappings:[],Pipelines:[],Components:[],Anchors:[],Ports:[],Segments:[],Supports:[],TopologyHints:[],RayEvidence:[],LossContract:[],Diagnostics:[]};
 let budget=detailBudgetBytes;const scope={includedMemberDetails:0,withheldMemberDetails:0,unavailableMemberDetails:0,sourceCompleteMemberDetails:0,includedCompleteMemberDetails:0,clauseRegistry:'NOT_RUN',civil:'NOT_RUN'};
 const attach=(o)=>{const n=bytes(o);if(n>budget)return false;budget-=n;return true};
 const sectionDefinitions=new Map(),definitions=[];
 for(const g of pieces){
   const m=g.segments[0],r=g.rows[0],id='steel:'+encodeURIComponent(g.id),a=workbenchMToStoredMm(g.a),b=workbenchMToStoredMm(g.b),axis=unit(sub(b,a));
   const native=jointMemberAxes(m),up=native?direction(native.y):null,major=native?direction(native.z).map(v=>-v):null;
   const roll=up&&axis?consumerRoll(axis,up):null;
   if(roll===null||m.rotated_90)diagnostics.push({code:'ORIENTATION_REVIEW',id:g.id,message:m.rotated_90?'Legacy property swap is not a physical extra roll; retain engineering review':'Source frame cannot be mapped for legacy geometry'});
   const marks=[...new Set(g.segments.map(s=>s.provenance?.source_mark??null))],mark=marks.length===1&&marks[0]?marks[0]:g.id;
   const sec=custom.get(m.section)??bySection.get(m.section);
   if(!sectionDefinitions.has(m.section)){
     let rec={id:m.section,identity:r.identity,source:r.source??null,sourceLine:r.sourceLine??null,binding:r.binding??null,properties:r.identity.startsWith('Unresolved')?null:sec?structuredClone(sec):null};
     sectionDefinitions.set(m.section,rec);definitions.push(rec);
   }
   const attrs={MATERIAL:model.grade,'STEEL-SECTION':m.section,'STEEL-CATALOGUE':r.source??'UNRESOLVED','STEEL-ROLL-DEG':roll,'STEEL-INSERTION-POINT':'CENTROID','STEEL-MARK':mark,ORIENTATION:Math.abs(g.a[0]-g.b[0])<1e-9&&Math.abs(g.a[2]-g.b[2])<1e-9?'VERTICAL':Math.abs(g.a[1]-g.b[1])<1e-9?'HORIZONTAL':'INCLINED','PIPELINE-REFERENCE':'STEEL',SOURCE:'SteelSections'};
   const anchorIds=[id+':a1',id+':a2'],portIds=[id+':STEEL-MEMBER_END_1',id+':STEEL-MEMBER_END_2'],segmentIds=[id+':SEG'];
   const localFrame=axis&&major&&up?{memberAxis:axis,majorAxis:major,webPlaneAxis:up,rollDeg:roll,insertionPoint:'CENTROID',axisParityChecked:roll!==null&&!m.rotated_90}:null;
   const extension={quantityBasis:{workpointLengthM:norm(sub(b,a))/1000,massPerM:r.massPerM??null,estimatedRolledMassKg:r.massPerM!=null?norm(sub(b,a))/1000*r.massPerM:null,cutLengthStatus:'NOT_PROVIDED'},physicalMemberKey:g.id,mark,sourceSegments:g.segments.map(s=>structuredClone(s)),workpointLengthMm:norm(sub(b,a)),cutLengthMm:null,localFrame,geometryAuthority:'ANALYTICAL_REFERENCE_AXIS',legacyPropertySwap:!!m.rotated_90,resultState:authority};
   if(result){
     if(Object.keys(result.coupled_sleeper_studies??{}).length)extension.resultBasis='RIGID_REFERENCE_ONLY_COUPLED_STUDY';
     const details=g.segments.map(s=>({id:s.id,member:result.members?.[s.id]??null,steelCheck:result.steel_design?.members?.[s.id]??null,endActions:Object.fromEntries(Object.entries(result.member_local_end_actions??{}).filter(([,rows])=>Array.isArray(rows?.[s.id])).map(([id,rows])=>[id,rows[s.id]]))}));
     const available=details.filter(x=>x.member!==null||x.steelCheck!==null||Object.keys(x.endActions).length);
     const unavailable=details.filter(x=>!available.includes(x)).map(x=>x.id);scope.unavailableMemberDetails+=unavailable.length;
     const named=['ULS','SLS'].flatMap(group=>Object.keys(result.combination_factors?.[group]??{}));
     const availability=details.map(x=>{const member=Object.hasOwn(result.members??{},x.id)?x.member===null?'EXPLICIT_NULL':'REPORTED':'NOT_REPORTED',steel=Object.hasOwn(result.steel_design?.members??{},x.id)?x.steelCheck===null?'EXPLICIT_NULL':'REPORTED':'NOT_REPORTED';
       const endCases=named.map(combo=>{const v=result.member_local_end_actions?.[combo]?.[x.id];return {combo,state:!Object.hasOwn(result.member_local_end_actions?.[combo]??{},x.id)?'NOT_REPORTED':v===null?'EXPLICIT_NULL':Array.isArray(v)&&v.length===12&&v.every(finite)?'SIGNED_12_COMPONENTS_REPORTED':'REPORTED_INCOMPLETE'};});
       return {memberId:x.id,member,steelCheck:steel,endCases,completeSourceRecords:member==='REPORTED'&&steel==='REPORTED'&&named.length>0&&new Set(named).size===named.length&&endCases.every(c=>c.state==='SIGNED_12_COMPONENTS_REPORTED')};});
     const complete=availability.filter(x=>x.completeSourceRecords).length;scope.sourceCompleteMemberDetails+=complete;
     extension.memberResultCoverage={sourceAvailable:available.length,unavailableMemberIds:unavailable,withheldMemberIds:[],sourceComplete:complete,availability};
     if(available.length&&attach(available)){extension.memberResults=available;scope.includedMemberDetails+=available.length;scope.includedCompleteMemberDetails+=complete;if(unavailable.length)extension.resultState='PARTIAL_MEMBER_RESULT_SOURCE';}
     else if(available.length){scope.withheldMemberDetails+=available.length;extension.memberResultCoverage.withheldMemberIds=available.map(x=>x.id);extension.resultState='DETAIL_BUDGET_WITHHELD';}
     else extension.resultState='MEMBER_RESULTS_UNAVAILABLE';
   }
   doc.Components.push({id,type:'STEEL-MEMBER',normalizedType:'STEEL-MEMBER',pipelineRef:'STEEL',lineKey:'',refNo:'',seqNo:'',name:mark,bore:null,branchBore:null,boreUnit:'MM',sizeRaw:'',skey:'',ca:{},sourceRefs:[{format:'SteelSections',componentId:g.id}],rawAttributes:attrs,normalized:{type:'STEEL-MEMBER'},derived:{sourceAnchorRolesExplicit:true,engineeringAttributes:structuredClone(attrs),engineeringGeometry:{},[memberCarrier]:extension},anchorIds,portIds,segmentIds,supportId:'',confidence:'EXPLICIT_ENGINEERING',diagnostics:[]});
   for(let i=0;i<2;i++){doc.Anchors.push({id:anchorIds[i],componentId:id,role:'EP'+(i+1),point:point([a,b][i]),sourceField:'workpoint',confidence:'EXPLICIT_ENGINEERING',derivationMethod:'WORKBENCH_PHYSICAL_SPAN',diagnostics:[]});doc.Ports.push({id:portIds[i],componentId:id,anchorId:anchorIds[i],role:'STEEL-MEMBER_END_'+(i+1),bore:null,connectsTo:'ENDPOINT',maxDegree:1,diagnostics:[]})}
   doc.Segments.push({id:segmentIds[0],componentId:id,type:'STEEL-MEMBER_AXIS',startAnchorId:anchorIds[0],endAnchorId:anchorIds[1],supportAnchorId:'',bore:null,length:norm(sub(b,a)),lengthUnit:'MM',diagnostics:[]});
 }
 doc.Pipelines.push({id:'pipeline:STEEL',pipelineRef:'STEEL',name:'STEEL',componentIds:doc.Components.map(c=>c.id),componentCount:doc.Components.length,pipeLength:0,lengthUnit:'MM',derivationMethod:'PHYSICAL_SPAN_EXPORT'});
 // Bystander references remain drawing-only, independent of analytical inputs.
 const historical=model.metadata?.uxml_exchange_source;
 if(historical){
   try{
     const src=historical.schemaVersion===V21?await v21ToV1Rich(historical):historical;
     if(!inspectStructuralDocument(src).geometryValid)fail('source geometry is invalid');
     const refs=src.Components.filter(c=>structuralScope(c)==='REFERENCE');
     const ids=new Set(refs.map(c=>c.id));
     const records={Components:refs,Anchors:src.Anchors.filter(a=>ids.has(a.componentId)),Ports:src.Ports.filter(p=>ids.has(p.componentId)),Segments:src.Segments.filter(p=>ids.has(p.componentId))};
     for(const [key,rows] of Object.entries(records)){const used=new Set(doc[key].map(r=>r.id));if(rows.some(r=>used.has(r.id)))fail('reference identifier collision');}
     const usedP=new Set(doc.Pipelines.map(p=>p.pipelineRef));
     const pipes=src.Pipelines.filter(p=>p.componentIds.some(id=>ids.has(id))).map(p=>({...structuredClone(p),componentIds:p.componentIds.filter(id=>ids.has(id)),componentCount:p.componentIds.filter(id=>ids.has(id)).length}));
     if(pipes.some(p=>usedP.has(p.pipelineRef)||doc.Pipelines.some(q=>q.id===p.id)))fail('reference pipeline identifier collision');
     for(const [key,rows] of Object.entries(records))doc[key].push(...structuredClone(rows));doc.Pipelines.push(...pipes);
     diagnostics.push({code:'REFERENCE_GEOMETRY_ONLY',count:refs.length,message:'Reference components preserved without structural loads or stiffness'});
   }catch(e){diagnostics.push({code:'REFERENCE_REVIEW',message:e.message});}
 }
 const inputs=structuredClone(omit(model,['members']));
 const run=result?{state:authority,inputSha256:payload.input_sha256,hashes:payload.hashes??null,method:result.analysis_method??null,settings:result.analysis_settings??null,frameStatus:result.frame_analysis_status??null,designStatus:result.analysis_status??null,equilibrium:result.equilibrium_by_combo??null,caseCoverage:result.load_case_coverage??null,combinationFactors:result.combination_factors??null,endActionBasis:result.member_end_action_basis??null,materialStiffnessBasis:result.material_stiffness_basis??null,deflectionStatus:result.deflection_status??null}: {state:'NOT_RUN_OR_STALE'};
 if(result){
   if(Object.keys(result.coupled_sleeper_studies??{}).length){run.resultBasis='RIGID_REFERENCE_ONLY_COUPLED_STUDY';run.coupledStudyStatus='REVIEW_ONLY_NOT_CODE_QUALIFICATION';if(attach(result.coupled_sleeper_studies)){run.coupledSleeperStudies=result.coupled_sleeper_studies;scope.coupledSleeperStudies='INCLUDED'}else scope.coupledSleeperStudies='DETAIL_BUDGET_WITHHELD';}
   if(payload.clause_registry&&attach(payload.clause_registry)){run.clauseRegistry=payload.clause_registry;scope.clauseRegistry='INCLUDED'}else scope.clauseRegistry='WITHHELD_OR_UNAVAILABLE';
   if(result.component_design&&attach(result.component_design))run.componentDesign=result.component_design;
   if(result.physical_span_serviceability&&attach(result.physical_span_serviceability))run.physicalSpanServiceability=result.physical_span_serviceability;
   const civil=buildCivilHandover(model,authority==='CURRENT_SOURCE_BOUND'?bound:null);if(attach(civil)){run.civilHandover=civil;scope.civil='INCLUDED'}else scope.civil='DETAIL_BUDGET_WITHHELD';
   if(result.node_displacements_all&&attach(result.node_displacements_all))run.nodeDisplacements=result.node_displacements_all;
 }
 const extension={version:'steel-sections/workbench-analysis-v1',inputModelDigest:await sha(model),geometryDigestVersion:2,geometryDigest:await sha(geometrySignature(doc,2)),inputs,inputMemberOrder:model.members.map(m=>m.id),sectionDefinitions:definitions,run,coverage:scope,physicalToAnalytical:pieces.map(g=>({physicalId:g.id,memberIds:g.segments.map(m=>m.id)})),quantitySchedule:schedule.takeoff.map(r=>Object.fromEntries(Object.entries(r).map(([k,v])=>[k,v??null]))),drawingAuthority:'ANALYTICAL_REFERENCE_AXIS_ONLY',resultHistoryPolicy:'Imported results always external; local re-solve required',diagnostics};
 await appendEngineeringMetadata({doc,extension,model,payload,attach,studies:includeResults?studies:[]});
 if(result){
   const steel=JSON.parse(JSON.stringify(buildSteelHandover(model,sectionRows,authority==='CURRENT_SOURCE_BOUND'?bound:null,{modelDigest:extension.inputModelDigest,sectionSourceDigest:run.engineeringMetadata.sectionDefinitionsDigest}),(_,v)=>v===undefined?null:v));
   if(attach(steel)){run.steelHandover=steel;scope.steel='INCLUDED'}else scope.steel='DETAIL_BUDGET_WITHHELD';
 }else scope.steel='NOT_RUN_OR_STALE';
 run.engineeringMetadata.handover=[];for(const [key,coverage] of [['civilHandover',scope.civil],['steelHandover',scope.steel]])run.engineeringMetadata.handover.push({key,state:coverage,semanticSha256:Object.hasOwn(run,key)?await engineeringDigest(run[key]):null});
 run.engineeringMetadataDigest=await engineeringDigest(run.engineeringMetadata);
 if(scope.engineeringMetadata.withheldFields||scope.engineeringMetadata.heldStudies||scope.steel==='DETAIL_BUDGET_WITHHELD')doc.LossContract.push({kind:'ENGINEERING_METADATA_SCOPE',severity:'WARNING',message:'See per-field and per-study engineering metadata ledger for withheld, stale, or unavailable historical receipts. Restore exact editable inputs only.'});
 doc.Header[carrier]=extension;
 // Source reference-only geometry is carried in the historical typed source model,
 // not silently projected as a load-bearing current model. Alert about export scope.
 if(model.metadata?.uxml_reference_ids?.length&&!diagnostics.some(d=>d.code==='REFERENCE_GEOMETRY_ONLY'))doc.LossContract.push({kind:'REFERENCE_SCOPE',severity:'WARNING',message:'Reference-only objects retained in source custody; not exported as current steel geometry.',ids:cloneIds(model.metadata.uxml_reference_ids)});
 doc.Header.recipientApplicability={structural:'STRUCTURAL_GEOMETRY_AND_HISTORICAL_ANALYSIS_ONLY',piping:'NOT_FOR_PIPING_ONLY_RECEIVERS',warning:'Legacy v1 carrier is a structural geometry exchange; piping-only readers may misclassify steel. Native v2.1 remains a structural drawing contract. No downstream engineering-result interpretation assumed.'};
 doc.LossContract.push({kind:'DRAWING_QUALIFICATION',severity:'WARNING',message:'Analytical workpoint geometry, no approved physical cut or fabrication detail; native v2.1 publication requires explicit complete drawing contract.'});
 const v=inspectStructuralDocument(doc);if(!v.geometryValid)fail(v.issues.filter(x=>x.severity==='ERROR').map(x=>x.message).join('; '));
 return {document:doc,receipt:{modelDigest:extension.inputModelDigest,geometryDigest:extension.geometryDigest,physicalPieces:pieces.length,analyticalSegments:model.members.length,state:run.state,coverage:scope,diagnostics,sourceBoundResult:authority==='CURRENT_SOURCE_BOUND'}};
}
const cloneIds=x=>[...x].map(String);
export async function restoreWorkbenchRichUxml(doc){
 const exchange=doc.Header?.[carrier];
 if(!exchange||exchange.version!=='steel-sections/workbench-analysis-v1')return {model:null,state:'NOT_PRESENT'};
 if(doc.schemaVersion!==V1)return {model:null,state:'NATIVE_DRAWING_REQUIRES_RECONCILIATION',historicalResult:exchange.run?.state??null,localSolveRequired:true,historicalIntegrity:{state:'HISTORICAL_DRAWING_ONLY',issues:['Native v2.1 consumer drawing and any inherited v1 analysis header are not an exact current editable frame binding.']}};
 if(!inspectStructuralDocument(doc).geometryValid)return {model:null,state:'INVALID_GEOMETRY'};
 if(![1,2].includes(exchange.geometryDigestVersion??1)||await sha(geometrySignature(doc,exchange.geometryDigestVersion??1))!==exchange.geometryDigest)return {model:null,state:'STALE_GEOMETRY',historicalResult:exchange.run?.state??null};
 const segments=doc.Components.flatMap(c=>c.derived?.[memberCarrier]?.sourceSegments??[]);
 const byId=new Map(segments.map(s=>[s.id,s]));
 const order=exchange.physicalToAnalytical.flatMap(x=>x.memberIds);
 if(segments.length!==byId.size||order.length!==segments.length||new Set(order).size!==order.length||order.some(id=>!byId.has(id)))return {model:null,state:'INVALID_SEGMENT_MAPPING'};
 // Preserve original canonical order, which may differ from physical grouping.
 const seq=exchange.inputMemberOrder??order;
 if(seq.length!==segments.length||new Set(seq).size!==seq.length||seq.some(id=>!byId.has(id)))return {model:null,state:'INVALID_SEGMENT_MAPPING'};
 const model={...structuredClone(exchange.inputs),members:seq.map(id=>structuredClone(byId.get(id)))};
 if(await sha(model)!==exchange.inputModelDigest||inspectRawWorkbench(model).length)return {model:null,state:'INPUT_DIGEST_MISMATCH'};
 let historicalIntegrity;try{historicalIntegrity=await inspectEngineeringMetadata(doc,exchange);}catch(e){historicalIntegrity={state:'HISTORICAL_METADATA_INCONSISTENT',issues:[String(e.message||e)],localSolveRequired:true};}
 return {model,state:'EXACT_INPUT_RESTORED',historicalResult:exchange.run?.state??null,historicalIntegrity,localSolveRequired:true};
}
