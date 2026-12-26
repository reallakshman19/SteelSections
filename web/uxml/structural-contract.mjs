import {V1,V21,validateConsumerHistoricalExtension} from './structural-xml.mjs';
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const vec=x=>Array.isArray(x)&&x.length===3&&x.every(finite);
const point=v=>obj(v)&&['x','y','z'].every(k=>finite(v[k]))?[v.x,v.y,v.z]:null;
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
const norm=a=>Math.hypot(...a);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const str=s=>typeof s==='string'&&!!s.trim();
const arr=(a)=>Array.isArray(a)?a:[];
const near=(a,b,t=1e-7)=>Math.abs(a-b)<=t;
const profile=(c)=>c.sectionRef??c.rawAttributes?.['STEEL-SECTION']??c.derived?.engineeringAttributes?.['STEEL-SECTION']??null;
const attr=(c,k)=>c.rawAttributes?.[k]??c.derived?.engineeringAttributes?.[k]??null;
export function structuralScope(c){
  const group=String(c?.pipelineRef??'').toUpperCase(),discipline=c?.draftingRole?.discipline,section=String(profile(c)??'').toUpperCase();
  if(c?.type==='CABLE-TRAY'||discipline==='ELECTRICAL_REFERENCE'||group.includes('CABLE TRAY')||section.startsWith('TRAY '))return 'REFERENCE';
  if(c?.type==='STEEL-MEMBER'&&(!discipline||typeof discipline==='string'&&discipline.startsWith('STRUCTURAL_')))return 'STEEL';
  return 'UNSUPPORTED';
}
function triad(a,b,c){return [a,b,c].every(vec)&&[a,b,c].every(v=>near(norm(v),1))&&near(dot(a,b),0)&&near(dot(a,c),0)&&near(dot(b,c),0)&&near(dot(cross(a,b),c),1)}
// Semantic checks are separate from syntax and engineering certification.
// A HOLD permits source custody/geometry preview but never automatic solver-ready promotion.
export function inspectStructuralDocument(doc,{geometryToleranceMm=1e-6}={}){
  const issues=[];const add=(severity,code,message,id=null)=>issues.push({severity,code,message,entityId:id});
  const error=(code,message,id)=>add('ERROR',code,message,id);
  const hold=(code,message,id)=>add('HOLD',code,message,id);
  const warning=(code,message,id)=>add('WARNING',code,message,id);
  const maps={};
  function index(name,key='id'){
    const m=new Map();if(!Array.isArray(doc?.[name])){error('COLLECTION_MISSING',name+' missing');return m;}
    for(const r of doc[name]){const id=r?.[key];if(!str(id)){error('ID_MISSING',name+' has missing '+key);continue;}if(m.has(id))error('ID_DUPLICATE',name+' duplicates '+id,id);else m.set(id,r);}
    maps[name]=m;return m;
  }
  if(![V1,V21].includes(doc?.schemaVersion))error('VERSION','Unknown UXML version');
  const modern=doc?.schemaVersion===V21;
  if(modern&&Object.hasOwn(doc,'MtoSnapshot')){try{validateConsumerHistoricalExtension('MtoSnapshot',doc.MtoSnapshot);hold('HISTORICAL_CONSUMER_MTO','Consumer-returned MtoSnapshot has no verified quantity basis, source identity, or current procurement authority. Recalculate from actual source geometry.');}catch(e){error('HISTORICAL_CONSUMER_MTO_INVALID',e.message);}}
  if(modern&&Object.hasOwn(doc,'LossContract')){try{validateConsumerHistoricalExtension('LossContract',doc.LossContract);for(const row of doc.LossContract)hold('HISTORICAL_CONSUMER_LOSS',row.kind+': '+row.message,row.id??null);}catch(e){error('HISTORICAL_CONSUMER_LOSS_INVALID',e.message);}}
  const axes=doc?.Header?.axes;
  if(!axes){
    hold('AXES_MISSING','Legacy file has no declared coordinate basis; confirm before engineering use');
  }else{
    if(axes.version!==(modern?'uxml-axes/2.1':'uxml-axes/1'))error('AXES_VERSION','Unsupported axes version for profile');
    const s=axes.stored;if(s?.id!=='PSI116_XYZ_MM'||s?.up!=='+Z'||s?.unit!=='mm'||(modern&&s?.handedness!=='RIGHT_HANDED'))error('AXES_BASIS','Stored coordinates must be right-handed PSI116 XYZ mm (+Z up)');
    if(axes.source&&(axes.source.up==='+Y'?axes.source.map!=='X,-Z,Y':axes.source.up==='+Z'?axes.source.map!=='X,Y,Z':true))error('AXES_SOURCE_MAP','Source basis mapping invalid or mirrored');
  }
  if(doc?.Units?.coordinates!=='MM'||doc?.Units?.length!=='MM')error('UNITS','Coordinate and length units must be explicitly MM');
  const components=index('Components'),anchors=index('Anchors'),ports=index('Ports'),segments=index('Segments'),pipes=index('Pipelines');
  const members=[],referenceIds=[],unsupportedIds=[];
  const requireRef=(m,k,where,id)=>{if(!str(k)||!m.has(k)){error('REFERENCE',where+' references missing '+k,id);return null}return m.get(k)};
  for(const a of anchors.values()){requireRef(components,a.componentId,'Anchor',a.id);if(!point(a.point))error('POINT','Anchor coordinates must be finite XYZ',a.id);}
  for(const a of ports.values()){
    requireRef(components,a.componentId,'Port',a.id);const b=requireRef(anchors,a.anchorId,'Port anchor',a.id);if(b&&b.componentId!==a.componentId)error('OWNERSHIP','Port references anchor of different component',a.id);
  }
  for(const s of segments.values()){
    requireRef(components,s.componentId,'Segment',s.id);
    if(s.startAnchorId||s.endAnchorId){
      for(const id of [s.startAnchorId,s.endAnchorId]){const a=requireRef(anchors,id,'Segment anchor',s.id);if(a&&a.componentId!==s.componentId)error('OWNERSHIP','Segment references anchor of different component',s.id);}
    }
  }
  const pipeMembership=new Map();
  for(const p of pipes.values()){
    if(!Array.isArray(p.componentIds))error('PIPELINE','Pipeline missing componentIds',p.id);
    for(const id of arr(p.componentIds)){const c=requireRef(components,id,'Pipeline',p.id);if(c&&c.pipelineRef!==p.pipelineRef)error('PIPELINE','Pipeline membership conflicts with component',id);pipeMembership.set(id,(pipeMembership.get(id)??0)+1);}
  }
  for(const c of components.values()){
    for(const [name,ids,map] of [['anchorIds',c.anchorIds,anchors],['portIds',c.portIds,ports],['segmentIds',c.segmentIds,segments]]){
      if(!Array.isArray(ids)||new Set(ids).size!==ids.length){error('OWNERSHIP','Missing or duplicate '+name,c.id);continue;}
      for(const id of ids){const row=requireRef(map,id,name,c.id);if(row&&row.componentId!==c.id)error('OWNERSHIP',name+' references another component',c.id);}
    }
    if(pipeMembership.get(c.id)!==1)error('PIPELINE','Component needs one declared pipeline membership',c.id);
    const scope=structuralScope(c);
    if(scope==='REFERENCE'){referenceIds.push(c.id);continue;}
    if(scope==='UNSUPPORTED'){unsupportedIds.push(c.id);warning('UNSUPPORTED_TYPE','Not included in structural analysis',c.id);continue;}
    const as=arr(c.anchorIds).map(id=>anchors.get(id));
    const a=as.filter(q=>q?.role==='EP1'),b=as.filter(q=>q?.role==='EP2');
    if(as.length!==2||a.length!==1||b.length!==1||!point(a[0]?.point)||!point(b[0]?.point)){
      hold('MEMBER_ENDS','Explicit two distinct EP1/EP2 anchors needed',c.id);continue;
    }
    const pi=point(a[0].point),pj=point(b[0].point),L=norm(sub(pj,pi));
    if(!(L>geometryToleranceMm)){error('ZERO_LENGTH','Degenerate steel member',c.id);continue;}
    const ss=arr(c.segmentIds).map(id=>segments.get(id));
    if(ss.length!==1||ss[0]?.type!=='STEEL-MEMBER_AXIS'||ss[0]?.startAnchorId!==a[0].id||ss[0]?.endAnchorId!==b[0].id)hold('SEGMENT_BASIS','Cannot establish unique directed member axis from declared segment',c.id);
    else if(!finite(ss[0].length)||ss[0].lengthUnit!=='MM'||Math.abs(ss[0].length-L)>geometryToleranceMm)hold('SEGMENT_LENGTH','Declared segment length differs from endpoints',c.id);
    const sec=profile(c),mark=c.draftingRole?.memberMark??attr(c,'STEEL-MARK'),material=c.material??attr(c,'MATERIAL');
    const roll=c.localFrame?.rollDeg??attr(c,'STEEL-ROLL-DEG'),insertion=c.localFrame?.insertionPoint??attr(c,'STEEL-INSERTION-POINT');
    if(!str(sec))hold('SECTION_MISSING','No explicit section identity',c.id);
    if(!str(mark))hold('MARK_MISSING','No physical piece mark',c.id);
    if(!str(material))hold('MATERIAL_MISSING','No grade',c.id);
    if(!finite(roll)||!str(insertion))hold('ORIENTATION_MISSING','Roll and insertion point not fully declared',c.id);
    if(modern){
      const f=c.localFrame;
      if(!triad(f?.memberAxis,f?.majorAxis,f?.webPlaneAxis)||!near(dot(f.memberAxis,sub(pj,pi).map(x=>x/L)),1))hold('MEMBER_FRAME','Local frame does not match directed endpoint triad',c.id);
      if(f?.axisParityChecked!==true)hold('AXIS_PARITY','Axis parity not confirmed',c.id);
      const e=c.physicalEnds;
      if(![e?.startSetbackMm,e?.endSetbackMm,e?.workPointLengthMm,e?.cutLengthMm].every(finite)||e.startSetbackMm<0||e.endSetbackMm<0||e.cutLengthMm<=0||!near(e.workPointLengthMm,L,geometryToleranceMm)||!near(e.cutLengthMm,L-e.startSetbackMm-e.endSetbackMm,geometryToleranceMm))hold('CUT_LENGTH','Provisional cut dimensions inconsistent with directed workpoint length',c.id);
    }
    members.push({id:c.id,mark:mark??null,section:sec,grade:material,rollDeg:roll??null,insertionPoint:insertion??null,startAnchorId:a[0].id,endAnchorId:b[0].id,startMm:pi,endMm:pj,lengthMm:L,localFrame:c.localFrame??null,physicalEnds:c.physicalEnds??null});
  }
  // Coincidence and endpoint-on-span in geometry are advisory, never auto-connect.
  // Orthogonal spatial bucketing in a later UI phase will optimize scale; qualification
  // reports withheld discovery on large N instead of an expensive unbounded loop.
  const candidates=[];
  if(members.length>2500)warning('CANDIDATE_BUDGET','Geometry junction search withheld above 2500-member preview; use explicit node graph');
  else for(const h of members){
    const p=h.startMm,q=h.endMm,v=sub(q,p),L2=dot(v,v);
    const minX=Math.min(p[0],q[0])-geometryToleranceMm,maxX=Math.max(p[0],q[0])+geometryToleranceMm,minY=Math.min(p[1],q[1])-geometryToleranceMm,maxY=Math.max(p[1],q[1])+geometryToleranceMm,minZ=Math.min(p[2],q[2])-geometryToleranceMm,maxZ=Math.max(p[2],q[2])+geometryToleranceMm;
    for(const g of members){if(g.id===h.id)continue;for(const [end,w] of [['I',g.startMm],['J',g.endMm]]){
      // Broad phase only: rejection beyond the tolerance-inflated chord AABB
      // cannot remove any point accepted by the exact perpendicular residual.
      if(w[0]<minX||w[0]>maxX||w[1]<minY||w[1]>maxY||w[2]<minZ||w[2]>maxZ)continue;
      const t=dot(sub(w,p),v)/L2;if(t<=geometryToleranceMm/h.lengthMm||t>=1-geometryToleranceMm/h.lengthMm)continue;
      if(norm(sub(w,p.map((x,i)=>x+t*v[i])))<=geometryToleranceMm)candidates.push({hostMemberId:h.id,guestMemberId:g.id,guestEnd:end,stationRatio:t,pointMm:w,status:'PROPOSED_NOT_CONNECTED'});
    }}
  }
  if(candidates.length)hold('INTERIOR_CONNECTIONS','Endpoint-on-span connections require explicit topology intent');
  if(modern){
    const sections=index('SectionCatalog','sectionId'),nodes=index('Nodes'),templates=index('ConnectionTemplates','templateId'),connections=index('Connections'),supports=index('Supports'),holds=index('HoldLedger','holdId');
    for(const c of components.values())requireRef(sections,c.sectionRef,'Section catalogue',c.id);
    const levels=new Set(arr(doc.GridSystem?.levels).map(l=>l?.id));
    for(const n of nodes.values()){
      if(!point(n.pointMm))error('NODE_POINT','Invalid node point',n.id);
      requireRef(components,n.primaryMemberId,'Node primary member',n.id);
      if(!levels.has(n.levelId))error('LEVEL_REFERENCE','Node level missing',n.id);
      for(const e of arr(n.incomingEnds))requireRef(components,e.componentId,'Node incoming end',n.id);
    }
    const all=[...connections.values(),...supports.values()];
    for(const c of all){
      requireRef(nodes,c.nodeId,'Connection node',c.id);
      const tpl=requireRef(templates,c.templateId,'Connection template',c.id);
      if(tpl&&c.detailRef!==tpl.detailRef)error('DETAIL_REFERENCE','Template detail ID inconsistent',c.id);
      if(connections.has(c.id)){
        requireRef(components,c.supportedComponentId,'Supported component',c.id);requireRef(components,c.supportingComponentId,'Supporting component',c.id);
        const f=c.jointLocalFrame;if(!point(f?.originMm)||!triad(f?.xj,f?.yj,f?.zj))hold('JOINT_FRAME','Invalid joint-local frame',c.id);
        if(tpl&&!arr(tpl.applicableEntryFaces).includes(c.entryFace))hold('ENTRY_FACE','Template not applicable to declared entry face',c.id);
      }else requireRef(components,c.componentId,'Support component',c.id);
      if(!['INTENT_ONLY','TYPICAL_STANDARD','SHOP_EXACT'].includes(c.authorityLevel))error('AUTHORITY','Unknown connection authority',c.id);
      for(const h of arr(c.holdIds))requireRef(holds,h,'Connection hold',c.id);
      if(c.status!=='CONFIRMED')hold('PROVISIONAL_DETAIL','Connection/support not confirmed; no design qualification',c.id);
    }
    for(const h of holds.values())if(h.status!=='RESOLVED')hold('SOURCE_HOLD',h.description??'Source hold',h.holdId);
  }else hold('STRUCTURAL_INTENT_MISSING','Legacy geometry does not establish structural joints, supports or loads');
  hold('ANALYSIS_NOT_VERIFIED','Drawing exchange never establishes an analysis pass');
  const totalLengthMm=members.reduce((sum,m)=>sum+m.lengthMm,0);
  return {schemaVersion:doc.schemaVersion,profile:doc.profile,issues,members,referenceIds,unsupportedIds,candidates,totalLengthMm,geometryValid:!issues.some(x=>x.severity==='ERROR'),analysisReady:false};
}
export const storedMmToWorkbenchM=p=>{if(!vec(p))throw Error('Explicit finite XYZ required');return [p[0]/1000,p[2]/1000,-p[1]/1000].map(v=>v===0?0:v)};
export const workbenchMToStoredMm=p=>{if(!vec(p))throw Error('Explicit finite XYZ required');return [p[0]*1000,-p[2]*1000,p[1]*1000].map(v=>v===0?0:v)};
