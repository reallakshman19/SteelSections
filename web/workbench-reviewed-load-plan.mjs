// Review schedules contain exact IDs and explicit units; planners call the same
// domain functions as the existing native editors. No solver-side expansion.
import {readDelimitedRecords} from './workbench-bulk-load-register.mjs';
import {createMemberLoad,editMemberLoad,memberLoadDraft,memberStation,parseSignedLoadTuple,MEMBER_LOAD_COMPONENTS} from './workbench-load-editor.mjs';
import {saveMemberLineLoad} from './workbench-line-loads.mjs';
import {createWorkbenchStore} from './workbench-store.mjs';
import {isPipeSourceLoad} from './workbench-pipe-custody.mjs';

export const REVIEWED_LOAD_COLUMNS=Object.freeze(['kind','operation','member_id','load_id','field','case','value']);
const pointMeta=['axes','from_end','station_mm','name','interface_kind','action_reference','ecc_x_mm','ecc_y_mm','ecc_z_mm'];
const lineMeta=['axes','start_mm','end_mm'];
const pointAction=Object.fromEntries(MEMBER_LOAD_COMPONENTS.map(k=>[k.toLowerCase()+(k.startsWith('F')?'_kn':'_knm'),k]));
const lineAction=['start','end'].flatMap(s=>['x','y','z'].map(a=>s+'_'+a+'_kn_m'));
const plainText=v=>typeof v==='string'&&!!v.trim()&&v.trim()===v&&!/[\u0000-\u001f\u007f]/u.test(v);
const fail=m=>{throw Error(m);};
const requireFields=(fields,names)=>{for(const name of names)if(!fields.has(name))fail('Missing explicit field: '+name+'.');};
const number=(raw,key)=>Number(parseSignedLoadTuple(raw,1,key)[0]);
const reserved=v=>/^(PCD[-_]|HYP[-_]PCD[-_]|ENV[WSR]_)/.test(v);
const exactKeys=(row,names)=>row.cells.length===names.length&&names.every((k,i)=>row.cells[i]===k);
export function reviewedLoadHeader(projectId){
  return ['project\t'+projectId,'source\t',REVIEWED_LOAD_COLUMNS.join('\t')].join('\n')+'\n';
}
export function parseReviewedLoadSchedule(tsv,model){
  if(typeof tsv!=='string'||!tsv.trim())fail('Paste a project-bound load schedule and explicit source reference.');
  const rows=readDelimitedRecords(tsv.replace(/^\uFEFF/u,''),'\t');
  const [projectRow,sourceRow,header,...data]=rows;
  if(!projectRow||projectRow.cells.length!==2||projectRow.cells[0]!=='project'||!plainText(model.project_id)||projectRow.cells[1]!==model.project_id)
    fail('Schedule project must match exact current project: '+model.project_id+'.');
  if(!sourceRow||sourceRow.cells.length!==2||sourceRow.cells[0]!=='source'||!plainText(sourceRow.cells[1]))
    fail('Supply an explicit source document / schedule reference.');
  if(!header||!exactKeys(header,REVIEWED_LOAD_COLUMNS)||!data.length)fail('Use the exact schedule headings and at least one explicit field.');
  const targets=new Map();
  for(const {line,cells} of data){
    const error=m=>fail('Schedule row '+line+': '+m);
    if(cells.length!==REVIEWED_LOAD_COLUMNS.length)error('Expected exactly seven tab-separated cells.');
    const [kind,operation,memberId,id,field,caseName,value]=cells;
    if(!['point','line'].includes(kind)||!['add','edit'].includes(operation))error('Use point/line and add/edit explicitly.');
    if(![memberId,id,field,value].every(plainText)||!model.members.some(m=>m.id===memberId))error('Exact member, load ID, field and nonblank value required.');
    if(reserved(id))error('Source-linked or generated load ID must use its dedicated feature.');
    let target=targets.get(id);
    if(!target){target={kind,operation,memberId,id,fields:new Map(),cases:new Map()};targets.set(id,target);}
    else if(target.kind!==kind||target.operation!==operation||target.memberId!==memberId)error('One load ID cannot change kind, operation or member across rows.');
    let fields=target.fields;
    if(caseName!==''){
      if(!plainText(caseName)||reserved(caseName))error('Explicit nonreserved case required.');
      if(!(kind==='point'?Object.hasOwn(pointAction,field):lineAction.includes(field)))error('Unknown case action field or units: '+field+'.');
      if(!target.cases.has(caseName))target.cases.set(caseName,new Map());
      fields=target.cases.get(caseName);
    }else if(!(kind==='point'?pointMeta:lineMeta).includes(field))error('Unknown geometry / datum field or units: '+field+'.');
    if(fields.has(field))error('Duplicate field for exact load and case: '+field+'.');
    fields.set(field,value);
  }
  return {project:model.project_id,source:sourceRow.cells[1],targets:[...targets.values()]};
}

