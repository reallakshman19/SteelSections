// Native drawing contract may be carried forward only for an exact physical
// source relationship. Analysis metadata is a versioned header extension;
// source drawing fields retain their original provisional authority.
import {V21} from './structural-xml.mjs';
import {inspectStructuralDocument} from './structural-contract.mjs';
import {loadV21Schema,validatePinnedV21} from './structural-schema.mjs';
const same=(a,b,t=1e-6)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>Number.isFinite(v)&&Number.isFinite(b[i])&&Math.abs(v-b[i])<=t);
export function matchSourceDrawing(current,source){
 if(source?.schemaVersion!==V21)return {state:'NO_NATIVE_SOURCE',mapping:[]};
 const sr=inspectStructuralDocument(source),cr=inspectStructuralDocument(current);
 if(!sr.geometryValid||!cr.geometryValid||sr.members.length!==cr.members.length)return {state:'GEOMETRY_RECONCILIATION_REQUIRED',mapping:[]};
 const m=new Map(sr.members.map(r=>[r.id,r])),byId=new Map(cr.members.map(r=>[r.id,r])),used=new Set(),mapping=[];
 for(const c of current.Components){
   const x=c.derived?.steelSectionsPhysicalMember;if(!x)continue;
   const ids=[...new Set(x.sourceSegments.map(s=>s.provenance?.source_component_id))];
   const id=ids.length===1?ids[0]:null,prior=m.get(id),now=byId.get(c.id),frame=x.localFrame;
   if(!prior||!now||used.has(id)||prior.mark!==now.mark||prior.section!==now.section||prior.grade!==now.grade||prior.insertionPoint!==now.insertionPoint||!same(prior.startMm,now.startMm)||!same(prior.endMm,now.endMm)||!same(prior.localFrame?.memberAxis,frame?.memberAxis,1e-8)||!same(prior.localFrame?.majorAxis,frame?.majorAxis,1e-8)||!same(prior.localFrame?.webPlaneAxis,frame?.webPlaneAxis,1e-8)||!frame.axisParityChecked)return {state:'GEOMETRY_RECONCILIATION_REQUIRED',mapping:[]};
   used.add(id);mapping.push({sourceComponentId:id,currentComponentId:c.id,physicalMemberKey:x.physicalMemberKey,analyticalSegmentIds:x.sourceSegments.map(s=>s.id),memberResults:x.memberResults??null,resultState:x.resultState});
 }
 if(used.size!==sr.members.length)return {state:'GEOMETRY_RECONCILIATION_REQUIRED',mapping:[]};
 return {state:'MATCHED_SOURCE_GEOMETRY_ONLY',mapping};
}
export async function buildNativeDrawingExchange(current,source,{schema=null}={}){
 const match=matchSourceDrawing(current,source);if(match.state!=='MATCHED_SOURCE_GEOMETRY_ONLY')return {...match,document:null};
 const doc=structuredClone(source);
 const a=current.Header.steelSectionsAnalysisExchange;
 doc.Header.steelSectionsCurrentAnalysis={version:'steel-sections/uxml-v21-analysis-extension-v1',state:match.state,sourceDrawingAuthority:'ORIGINAL_SOURCE_HOLDS_RETAINED_NOT_FABRICATION_APPROVAL',recipientApplicability:current.Header.recipientApplicability??null,inputModelDigest:a.inputModelDigest,currentGeometryDigest:a.geometryDigest,physicalMapping:match.mapping,sectionDefinitions:a.sectionDefinitions,quantitySchedule:a.quantitySchedule,run:a.run,coverage:a.coverage,compatibility:'Use companion current v1-rich UXML for editable analytical input re-import. Native v2.1 sheet geometry and source connection templates are unchanged, not independently checked by analysis.'};
 const v=validatePinnedV21(schema??await loadV21Schema(),doc);
 if(!v.valid)return {state:'NATIVE_SCHEMA_HOLD',mapping:match.mapping,issues:v.issues,document:null};
 return {...match,document:doc};
}
