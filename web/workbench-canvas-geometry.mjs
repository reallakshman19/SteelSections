// Pure canvas plans: callers commit one complete model through applyCanonicalEdit.
import {attachmentHostOwner} from './workbench-attachment.mjs';
import {arrayStationPortIds,deriveWorkbenchGrid} from './workbench-store.mjs';
import {PUBLISHED_SHA256_R01,publishedBindings,reservedPublishedName,validateSavedBindings} from './published-supplement.mjs';

const MIN=0.02;
const END=['i','j'];
const AX=['x','y','z'];
const err=msg=>{throw Error(msg);};
const fin=p=>Array.isArray(p)&&p.length===3&&[0,1,2].every(i=>Number.isFinite(p[i]));
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
const distance=(a,b)=>Math.hypot(...sub(a,b));
const at=(a,b,t)=>t===0?[...a]:t===1?[...b]:a.map((v,i)=>v+(b[i]-v)*t);
const pos=(m,e)=>AX.map(a=>m[a+e+'_m']);
const linked=(m,e,id)=>m['n'+e+'_port']===id;
const inherited=x=>x?.provenance?.array_def_id||x?.provenance?.array_instance_id;
const span=m=>m.physical_span_id||m.id;
const schema=m=>{if(m?.schema!=='steel-sections/workbench-v2')err('Expected exact Workbench v2 model');};
function exact(rows,id,what){
  if(typeof id!=='string'||!id.trim()||id.trim()!==id)err('Select an exact '+what+' ID.');
  const hits=(rows??[]).filter(x=>x.id===id);
  if(hits.length!==1)err('Missing or ambiguous '+what+' ID: '+id);
  return hits[0];
}
function portOwnership(model,p){
  const instances=(model.array_instances??[]).filter(i=>i.id===p.provenance?.array_instance_id||arrayStationPortIds(model,i.id).has(p.id));
  if(instances.length>1||((inherited(p))&&instances.length!==1))err('Port has ambiguous array ownership.');
  if(instances.length){
    const i=instances[0];
    exact(model.array_defs,i.array_def_id,'array definition');
    if(p.provenance?.array_def_id&&p.provenance.array_def_id!==i.array_def_id)err('Port has inconsistent array ownership.');
    if(i.detached!==true)err('Linked array station: use its station controls or detach it explicitly.');
  }
  return instances[0]?.id??null;
}

export function planPortMove(model,{portId,xyzM,loadDatum}={}){
  schema(model);
  const port=exact(model.joint_ports,portId,'joint port');
  if(!fin(port.xyz_m)||!fin(xyzM))err('Supply all three finite global XYZ coordinates in metres.');
  if(xyzM.every((v,i)=>v===port.xyz_m[i]))err('Port is already at this exact position.');
  if(loadDatum!=null&&!['member-i','member-j','fraction','follow-port'].includes(loadDatum))err('Unknown action datum policy.');
  if((model.supports??[]).some(s=>s.port_id===portId))err('Attached support or foundation: adjust it in its owning editor before moving the port.');
  const owner=portOwnership(model,port);
  const incident=model.members.filter(m=>END.some(e=>linked(m,e,portId)));
  const moved=new Map();
  for(const m of incident){
    exact(model.members,m.id,'member');
    if(Object.values(model.metadata?.physical_stubs??{}).some(r=>r.host_id===m.id))err('Physical-stub equivalent receipt on this host. Remove or regenerate it before moving the host.');
    const memberOwner=attachmentHostOwner(model,m.id);
    if(memberOwner&&(!memberOwner.detached||memberOwner.instanceId!==owner))err('Member has linked or inconsistent array ownership.');
    if(m.provenance?.source==='centreline_attachment'||(model.members??[]).some(x=>x.provenance?.host_physical_span_id===span(m)))
      err('Joint belongs to a centreline attachment; rebuild the attachment rather than moving one port independently.');
    if(model.members.some(x=>x!==m&&span(x)===span(m)))err('Segmented physical span: move through its owning assembly to preserve load and restraint stations.');
    for(const e of END){
      const p=exact(model.joint_ports,m['n'+e+'_port'],'member end port');
      if(!fin(pos(m,e))||!fin(p.xyz_m)||distance(pos(m,e),p.xyz_m)>1e-6)err('Incident member endpoint does not match its canonical port.');
    }
    const a=pos(m,'i'),b=pos(m,'j');
    const nextA=linked(m,'i',portId)?xyzM:a,nextB=linked(m,'j',portId)?xyzM:b;
    const oldLength=distance(a,b),length=distance(nextA,nextB);
    if(!Number.isFinite(oldLength)||oldLength<=0||!Number.isFinite(length)||length<MIN)err('Port move creates or encounters an invalid length (minimum new member length 20 mm).');
    moved.set(m.id,{a,b,nextA,nextB,oldLength,length});
  }
  const following=[];
  const nextLoads=(model.interface_loads??[]).map(l=>{
    if(l.target_type==='port'&&l.target_id===portId){
      exact(model.interface_loads,l.id,'load');
      if(!loadDatum)err('Choose a deliberate action datum before moving the attached port load.');
      if(!fin(l.xyz_m)||distance(l.xyz_m,port.xyz_m)>1e-6)err('Port load does not match its canonical target.');
      following.push(l.id);return {...l,xyz_m:[...xyzM]};
    }
    if(l.target_type!=='member'||!moved.has(l.target_id))return l;
    exact(model.interface_loads,l.id,'load');
    if(!['member-i','member-j','fraction'].includes(loadDatum))err('Choose i-end distance, j-end distance, or fraction for attached member loads.');
    const t=l.station_ratio,g=moved.get(l.target_id);
    if(!Number.isFinite(t)||t<0||t>1||!fin(l.xyz_m)||distance(l.xyz_m,at(g.a,g.b,t))>1e-6)err('Member load has inconsistent canonical station.');
    const d=(loadDatum==='member-j'?1-t:t)*g.oldLength;
    if(loadDatum!=='fraction'&&d>g.length)err('Load '+l.id+' would be out of span; no station was clamped.');
    const ratio=loadDatum==='fraction'?t:loadDatum==='member-j'?(g.length-d)/g.length:d/g.length;
    following.push(l.id);
    return {...l,station_ratio:ratio,xyz_m:at(g.nextA,g.nextB,ratio)};
  });
  const draft=structuredClone(model);
  exact(draft.joint_ports,portId,'joint port').xyz_m=[...xyzM];
  for(const m of draft.members)if(moved.has(m.id))for(const e of END)if(linked(m,e,portId))
    AX.forEach((a,i)=>{m[a+e+'_m']=xyzM[i];});
  for(const m of draft.members)if(moved.has(m.id)&&m.provenance?.source==='repository_generic_support')m.provenance={...m.provenance,geometry_overridden:true,physical_span_m:moved.get(m.id).length};
  draft.interface_loads=structuredClone(nextLoads);
  draft.grid=deriveWorkbenchGrid(draft);
  const warnings=[];
  if(model.joint_ports.some(p=>p!==port&&fin(p.xyz_m)&&distance(p.xyz_m,xyzM)<=1e-6))warnings.push('Another port is nearby or coincident. The two IDs remain unjoined.');
  if(incident.some(m=>[m.Le_x_m,m.Le_y_m,m.L_ltb_m].some(x=>x!=null)))warnings.push('Explicit effective/unrestrained lengths were retained. Review them after changing geometry.');
  return {model:draft,portId,memberIds:[...moved.keys()],loadIds:following,warnings};
}