function planPoint(model,target){
  const {memberId,id,operation,fields,cases}=target,old=operation==='edit'?(model.interface_loads??[]).find(l=>l.id===id&&l.target_type==='member'&&l.target_id===memberId):null;
  if(operation==='edit'&&(!old||isPipeSourceLoad(old)||String(old.interface_kind).startsWith('environmental')||Object.keys(old.actions_by_case??{}).some(reserved)))
    fail('Editable independent member point load not found: '+memberId+'/'+id+'. Use the source feature for generated loads.');
  requireFields(fields,['axes','from_end','station_mm']);
  if(fields.get('axes')!=='global')fail('Point load axes must be global; use native signed global actions.');
  if(!old)requireFields(fields,pointMeta);
  const end=fields.get('from_end');
  const draft=old?memberLoadDraft(model,memberId,id,end):{id,actions_by_case:Object.create(null),eccentricity_xyz_mm:[]};
  draft.end=end;draft.station_mm=fields.get('station_mm');
  for(const [key,prop] of [['name','label'],['interface_kind','interface_kind'],['action_reference','action_reference']])
    if(fields.has(key))draft[prop]=fields.get(key);
  for(const [i,axis] of ['x','y','z'].entries()){
    const key='ecc_'+axis+'_mm';if(fields.has(key))draft.eccentricity_xyz_mm[i]=fields.get(key);
  }
  // Case rows are explicit signed component edits. Omitted cases and components
  // on named edits are preserved, never silently zeroed or removed.
  const actions=Object.assign(Object.create(null),draft.actions_by_case);
  for(const [name,values] of cases){
    const row=Object.assign(Object.create(null),Object.hasOwn(actions,name)?actions[name]:{});
    for(const [field,raw] of values)row[pointAction[field]]=raw;
    actions[name]=row;
  }
  draft.actions_by_case=actions;
  return {before:old,next:old?editMemberLoad(model,memberId,id,draft):createMemberLoad(model,memberId,draft)};
}
function planLine(model,target){
  const {memberId,id,operation,fields,cases}=target,old=operation==='edit'?(model.member_line_loads??[]).find(l=>l.id===id&&l.member_id===memberId):null;
  if(operation==='edit'&&!old)fail('Exact native line load not found: '+memberId+'/'+id+'.');
  requireFields(fields,lineMeta);
  const actions=Object.assign(Object.create(null),old?.actions_by_case??{});
  for(const [name,values] of cases){
    requireFields(values,lineAction);
    actions[name]=Object.fromEntries(['start','end'].map(s=>[s+'_kn_m',['x','y','z'].map(a=>number(values.get(s+'_'+a+'_kn_m'),s+' '+a+' kN/m'))]));
  }
  const draft={id,start_mm:number(fields.get('start_mm'),'start mm'),end_mm:number(fields.get('end_mm'),'end mm'),axes:fields.get('axes'),actions_by_case:actions};
  return {before:old,next:saveMemberLineLoad(model,memberId,draft,old?id:null)};
}
function findTarget(model,t){
  return (t.kind==='point'?model.interface_loads:model.member_line_loads).find(l=>l.id===t.id);
}
export function stageReviewedLoadSchedule(model,tsv){
  const parsed=parseReviewedLoadSchedule(tsv,model),changes=[];
  let next=model;
  for(const t of parsed.targets){
    try{
      const planned=(t.kind==='point'?planPoint:planLine)(next,t);
      next=planned.next;
      changes.push({id:t.id,memberId:t.memberId,kind:t.kind,operation:t.operation,before:planned.before,after:findTarget(next,t)});
    }catch(e){fail(t.memberId+'/'+t.id+' · '+e.message);}
  }
  const reason=parsed.targets.some(t=>t.kind==='line')?'member_line_load_edit':'edit_member_load';
  // Reuse all store custody guards, including environmental and imported pipe
  // action receipts, without notifying or mutating the live engineering model.
  const guard=createWorkbenchStore(model);guard.applyCanonicalEdit(next,reason);
  const changedCases=new Set(parsed.targets.flatMap(t=>[...t.cases.keys()]));
  const combinations=Object.values(model.load_combinations??{}).flatMap(group=>Object.values(group??{}));
  const uncombined=[...changedCases].filter(c=>combinations.length?!combinations.some(f=>Number.isFinite(f?.[c])&&f[c]!==0):!['D','T','W','H','E'].includes(c));
  return {base:model,tsv,project:parsed.project,source:parsed.source,changes,next,reason,uncombined};
}
export function assertReviewedLoadSchedule(stage,model,tsv,canEdit){
  if(!stage||stage.base!==model||stage.tsv!==tsv||!canEdit)fail('Model, source schedule or draft changed since review. Review again; no changes applied.');
  return stage;
}
export function describeReviewedLoad(model,change,row){
  if(!row)return 'New load';
  const member=model.members.find(m=>m.id===change.memberId),L=memberStation(member,'i',0).length_mm;
  if(change.kind==='point'){
    const station=Number.isFinite(row.station_ratio)?(row.station_ratio*L)+' mm from i':'Station not recorded';
    return station+' · global · '+(row.label??'Unnamed')+' · '+(row.interface_kind??'Type not recorded')+' · '+(row.action_reference??'Not recorded')+' datum · offsets XYZ '+(row.eccentricity_xyz_m?.map(v=>v*1000).join(', ')??'Not recorded')+' mm\n'+Object.entries(row.actions_by_case??{}).map(([c,actions])=>c+': '+Object.entries(actions).map(([a,v])=>a+' '+v+(a.startsWith('F')?' kN':' kN·m')).join(', ')).join('\n');
  }
  return (row.start_ratio*L)+'–'+(row.end_ratio*L)+' mm from i · '+row.axes+'\n'+Object.entries(row.actions_by_case).map(([c,v])=>c+': start XYZ '+v.start_kn_m.join(', ')+'; end XYZ '+v.end_kn_m.join(', ')+' kN/m').join('\n');
}
