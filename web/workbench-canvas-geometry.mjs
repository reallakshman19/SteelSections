import {staleConnections,RECONFIRM_REASON} from "./workbench-connection-freshness.mjs";
import {splitLineLoads} from "./workbench-line-loads.mjs";
import {isAiscReference} from "./aisc-benchmark-sections.mjs";
// Pure canvas plans: callers commit one complete model through applyCanonicalEdit.
import {patchJointEndReleases,incidentJointEnds} from './workbench-joint-editor.mjs';
import {attachmentHostOwner} from './workbench-attachment.mjs';
import {memberLocalAxes} from './workbench-spatial.mjs';
import {arrayStationPortIds,deriveWorkbenchGrid} from './workbench-store.mjs';
import {publishedDigestForName,publishedBindings,reservedPublishedName,validateSavedBindings} from './published-supplement.mjs';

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

// Property editing is not geometric attachment. For a generated longitudinal
// tie, both ports intentionally belong to distinct exact stations of one
// array. Accept that identity only for explicit instance-property overrides.
export function memberPropertyOwner(model,memberId){
  const m=exact(model.members,memberId,"member");
  if(m.role!=="tie"||!m.provenance?.array_def_id)return attachmentHostOwner(model,memberId);
  const own=exact(model.array_instances,m.provenance.array_instance_id,"owning array station");
  const definition=exact(model.array_defs,m.provenance.array_def_id,"array definition");
  if(own.array_def_id!==definition.id)err("Tie has inconsistent owning array station.");
  const pa=exact(model.joint_ports,m.ni_port,"tie i-port"),pb=exact(model.joint_ports,m.nj_port,"tie j-port");
  if(pa.provenance?.array_instance_id===pb.provenance?.array_instance_id)return attachmentHostOwner(model,memberId);
  if(pa.provenance?.array_instance_id!==own.id||[pa,pb].some(p=>p.provenance?.array_def_id!==definition.id))err("Tie source/endpoints have ambiguous array ownership.");
  const other=exact(model.array_instances,pb.provenance.array_instance_id,"tie j-station");
  if(other.array_def_id!==definition.id)err("Tie endpoints do not share an exact array definition.");
  return {instanceId:own.id,arrayDefId:definition.id,detached:own.detached===true};
}
function editOwner(model,id,explicit){
  const o=explicit?memberPropertyOwner(model,id):attachmentHostOwner(model,id);
  if(o&&!o.detached&&!explicit)err("Linked array member "+id+": use its explicit override path or detach the station.");
  return o;
}
export function markMemberPropertyOverride(draft,memberId,owner){
  if(owner&&!owner.detached){const inst=exact(draft.array_instances,owner.instanceId,"owning array station");inst.override_ownership={...(inst.override_ownership??{}),[memberId]:"instance_override"};}
}
export function planSectionReassignment(model,{memberIds,section,sections,sectionBinding,instanceOverride=false}={}){
  schema(model);
  if(!Array.isArray(memberIds)||!memberIds.length||new Set(memberIds).size!==memberIds.length)err('Select distinct member IDs.');
  const matches=(sections??[]).filter(x=>x.name===section);
  if(typeof section!=='string'||!section.trim()||matches.length!==1)err('Select an exact, unambiguous loaded catalogue section.');
  const row=matches[0];
  if(reservedPublishedName(section)){
    if(row.published_supplement!==true||sectionBinding!==publishedDigestForName(section)||row.supplement_sha256!==sectionBinding)
      err('Explicit verified versioned published section binding required.');
  }else if(sectionBinding!=null||row.published_supplement===true)err('Unexpected source binding for a nonpublished section.');
  const owners=new Map();
  for(const id of memberIds){
    const m=exact(model.members,id,'member');
    if(m.section!==section&&Object.values(model.metadata?.physical_stubs??{}).some(r=>r.host_id===m.id))err('Physical-stub equivalent receipt on this host. Remove or regenerate it before reassigning section.');
    owners.set(id,editOwner(model,id,instanceOverride));
    for(const mate of model.members)if(span(mate)===span(m)&&mate.section!==section&&!memberIds.includes(mate.id))
      err('Reassign all affected pieces of physical span '+span(m)+' together.');
  }
  const draft=structuredClone(model), ids=new Set(memberIds);
  for(const member of draft.members)if(ids.has(member.id)){
    if(member.section!==section){
      member.section=section;markMemberPropertyOverride(draft,member.id,owners.get(member.id));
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
  const stale=staleConnections(model,draft);
  return {model:draft,memberIds:[...memberIds],warnings:['Section changed; rotation, restraints, load data and material grade were not changed. Review connection and member checks.',...(Array.from(owners.values()).some(o=>o&&!o.detached)?['Selected linked members retain explicit instance overrides; no station detachment.']:[]),...(stale.length?['RECONFIRM REQUIRED for physical connections: '+stale.map(([id,end])=>id+'/'+end).join(', ')]:[])]};
}


function sectionMassKey(row) {
  for (const k of ['mass_kg_m', 'mass', 'weight_kg_m', 'A_cm2', 'Ix_cm4']) {
    const v = Number(row?.[k]);
    if (Number.isFinite(v) && v > 0) return v;
  }
  return Infinity;
}

export function adjacentFamilySection(sections, currentName, direction) {
  if (!currentName || (direction !== 1 && direction !== -1)) return null;
  const rows = (sections ?? []).filter(r => r && !r.conflict && typeof r.name === 'string');
  const current = rows.find(r => r.name === currentName);
  if (!current) return null;
  const family = current.section_type || '';
  const peers = rows
    .filter(r => (r.section_type || '') === family && isAiscReference(r.name)===isAiscReference(currentName))
    .sort((a, b) => sectionMassKey(a) - sectionMassKey(b) || (Number(a.Ix_cm4 || 0) - Number(b.Ix_cm4 || 0)) || a.name.localeCompare(b.name));
  const idx = peers.findIndex(r => r.name === currentName);
  if (idx < 0) return null;
  return peers[idx + direction] ?? null;
}

function nextUniqueId(existingIds, prefix) {
  const used = new Set(existingIds);
  let i = 1;
  while (used.has(prefix + i)) i++;
  return prefix + i;
}

export function planMemberSplit(model, { memberId, mode = 'midspan', count = 2, distanceMm = null } = {}) {
  schema(model);
  const m = exact(model.members, memberId, 'member');
  if(m.pinned)err('Legacy axial-only pinned member cannot be split without a separately verified equivalent model.');
  if(m.provenance?.source==='centreline_attachment'||
     model.members.some(x=>x.provenance?.host_physical_span_id===(m.physical_span_id||m.id)))
    err('A centreline attachment owns this member or its physical span; rebuild it explicitly.');
  if((model.sleepers??[]).some(x=>x.coupled_tie_ids?.includes(m.id)))
    err('Sleeper tie ownership must be preserved in its owning editor before splitting.');
  if (Object.values(model.metadata?.physical_stubs ?? {}).some(r => r.host_id === m.id)) {
    err('Physical-stub equivalent receipt on this host. Remove or regenerate it before splitting.');
  }
  const owner = attachmentHostOwner(model, m.id);
  if (owner && !owner.detached) err('Linked array member ' + m.id + ': detach the station before splitting.');
  const a = pos(m, 'i'), b = pos(m, 'j');
  if (!fin(a) || !fin(b)) err('Member endpoints must be finite before splitting.');
  for(const e of END){
    const p=exact(model.joint_ports,m['n'+e+'_port'],'member end port');
    if(!fin(p.xyz_m)||distance(pos(m,e),p.xyz_m)>1e-6)err('Member endpoint does not match its declared port.');
    if(m['releases_'+e]!=null&&(!Array.isArray(m['releases_'+e])||m['releases_'+e].length!==6||m['releases_'+e].some(x=>typeof x!=='boolean')))
      err('Invalid canonical end releases.');
  }
  if(model.metadata?.include_self_weight!==false&&Math.abs(a[0]-b[0])<1e-6&&Math.abs(a[2]-b[2])<1e-6)
    err('Vertical member uses nodal self-weight; splitting would change its allocation. Do not split this model.');
  const lenM = distance(a, b);
  const physicalLength=m.provenance?.physical_span_m??lenM;
  if(!Number.isFinite(physicalLength)||physicalLength<lenM-1e-6)err('Invalid existing physical span length.');
  const ownership=owner?{array_def_id:owner.arrayDefId,array_instance_id:owner.instanceId}:{};

  if (!Number.isFinite(lenM) || lenM < MIN * 2) err('Member is too short to split (minimum 20 mm per resulting segment).');

  let fractions;
  if (mode === 'midspan') {
    fractions = [0.5];
  } else if (mode === 'equal') {
    const n = count;
    if (!Number.isInteger(n) || n < 2 || n > 20) err('Choose an integer segment count between 2 and 20.');
    if (lenM / n < MIN) err('Split creates segments shorter than 20 mm.');
    fractions = Array.from({ length: n - 1 }, (_, k) => (k + 1) / n);
  } else if (mode === 'distance') {
    const dM = typeof distanceMm==='number'?distanceMm/1000:NaN;
    if (!Number.isFinite(dM) || dM < MIN || lenM - dM < MIN) err('Split distance must leave at least 20 mm on both sides.');
    fractions = [dM / lenM];
  } else {
    err('Unknown split mode: ' + mode);
  }

  const draft = structuredClone(model);
  const usedPorts = new Set((draft.joint_ports ?? []).map(p => p.id));
  const usedMembers = new Set((draft.members ?? []).map(x => x.id));
  const newPortIds = [];
  const points = [a];
  const portChain = [m.ni_port];
  for (const t of fractions) {
    const pid = nextUniqueId(usedPorts, 'P_SPL_');
    usedPorts.add(pid);
    const xyz = at(a,b,t);
    if(draft.joint_ports.some(p=>fin(p.xyz_m)&&distance(p.xyz_m,xyz)<=1e-6))
      err('Split point coincides with an existing port; do not assume connectivity.');
    draft.joint_ports.push({ id: pid, xyz_m: xyz, connection_kind: 'rigid',
      releases_6dof:Array(6).fill(false),eccentric_offset_xyz_m:[0,0,0],
      provenance:{...ownership,source:'canvas_split',parent_member_id:m.id} });
    newPortIds.push(pid);
    points.push(xyz);
    portChain.push(pid);
  }
  points.push(b);
  portChain.push(m.nj_port);

  const cuts = [0, ...fractions, 1];
  const physSpan = m.physical_span_id || m.id;
  const newMembers = [];
  const newMemberIds = [];
  const rigidFlags = [false, false, false, false, false, false];
  for (let k = 0; k < cuts.length - 1; k++) {
    const segId = k === 0 ? m.id : nextUniqueId(usedMembers, m.id + '_S');
    usedMembers.add(segId);
    const pA = points[k], pB = points[k + 1];
    const seg = {
      ...structuredClone(m),
      id: segId,
      ni_port: portChain[k],
      nj_port: portChain[k + 1],
      xi_m: pA[0], yi_m: pA[1], zi_m: pA[2],
      xj_m: pB[0], yj_m: pB[1], zj_m: pB[2],
      physical_span_id: physSpan,
      Le_x_m:m.Le_x_m??lenM,Le_y_m:m.Le_y_m??lenM,L_ltb_m:m.L_ltb_m??lenM,
      provenance:{...m.provenance,...ownership,physical_span_m:physicalLength},
      releases_i: k === 0 ? structuredClone(m.releases_i ?? rigidFlags) : [...rigidFlags],
      releases_j: k === cuts.length - 2 ? structuredClone(m.releases_j ?? rigidFlags) : [...rigidFlags],
      pinned: false,
    };
    newMembers.push(seg);
    newMemberIds.push(segId);
  }

  const mIdx = draft.members.findIndex(x => x.id === m.id);
  draft.members.splice(mIdx, 1, ...newMembers);
  if(model.member_line_loads?.length)draft.member_line_loads=splitLineLoads(model,memberId,cuts,newMemberIds);

  const remappedLoads = [];
  for (const ld of draft.interface_loads ?? []) {
    if (ld.target_type !== 'member' || ld.target_id !== m.id) continue;
    const t = ld.station_ratio;
    exact(model.interface_loads,ld.id,'load');
    if(!Number.isFinite(t)||t<0||t>1||!fin(ld.xyz_m)||distance(ld.xyz_m,at(a,b,t))>1e-6)
      err('Load '+ld.id+' has an inconsistent explicit station or XYZ; cannot split host.');
    const cut=fractions.findIndex(f=>Math.abs(t-f)*lenM<=1e-12);
    if(cut>=0){
      ld.target_type='port';ld.target_id=newPortIds[cut];ld.station_ratio=null;
    }else{
      const segIdx=fractions.filter(f=>t>f).length;
      ld.target_id=newMemberIds[segIdx];
      ld.station_ratio=(t-cuts[segIdx])/(cuts[segIdx+1]-cuts[segIdx]);
    }
    remappedLoads.push(ld.id);
  }

  if(Array.isArray(draft.design_opts?.joint_connection_checks))
    draft.design_opts.joint_connection_checks=draft.design_opts.joint_connection_checks.map(check=>{
      if(check?.member_id!==m.id)return check;
      if(!END.includes(check.end)||check.port_id!==m['n'+check.end+'_port'])
        err('Existing joint assessment does not match the original member end.');
      return {...check,member_id:check.end==='j'?newMemberIds.at(-1):m.id,
        reconfirm_required:true,reconfirm_reason:RECONFIRM_REASON};
    });
  draft.grid = deriveWorkbenchGrid(draft);
  const warnings = [];
  if((model.design_opts?.joint_connection_checks??[]).some?.(c=>c?.member_id===m.id))
    warnings.push('Physical end resistance records follow the original ports, but require explicit reconfirmation after split.');
  if((model.metadata?.parametric_recipes??[]).some(r=>r.ids?.members?.includes(m.id)))
    warnings.push('This explicit split changes a generated recipe. Its parametric study will hold until regenerated from a new baseline.');
  if (remappedLoads.length) warnings.push('Remapped ' + remappedLoads.length + ' member load(s) to split segments.');
  if ([m.Le_x_m, m.Le_y_m, m.L_ltb_m].some(x => x != null)) warnings.push('Explicit effective/unrestrained lengths were retained; review them after splitting.');
  return { model: draft, memberIds: newMemberIds, portIds: newPortIds, loadIds: remappedLoads, warnings };
}

export function planBatchMemberReleases(model, { memberIds, mode, instanceOverride=false, convertLegacyPins=false } = {}) {
  schema(model);
  if (!Array.isArray(memberIds) || !memberIds.length || new Set(memberIds).size !== memberIds.length) err('Select distinct member IDs.');
  if (!['pin-both', 'fix-both', 'pin-i', 'fix-i', 'pin-j', 'fix-j'].includes(mode)) err('Unknown release action: ' + mode);
  const owners=new Map();
  for (const id of memberIds) {exact(model.members,id,'member');owners.set(id,editOwner(model,id,instanceOverride));}
  let draft=model;
  if(convertLegacyPins){draft=structuredClone(model);for(const m of draft.members)if(memberIds.includes(m.id)&&m.pinned)m.pinned=false;}
  for(const id of memberIds)for(const end of END){
    if(!mode.endsWith('both')&&!mode.endsWith('-'+end))continue;
    const m=exact(draft.members,id,'member');
    const flags=m['releases_'+end]??Array(6).fill(false);
    const portId=m['n'+end+'_port'];
    draft=patchJointEndReleases(draft,{memberId:id,end,portId,rotations:[flags[3],mode.startsWith('pin'),mode.startsWith('pin')]});
  }
  if(draft!==model)for(const id of memberIds)markMemberPropertyOverride(draft,id,owners.get(id));
  return { model: draft, memberIds: [...memberIds], warnings: ['End releases updated; review stability and connection capacity separately.',...(Array.from(owners.values()).some(o=>o&&!o.detached)?['Explicit instance overrides retained.']:[])] };
}

export function planBatchMemberRotation(model, { memberIds, deltaDeg = 90, instanceOverride=false } = {}) {
  schema(model);
  if (!Array.isArray(memberIds) || !memberIds.length || new Set(memberIds).size !== memberIds.length) err('Select distinct member IDs.');
  if (!Number.isFinite(Number(deltaDeg))) err('Rotation increment must be finite.');
  const owners=new Map();
  for (const id of memberIds) {
    const m = exact(model.members, id, 'member');
    if (Object.values(model.metadata?.physical_stubs ?? {}).some(r => r.host_id === m.id)) {
      err('Physical-stub equivalent receipt on ' + m.id + '. Remove or regenerate it before rotating.');
    }
    owners.set(id,editOwner(model,id,instanceOverride));
  }
  const draft = structuredClone(model);
  const ids = new Set(memberIds);
  const step = Number(deltaDeg);
  for (const m of draft.members) {
    if (!ids.has(m.id)) continue;
    const next = (((Number(m.rotation_deg || 0) + step) % 360) + 360) % 360;
    m.rotation_deg = Math.round(next * 1e6) / 1e6;markMemberPropertyOverride(draft,m.id,owners.get(m.id));
  }
  return { model: draft, memberIds: [...memberIds], warnings: ['Section rotation updated; review member and connection checks.',...(Array.from(owners.values()).some(o=>o&&!o.detached)?['Explicit instance overrides retained.']:[])] };
}

export function selectSimilarMembers(model, memberId, criterion, utilizationMap = null) {
  const ref = (model?.members ?? []).find(m => m.id === memberId);
  if (!ref) return [];
  const members = model?.members ?? [];
  if (criterion === 'section') return members.filter(m => m.section === ref.section).map(m => m.id);
  if (criterion === 'role') return members.filter(m => m.role === ref.role).map(m => m.id);
  if (criterion === 'elevation') {
    if (!Number.isFinite(ref.yi_m) || !Number.isFinite(ref.yj_m) || Math.abs(ref.yi_m - ref.yj_m) > 1e-4) {
      return [ref.id];
    }
    const y = ref.yi_m;
    return members.filter(m => Number.isFinite(m.yi_m) && Number.isFinite(m.yj_m) && Math.abs(m.yi_m - y) <= 1e-4 && Math.abs(m.yj_m - y) <= 1e-4).map(m => m.id);
  }
  if (criterion === 'failing') {
    if (!utilizationMap) return [];
    return members.filter(m => utilizationMap.get(m.id) === 'fail').map(m => m.id);
  }
  return [ref.id];
}

export function planCopyJointReleases(model, { sourceMemberId, sourceEnd, targetEnds, includeConnectionCheck = false } = {}) {
  schema(model);
  if (!['i', 'j'].includes(sourceEnd)) err('Select exact source end i or j.');
  const srcMember = exact(model.members, sourceMemberId, 'source member');
  if (!Array.isArray(targetEnds) || !targetEnds.length) err('Select at least one target member end.');
  const srcPort=exact(model.joint_ports,srcMember['n'+sourceEnd+'_port'],'source port');
  if(srcMember.pinned)err('Legacy axial-only pins cannot be copied as ordinary rotational mechanics.');
  const src=incidentJointEnds(model,srcPort.id).find(row=>row.member.id===srcMember.id&&row.end===sourceEnd);
  if(!src?.release||!fin(srcPort.xyz_m)||distance(src.at,srcPort.xyz_m)>1e-6||
     srcPort.stiffness_6dof&&Object.keys(srcPort.stiffness_6dof).length||
     srcPort.releases_6dof?.some(Boolean)||srcPort.eccentric_offset_xyz_m?.some(Boolean))
    err('Source end mechanics are not explicit or supported.');
  const beamAxis=m=>{const d=sub(pos(m,'j'),pos(m,'i')), L=Math.hypot(...d);return d.map(x=>x/L);};
  const supportAt=p=>(model.supports??[]).some(s=>s.port_id===p.id);
  const dot=(a,b)=>a.reduce((sum,x,i)=>sum+x*b[i],0);
  // Equal signed roll values and parallel/antiparallel centre lines do not
  // guarantee that a directional release is on the same physical axis.
  // Compare the released rotational subspace in global XYZ up to sign.
  const projector=(m,flags)=>{
    const axes=memberLocalAxes(pos(m,'i'),pos(m,'j'),m.rotation_deg??0);
    if(!axes||![axes.x,axes.y,axes.z].every(fin))err('Member has no valid global release axes.');
    const released=[axes.x,axes.y,axes.z].filter((_,i)=>flags[i]);
    return [0,1,2].flatMap(i=>[0,1,2].map(j=>released.reduce((sum,u)=>sum+u[i]*u[j],0)));
  };
  const rotations=src.release.slice(3),sourceProjector=projector(srcMember,rotations);
  let draft=model;
  const applied=[], connectionCandidates=[], seen=new Set();
  const checks=model.design_opts?.joint_connection_checks??[];
  for(const item of targetEnds){
    if(!item||!END.includes(item.end))err('Select exact target member ID and end.');
    const key=JSON.stringify([item.memberId,item.end]);
    if(seen.has(key)||item.memberId===sourceMemberId&&item.end===sourceEnd)err('Use distinct target ends other than the source.');
    seen.add(key);
    const m=exact(draft.members,item.memberId,'target member'), portId=m['n'+item.end+'_port'];
    const port=exact(draft.joint_ports,portId,'target port');
    const owner=attachmentHostOwner(model,m.id);
    if(owner&&!owner.detached)err('Linked array member: use its owning release operation.');
    if(m.section!==srcMember.section||m.role!==srcMember.role||(m.rotation_deg??0)!==(srcMember.rotation_deg??0)||
       Boolean(m.rotated_90)!==Boolean(srcMember.rotated_90)||!(Math.abs(dot(beamAxis(m),beamAxis(srcMember)))>1-1e-9)||
       port.connection_kind!==srcPort.connection_kind||supportAt(port)!==supportAt(srcPort)||
       incidentJointEnds(model,portId).length!==incidentJointEnds(model,srcPort.id).length)
      err('Target end has different section, orientation or joint context: '+m.id+':'+item.end);
    const targetProjector=projector(m,rotations);
    if(targetProjector.some((x,i)=>Math.abs(x-sourceProjector[i])>1e-8))
      err('Target end has a different physical released rotational axis or subspace: '+m.id+':'+item.end+'. Edit this end explicitly.');
    draft=patchJointEndReleases(draft,{memberId:m.id,portId,end:item.end,rotations});
    applied.push({memberId:m.id,end:item.end,portId});
    if(includeConnectionCheck&&!supportAt(port)&&
       !checks.some(c=>c.member_id===m.id&&c.end===item.end)&&
       checks.some(c=>c.member_id===srcMember.id&&c.end===sourceEnd&&c.port_id===srcPort.id))
      connectionCandidates.push({status:'UNVERIFIED',sourceMemberId,sourceEnd,sourcePortId:srcPort.id,memberId:m.id,end:item.end,portId});
  }
  return {model:draft,applied,connectionCandidates,warnings:[
    'Copied rotational mechanics to '+applied.length+' explicit end(s). Existing physical assessments are unchanged.',
    ...(includeConnectionCheck?['Connection candidates are references only; rebuild each assessment with actual geometry and resistance.']:[])]};
}

function orderBayCorners(ports,useLevelPairs) {
  const ys = ports.map(p => p.xyz_m[1]);
  const spanY = Math.max(...ys) - Math.min(...ys);
  if (useLevelPairs && spanY > 0.05) {
    const byY = [...ports].sort((a, b) => a.xyz_m[1] - b.xyz_m[1]);
    const bot = byY.slice(0, 2), top = byY.slice(2, 4);
    const hVec = sub(bot[1].xyz_m, bot[0].xyz_m);
    const hLen = Math.hypot(...hVec);
    if (hLen < MIN) err('Bay bottom corners are too close.');
    const hUnit = hVec.map(v => v / hLen);
    const proj = p => p.xyz_m[0] * hUnit[0] + p.xyz_m[1] * hUnit[1] + p.xyz_m[2] * hUnit[2];
    bot.sort((a, b) => proj(a) - proj(b));
    top.sort((a, b) => proj(a) - proj(b));
    return [bot[0], bot[1], top[1], top[0]]; // [bl, br, tr, tl]
  }
  const c = [0, 1, 2].map(i => ports.reduce((s, p) => s + p.xyz_m[i], 0) / 4);
  const uRaw = sub(ports[0].xyz_m, c);
  const uLen = Math.hypot(...uRaw);
  if (uLen < MIN) err('Bay corners are too close.');
  const u = uRaw.map(v => v / uLen);
  let n = null;
  for (let k = 1; k < 4; k++) {
    const w = sub(ports[k].xyz_m, c);
    const cr = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
    const cl = Math.hypot(...cr);
    if (cl > 1e-4) { n = cr.map(v => v / cl); break; }
  }
  if (!n) err('Bay corners are collinear.');
  const v = [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]];
  const sorted = [...ports].sort((a, b) => {
    const da = sub(a.xyz_m, c), db = sub(b.xyz_m, c);
    return Math.atan2(da[0] * v[0] + da[1] * v[1] + da[2] * v[2], da[0] * u[0] + da[1] * u[1] + da[2] * u[2]) -
           Math.atan2(db[0] * v[0] + db[1] * v[1] + db[2] * v[2], db[0] * u[0] + db[1] * u[1] + db[2] * u[2]);
  });
  return sorted;
}

export function planBayBracing(model, { portIds, pattern, section, sections, sectionBinding, kneeOffsetMm = 600, pinned = true } = {}) {
  schema(model);
  if (!['x-brace', 'k-brace', 'knee-brace'].includes(pattern)) err('Unknown bracing pattern: ' + pattern);
  if (!Array.isArray(portIds) || portIds.length !== 4 || new Set(portIds).size !== 4) err('Select exactly 4 distinct bay corner ports.');
  const matches = (sections ?? []).filter(x => x.name === section);
  if (typeof section !== 'string' || !section.trim() || matches.length !== 1) err('Select an exact, unambiguous loaded catalogue section for bracing.');
  const row = matches[0];
  if (reservedPublishedName(section)) {
    if (row.published_supplement !== true || sectionBinding !== publishedDigestForName(section) || row.supplement_sha256 !== sectionBinding) {
      err('Explicit verified versioned published section binding required.');
    }
  } else if (sectionBinding != null || row.published_supplement === true) {
    err('Unexpected source binding for a nonpublished section.');
  }

  const ports=portIds.map(id=>exact(model.joint_ports,id,'joint port'));
  if(ports.some(p=>!fin(p.xyz_m)))err('Bay ports need finite canonical XYZ.');
  if(ports.some(p=>portOwnership(model,p)))err('Array-owned bays require explicit assembly/station bracing controls.');
  const corners=orderBayCorners(ports,pattern!=='x-brace'),[bl,br,tr,tl]=corners;
  const u=sub(br.xyz_m,bl.xyz_m),v=sub(tl.xyz_m,bl.xyz_m);
  const L=Math.hypot(...u),H=Math.hypot(...v);
  if(L<MIN||H<MIN||Math.abs(u.reduce((x,d,i)=>x+d*v[i],0))>L*H*1e-8||
     distance(tr.xyz_m,bl.xyz_m.map((x,i)=>x+u[i]+v[i]))>1e-6)
    err('Select four corners of a planar right-angle rectangular bay.');
  if(pattern!=='x-brace'&&(Math.abs(bl.xyz_m[1]-br.xyz_m[1])>1e-6||Math.abs(tl.xyz_m[1]-tr.xyz_m[1])>1e-6||tl.xyz_m[1]-bl.xyz_m[1]<MIN))
    err('K and knee braces require distinguishable level lower and upper corner pairs.');
  if(typeof pinned!=='boolean')err('Choose explicit brace-end bending intent.');
  const bayKey=JSON.stringify([...portIds].sort());
  if(model.members.some(m=>m.provenance?.bay_key===bayKey)||
     model.members.some(m=>m.provenance?.source==='canvas_bay_bracing'&&portIds.includes(m.ni_port)&&portIds.includes(m.nj_port)))
    err('This bay already carries a generated brace; remove it explicitly before regenerating.');
  let draft = structuredClone(model);
  const addedMembers = [];
  const addedPorts = [];
  const warnings = [];
  const relFlags = [false, false, false, false, Boolean(pinned), Boolean(pinned)];

  const findSpanningMember=(mState,p1Id,p2Id)=>{
    const members=mState.members.filter(m=>[m.ni_port,m.nj_port].includes(p1Id)&&[m.ni_port,m.nj_port].includes(p2Id));
    if(members.length>1)err('Ambiguous parallel members at bay edge '+p1Id+'–'+p2Id);
    if(members.length){
      const m=members[0],p=exact(mState.joint_ports,m.ni_port,'port'),q=exact(mState.joint_ports,m.nj_port,'port');
      if(!fin(pos(m,'i'))||!fin(pos(m,'j'))||distance(pos(m,'i'),p.xyz_m)>1e-6||distance(pos(m,'j'),q.xyz_m)>1e-6)
        err('Bay edge member does not match its corner ports.');
      if(attachmentHostOwner(mState,m.id))err('Bay edge has array ownership.');
    }
    return members[0];
  };
  if(pattern==='x-brace'){
    const perimeter=corners.map((p,i)=>findSpanningMember(draft,p.id,corners[(i+1)%4].id));
    if(perimeter.filter(Boolean).length<3)err('X bracing needs at least three existing members along the bay perimeter.');
  }else if(!findSpanningMember(draft,bl.id,tl.id)||!findSpanningMember(draft,br.id,tr.id)||
     !findSpanningMember(draft,tl.id,tr.id))
    err('Bracing requires the existing upper chord and both side members of the selected bay.');

  const addBrace = (pAId, pBId) => {
    const pA = exact(draft.joint_ports, pAId, 'joint port');
    const pB = exact(draft.joint_ports, pBId, 'joint port');
    if(findSpanningMember(draft,pAId,pBId)||draft.members.some(m=>fin(pos(m,'i'))&&fin(pos(m,'j'))&&
       ((distance(pos(m,'i'),pA.xyz_m)<=1e-6&&distance(pos(m,'j'),pB.xyz_m)<=1e-6)||
        (distance(pos(m,'j'),pA.xyz_m)<=1e-6&&distance(pos(m,'i'),pB.xyz_m)<=1e-6))))
      err('Duplicate brace geometry or connectivity is not allowed.');
    if (distance(pA.xyz_m, pB.xyz_m) < MIN) err('Brace length would be less than 20 mm.');
    const usedIds = new Set((draft.members ?? []).map(m => m.id));
    const id = nextUniqueId(usedIds, 'BR_');
    const mem = {
      id,
      ni_port: pA.id,
      nj_port: pB.id,
      xi_m: pA.xyz_m[0], yi_m: pA.xyz_m[1], zi_m: pA.xyz_m[2],
      xj_m: pB.xyz_m[0], yj_m: pB.xyz_m[1], zj_m: pB.xyz_m[2],
      section,
      role: 'brace',
      rotation_deg: 0,
      pinned: false,
      physical_span_id:id,
      releases_i: [...relFlags],
      releases_j: [...relFlags],
      provenance: { source: 'canvas_bay_bracing', pattern, bay_key:bayKey },
    };
    draft.members.push(mem);
    addedMembers.push(id);
  };

  if (pattern === 'x-brace') {
    addBrace(bl.id, tr.id);
    addBrace(br.id, tl.id);
    warnings.push('Added 2 X-brace diagonals (no centre crossing node created; split explicitly if connected at midspan).');
  } else if (pattern === 'k-brace') {
    const topChord = findSpanningMember(draft, tl.id, tr.id);
    const splitRes=planMemberSplit(draft,{memberId:topChord.id,mode:'midspan'});
    draft=splitRes.model;
    const midPortId=splitRes.portIds[0];
    addedPorts.push(midPortId);
    warnings.push('Split top chord '+topChord.id+' at explicit midpoint '+midPortId+'.');
    addBrace(bl.id, midPortId);
    addBrace(br.id, midPortId);
  } else if (pattern === 'knee-brace') {
    const offMm = kneeOffsetMm;
    if (!Number.isFinite(offMm) || offMm < 50) err('Knee brace offset must be at least 50 mm.');
    const topChord = findSpanningMember(draft, tl.id, tr.id);
    const colL = findSpanningMember(draft, bl.id, tl.id);
    const colR = findSpanningMember(draft, br.id, tr.id);
    if (!topChord || (!colL && !colR)) err('Knee bracing requires an existing top beam and at least one column member connecting the selected bay corners.');
    const beamLenMm = distance(tl.xyz_m, tr.xyz_m) * 1000;
    const minBeamNeeded = (colL && colR ? 2 * offMm : offMm) + 40;
    if (beamLenMm < minBeamNeeded) err('Top beam is too short for ' + offMm + ' mm knee braces.');

    const splitFromCorner = (memberId, cornerPortId, distMm) => {
      const cur = exact(draft.members, memberId, 'member');
      const curLenMm = distance(pos(cur, 'i'), pos(cur, 'j')) * 1000;
      const fromI = cur.ni_port === cornerPortId ? distMm : curLenMm - distMm;
      const res = planMemberSplit(draft, { memberId: cur.id, mode: 'distance', distanceMm: fromI });
      draft = res.model;
      addedPorts.push(res.portIds[0]);
      return { portId: res.portIds[0], segIds: res.memberIds };
    };

    let beamSegForRight = topChord.id;
    if (colL) {
      const colSplit = splitFromCorner(colL.id, tl.id, offMm);
      const beamSplit = splitFromCorner(topChord.id, tl.id, offMm);
      addBrace(colSplit.portId, beamSplit.portId);
      beamSegForRight = draft.members.find(m => beamSplit.segIds.includes(m.id) && (m.ni_port === tr.id || m.nj_port === tr.id))?.id ?? topChord.id;
    }
    if (colR) {
      const colSplit = splitFromCorner(colR.id, tr.id, offMm);
      const beamSplit = splitFromCorner(beamSegForRight, tr.id, offMm);
      addBrace(colSplit.portId, beamSplit.portId);
    }
    warnings.push('Split bay column(s) and top beam at ' + offMm + ' mm from corner(s) and added 45° knee brace(s).');
  }

  const names = items => [...(items.members ?? []), ...(items.sleepers ?? [])].map(m => m.section);
  const old = model.metadata?.published_section_bindings;
  validateSavedBindings(names(model), old);
  const known = [...(sections ?? [])];
  for (const [name, supplement_sha256] of Object.entries(old ?? {})) {
    if (!known.some(x => x.name === name)) known.push({ name, published_supplement: true, supplement_sha256 });
  }
  const bindings = publishedBindings(names(draft), known, old);
  validateSavedBindings(names(draft), bindings);
  if (Object.keys(bindings).length || old != null) {
    draft.metadata = { ...draft.metadata };
    if (Object.keys(bindings).length) draft.metadata.published_section_bindings = bindings;
    else delete draft.metadata.published_section_bindings;
  }
  draft.grid = deriveWorkbenchGrid(draft);
  return { model: draft, memberIds: addedMembers, portIds: addedPorts, warnings };
}
