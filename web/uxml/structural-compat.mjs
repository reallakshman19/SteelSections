// Separate native v2.1 and backward-compatible v1 transport. No opaque original XML replay.
// The typed v2.1 drawing collections are retained in the recognized Header carrier,
// while the editable component fields stay in ordinary legacy records + derived metadata.
import {V1,V21} from './structural-xml.mjs';
import {inspectStructuralDocument,structuralScope} from './structural-contract.mjs';
const clone=x=>structuredClone(x);
const carrier='steelSectionsExchange',componentCarrier='steelSectionsV21';
const version='steel-sections/uxml-drawing-bridge-v1';
const extSections=['GridSystem','SectionCatalog','Nodes','ConnectionTemplates','Connections','Supports','DrawingContract','HoldLedger'];
const keep=(x,keys)=>Object.fromEntries(keys.filter(k=>Object.hasOwn(x,k)).map(k=>[k,clone(x[k])]));
const canonical=x=>JSON.stringify(x,(_k,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
const sha=async x=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(canonical(x))))).map(b=>b.toString(16).padStart(2,'0')).join('');
const groupBy=(rows,key)=>{const m=new Map();for(const r of rows){const k=r[key];if(!m.has(k))m.set(k,[]);m.get(k).push(r);}return m;};
const raw=(c,k)=>c.rawAttributes?.[k]??c.derived?.engineeringAttributes?.[k]??null;
const fail=m=>{throw Error('Structural exchange: '+m)};
const componentFields=['type','orientation','localFrame','physicalEnds','draftingRole','confidence','sectionRef','material'];
const omit=(x,keys)=>Object.fromEntries(Object.entries(x).filter(([k])=>!keys.includes(k)).map(([k,v])=>[k,clone(v)]));
// Deliberately bind all base geometry and physical attributes, not cosmetic output
// fields. A namespace change requires a reviewed explicit correspondence rather than
// treating historical drawing attachments as current.
function fingerprintRecord(d,onlySteel=false){
 const anchors=new Map(d.Anchors.map(a=>[a.id,a]));
 return d.Components.filter(c=>!onlySteel||structuralScope(c)==='STEEL').map(c=>({
   id:c.id,pipelineRef:c.pipelineRef,scope:structuralScope(c),
   section:raw(c,'STEEL-SECTION'),material:raw(c,'MATERIAL'),mark:raw(c,'STEEL-MARK'),
   roll:raw(c,'STEEL-ROLL-DEG'),insertion:raw(c,'STEEL-INSERTION-POINT'),
   anchors:c.anchorIds.map(id=>{const a=anchors.get(id);return {id,role:a?.role??null,point:a?.point??null}}).sort((a,b)=>String(a.role).localeCompare(String(b.role))||a.id.localeCompare(b.id))
 })).sort((a,b)=>a.id.localeCompare(b.id));
}
function atomicGeometryGuard(d){let v=inspectStructuralDocument(d);if(!v.geometryValid)fail(v.issues.filter(x=>x.severity==='ERROR').map(x=>x.code+': '+x.message).join('; '));return v;}
export async function v21ToV1Rich(d){
 if(d.schemaVersion!==V21)fail('native v2.1 document required');
 atomicGeometryGuard(d);
 const sections=new Map(d.SectionCatalog.map(x=>[x.sectionId,x])),anchorByOwner=groupBy(d.Anchors,'componentId'),portByOwner=groupBy(d.Ports,'componentId'),segmentByOwner=groupBy(d.Segments,'componentId');
 const out={schemaVersion:V1,profile:'UXML-TOPOLOGY-FULL',Header:{...clone(d.Header),axes:{version:'uxml-axes/1',stored:{id:'PSI116_XYZ_MM',up:'+Z',unit:'mm'},source:clone(d.Header.axes.source)}},Units:clone(d.Units),Adapter:{...clone(d.Adapter),schema:'piping-adapter/v1'},Sources:[],Mappings:[],Pipelines:d.Pipelines.map(p=>({...clone(p),pipeLength:0,derivationMethod:'COMPONENT_PIPELINE_REF'})),Components:[],Anchors:d.Anchors.map(a=>({...clone(a),sourceField:a.role,confidence:'EXACT_SOURCE',fallbackLevel:'',derivationMethod:'STRUCTURAL_EXCHANGE',diagnostics:[]})),Ports:d.Ports.map(a=>({...clone(a),bore:null,connectsTo:'ENDPOINT',maxDegree:1,diagnostics:[]})),Segments:d.Segments.map(a=>({...clone(a),bore:null,supportAnchorId:'',diagnostics:[]})),Supports:[],TopologyHints:[],RayEvidence:[],LossContract:[],Diagnostics:[]};
 for(const c of d.Components){
   const baseType=c.type==='CABLE-TRAY'?'STEEL-MEMBER':c.type;
   const mark=c.draftingRole?.memberMark??null;
   const attrs={MATERIAL:c.material,'STEEL-SECTION':c.sectionRef,'STEEL-CATALOGUE':sections.get(c.sectionRef)?.catalogueRef??null,'STEEL-ROLL-DEG':c.localFrame?.rollDeg??null,'STEEL-INSERTION-POINT':c.localFrame?.insertionPoint??null,'STEEL-MARK':mark,ORIENTATION:c.orientation,'PIPELINE-REFERENCE':c.pipelineRef,SOURCE:'structural-exchange'};
   const stableKey='ss:'+await sha([d.Header.projectId??null,d.Header.modelId??null,c.id]);
   const extension={stableKey,...keep(c,componentFields),sourceComponentId:c.id,sourceMetadata:omit(c,['id','pipelineRef','anchorIds','portIds','segmentIds']),sourceAnchors:(anchorByOwner.get(c.id)??[]).map(a=>omit(a,['point'])),sourcePorts:(portByOwner.get(c.id)??[]).map(p=>clone(p)),sourceSegments:(segmentByOwner.get(c.id)??[]).map(s=>clone(s))};
   out.Components.push({id:c.id,sourceRefs:[{format:'UXML-V2.1',componentId:c.id}],type:baseType,normalizedType:baseType,pipelineRef:c.pipelineRef,lineKey:'',refNo:'',seqNo:'',name:c.id,bore:null,branchBore:null,boreUnit:'MM',sizeRaw:'',skey:'',ca:{},rawAttributes:attrs,normalized:{type:baseType,subtype:'',nps:'',dn:'',schedule:'',classRating:'',facing:'',endType:'',supportKind:''},derived:{bore:null,outletBore:null,branchBore:null,sourceAnchorRolesExplicit:true,engineeringGeometry:{},engineeringAttributes:clone(attrs),[componentCarrier]:extension},anchorIds:clone(c.anchorIds),portIds:clone(c.portIds),segmentIds:clone(c.segmentIds),supportId:'',confidence:c.confidence??'EXACT_SOURCE',diagnostics:[]});
 }
 const ext=Object.fromEntries([...extSections,...['MtoSnapshot','LossContract'].filter(k=>Object.hasOwn(d,k))].map(k=>[k,clone(d[k])]));
 // A consumer can retain a v1 analysis header after converting or editing native
 // drawing fields; it is historical custody, never a new editable frame source.
 delete out.Header.steelSectionsAnalysisExchange;
 if(d.LossContract)out.LossContract=clone(d.LossContract);
 if(d.MtoSnapshot)out.LossContract.push({kind:'HISTORICAL_CONSUMER_MTO',severity:'WARNING',message:'Consumer MtoSnapshot retained as historical drawing metadata; not current quantities.'});
 out.Header[carrier]={version,sourceSchema:V21,sourceProfile:d.profile,sourceHeader:clone(d.Header),sourceUnits:clone(d.Units),sourceAxes:clone(d.Header.axes),sourceAdapter:clone(d.Adapter),sourcePipelines:clone(d.Pipelines),drawingSections:ext,geometryDigest:await sha(fingerprintRecord(out)),structuralGeometryDigest:await sha(fingerprintRecord(out,true)),resultState:'EXTERNAL_UNVERIFIED',scope:'STRUCTURAL_DRAWING_AND_REFERENCE'};
 // Structural support records are not encoded as piping restraints.
 out.Header[carrier].transportNotice='Structural support and connection records retained in Header; not pipe support definitions.';
 return out;
}
export async function inspectRichFreshness(d){
 const c=d?.Header?.[carrier];if(!c||c.version!==version)return {state:'NOT_PRESENT',structuralState:'NOT_PRESENT',reason:'No supported v2.1 compatibility carrier'};
 let geom=await sha(fingerprintRecord(d)),structural=await sha(fingerprintRecord(d,true));
 const state=geom===c.geometryDigest?'MATCHED_GEOMETRY':'STALE_GEOMETRY';
 return {state,structuralState:structural===c.structuralGeometryDigest?'MATCHED_GEOMETRY':'STALE_GEOMETRY',geometryDigest:geom,structuralGeometryDigest:structural,reason:state==='MATCHED_GEOMETRY'?'Geometry matches source carrier; imported results remain external/unverified':'Geometry or identity changed; review/remap prior drawing records before native v2.1 restoration'};
}
export async function restoreUneditedV21(d){
 if(d.schemaVersion!==V1)fail('v1 compatibility document required');
 atomicGeometryGuard(d);
 const c=d.Header[carrier],freshness=await inspectRichFreshness(d);
 if(freshness.state!=='MATCHED_GEOMETRY')return {document:null,freshness,canExportV1:true};
 const Header=clone(c.sourceHeader??d.Header);delete Header[carrier];Header.axes=clone(c.sourceAxes);
 for(const [key,value] of Object.entries(Header)){if(key!=='axes'&&key!=='steelSectionsAnalysisExchange'&&canonical(d.Header[key])!==canonical(value))return {document:null,freshness:{...freshness,state:'STALE_HEADER',reason:'Source header changed; review explicit metadata correspondence'},canExportV1:true};}
 for(const [key,value] of Object.entries(c.sourceUnits??{})){if(canonical(d.Units[key])!==canonical(value))return {document:null,freshness:{...freshness,state:'STALE_UNITS',reason:'Source unit changed; review coordinate and value basis'},canExportV1:true};}
 const componentsById=new Map(d.Components.map(b=>[b.id,b])),portByOwner=groupBy(d.Ports,'componentId'),segmentByOwner=groupBy(d.Segments,'componentId'),pipelinesById=new Map((c.sourcePipelines??[]).map(p=>[p.id,p]));
 const out={schemaVersion:V21,profile:c.sourceProfile,Header,Units:clone(c.sourceUnits??d.Units),Adapter:clone(c.sourceAdapter),
   ...clone(c.drawingSections),
   Pipelines:d.Pipelines.map(p=>{const q=pipelinesById.get(p.id);if(!q||q.pipelineRef!==p.pipelineRef||canonical(q.componentIds)!==canonical(p.componentIds))fail('pipeline membership changed '+p.id);return clone(q);}),
   Components:d.Components.map(b=>{
     const x=b.derived?.[componentCarrier];if(!x||x.sourceComponentId!==b.id)fail('missing or ambiguous component mapping '+b.id);
     return {id:b.id,pipelineRef:b.pipelineRef,...clone(x.sourceMetadata??keep(x,componentFields)),anchorIds:clone(b.anchorIds),portIds:x.sourcePorts.map(p=>p.id),segmentIds:x.sourceSegments.map(s=>s.id)};
   }),
   Anchors:d.Anchors.map(a=>{const x=componentsById.get(a.componentId)?.derived?.[componentCarrier]?.sourceAnchors?.find(b=>b.id===a.id);if(!x||x.role!==a.role)fail('anchor ownership changed '+a.id);return {...clone(x),point:clone(a.point)};}),
   Ports:d.Components.flatMap(b=>{const x=b.derived[componentCarrier];const current=(portByOwner.get(b.id)??[]);if(current.length!==x.sourcePorts.length||x.sourcePorts.some(p=>!current.some(q=>q.anchorId===p.anchorId)))fail('port ownership changed '+b.id);return clone(x.sourcePorts);}),
   Segments:d.Components.flatMap(b=>{const x=b.derived[componentCarrier];const current=(segmentByOwner.get(b.id)??[]);if(current.length!==x.sourceSegments.length||x.sourceSegments.some(p=>!current.some(q=>q.startAnchorId===p.startAnchorId&&q.endAnchorId===p.endAnchorId&&q.lengthUnit===p.lengthUnit&&q.length===p.length)))fail('segment geometry changed '+b.id);return clone(x.sourceSegments);})
 };
 atomicGeometryGuard(out);
 return {document:out,freshness,canExportV1:true};
}
