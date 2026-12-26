import {loadCoverageNotice} from "../workbench-result-metrics.mjs";
// Steel handover is a current canonical model + exact solved receipt, not a
// fabrication drawing, procurement quantity, solver or replacement for Civil.
import {buildWorkbenchSchedules,matchingWorkbenchResult,workbenchScheduleCSV} from '../workbench-report-schedule.mjs';
import {jointMemberAxes,jointCapacityContext} from '../workbench-joint-editor.mjs';
import {utilizationFor} from '../workbench-results-explorer.mjs';
import {ACTION_STATIONS} from '../workbench-result-metrics.mjs';
const finite=Number.isFinite,arr=x=>Array.isArray(x)?x:[],own=(x,k)=>x!=null&&Object.hasOwn(x,k)?x[k]:undefined;
const point=x=>Array.isArray(x)&&x.length===3&&x.every(finite);
const copy=x=>x==null?null:structuredClone(x),clean=x=>x===0?0:x;
const endKeys=['Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm'];
const stationKeys=ACTION_STATIONS.map(([k])=>k);
const sectionKeys=['N_compression_kn','Vy_kn','Vz_kn','T_knm','M_major_knm','M_minor_knm'];
const vector=(keys,values)=>Object.fromEntries(keys.map((k,i)=>[k,clean(values[i])]));
const read=(keys,x)=>keys.map(k=>own(x,k));
const complete=x=>Array.isArray(x)&&x.every(finite);
const pair=(a,b)=>JSON.stringify([a,b]);
const index=(rows,key)=>{const map=new Map();for(const r of arr(rows)){const k=key(r);if(!map.has(k))map.set(k,[]);map.get(k).push(r);}return map};
const duplicate=(rows,key)=>[...index(rows,key)].filter(([,v])=>v.length!==1).map(([k])=>k);
const END_BASIS='Local nodal member-end forces [Fx,Fy,Fz,Mx,My,Mz] i then j; member-on-node sign opposite; not cut actions.';
const FACE_BASIS='Member-on-connection at explicit face; F in kN, M in kNm. Plane axes normal/u/v; positive normal toward member for x face.';
const CUT_BASIS='Concurrent native local member cut samples; N positive compression; local axes i→j. Section axes retained separately if supplied. Not nodal end actions, not a continuous envelope.';

