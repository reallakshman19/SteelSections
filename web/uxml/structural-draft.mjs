import {inspectStructuralDocument,storedMmToWorkbenchM} from './structural-contract.mjs';
import {createEmptyWorkbench} from '../workbench-store.mjs';
import {jointMemberAxes} from '../workbench-joint-editor.mjs';
const sub=(a,b)=>a.map((x,i)=>x-b[i]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),dist=(a,b)=>Math.hypot(...sub(a,b));
const xyz=p=>[p.x,p.y,p.z],finite=x=>typeof x==='number'&&Number.isFinite(x);
const direction=p=>[p[0],p[2],-p[1]];
const finiteVec=p=>Array.isArray(p)&&p.length===3&&p.every(finite);
const kinds=new Set(['BS5950_BS8110_LEGACY','EUROCODE_EN1993_EN1992','AISC360_ASCE7_ACI318']);
const fail=m=>{throw Error('UXML geometry draft: '+m)};
const clean=x=>x===0?0:x;
function rotationFor(m,a,b){
 const row={xi_m:a[0],yi_m:a[1],zi_m:a[2],xj_m:b[0],yj_m:b[1],zj_m:b[2],rotation_deg:0};
 const axes=jointMemberAxes(row),web=m.localFrame?.webPlaneAxis,major=m.localFrame?.majorAxis;
 if(!axes||!finiteVec(web)||!finiteVec(major))return {rotationDeg:finite(m.rollDeg)?m.rollDeg:0,status:'SOURCE_ORIENTATION_UNRESOLVED'};
 const w=direction(web),z=direction(major).map(v=>-v);
 const angle=Math.atan2(dot(w,axes.z),dot(w,axes.y))*180/Math.PI;
 const r=jointMemberAxes({...row,rotation_deg:angle});
 if(!r||Math.abs(dot(r.y,w)-1)>1e-8||Math.abs(dot(r.z,z)-1)>1e-8)return {rotationDeg:finite(m.rollDeg)?m.rollDeg:0,status:'SOURCE_ORIENTATION_UNRESOLVED'};
 return {rotationDeg:clean(angle),status:'SOURCE_FRAME_MAPPED_NOT_CONFIRMED'};
}
function hostStation(row,p,tol){
 const d=sub(row.endMm,row.startMm),L2=dot(d,d),s=dot(sub(p,row.startMm),d)/L2;
 if(s< -tol/row.lengthMm||s>1+tol/row.lengthMm||dist(p,row.startMm.map((v,i)=>v+s*d[i]))>tol)fail('declared node not on member '+row.id);
 if(Math.abs(s)*row.lengthMm<=tol)return 0;if(Math.abs(1-s)*row.lengthMm<=tol)return 1;return s;
}
// Creates a deliberately unsolved physical topology draft. Every port is
// explicitly unresolved and the solve API independently refuses it. Nothing
// in a typical drawing template becomes an analytical support or end release.
export function stageStructuralDraft(source,{codeBasis,topology='independent',projectId=null}={}){
 if(!kinds.has(codeBasis))fail('choose an explicit project code basis');
 if(!['independent','declared_nodes'].includes(topology))fail('choose explicit topology intent');
 const v=inspectStructuralDocument(source);if(!v.geometryValid||!v.members.length)fail('valid supported steel geometry required');
 if(v.members.length>2500)fail('geometry draft preview budget exceeded; source export remains available');
 if(v.members.some(m=>!m.section||!m.grade||!m.mark))fail('steel member section, material and physical mark must be declared');
 const grades=[...new Set(v.members.map(m=>m.grade))];if(grades.length!==1)fail('mixed grades require a project material mapping; source preview remains editable/exportable');
 const model=createEmptyWorkbench(projectId??source.Header?.modelId??'UXML-DRAFT',codeBasis);
 model.grade=grades[0];model.metadata.include_self_weight=false;
 model.metadata.uxml_geometry_draft={status:'UNRESOLVED_STRUCTURAL_INTENT',sourceSchema:source.schemaVersion,topology,codeBasisSelection:'EXPLICIT_USER_DRAFT_PROFILE',materialBasis:'Source grade; elastic properties not qualified',missing:['connection fixity','supports','loads and combinations','material stiffness provenance','source holds']};
 model.metadata.uxml_exchange_source=structuredClone(source);
 model.metadata.uxml_reference_ids=[...v.referenceIds];
 const rows=new Map(v.members.map(m=>[m.id,m])),stations=new Map(v.members.map(m=>[m.id,new Map()]));
 const ports=new Map(),tol=1e-6;
 function setStation(m,t,port,p){
   const map=stations.get(m.id);
   for(const [s,j] of map)if(Math.abs(s-t)*m.lengthMm<=tol){
     if(j.port!==port)fail('ambiguous distinct nodes at same physical station on '+m.id);
     return;
   }
   map.set(t,{port,p});
 }
 if(topology==='declared_nodes'){
   if(source.schemaVersion!=='uxml-topology-v2.1')fail('no explicit structural node graph in legacy source; use independent geometry until reviewed');
   for(const node of source.Nodes??[]){
     if(node.nodeKind==='TRAY_SUPPORT_NODE')continue;
     const host=rows.get(node.primaryMemberId);if(!host)fail('node host is not a selected structural member '+node.id);
     const p=xyz(node.pointMm);if(!finiteVec(p))fail('invalid node coordinates');
     const pid='uxml-node:'+node.id;
     setStation(host,hostStation(host,p,tol),pid,p);
     for(const e of node.incomingEnds??[]){
       const m=rows.get(e.componentId);if(!m)continue;
       const t=e.end==='EP1'?0:e.end==='EP2'?1:null;if(t===null)fail('unresolved incoming station '+e.componentId);
       if(dist(t===0?m.startMm:m.endMm,p)>tol)fail('incoming endpoint misses node '+node.id);
       setStation(m,t,pid,p);
     }
   }
 }
 const addPort=(pid,p)=>{
  const xyz_m=storedMmToWorkbenchM(p),old=ports.get(pid);
  if(old){if(dist(old.xyz_m,xyz_m)>tol/1000)fail('shared port coordinate conflict');return;}
  ports.set(pid,{id:pid,xyz_m,connection_kind:'uxml_unresolved',releases_6dof:[false,false,false,false,false,false],stiffness_6dof:null,eccentric_offset_xyz_m:[0,0,0],spec:'UXML geometry only — release/support intent not established',provenance:{source:'UXML',state:'UNRESOLVED'}});
 };
 for(const m of v.members){
   const map=stations.get(m.id);
   if(!map.has(0))setStation(m,0,'uxml-end:'+m.startAnchorId,m.startMm);
   if(!map.has(1))setStation(m,1,'uxml-end:'+m.endAnchorId,m.endMm);
   const seq=[...map.entries()].sort((a,b)=>a[0]-b[0]);
   for(const [,r] of seq)addPort(r.port,r.p);
   const physicalId='uxml-member:'+m.id;
   for(let i=0;i<seq.length-1;i++){
     const [t0,r0]=seq[i],[t1,r1]=seq[i+1],a=storedMmToWorkbenchM(r0.p),b=storedMmToWorkbenchM(r1.p),rot=rotationFor(m,a,b);
     if(dist(a,b)<=tol/1000)fail('zero-length split member');
     model.members.push({id:seq.length===2?physicalId:physicalId+':seg'+(i+1),ni_port:r0.port,nj_port:r1.port,
       xi_m:a[0],yi_m:a[1],zi_m:a[2],xj_m:b[0],yj_m:b[1],zj_m:b[2],section:m.section,
       role:Math.abs(a[0]-b[0])<=tol/1000&&Math.abs(a[2]-b[2])<=tol/1000?'column':'beam',
       rotation_deg:rot.rotationDeg,rotated_90:false,physical_span_id:physicalId,Le_x_m:null,Le_y_m:null,L_ltb_m:null,
       restraint_directions:{},releases_i:[false,false,false,false,false,false],releases_j:[false,false,false,false,false,false],
       is_cantilever:false,pinned:false,provenance:{source:'UXML',source_component_id:m.id,source_mark:m.mark,source_roll_deg:m.rollDeg,source_insertion_point:m.insertionPoint,source_station_interval:[t0,t1],orientation_status:rot.status}});
   }
 }
 model.joint_ports=[...ports.values()];
 const sortedUnique=a=>[...new Set(a)].sort((x,y)=>x-y);
 model.grid={x_stations_m:sortedUnique(model.joint_ports.map(p=>p.xyz_m[0])),y_elevations_m:sortedUnique(model.joint_ports.map(p=>p.xyz_m[1])),z_stations_m:sortedUnique(model.joint_ports.map(p=>p.xyz_m[2]))};
 return {model,physicalMembers:v.members.length,analyticalSegments:model.members.length,ports:model.joint_ports.length,referenceOnly:v.referenceIds.length,sourceLengthMm:v.totalLengthMm,topology,analysisReady:false};
}
