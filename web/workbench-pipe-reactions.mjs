import {pipeCustodyIssues,createPipeHypotheticalScenario} from "./workbench-pipe-custody.mjs";
// Read-only PipeComponentData result adapter. No source mutation; no design defaults.
import {readDelimitedRecords,validateBulkLoadRegister,applyBulkLoadRegister} from './workbench-bulk-load-register.mjs';
import {MEMBER_LOAD_COMPONENTS as AXES,parseSignedLoadTuple} from './workbench-load-editor.mjs';

const ABSOLUTE=new Set(['SUS','SUS2','OPE1','OPE2','HYD']);
const SOURCE_COLS=['supportOnPipe_Fx_N','supportOnPipe_Fy_N','supportOnPipe_Fz_N','supportOnPipe_Mx_Nmm','supportOnPipe_My_Nmm','supportOnPipe_Mz_Nmm'];
const CSV_FIELDS='inputFingerprint,freshness,resultStatus,solver,caseBasis,entityType,entityId,sourceComponentId,sourceLineRef,dx_mm,dy_mm,dz_mm,rx_rad,ry_rad,rz_rad,supportOnPipe_Fx_N,supportOnPipe_Fy_N,supportOnPipe_Fz_N,supportOnPipe_Mx_Nmm,supportOnPipe_My_Nmm,supportOnPipe_Mz_Nmm,stress_MPa,ratio,peakStressMemberId,peakRatioMemberId,caseId,rangeFrom,rangeTo,stressBasis,station_mm,allowable_MPa,Sc_MPa,ScSource,Sh_MPa,ShBasis,ShSource,allowableEquation,testAllowableSource,assessment,notes'.split(',');
const LIMIT=5000,MAX_BYTES=20_000_000;
const fail=m=>{throw Error(m);};
const validText=s=>typeof s==='string'&&s.trim()===s&&s.length>0&&!/[\u0000-\u001f\u007f]/u.test(s);
const validFingerprint=s=>typeof s==='string'&&/^[a-f0-9]{8}$/u.test(s);
const validNumber=(x)=>typeof x==='number'&&Number.isFinite(x);
const finiteText=x=>typeof x==='string'&&/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/u.test(x)&&Number.isFinite(Number(x))&&!(Number(x)===0&&/[1-9]/u.test(x.split(/[eE]/u)[0]));
const canonicalNum=x=>x===0?0:x;
const pair=(a,b)=>JSON.stringify([a,b]);
export const PIPE_CASE_PREFIX='PCD_';
// Proper right-handed rotations, applied equally to force and axial moment.
export const PIPE_AXES=Object.freeze({
  'zup-x':{label:'Source +X → steel +X; +Z → +Y; +Y → −Z',rotate:([x,y,z])=>[x,z,-y]},
  'zup-z':{label:'Source +X → steel +Z; +Z → +Y; +Y → +X',rotate:([x,y,z])=>[y,z,x]},
  'zup-negx':{label:'Source +X → steel −X; +Z → +Y; +Y → +Z',rotate:([x,y,z])=>[-x,z,y]},
  'zup-negz':{label:'Source +X → steel −Z; +Z → +Y; +Y → −X',rotate:([x,y,z])=>[-y,z,-x]},
});
export function pipeLoadOnSteel(raw,axes){
  if(!Array.isArray(raw)||raw.length!==6||!raw.every(validNumber))fail('All six concurrent finite actions are required; blank is not zero.');
  const t=Object.hasOwn(PIPE_AXES,axes)&&PIPE_AXES[axes];if(!t)fail('Confirm a verified right-handed source-to-steel axis mapping.');
  const out=[...t.rotate(raw.slice(0,3)).map(x=>-x/1000),...t.rotate(raw.slice(3)).map(x=>-x/1e6)];
  if(out.some(x=>!validNumber(x))||out.some((x,i)=>x===0&&[...t.rotate(raw.slice(0,3)),...t.rotate(raw.slice(3))][i]!==0))fail('Action unit conversion is outside finite representable range.');
  return out.map(canonicalNum);
}
function rowReasons(row){
  const reasons=[];
  if(row.freshness!=='DONE')reasons.push('Source export is not DONE (stale or incomplete).');
  if(row.solver!=='piping-load-cases')reasons.push('Source solver is outside the verified case-export contract.');
  if(!validFingerprint(row.fingerprint))reasons.push('Missing or unsupported input fingerprint.');
  if(!validText(row.node)||!validText(row.caseId))reasons.push('Exact source node and case identity required.');
  if(!ABSOLUTE.has(row.caseId)||row.from||row.to)reasons.push('Signed range or unsupported case; not an absolute concurrent action.');
  if(row.status!=='CALCULATED'||row.ok===false)reasons.push('Source case is not CALCULATED.');
  if(!Array.isArray(row.raw)||row.raw.length!==6||!row.raw.every(validNumber))reasons.push('Incomplete six-action vector (blank is not zero); free/displacement-only node is not a load.');
  return reasons;
}
function csvRows(text){
  const records=readDelimitedRecords(text.replace(/^\uFEFF/u,''),',');
  const head=records[0]?.cells;
  if(!head||head.length!==CSV_FIELDS.length||new Set(head).size!==head.length||!CSV_FIELDS.every(k=>head.includes(k)))fail('Use an original PipeComponentData ISO result CSV with exact current result-export headers.');
  const rows=[]; let ignored=0;
  for(const {line,cells} of records.slice(1)){
    if(cells.length!==head.length)fail('Malformed source CSV record at line '+line+'.');
    const v=Object.fromEntries(head.map((k,i)=>[k,cells[i]]));
    if(v.entityType!=='NODE'){ignored++;continue;}
    rows.push({node:v.entityId,caseId:v.caseId,fingerprint:v.inputFingerprint,freshness:v.freshness,solver:v.solver,status:v.resultStatus,
      from:v.rangeFrom,to:v.rangeTo,sourceComponentId:v.sourceComponentId,sourceLineRef:v.sourceLineRef,
      sourceTag:null,sourceXYZmm:null,raw:SOURCE_COLS.map(k=>finiteText(v[k])?Number(v[k]):null),sourceLine:line,
      sourceBasis:v.caseBasis,ok:v.resultStatus==='CALCULATED'&&v.assessment==='CALCULATED'&&v.caseBasis===v.caseId});
  }
  return {rows,ignored};
}
function jsonRows(text){
  const x=JSON.parse(text.replace(/^\uFEFF/u,''));
  if(x?.identity?.kind!=='solve'||x.identity.mode!=='ISO_CASES'||x.identity.profileVersion!=='iso-existing-solver/v1'||
     x.units?.force!=='N'||x.units?.moment!=='N·mm'||x.units?.displacement!=='mm'||!x.cases||Array.isArray(x.cases)||
     typeof x.cases!=='object')fail('Original ISO_CASES JSON result receipt with N, N·mm and mm required.');
  const nodes=x.raw?.readiness?.geometry?.nodes;
  if(!Array.isArray(nodes)||!nodes.length)fail('Original source JSON node geometry is missing.');
  const geo=new Map();
  for(const n of nodes){
    if(!validText(n.id)||geo.has(n.id))fail('Missing or duplicate original source node identity.');
    geo.set(n.id,n);
  }
  const rows=[];
  for(const [caseId,c] of Object.entries(x.cases)){
    if(!c||typeof c!=='object'||!c.nodeReactions||typeof c.nodeReactions!=='object'||Array.isArray(c.nodeReactions))fail('Malformed source case '+caseId+'.');
    const ids=new Set([...Object.keys(c.nodeReactions),...Object.keys(c.nodeDisplacements||{})]);
    for(const node of ids){
      const g=geo.get(node);
      if(!g)fail('Source reaction/displacement references unknown source node '+node+'.');
      const xyz=[g.x,g.y,g.z];
      rows.push({node,caseId,fingerprint:x.identity.inputFingerprint,freshness:x.status,solver:c.solverId,status:c.status,
        from:c.from??null,to:c.to??null,sourceTag:g.meta?.isoSupport?.tag??null,sourceXYZmm:xyz.every(validNumber)?xyz:null,
        sourceComponentId:g.meta?.sourceComponentId??null,sourceLineRef:g.meta?.sourceLineRef??null,
        raw:Array.isArray(c.nodeReactions[node])?[...c.nodeReactions[node]]:null,sourceBasis:c.caseId,ok:c.ok===true&&c.caseId===caseId});
    }
  }
  return {rows,ignored:0};
}
/** Parses file without interpreting case extrema, free nodes, range or stale results as forces. */
export function readPipeReactionSource(text,{fileName,sha256}){
  if(typeof text!=='string'||text.length>MAX_BYTES||!validText(fileName)||!(/^[a-f0-9]{64}$/u.test(sha256)))fail('Valid original source file and SHA-256 required (20 MB maximum).');
  const format=text.trimStart().startsWith('{')?'JSON':'CSV';
  const {rows,ignored}=format==='JSON'?jsonRows(text):csvRows(text);
  if(!rows.length||rows.length>LIMIT)fail('No source node cases, or exceeds '+LIMIT+' node-case rows per reviewed import.');
  const fingerprints=new Set(rows.map(r=>r.fingerprint)),freshness=new Set(rows.map(r=>r.freshness));
  if(fingerprints.size!==1||freshness.size!==1)fail('Mixed source job fingerprints or freshness states; use one original export.');
  const totals=new Map();
  for(const r of rows)totals.set(pair(r.node,r.caseId),(totals.get(pair(r.node,r.caseId))||0)+1);
  for(const r of rows){
    r.reasons=rowReasons(r);
    if(totals.get(pair(r.node,r.caseId))!==1)r.reasons.push('Duplicate source node and case; cannot choose a row silently.');
  }
  return {format,fileName,sha256,fingerprint:rows[0].fingerprint,freshness:rows[0].freshness,rows,ignored};
}
export function defaultPipeCase(source,caseId){return PIPE_CASE_PREFIX+source.fingerprint+'_'+caseId;}
function targetMoment(converted,ref,offset){
  const f=converted.slice(0,3),m=converted.slice(3);
  const [x,y,z]=offset.map(v=>v/1000),[fx,fy,fz]=f;
  return ref==='interface'?[m[0]+y*fz-z*fy,m[1]+z*fx-x*fz,m[2]+x*fy-y*fx].map(canonicalNum):m;
}
const allCases=model=>new Set((model.interface_loads||[]).flatMap(l=>Object.keys(l.actions_by_case||{})));
const receiptRecords=model=>{
  const records=model.metadata?.pipe_reaction_imports;
  if(records==null)return [];
  if(!Array.isArray(records)||records.some(r=>r?.schema!=='pcd-review-v1'||!r.source||!Array.isArray(r.rows)||!Array.isArray(r.loadSnapshots)||r.rows.some(v=>!v||typeof v.loadId!=='string')||r.loadSnapshots.some(v=>!v||typeof v.id!=='string')))fail('Saved pipe import receipt metadata is invalid. Review or restore the original project before a new import.');
  return records;
};
/** One independently reviewed mapping per source node, one dedicated case per absolute source case. */
export function previewPipeReactionImport(model,source,{axes,caseMappings,nodeMappings,confirmed}){
  if(model.metadata?.pipe_hypothetical_scenario)fail("Use a separate actual project for source import; this is a hypothetical study.");
  if(confirmed!==true)fail('Confirm the source is unfactored absolute actions, source frame, interface mapping and separate combinations; no factors or steel self-weight settings are changed.');
  if(!Object.hasOwn(PIPE_AXES,axes))fail('Select and confirm source axis rotation.');
  if(!Array.isArray(caseMappings)||!caseMappings.length||!Array.isArray(nodeMappings)||!nodeMappings.length)fail('Select source cases and map at least one exact source node.');
  if(caseMappings.length*nodeMappings.length>LIMIT)fail('Too many mapped node-case rows.');
  const cases=new Map(),usedCase=new Set(),existing=allCases(model);
  const activeIds=new Set((model.interface_loads||[]).map(l=>l.id));
  const activeRecords=receiptRecords(model).filter(r=>r.loadSnapshots.some(s=>activeIds.has(s.id)));
  const activeReceipts=activeRecords.flatMap(r=>r.rows||[]).filter(r=>activeIds.has(r.loadId));
  const issues=pipeCustodyIssues(model);if(issues.length)fail(issues[0].detail);
  if(activeReceipts.some(r=>r.fingerprint!==source.fingerprint))fail('A different source job is already active. Review and remove superseded imported loads before importing a new job.');
  if(activeRecords.some(r=>r.source.sha256!==source.sha256)){
    if(nodeMappings.some(m=>activeReceipts.some(r=>r.node===m.node)))fail("Source node already imported; remove superseded loads before a different source file is reviewed.");
    fail("Different original source file SHA-256 is already active; remove superseded loads before import.");
  }
  for(const c of caseMappings){
    if(activeReceipts.some(r=>r.sourceCase===c.source&&r.targetCase!==c.target))fail('Use the same dedicated steel case name for this source case across the reviewed job.');
    if(cases.has(c.source)||usedCase.has(c.target)||!ABSOLUTE.has(c.source)||typeof c.target!=='string'||!/^PCD_[A-Za-z0-9_\-]{1,64}$/u.test(c.target))fail('Each absolute source case needs a distinct dedicated PCD_ case name.');
    const other=activeReceipts.filter(r=>r.targetCase===c.target);
    if(existing.has(c.target)&&(!other.length||other.some(r=>r.sourceCase!==c.source||r.fingerprint!==source.fingerprint)||(model.interface_loads||[]).some(l=>Object.hasOwn(l.actions_by_case||{},c.target)&&!other.some(r=>r.loadId===l.id))))fail('Case name already belongs to another action basis; choose a fresh dedicated PCD_ case.');
    if(Object.values(model.load_combinations||{}).flatMap(g=>Object.values(g||{})).some(f=>Object.hasOwn(f||{},c.target))&&!existing.has(c.target))fail('Case name already referenced by model combinations; choose an unused name.');
    cases.set(c.source,c.target);usedCase.add(c.target);
  }
  const existingBasis=new Set(activeReceipts.map(r=>r.targetCase));
  if(existingBasis.size&&(existingBasis.size!==usedCase.size||[...existingBasis].some(c=>!usedCase.has(c))))fail('Additional source nodes must retain the same complete selected absolute case basis as the active import.');
  const reg=[],receipts=[],nodes=new Set(),sourceIndex=new Map(source.rows.map(r=>[pair(r.node,r.caseId),r]));
  for(const mapping of nodeMappings){
    if(nodes.has(mapping.node)||!validText(mapping.node))fail('Each source node must be mapped exactly once.');
    nodes.add(mapping.node);
    const baseId='PCD-'+source.fingerprint+'-'+mapping.node;
    const historical=new Set(receiptRecords(model).flatMap(r=>r.loadSnapshots.map(s=>s.id)));
    let id=baseId,seq=1;while(historical.has(id)&&!activeIds.has(id))id=baseId+'~R'+(++seq);
    if((model.interface_loads||[]).some(l=>l.id===id))fail('Source node already imported: '+mapping.node+'. Review existing load; no silent overwrite or duplicate.');
    if(activeReceipts.some(r=>r.fingerprint===source.fingerprint&&r.node===mapping.node))fail('Source node already imported under a different load ID.');
    for(const [sourceCase,targetCase] of cases){
      const r=sourceIndex.get(pair(mapping.node,sourceCase));
      if(!r||r.reasons.length)fail('Held '+mapping.node+' / '+sourceCase+': '+(r?.reasons.join(' ')||'No source vector.'));
      if(mapping.reference!=='interface'&&mapping.reference!=='target')fail('Select the physical interface or already coincident target reference.');
      // An original reaction is at the pipe node. A target-datum import is allowed
      // only when the engineer confirms that point is coincident; never discard an offset.
      if(!Array.isArray(mapping.offset)||mapping.offset.length!==3||!mapping.offset.every(x=>validNumber(x)||finiteText(x)))fail('All three global reference offsets are explicit (0 permitted).');
      const offset=mapping.offset.map(Number);
      if(mapping.reference==='target'&&offset.some(x=>x!==0))fail('Original reaction is at the source node; a noncoincident target needs interface reference and r × F.');
      const converted=pipeLoadOnSteel(r.raw,axes);
      const values={member_id:mapping.member,load_id:id,load_name:'Pipe reaction '+mapping.node+(r.sourceTag?' · '+r.sourceTag:''),from_end:mapping.end,station_mm:mapping.station,
        interface_kind:mapping.kind,action_reference:mapping.reference,ecc_x_mm:offset[0],ecc_y_mm:offset[1],ecc_z_mm:offset[2],case:targetCase,
        ...Object.fromEntries(AXES.map((a,i)=>[a,converted[i]]))};
      reg.push({line:reg.length+2,values});
      const atTarget=targetMoment(converted,mapping.reference,offset);
      if(!atTarget.every(validNumber))fail('Datum transport exceeds finite moment range.');
      receipts.push({fingerprint:source.fingerprint,node:r.node,sourceCase,sourceTag:r.sourceTag,sourceXYZmm:r.sourceXYZmm,
        sourceComponentId:r.sourceComponentId,sourceLineRef:r.sourceLineRef,sourceLine:r.sourceLine??null,sourceStatus:r.status,sourceBasis:r.sourceBasis,
        rawSupportOnPipe_N_Nmm:[...r.raw],targetCase,loadId:id,targetMember:mapping.member,reference:mapping.reference,offset_mm:offset,
        loadOnSteel_kN_kNm:converted,targetMoment_kNm:atTarget});
    }
  }
  const checked=validateBulkLoadRegister(model,reg);
  if(checked.errors.length)fail(checked.errors.map(e=>e.messages.join(' ')).join(' '));
  for(let i=0;i<receipts.length;i++)receipts[i].targetXYZ_m=checked.rows[i].preview;
  const selectedKeys=new Set(receipts.map(r=>pair(r.node,r.sourceCase)));
  const sourceAudit={eligible:source.rows.filter(r=>!r.reasons.length).length,held:source.rows.filter(r=>r.reasons.length).length,ignoredNonNodeRows:source.ignored,
    heldRows:source.rows.filter(r=>r.reasons.length).map(r=>({node:r.node,case:r.caseId,status:r.status,reasons:[...r.reasons],rawSupportOnPipe_N_Nmm:r.raw})),
    eligibleNotMapped:source.rows.filter(r=>!r.reasons.length&&!selectedKeys.has(pair(r.node,r.caseId))).map(r=>({node:r.node,case:r.caseId}))};
  return {source:{fileName:source.fileName,sha256:source.sha256,format:source.format,fingerprint:source.fingerprint,exportFreshness:source.freshness},sourceAudit,
    axes,rows:reg,receiptRows:receipts,steelSelfWeight:model.metadata?.include_self_weight!==false};
}
export function applyPipeReactionImport(model,source,options){
  const preview=previewPipeReactionImport(model,source,options);
  const next=applyBulkLoadRegister(model,preview.rows,preview.rows.map((_,i)=>i));
  const ids=new Set(preview.receiptRows.map(r=>r.loadId));
  const snapshots=next.interface_loads.filter(l=>ids.has(l.id)).map(l=>structuredClone(l));
  next.metadata={...next.metadata,pipe_reaction_imports:[...receiptRecords(model),{schema:'pcd-review-v1',source:preview.source,axes:preview.axes,
    sourceAudit:preview.sourceAudit,sign:'support-on-pipe reversed once',sourceUnits:'N, N·mm',targetUnits:'kN, kN·m',factorPolicy:'unfactored absolute actions; separate explicit combinations',
    steelSelfWeightUnchanged:preview.steelSelfWeight,rows:preview.receiptRows,loadSnapshots:snapshots}]};
  const issues=pipeCustodyIssues(next);if(issues.length)fail(issues[0].detail);
  return next;
}

