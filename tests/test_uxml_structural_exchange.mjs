import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {parseStructuralXml,writeStructuralXml,V1,V21} from '../web/uxml/structural-xml.mjs';
import {inspectStructuralDocument,storedMmToWorkbenchM,workbenchMToStoredMm} from '../web/uxml/structural-contract.mjs';
import {v21ToV1Rich,restoreUneditedV21,inspectRichFreshness} from '../web/uxml/structural-compat.mjs';
import {validatePinnedV21} from '../web/uxml/structural-schema.mjs';
const schema=JSON.parse(readFileSync(new URL('../web/uxml/schema/uxml-topology-v2.1.schema.json',import.meta.url),'utf8'));
const P=(x,y,z)=>({x,y,z});
const x=[1,0,0],y=[0,1,0],z=[0,0,1];
export function fixture(){
 const doc={schemaVersion:V21,profile:'UXML-STRUCTURAL-CAD-FULL',Header:{projectId:'SYNTHETIC',modelId:'M1',createdBy:'test',createdAt:'2026-01-01T00:00:00Z',axes:{version:'uxml-axes/2.1',stored:{id:'PSI116_XYZ_MM',up:'+Z',unit:'mm',handedness:'RIGHT_HANDED'},source:{format:'test',up:'+Z',map:'X,Y,Z'},verticalZeroRollRule:{webDirAtRollZero:x,majorAxisDirAtRollZero:[0,-1,0],notationStandard:'BS_EN_YY_MAJOR',status:'ASSUMED_HOLD'}},datumContract:{zZeroMeaning:'UNDERSIDE_BASE_PLATE',beamElevationReference:'CENTROID',status:'ASSUMED_HOLD'}},Units:{coordinates:'MM',bore:'MM',length:'MM',weight:'KG',force:'kN',moment:'kN-m',rotation:'DEGREES'},Adapter:{schema:'piping-adapter/v2.1',idNamespace:'fixture'},GridSystem:{xGrids:[],yGrids:[],levels:[]},SectionCatalog:[{sectionId:'S',catalogueRef:'test',profileShape:'I_SECTION',D_mm:100,B_mm:50,tw_mm:4,tf_mm:6,massKgPerM:10}],Pipelines:[],Components:[],Anchors:[],Ports:[],Segments:[],Nodes:[],ConnectionTemplates:[],Connections:[],Supports:[],DrawingContract:{sheets:[],generalNotes:[],draftingStandards:{weldSymbolStandard:'ISO_2553',dimensionTickStyle:'ARCHITECTURAL_45DEG',columnPlanSymbolExaggeration:2,showHiddenWebLinesInFlangeView:true}},HoldLedger:[]};
 const add=(id,a,b,scope,axis,major,web)=>{
  const type=scope==='STEEL'?'STEEL-MEMBER':'CABLE-TRAY',pipe=scope==='STEEL'?'STEEL':'CABLE TRAY';
  const aids=[id+':a',id+':b'],pids=[id+':p1',id+':p2'],sid=id+':seg';
  const L=Math.hypot(b.x-a.x,b.y-a.y,b.z-a.z);
  doc.Components.push({id,type,pipelineRef:pipe,sectionRef:'S',material:'S355',orientation:'HORIZONTAL',localFrame:{memberAxis:axis,majorAxis:major,webPlaneAxis:web,rollDeg:0,insertionPoint:'CENTROID',axisParityChecked:true},physicalEnds:{startSetbackMm:0,endSetbackMm:0,workPointLengthMm:L,cutLengthMm:L,startCope:null,endCope:null},draftingRole:{discipline:scope==='STEEL'?'STRUCTURAL_PRIMARY':'ELECTRICAL_REFERENCE',cadLayer:'S-BEAM-MAIN',lineStyle:'CONTINUOUS',showAxisSymbol:false,memberMark:id},anchorIds:aids,portIds:pids,segmentIds:[sid],confidence:'EXACT_SOURCE'});
  for(let i=0;i<2;i++){doc.Anchors.push({id:aids[i],componentId:id,role:'EP'+(i+1),point:[a,b][i]});doc.Ports.push({id:pids[i],componentId:id,anchorId:aids[i],role:type+'_END_'+(i+1)})}
  doc.Segments.push({id:sid,componentId:id,type:type+'_AXIS',startAnchorId:aids[0],endAnchorId:aids[1],length:L,lengthUnit:'MM'});
 };
 add('H',P(0,0,0),P(4000,0,0),'STEEL',x,y,z);
 add('G',P(2000,0,0),P(2000,3000,0),'STEEL',y,[-1,0,0],z);
 add('E',P(0,0,200),P(4000,0,200),'REF',x,y,z);
 for(const p of ['STEEL','CABLE TRAY']){let ids=doc.Components.filter(c=>c.pipelineRef===p).map(c=>c.id);doc.Pipelines.push({id:'pipeline:'+p,pipelineRef:p,name:p,componentIds:ids,componentCount:ids.length,lengthUnit:'MM'});}
 return doc;
}
const normalized=d=>JSON.parse(JSON.stringify(d));
test('native schema and XML round-trip normalized signed zero; no fabricated connection',()=>{
 const d=fixture(),v=inspectStructuralDocument(d);assert.equal(validatePinnedV21(schema,d).valid,true);assert(v.geometryValid);assert.equal(v.analysisReady,false);assert.equal(v.members.length,2);assert.equal(v.totalLengthMm,7000);assert.deepEqual(v.referenceIds,['E']);assert.equal(v.candidates.length,1);assert.equal(v.candidates[0].stationRatio,.5);assert.equal(v.candidates[0].status,'PROPOSED_NOT_CONNECTED');
 const p=parseStructuralXml(writeStructuralXml(d));assert.deepEqual(normalized(p),normalized(d));
});
test('v21 → legacy compatible → native keeps source records and external analysis status',async()=>{
 const d=fixture(),v1=await v21ToV1Rich(d);assert.equal(v1.schemaVersion,V1);assert.equal(inspectStructuralDocument(v1).members.length,2);assert.equal(v1.Components.find(c=>c.id==='E').type,'STEEL-MEMBER');assert.equal(v1.Header.steelSectionsExchange.resultState,'EXTERNAL_UNVERIFIED');
 const r=await restoreUneditedV21(parseStructuralXml(writeStructuralXml(v1)));assert.deepEqual(normalized(r.document),normalized(d));assert.equal(r.freshness.state,'MATCHED_GEOMETRY');
});
test('edited structural member and reference-only edit are separately stale, retain v1',async()=>{
 const d=await v21ToV1Rich(fixture());d.Anchors.find(a=>a.id==='H:b').point.x=4200;
 let f=await inspectRichFreshness(d);assert.equal(f.state,'STALE_GEOMETRY');assert.equal(f.structuralState,'STALE_GEOMETRY');assert.equal((await restoreUneditedV21(d)).document,null);assert((await restoreUneditedV21(d)).canExportV1);
 const r=await v21ToV1Rich(fixture());r.Anchors.find(a=>a.id==='E:b').point.x=4300;f=await inspectRichFreshness(r);assert.equal(f.state,'STALE_GEOMETRY');assert.equal(f.structuralState,'MATCHED_GEOMETRY');
});
test('explicit signed Y-up m ↔ Z-up mm map',()=>{assert.deepEqual(storedMmToWorkbenchM([1000,2000,3000]),[1,3,-2]);assert.deepEqual(workbenchMToStoredMm([1,3,-2]),[1000,2000,3000]);});
test('reference ownership, duplicate IDs and invalid axis basis are visible errors',()=>{
 const a=fixture();a.Ports[0].anchorId='G:a';assert(!inspectStructuralDocument(a).geometryValid);
 const b=fixture();b.Anchors.push(b.Anchors[0]);assert(!inspectStructuralDocument(b).geometryValid);
 const c=fixture();c.Header.axes.source={up:'+Y',map:'X,Z,Y'};assert(!inspectStructuralDocument(c).geometryValid);
});
test('mirrored member triad, cut inconsistency and provisional detail stay holds',()=>{
 const d=fixture();d.Components[0].localFrame.majorAxis=[0,-1,0];d.Components[1].physicalEnds.cutLengthMm=123;
 const v=inspectStructuralDocument(d);assert(v.geometryValid);assert(v.issues.some(x=>x.code==='MEMBER_FRAME'));assert(v.issues.some(x=>x.code==='CUT_LENGTH'));assert(!v.analysisReady);
});
test('pinned schema catches missing local frame and invalid authority; parser rejects harmful XML and ambiguity',()=>{
 const a=fixture();delete a.Components[0].localFrame;assert(!validatePinnedV21(schema,a).valid);
 const text=writeStructuralXml(fixture());
 for(const bad of [text.replace('<UXML','<!DOCTYPE UXML SYSTEM "x"><UXML'),text.replace('</UXML>','<Unknown/></UXML>'),text.replace('schemaVersion="uxml-topology-v2.1"','schemaVersion="new"'),text.replace('</UXML>','<Header data="{}"/></UXML>'),text.replace('&quot;projectId&quot;:', '&quot;projectId&quot;:&quot;other&quot;,&quot;projectId&quot;:'),text.replace('&quot;D_mm&quot;:100','&quot;D_mm&quot;:1e999')])assert.throws(()=>parseStructuralXml(bad));
});
test('canonical writer refuses unsupported top-level records and nonfinite values',()=>{
 const a=fixture();a.Hidden={};assert.throws(()=>writeStructuralXml(a));const b=fixture();b.Anchors[0].point.x=Infinity;assert.throws(()=>writeStructuralXml(b));
});