// Section mass comes from the existing model-bound schedule, never a guessed
// profile density or geometry. Physical spans are analytical centreline groups;
// no fabrication cut length, stock, holes, copes, weld/bolt quantity or mass.
export function buildSteelHandover(model,sectionRows=[],bound=null,{maxActionRows=150000,modelDigest=null,sectionSourceDigest=null,sourceWarning=null}={}){
 if(!Number.isInteger(maxActionRows)||maxActionRows<0||maxActionRows>500000)throw Error('Invalid steel handover action row budget');
 const schedule=buildWorkbenchSchedules(model,sectionRows);
 const payload=matchingWorkbenchResult(model,bound),body=payload&&!payload.resultExport?payload.result:null;
 const members=[],spans=[],connections=[],ends=[],stations=[],holds=[];
 const coupledHold=!!Object.keys(body?.coupled_sleeper_studies??{}).length;
 const hold=(category,reason,more={})=>holds.push({category,reason,...more});
 if(coupledHold)hold('RESULT','Rigid support reference only; separately exported coupled study has no code qualification.');
 if(!body)hold('RESULT',sourceWarning||'Exact current solved snapshot unavailable; geometry and quantities only; no current signed steel demands.');
 if(schedule.totals.topologyHold)hold('GEOMETRY',schedule.totals.topologyHold);
 hold('FABRICATION','Analytical workpoints and source member mass only; cut lengths, stock quantities, connection parts and fabrication approval require reconciled detailed source drawings.');
 const memberIndex=index(model.members,m=>m?.id),portIndex=index(model.joint_ports,p=>p?.id),bySpan=index(schedule.members,m=>m.span);
 const marks=new Map(),markOwners=new Map();
 for(const s of schedule.physicalSpans){
  const rows=bySpan.get(s.id)??[];
  const src=rows.map(r=>memberIndex.get(r.id)?.length===1?memberIndex.get(r.id)[0].provenance?.source_mark:null);
  const supplied=src.filter(v=>typeof v==='string'&&v.trim());
  const exact=supplied.length===rows.length&&supplied.length>0&&new Set(supplied).size===1;
  const mark=exact?supplied[0]:s.id;
  if(exact){if(!markOwners.has(mark))markOwners.set(mark,[]);markOwners.get(mark).push(s.id);}
  const markBasis=exact?'SOURCE_MEMBER_MARK':'PHYSICAL_SPAN_ID_NOT_FABRICATION_MARK';
  marks.set(s.id,{mark,markBasis});
  spans.push({...copy(s),mark,markBasis,cutLengthM:null,quantityBasis:'DECLARED_PHYSICAL_SPAN_GEOMETRY_NOT_CUT_PIECE_COUNT'});
  if(s.warning)hold('QUANTITY',s.warning,{physicalSpanId:s.id});
  if(supplied.length&&!exact)hold('IDENTITY','Source marks are mixed or incomplete; stable span ID displayed instead of inventing a fabrication mark.',{physicalSpanId:s.id});
 }
 for(const [mark,owners] of markOwners)if(owners.length>1)hold('IDENTITY','Same supplied mark occurs on multiple distinct spans; preserve all IDs, not a merged fabrication item.',{mark,physicalSpanIds:owners});
 const incident=new Map();const add=(port,r)=>{if(!incident.has(port))incident.set(port,[]);incident.get(port).push(r);};
 for(const r of schedule.members){
  const m=memberIndex.get(r.id)?.length===1?memberIndex.get(r.id)[0]:null;
  const axes=m&&r.length!==null?jointMemberAxes(m):null;
  const mark=marks.get(r.span)??{mark:r.span,markBasis:'PHYSICAL_SPAN_ID_NOT_FABRICATION_MARK'};
  const steel=body&&m?utilizationFor(body,m.id):{status:'NOT_RUN_OR_STALE',ur:null,combo:null,lowerBound:false};
  const row={...copy(r),...mark,cutLengthM:null,sectionMassBasis:'centreline length × source section kg/m; not gross cut mass',localAxes:copy(axes),sourceMemberMark:m?.provenance?.source_mark??null,
   steelCheck:{...steel,scope:coupledHold?'Rigid reference only; coupled resistance NOT_EVALUATED':'Reported member resistance screen; not release approval'}};
  members.push(row);
  // Geometry source remains in the register even when dimensions or identity
  // are held; never use an ambiguous member or unknown local axes for demand CSV.
  if(r.geometry)hold('GEOMETRY',r.geometry,{memberId:r.id});
  if(!axes)hold('AXES','Exact native member-local axes unavailable; signed vectors withheld.',{memberId:r.id});
  if(r.mass===null)hold('QUANTITY','Centreline member mass unresolved; known subtotal only.',{memberId:r.id});
  if(r.identity?.includes('unverified')&&r.mass!==null)hold('QUANTITY','Custom section mass is a declared unverified source quantity; procurement not approved.',{memberId:r.id});
  if(body&&steel.status==='NOT_EVALUATED')hold('RESISTANCE','Member resistance explicitly not evaluated.',{memberId:r.id});
  if(m){add(r.ni,{member:m,end:'i',row,portId:r.ni});add(r.nj,{member:m,end:'j',row,portId:r.nj});}
 }
 const supports=index(model.supports,s=>s?.port_id),dupSupportIds=new Set(duplicate(model.supports,s=>s?.id));
 const defs=index(model.design_opts?.joint_connection_checks,s=>pair(s?.member_id,s?.end));
 const solvedDefs=index(body?.component_design?.joint_connections?.checks,s=>pair(s?.member_id,s?.end));
 const memberById=new Map(members.map(m=>[m.id,m]));
 // Explicit model-port and member-end connection declarations only. There is
 // no inferred bolt pattern, effective weld, connection type or face transport.
 for(const [portId,linked] of incident){
  const pp=portIndex.get(portId),p=pp?.length===1?pp[0]:null,ss=supports.get(portId)??[];
  for(const end of linked){
   const k=pair(end.member.id,end.end),declared=defs.get(k)??[],checked=solvedDefs.get(k)??[];
   const support=ss.length===1&&!dupSupportIds.has(ss[0].id)?ss[0]:null,internal=linked.length>1&&!ss.length;
   const scope=ss.length?'SUPPORT_INTERFACE':internal?'INTERNAL_JOINT':'TERMINAL_END';
   if(!p||pp.length!==1||end.row.length===null){hold('CONNECTION','Member end / port identity or current geometry is ambiguous.',{memberId:end.member.id,end:end.end,portId});continue;}
   if(ss.length&&!support)hold('CONNECTION','Support identity is ambiguous; no individual capacity result assigned.',{memberId:end.member.id,end:end.end,portId});
   if(declared.length>1||checked.length>1)hold('CONNECTION','Duplicate member-end declaration or result; no unique physical check assigned.',{memberId:end.member.id,end:end.end,portId});
   if(declared.length===1&&!internal)hold('CONNECTION','Declared physical joint check retained, but end is not a uniquely identified non-baseplate internal joint.',{memberId:end.member.id,end:end.end,portId});
   // Re-use exact context/reconfirmation checks for physical definitions.
   // For ordinary unconfigured ends avoid quadratic model scans.
   const uniqueDefinition=internal&&declared.length===1?declared[0]:null;
   const supportResult=body&&support?own(body.component_design?.connections,support.id):null;
   let context=uniqueDefinition?jointCapacityContext(model,portId,end.member,end.end,body):null;
   if(context?.freshness==='RECONFIRM_REQUIRED')hold('CONNECTION',context.reason,{memberId:end.member.id,end:end.end,portId});
   const sourceRecord=body&&uniqueDefinition&&checked.length===1&&checked[0].port_id===portId&&context?.freshness==='CURRENT_RESULT'?checked[0]:null;
   const connectionStatus=supportResult?.status??context?.status??'NOT_EVALUATED';
   const reason=supportResult?.reason??context?.reason??(scope==='TERMINAL_END'?'Terminal port intent only; no external attachment assumed.':'No unique current resistance definition/check for this connection.');
   const flags=end.member.pinned?(end.end==='i'?[false,false,false,true,true,true]:[false,false,false,false,true,true]):arr(end.member['releases_'+end.end]);
   const cases=[];
   if(sourceRecord)for(const [combo,c] of Object.entries(sourceRecord.cases??{})){
    // Keep exact signed face result only if the same declared current ULS case exists.
    if(sourceRecord.basis!==FACE_BASIS||!own(body.combination_factors?.ULS,combo)||!Array.isArray(c?.face_actions)||c.face_actions.length!==6||!complete(c.face_actions)){
      hold('CONNECTION_ACTION','Complete signed named connection face record unavailable.',{memberId:end.member.id,end:end.end,portId,comboId:combo});continue;
    }
    const eq=own(body.equilibrium_by_combo,combo)?.status??'NOT_EVALUATED';
    cases.push({comboId:combo,factors:copy(own(body.combination_factors.ULS,combo)),plane:sourceRecord.plane??null,
      offsetNUVmm:copy(sourceRecord.offset_nuv_mm),basis:sourceRecord.basis??null,
      faceActionsNUV:copy(c.face_actions.map(clean)),components:['Fn_kn','Fu_kn','Fv_kn','Mn_knm','Mu_knm','Mv_knm'],
      equilibriumStatus:eq,jointBalanceStatus:c.joint_balance?.status??'NOT_EVALUATED',status:c.status??'NOT_REPORTED',
      resistanceScreenUR:finite(c.ur)&&c.ur>=0&&['PASS','REVIEW','FAIL'].includes(c.status)&&eq==='PASS'&&c.joint_balance?.status==='PASS'?c.ur:null,
      sourceReason:c.reason??null,
      boundedConnectionEvidence:c.source_record&&eq==='PASS'&&c.joint_balance?.status==='PASS'?{source:copy(c.source_record),checks:copy(c.clause_checks),elasticGroup:copy(c.elastic_group),platePlies:copy(c.plate_plies),fit:copy(c.fit),held:copy(c.held),fabricationAuthority:'NONE'}:null});
   }
   const bp=support?.baseplate;
   const bpDetail=bp?{B_mm:bp.plate_B_mm??null,L_mm:bp.plate_L_mm??null,t_mm:bp.plate_t_mm??null,boltCount:bp.n_bolts??null,boltDia:bp.bolt_dia??null,boltGrade:bp.bolt_grade??null,edge_mm:bp.edge_dist_mm??null,detailRef:bp.detail_reference??null}:null;
   if(scope!=='TERMINAL_END'&&!supportResult&&(!sourceRecord||connectionStatus==='NOT_EVALUATED'))hold('CONNECTION','Physical connection resistance/geometry not independently released.',{memberId:end.member.id,end:end.end,portId});
   connections.push({memberId:end.member.id,mark:end.row.mark,end:end.end,portId,positionM:point(p.xyz_m)?copy(p.xyz_m):null,
    connectionKind:p.connection_kind??null,spec:p.spec??null,scope,portEccentricityM:copy(p.eccentric_offset_xyz_m),portReleases:copy(p.releases_6dof),
    portStiffness:copy(p.stiffness_6dof),memberEndReleases:flags.length===6&&flags.every(v=>typeof v==='boolean')?copy(flags):null,
    releaseBasis:end.member.pinned?'LEGACY_PINNED_OVERRIDE':'EXPLICIT_MEMBER_RELEASES',
    connectedEnds:linked.map(x=>({memberId:x.member.id,end:x.end})),supportId:support?.id??null,supportOrientation:support?.orientation??null,
    supportRestraints:copy(support?.restraint_6dof),baseplate:bpDetail,declaredPhysicalDefinitions:copy(declared),geometryAuthority:'MODEL_DECLARATIONS_ONLY',
    reportedResistanceStatus:connectionStatus,reason,sourceFreshness:context?.freshness??(body?'CURRENT_RESULT_NOT_QUALIFIED':'NO_CURRENT_RESULT'),faceCases:cases});
  }
 }
 for(const [k,definitions] of defs){const [id,end]=JSON.parse(k);if(!memberById.has(id)||!['i','j'].includes(end))hold('CONNECTION','Unresolved declared member-end definition; not mapped to arbitrary current member.',{declarations:copy(definitions)});}
 const counts={declaredMemberCases:0,completeEndCases:0,endRowsWritten:0,endRowsWithheldBudget:0,missingEndCases:0,
  stationCasesReported:0,stationRowsWritten:0,stationRowsWithheldBudget:0,missingULSStationCases:0,invalidStationRows:0};
 if(body){
  const groups=body.combination_factors??{};
  const named=['ULS','SLS'].flatMap(group=>Object.keys(groups[group]??{}).map(id=>({group,id,factors:groups[group][id]})));
  const duplicateCombos=new Set(duplicate(named,c=>c.id)),namedIds=new Set(named.map(c=>c.id));
  if(!named.length)hold('DEMAND','No declared solved ULS/SLS combination identities; end and cut tables withheld.');
  for(const id of duplicateCombos)hold('DEMAND','Combination identity appears in both ULS/SLS groups; not assigned an ambiguous load basis.',{comboId:id});
  if(body.member_end_action_basis!==END_BASIS)hold('DEMAND','Unknown or missing native nodal end-action basis; no reinterpretation or sign reversal attempted.');
  for(const id of Object.keys(body.member_local_end_actions??{}))if(!namedIds.has(id))hold('DEMAND','End action case is not declared in solved combination factors; withheld.',{comboId:id});
  for(const row of members){
   const m=memberIndex.get(row.id)?.length===1?memberIndex.get(row.id)[0]:null;
   if(!m||!row.localAxes||row.length===null)continue;
   const sourceMember=own(body.members,row.id);
   for(const {group,id,factors} of named){
    if(duplicateCombos.has(id))continue;
    counts.declaredMemberCases++;
    const eq=own(body.equilibrium_by_combo,id)?.status??'NOT_EVALUATED';
    const frame=body.frame_analysis_status??'NOT_EVALUATED',steel=body.steel_design?.status??'NOT_EVALUATED';
    const loadBasisStatus=body.load_case_coverage?.design_basis_status??'NOT_REPORTED',loadHold=!!loadCoverageNotice(body.load_case_coverage);
    const frameHold=eq!=='PASS'||!['PASS','REVIEW'].includes(frame);const state=frameHold||loadHold||coupledHold?'REVIEW_DIAGNOSTIC':'REPORTED_CONCURRENT';
    const reuseDisposition=frameHold?'DIAGNOSTIC_ONLY_FRAME_OR_EQUILIBRIUM_NOT_PASS':loadHold?'DIAGNOSTIC_ONLY_LOAD_BASIS_UNQUALIFIED':coupledHold?'DIAGNOSTIC_ONLY_RIGID_REFERENCE_COUPLED_STUDY':'REVIEW_ONLY_NOT_DESIGN_APPROVAL';
    const shared={memberId:row.id,physicalSpanId:row.span,mark:row.mark,group,comboId:id,factors:copy(factors),
      method:body.analysis_method??'NOT_REPORTED',inputSha256:payload.input_sha256,equilibriumStatus:eq,status:state,frameAnalysisStatus:frame,steelDesignStatus:steel,loadBasisStatus,reuseDisposition};
    const raw=own(own(body.member_local_end_actions,id),row.id);
    if(body.member_end_action_basis===END_BASIS&&Array.isArray(raw)&&raw.length===12&&complete(raw)){
     counts.completeEndCases++;
     if(ends.length+2<=maxActionRows)for(const [i,end] of ['i','j'].entries()){
      const v=raw.slice(i*6,i*6+6);
      ends.push({...shared,end,portId:end==='i'?row.ni:row.nj,positionM:end==='i'?copy(row.a):copy(row.b),basis:END_BASIS,
       nodalMemberEndActions:vector(endKeys,v),memberOnNodeActions:vector(endKeys,v.map(x=>-x))});
     }else counts.endRowsWithheldBudget+=2;
    }else{counts.missingEndCases++;hold('END_ACTION','Complete named 12-component native end record unavailable; no partial or envelope substitution.',{memberId:row.id,group,comboId:id});}
    const ss=own(own(sourceMember?.combo_forces,id),'signed_station_actions');
    if(!Array.isArray(ss)||!ss.length){if(group==='ULS')counts.missingULSStationCases++;continue;}
    counts.stationCasesReported++;
    for(const s of ss){
     const local=read(stationKeys,s?.local),section=read(sectionKeys,s?.section);
     if(!finite(s?.x_m)||!finite(s?.fraction)||s.x_m<0||s.x_m>row.length+1e-6||s.fraction<0||s.fraction>1||Math.abs(s.x_m-s.fraction*row.length)>1e-6||!complete(local)){
      counts.invalidStationRows++;continue;
     }
     if(stations.length>=maxActionRows){counts.stationRowsWithheldBudget++;continue;}
     stations.push({...shared,stationM:s.x_m,fraction:s.fraction,sampleSide:s.sample_side??'NOT_REPORTED',basis:CUT_BASIS,
      localCut:vector(stationKeys,local),sectionCut:complete(section)?vector(sectionKeys,section):null});
    }
   }
  }
  if(counts.missingULSStationCases||counts.invalidStationRows)hold('STATION_ACTION','Some ULS member/cases or cut samples unavailable/incomplete; only actual complete named cuts shown.',{missingCases:counts.missingULSStationCases,invalidRows:counts.invalidStationRows});
  if(counts.endRowsWithheldBudget||counts.stationRowsWithheldBudget)hold('ACTION_BUDGET','Bounded handover export; retain full analysis JSON separately for omitted source records.',{endRowsOmitted:counts.endRowsWithheldBudget,stationRowsOmitted:counts.stationRowsWithheldBudget,maxRowsPerTable:maxActionRows});
 }
 counts.endRowsWritten=ends.length;counts.stationRowsWritten=stations.length;
 return {schema:'steel-sections/steel-handover-v1',projectId:model.project_id,modelRevision:model.revision??null,modelDigest,
  resultInputSha256:body?payload.input_sha256:null,resultHashes:body?copy(payload.hashes):null,
  status:body?'SOURCE_BOUND_STEEL_HANDOVER_NOT_DESIGN_APPROVAL':'GEOMETRY_ONLY_NOT_RUN_OR_STALE',
  codeBasis:model.code_basis??null,grade:model.grade??null,modelAxes:copy(model.axes),
  sectionSourceDigest,
  units:{coordinates:'m',mass:'kg',force:'kN',moment:'kN·m',rotation:'degree'},
  resultBasis:coupledHold?'RIGID_REFERENCE_ONLY_COUPLED_STUDY':'ORDINARY_FRAME_RESULT',method:body?.analysis_method??null,frameAnalysisStatus:body?.frame_analysis_status??'NOT_EVALUATED',steelDesignStatus:body?.steel_design?.status??'NOT_EVALUATED',
  materialStiffnessBasis:body?copy(body.material_stiffness_basis):copy(model.metadata?.elastic_modulus_basis),
  combinationFactors:body?copy(body.combination_factors):null,loadCaseCoverage:body?copy(body.load_case_coverage):null,sourceModelGaps:body?copy(body.model_gaps):null,nativeDiagramCoverage:body?copy(body.member_diagram_fields?.coverage):null,actionCoverage:{...counts,stationBasis:CUT_BASIS,stationAvailability:'Actual supplied sampled cuts only (native standard result typically provides ULS cut samples). SLS continuous field recovery, other cases and native polynomials remain in full analysis JSON; not fabricated here.'},
  members,physicalSpans:spans,takeoff:schedule.takeoff,quantityTotals:schedule.totals,connections,endActions:ends,stationActions:stations,holds,
  warning:'DRAFT — not for construction or procurement. Physical spans are analytical grouping, not fabricated pieces. Signed end, sampled cut and explicit connection face components use different frames/datum; never equate them or reconstruct concurrent loads from envelope extrema.'};
}
const csv=v=>{let s=typeof v==='object'&&v!==null?JSON.stringify(v):String(v??'');if(typeof v==='string'&&/^[\s\u0000-\u001f]*[=+\-@]/u.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'};
const lines=rows=>rows.map(r=>r.map(csv).join(',')).join('\r\n');
export function steelHandoverCSV(report,kind='actions'){
 if(kind==='mto')return workbenchScheduleCSV('takeoff',{takeoff:report.takeoff});
 if(kind==='members'){
  const keys=['id','span','mark','markBasis','section','grade','role','ni','nj','a','b','length','massPerM','mass','cutLengthM','identity','source','sourceLine','binding','rotation','rotated90','endI','endJ','geometry'];
  return lines([['member','physical span','member mark / identifier','mark basis','section','grade','role','i port','j port','i XYZ m','j XYZ m','centreline length m','mass per m kg/m','centreline estimate kg','cut length m (not supplied)','section identity','section source','source locator','source SHA-256','rotation deg','rotated 90 properties','i releases','j releases','geometry hold','screen status','governing UR (reported)','governing case (reported)'],
   ...report.members.map(r=>[...keys.map(k=>r[k]),r.steelCheck.status,r.steelCheck.ur,r.steelCheck.combo])]);
 }
 if(kind==='connections')return lines([['member','mark','end','port','position XYZ m','scope','declared connection kind','declared spec','member release flags','port eccentricity m','support ID','support orientation','baseplate declaration','physical definitions JSON','reported screen status','source freshness','reason','face cases (JSON; signed N/U/V basis)'],
  ...report.connections.map(r=>[r.memberId,r.mark,r.end,r.portId,r.positionM,r.scope,r.connectionKind,r.spec,r.memberEndReleases,r.portEccentricityM,r.supportId,r.supportOrientation,r.baseplate,r.declaredPhysicalDefinitions,r.reportedResistanceStatus,r.sourceFreshness,r.reason,r.faceCases])]);
 if(kind!=='actions')throw Error('Unknown steel handover CSV kind');
 const common=r=>[r.memberId,r.physicalSpanId,r.mark,r.group,r.comboId,r.factors,r.basis,r.equilibriumStatus,r.status,r.method,r.inputSha256];
 const disposition=r=>[r.loadBasisStatus??report.loadCaseCoverage?.design_basis_status??'NOT_REPORTED',r.frameAnalysisStatus??report.frameAnalysisStatus??'NOT_EVALUATED',r.steelDesignStatus??report.steelDesignStatus??'NOT_EVALUATED',r.reuseDisposition??'DIAGNOSTIC_ONLY_UNQUALIFIED_SOURCE'];
 return lines([['member','physical span','mark','group','named combination','combination factors','basis','equilibrium','coverage','solver method','solved input SHA-256','kind','end','port','station m','station fraction','sample side','nodal Fx kN','cut N compression kN','local Fy kN','local Fz kN','local Mx kNm','local My kNm','local Mz kNm','section N compression kN','section Vy kN','section Vz kN','section torsion kNm','section M major kNm','section M minor kNm','load basis status','frame analysis status','steel design status','reuse disposition'],
  ...report.endActions.map(r=>[...common(r),'NODAL_MEMBER_END',r.end,r.portId,null,null,null,r.nodalMemberEndActions.Fx_kn,null,...endKeys.slice(1).map(k=>r.nodalMemberEndActions[k]),...Array(6).fill(null),...disposition(r)]),
  ...report.stationActions.map(r=>[...common(r),'SAMPLED_MEMBER_CUT',null,null,r.stationM,r.fraction,r.sampleSide,null,...stationKeys.map(k=>r.localCut[k]),...sectionKeys.map(k=>r.sectionCut?.[k]??null),...disposition(r)])]);
}
// Compact analytical centreline plan/elevation, not cut geometry. All valid
// member segments drawn; label count bounded for legibility.
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'})[c]);
const f=x=>Number.isFinite(x)?Number(x.toFixed(3)):0;
export function steelFramingPlanSVG(report,{maxLabels=48}={}){
 const rows=report.members.filter(r=>r.length!==null&&point(r.a)&&point(r.b)),p=rows.flatMap(r=>[r.a,r.b]);
 const out=['<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297"><style>text{font:3px Arial,sans-serif;fill:#163951}.title{font-size:6px;font-weight:bold}.head{font-size:4px;font-weight:bold}.warn{fill:#a44917;font-weight:bold}.member{stroke:#205b7d;stroke-width:.6}.pt{fill:#205b7d}</style><rect x="2" y="2" width="416" height="293" fill="white" stroke="#53677a"/>',
  '<text x="9" y="11" class="title">'+esc(report.projectId)+' — STEEL CENTRELINE HANDOVER</text><text x="411" y="11" text-anchor="end" class="warn">DRAFT / NOT FOR FABRICATION</text>',
  '<text x="9" y="17">'+esc(report.status)+' • '+rows.length+' analytical segments shown; '+(report.members.length-rows.length)+' geometry holds omitted</text>'];
 for(const [axis,label,x0,y0] of [[2,'PLAN X–Z',10,25],[1,'ELEVATION X–Y',215,25]]){
  const xs=p.map(v=>v[0]),ys=p.map(v=>v[axis]),xmin=xs.length?Math.min(...xs):0,xmax=xs.length?Math.max(...xs):0,ymin=ys.length?Math.min(...ys):0,ymax=ys.length?Math.max(...ys):0;
  const scale=Math.max((xmax-xmin)*1000/178,(ymax-ymin)*1000/205,1),X=v=>x0+10+1000*(v[0]-xmin)/scale,Y=v=>y0+15+1000*(ymax-v[axis])/scale;
  out.push('<rect x="'+x0+'" y="'+y0+'" width="195" height="235" fill="none" stroke="#a1b2bf" stroke-width=".3"/>','<text x="'+(x0+2)+'" y="'+(y0+7)+'" class="head">'+label+'  1:'+f(scale)+'</text>');
  const labelled=new Set();
  for(const r of rows){
   const a=[X(r.a),Y(r.a)],b=[X(r.b),Y(r.b)];
   if(Math.hypot(b[0]-a[0],b[1]-a[1])<.1)out.push('<circle class="pt" cx="'+f(a[0])+'" cy="'+f(a[1])+'" r="1"/>');
   else out.push('<line class="member" x1="'+f(a[0])+'" y1="'+f(a[1])+'" x2="'+f(b[0])+'" y2="'+f(b[1])+'"/>');
   if(labelled.size<maxLabels&&!labelled.has(r.span)){labelled.add(r.span);out.push('<text x="'+f((a[0]+b[0])/2+1)+'" y="'+f((a[1]+b[1])/2-1)+'">'+esc(r.mark)+'</text>');}
  }
 }
 out.push('<text x="9" y="269">'+report.physicalSpans.length+' analytical span groups • '+f(report.quantityTotals.knownLength)+' m known centreline length • '+f(report.quantityTotals.knownMass)+' kg known estimate; not a cut quantity.</text>',
 '<text x="9" y="277" class="warn">Profile outlines, setbacks, hole patterns, welds and fabrication cuts not represented. See declared steel connections and source-bound data.</text>','</svg>');
 return out.join('');
}