/** File stays in browser; source bytes are hashed before decoding. */
export async function openPipeReactionFile(file,cryptoApi=globalThis.crypto){
  if(!file||file.size>MAX_BYTES)fail('Select an original CSV or JSON file up to 20 MB.');
  const bytes=await file.arrayBuffer();
  if(bytes.byteLength>MAX_BYTES||!cryptoApi?.subtle)fail('A secure local browser context with SHA-256 is required.');
  const sha256=Array.from(new Uint8Array(await cryptoApi.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
  return readPipeReactionSource(new TextDecoder('utf-8',{fatal:true}).decode(bytes),{fileName:file.name,sha256});
}
export function renderPipeReactionImport(host,{getModel,onCommit=()=>{},onStatus=()=>{},onSelect=()=>{},getSelectedMember=()=>null,onReviewCombinations=()=>{}}){
  const doc=host.ownerDocument;
  const n=(tag,text,cls)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
  const button=(text,fn)=>{const b=n('button',text,'secondary');b.type='button';b.onclick=fn;return b;};
  const notice=n('p','Choose a source result file.','wb-bulk-load-status');notice.setAttribute('role','status');
  const say=s=>{notice.textContent=s;onStatus(s);};
  const guard=fn=>()=>{try{fn();}catch(e){say(e.message||String(e));}};
  const form=n('div'),preview=n('div',undefined,'wb-bulk-load-preview'),history=n('div');
  const file=n('input');file.type='file';file.accept='.csv,.json';file.setAttribute('aria-label','Original PipeComponentData result file');
  let source=null,base=null,opts=null,receipt=null,epoch=0;
  const box=n('details',undefined,'wb-pipe-import');
  box.append(n('summary','Import PipeComponentData support reactions'),n('p','Use the original ISO result CSV or JSON. Only complete, calculated concurrent absolute cases can be transferred. DONE is export status, not proof the upstream project is still current. No automatic proximity or case-factor mapping.','muted'),file,notice,form,preview,history);
  host.replaceChildren(box);
  function renderHistory(){
    const model=getModel();history.replaceChildren();let receipts;
    try{receipts=receiptRecords(model);}catch(e){history.append(n('p',e.message||String(e),'wb-health-warning'));return;}
    if(model.metadata?.pipe_hypothetical_scenario)history.append(n('p','HYPOTHETICAL STUDY — '+model.metadata.pipe_hypothetical_scenario.reason+'; original source actions are not verified in this project.','wb-health-warning'));
    if(!receipts.length)return;
    history.append(n('h4','Saved source import receipts'),button('Review load combinations',onReviewCombinations));
    const scenarioReason=n('input');scenarioReason.setAttribute('aria-label','Hypothetical scenario reason');scenarioReason.placeholder='Reason for separate study';
    const confirm=n('input');confirm.type='checkbox';confirm.setAttribute('aria-label','Confirm separate hypothetical study');
    const line=n('label',' Confirm separate hypothetical study (not verified source actions)');line.prepend(confirm);
    history.append(n('p','Need a what-if copy? Export a separate named study; this original model and receipt remain unchanged.'),scenarioReason,line,button('Export hypothetical study JSON',guard(()=>{
      const study=createPipeHypotheticalScenario(getModel(),{reason:scenarioReason.value,confirmed:confirm.checked});
      const url=doc.defaultView.URL.createObjectURL(new Blob([JSON.stringify(study,null,2)],{type:'application/json'}));const a=n('a');a.href=url;a.download='SteelSections-hypothetical-study.json';a.click();doc.defaultView.setTimeout(()=>doc.defaultView.URL.revokeObjectURL(url),1000);say('Separate hypothetical study exported; original source project unchanged.');
    })));
    for(const r of receipts){
      const d=n('details');d.append(n('summary',r.source.fileName+' · '+r.source.fingerprint+' · '+r.rows.length+' mapped case rows'),n('p','SHA-256 '+r.source.sha256,'muted'),n('p','Original signed rows and held/unmapped review are retained in model metadata; edits do not rewrite that history.'),n('p',r.sourceAudit?('Source audit: '+r.sourceAudit.eligible+' eligible · '+r.sourceAudit.held+' held · '+(r.sourceAudit.eligibleNotMapped?.length??'unknown')+' eligible not mapped'):'Older source receipt'));
      for(const snap of r.loadSnapshots||[]){
        const actual=(model.interface_loads||[]).find(l=>l.id===snap.id);
        const status=!actual?'Removed from active model':JSON.stringify(actual)===JSON.stringify(snap)?'Matches imported snapshot':'Edited since import — review current load';
        d.append(n('p',snap.id+' · '+status));
        if(actual)d.append(button('Locate '+snap.id,()=>onSelect(snap.id)));
      }
      d.append(button('Download source receipt',()=>{
        const url=doc.defaultView.URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
        const a=n('a');a.href=url;a.download='SteelSections-pipe-reaction-receipt-'+r.source.fingerprint+'.json';a.click();doc.defaultView.setTimeout(()=>doc.defaultView.URL.revokeObjectURL(url),1000);
      }));
      history.append(d);
    }
  }
  box.addEventListener('toggle',()=>{if(box.open)renderHistory();});
  function invalidate(){
    if(receipt){receipt=null;opts=null;preview.replaceChildren();notice.textContent='Mapping changed; preview again before applying.';}
  }
  const field=(parent,label,{choices=null,value='',type='text'}={})=>{
    const l=n('label',label),e=n(choices?'select':'input');e.setAttribute('aria-label',label);
    if(choices)for(const [v,t] of choices){const o=n('option',t);o.value=v;e.append(o);}
    else{e.type=type;if(type==='number')e.step='any';}
    e.value=value;e.addEventListener('input',invalidate);e.addEventListener('change',invalidate);l.append(e);parent.append(l);return e;
  };
  file.onchange=async()=>{
    const token=++epoch;source=null;base=null;opts=null;receipt=null;form.replaceChildren();preview.replaceChildren();
    if(!file.files?.length)return;
    try{say('Reading source and computing SHA-256 locally…');const parsed=await openPipeReactionFile(file.files[0],doc.defaultView.crypto);if(epoch!==token)return;source=parsed;build();}
    catch(e){if(epoch===token)say(e.message||String(e));}
  };
  function build(){
    form.replaceChildren();preview.replaceChildren();
    const eligible=source.rows.filter(r=>!r.reasons.length);
    const held=source.rows.length-eligible.length;
    form.append(n('h4',source.fileName),n('p','Input fingerprint '+(source.fingerprint||'missing')+' · '+source.freshness+' · '+eligible.length+' eligible / '+held+' held node-case rows · '+source.ignored+' non-NODE rows ignored.'),n('p','SHA-256 '+source.sha256,'muted'));
    const issues=n('details');issues.append(n('summary','Review held source rows ('+held+')'));
    const heldList=n('div',undefined,'wb-pipe-held');
    for(const r of source.rows.filter(r=>r.reasons.length))heldList.append(n('p',r.node+' / '+r.caseId+' — '+r.reasons.join(' ')));
    issues.append(heldList);form.append(issues);
    if(!eligible.length){say('No eligible source reactions. Model unchanged.');return;}
    const axes=field(form,'Source axes rotation',{choices:[['','Confirm right-handed rotation'],...Object.entries(PIPE_AXES).map(([k,v])=>[k,v.label])]});
    form.append(n('p','All six support-on-pipe actions are reversed to loads on steel, rotated, N → kN and N·mm → kN·m. Select the source cases as separate absolute states, never independent extrema.','muted'),n('h4','1. Select concurrent source cases'));
    const caseFields=[];
    for(const c of [...new Set(eligible.map(r=>r.caseId))]){
      const row=n('div',undefined,'wb-pipe-case-row'),label=n('label',c+' · '+eligible.filter(r=>r.caseId===c).length+' node(s)');
      const check=n('input');check.type='checkbox';check.setAttribute('aria-label','Import source case '+c);check.onchange=invalidate;label.prepend(check);row.append(label);
      const target=field(row,'Steel case for '+c,{value:defaultPipeCase(source,c)});
      caseFields.push({source:c,check,target});form.append(row);
    }
    const caseActions=n('div',undefined,'actions');
    // Explicit bulk choice over the exact eligible list only. Every selected
    // node/case still goes through the existing per-node preview/refusal.
    caseActions.append(button('Select all listed absolute cases',()=>{caseFields.forEach(x=>x.check.checked=true);invalidate();}),
      button('Clear selected source cases',()=>{caseFields.forEach(x=>x.check.checked=false);invalidate();}));
    form.append(caseActions);
    form.append(n('p','Dedicated PCD_ cases only: source SUS, operating and HYD are separate complete states, not D/T/H increments. Set explicit separate ULS/SLS factors in Project settings after import. No automatic factors or self-weight additions.','muted'),n('h4','2. Map exact source nodes to members'));
    const mapHost=n('div'),mappings=[];
    form.append(mapHost);
    const options=[...new Set(eligible.map(r=>r.node))].map(id=>{
      const r=eligible.find(v=>v.node===id);
      return [id,id+(r.sourceTag?' · '+r.sourceTag:'')+(r.sourceComponentId?' · '+r.sourceComponentId:'')+(r.sourceLineRef?' · '+r.sourceLineRef:'')+(r.sourceXYZmm?' · XYZ '+r.sourceXYZmm.join(', ')+' mm':' · source XYZ unavailable in CSV')];
    });
    function add(){
      invalidate();
      const block=n('fieldset',undefined,'wb-pipe-map'),legend=n('legend','Source node mapping');block.append(legend);
      const node=field(block,'Source node',{choices:[['','Select exact node/tag'],...options],value:options.length===1?options[0][0]:''});
      const selected=getSelectedMember();const exact=(getModel().members||[]).filter(m=>m.id===selected);
      const member=field(block,'Target steel member',{choices:[['','Select exact member'],...(getModel().members||[]).map(m=>[m.id,m.id])],value:exact.length===1?selected:''});
      if(options.length===1||exact.length===1)block.append(n('p','Visible draft preselection: sole eligible source node / exact currently selected member where available. Review the actual mapping; nothing applied.','muted'));
      const end=field(block,'Measure station from',{choices:[['i','i-end'],['j','j-end']],value:'i'});
      const station=field(block,'Station (mm)',{type:'number'});
      block.append(button('Use selected canvas member',guard(()=>{const id=getSelectedMember();if(!id||!Array.from(member.options).some(o=>o.value===id))fail('Select an exact steel member on the canvas first.');member.value=id;invalidate();})));
      const kind=field(block,'Physical interface type',{choices:[['','Choose physical interface'],...['shoe','guide','stop','anchor'].map(v=>[v,v])]});
      const reference=field(block,'Reaction datum',{choices:[['','Confirm original node datum'],['interface','Original node → target; r × F once'],['target','Coincident node and target; no transport']]});
      const offset='XYZ'.split('').map(a=>field(block,'Offset '+a+' (mm)',{type:'number'}));
      const tuple=field(block,'Paste three signed offsets (mm)',{value:''});
      block.append(button('Populate reviewed offsets',guard(()=>{const tokens=parseSignedLoadTuple(tuple.value,3,'offset');offset.forEach((x,i)=>x.value=tokens[i]);invalidate();say('Explicit offsets populated in draft; review signed preview.');})));
      block.append(button('Set offsets to explicit zero',()=>{offset.forEach(x=>x.value='0');invalidate();}));
      const row={block,node,member,end,station,kind,reference,offset};
      block.append(button('Remove mapping',()=>{mappings.splice(mappings.indexOf(row),1);block.remove();invalidate();}));
      mappings.push(row);mapHost.append(block);
    }
    form.append(button('Add source node mapping',add));add();
    const confirm=n('input');confirm.type='checkbox';confirm.setAttribute('aria-label','Confirm engineering review of source basis');confirm.onchange=invalidate;
    const confirmLabel=n('label',' I confirm the original result is current for this project, unfactored absolute reactions; exact node/member, datum, offsets and axes reviewed. Steel self-weight stays unchanged; I will review separate ULS/SLS combinations.','wb-pipe-confirm');confirmLabel.prepend(confirm);form.append(confirmLabel);
    const gather=()=>({axes:axes.value,confirmed:confirm.checked,caseMappings:caseFields.filter(x=>x.check.checked).map(x=>({source:x.source,target:x.target.value})),
      nodeMappings:mappings.map(x=>({node:x.node.value,member:x.member.value,end:x.end.value,station:x.station.value,kind:x.kind.value,reference:x.reference.value,offset:x.offset.map(a=>a.value)}))});
    form.append(button('Preview signed reactions',guard(()=>{
      receipt=null;opts=null;preview.replaceChildren();base=getModel();const selected=gather();const r=previewPipeReactionImport(base,source,selected);
      opts=selected;receipt=r;
      const summary=n('p',r.rows.length+' mapped case rows ('+r.sourceAudit.held+' held, '+r.sourceAudit.eligibleNotMapped.length+' eligible not mapped) · self-weight '+(r.steelSelfWeight?'ON':'OFF')+' unchanged · factors unchanged. No model changes yet.');
      const cards=n('div',undefined,'wb-pipe-preview-cards'),paging=n('div',undefined,'wb-pipe-preview-paging');
      const pageSize=10;let pageNo=0;
      const renderPage=()=>{
        cards.replaceChildren();paging.replaceChildren();
        const start=pageNo*pageSize,end=Math.min(start+pageSize,r.receiptRows.length);
        if(r.receiptRows.length>pageSize){
          const previous=button('Previous preview rows',()=>{pageNo--;renderPage();});previous.disabled=pageNo===0;
          const next=button('Next preview rows',()=>{pageNo++;renderPage();});next.disabled=end===r.receiptRows.length;
          paging.append(previous,n('span',(start+1)+'–'+end+' of '+r.receiptRows.length),next);
        }
        for(const row of r.receiptRows.slice(start,end)){
          const card=n('section',undefined,'wb-pipe-preview-card');
          card.append(n('strong',row.node+' / '+row.sourceCase+' → '+row.targetCase),
            n('p','Member '+row.targetMember+' · XYZ '+row.targetXYZ_m.join(', ')+' m · '+row.reference));
          const table=n('table',undefined,'wb-pipe-preview-table'),header=table.createTHead().insertRow();
          for(const label of ['Basis',...AXES])header.append(n('th',label));
          const body=table.createTBody();
          for(const [label,values] of [['On pipe (N, N·mm)',row.rawSupportOnPipe_N_Nmm],['On steel (kN, kN·m)',row.loadOnSteel_kN_kNm],['At target (kN, kN·m)',[...row.loadOnSteel_kN_kNm.slice(0,3),...row.targetMoment_kNm]]]){
            const tr=body.insertRow();tr.append(n('th',label));
            for(const value of values){const cell=tr.insertCell();cell.textContent=String(Number(value.toPrecision(6)));cell.title=String(value);}
          }
          card.append(table);cards.append(card);
        }
      };
      renderPage();
      const applyReviewed=(review)=>guard(()=>{
        if(!receipt||getModel()!==base||JSON.stringify(gather())!==JSON.stringify(opts))fail('Model or mapping changed since preview; review again.');
        const next=applyPipeReactionImport(base,source,opts);
        const count=receipt.rows.length;
        if(onCommit(next,'import_pipe_reactions')===false)fail('Model did not accept source import.');
        receipt=null;opts=null;preview.replaceChildren();form.replaceChildren();file.value='';source=null;renderHistory();
        say('Imported '+count+' complete case vector(s) atomically. Review explicit separate ULS/SLS combinations before solve.');
        if(review)onReviewCombinations({direct:true});
      });
      const apply=button('Apply reviewed pipe reactions',applyReviewed(false));
      const applyAndReview=button('Apply and review explicit combinations',applyReviewed(true));
      preview.append(summary,paging,cards,apply,applyAndReview);summary.scrollIntoView({block:'start'});say('Signed preview ready; review before applying.');
    })));
    say('Source read; select cases and exact target mapping.');
  }
  renderHistory();
  return {refresh:renderHistory};
}