export function planSectionReassignment(model,{memberIds,section,sections,sectionBinding}={}){
  schema(model);
  if(!Array.isArray(memberIds)||!memberIds.length||new Set(memberIds).size!==memberIds.length)err('Select distinct member IDs.');
  const matches=(sections??[]).filter(x=>x.name===section);
  if(typeof section!=='string'||!section.trim()||matches.length!==1)err('Select an exact, unambiguous loaded catalogue section.');
  const row=matches[0];
  if(reservedPublishedName(section)){
    if(row.published_supplement!==true||sectionBinding!==PUBLISHED_SHA256_R01||row.supplement_sha256!==sectionBinding)
      err('Explicit verified Published R01 section binding required.');
  }else if(sectionBinding!=null||row.published_supplement===true)err('Unexpected source binding for a nonpublished section.');
  for(const id of memberIds){
    const m=exact(model.members,id,'member');
    if(m.section!==section&&Object.values(model.metadata?.physical_stubs??{}).some(r=>r.host_id===m.id))err('Physical-stub equivalent receipt on this host. Remove or regenerate it before reassigning section.');
    const owner=attachmentHostOwner(model,m.id);
    if(owner&&!owner.detached)err('Linked array member '+m.id+': use its override path or detach the station.');
    for(const mate of model.members)if(span(mate)===span(m)&&mate.section!==section&&!memberIds.includes(mate.id))
      err('Reassign all affected pieces of physical span '+span(m)+' together.');
  }
  const draft=structuredClone(model), ids=new Set(memberIds);
  for(const member of draft.members)if(ids.has(member.id)){
    if(member.section!==section){
      member.section=section;
      if(member.provenance?.section_identity)member.provenance={...member.provenance,section_identity:{name:section,identity:row.custom?"model_custom":row.published_supplement?"published_bound":"locked_catalogue",reference:row.source??"explicit catalogue selection",locator:row.source_line??"",...(row.published_supplement?{published_section_sha256:sectionBinding}:{})},section_overridden:true};
    }
  }
  const names=items=>[...(items.members??[]),...(items.sleepers??[])].map(m=>m.section);
  const old=model.metadata?.published_section_bindings;
  validateSavedBindings(names(model),old);
  const known=[...(sections??[])];
  for(const [name,supplement_sha256] of Object.entries(old??{}))if(!known.some(x=>x.name===name))
    known.push({name,published_supplement:true,supplement_sha256});
  const bindings=publishedBindings(names(draft),known,old);
  validateSavedBindings(names(draft),bindings);
  if(Object.keys(bindings).length||old!=null){
    draft.metadata={...draft.metadata};
    if(Object.keys(bindings).length)draft.metadata.published_section_bindings=bindings;
    else delete draft.metadata.published_section_bindings;
  }
  return {model:draft,memberIds:[...memberIds],warnings:['Section changed; rotation, restraints, load data and material grade were not changed. Review connection and member checks.']};
}
