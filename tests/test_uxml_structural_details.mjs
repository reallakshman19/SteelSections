import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {parseStructuralXml} from '../web/uxml/structural-xml.mjs';
import {structuralTemplateGroups,stageTypicalTemplateEdit,buildStructuralTakeoff,buildStructuralDetailSheet,sourceMtoCSV} from '../web/uxml/structural-details.mjs';
import {validatePinnedV21} from '../web/uxml/structural-schema.mjs';
const schema=JSON.parse(readFileSync(new URL('../web/uxml/schema/uxml-topology-v2.1.schema.json',import.meta.url),'utf8'));
const P=(xj,yj,zj)=>({xj,yj,zj});
export function detailFixture(){
 let d=parseStructuralXml(readFileSync(new URL('../data/examples/UXML_structural_draft_nodes_v21.uxml',import.meta.url),'utf8'));
 d.ConnectionTemplates=[{templateId:'SYN-FIN',detailRef:'S1',family:'FIN_PLATE',fixity:'PINNED_SHEAR',gaSymbol:'NONE_DEFAULT_SHEAR',applicableEntryFaces:['BEAM_WEB_COPED'],jointLocalFrameConvention:{origin:'WORK_POINT',plusXj:'Guest axis',plusZj:'Up',plusYj:'Z cross X'},setbackRule:{mode:'FACE_PLUS_CLEARANCE',clearanceMm:10},copeRule:null,parts:[{partKey:'P',shape:'RECT_PLATE',material:'S355',thicknessMm:8,lengthXjMm:120,heightZjMm:160,originLocalMm:P(0,2,0),attachSide:'NEAR_SIDE_POS_YJ'}],boltGroups:[{groupKey:'B',grade:'8.8',diameterMm:16,holeDiameterMm:18,holeType:'STANDARD',installationClass:'SNUG_TIGHT',rows:2,cols:1,firstBoltXjMm:60,centerZjMm:0,pitchZjMm:60,gaugeXjMm:0,minEdgeEndMm:30}],welds:[{weldKey:'W',standard:'ISO_2553',weldType:'FILLET',legMm:5,sides:'BOTH_SIDES',allAround:false,fieldWeld:false,seamStartLocalMm:P(0,2,-80),seamEndLocalMm:P(0,2,80)}]}];
 d.Connections=[{id:'G-to-H',nodeId:'J1',templateId:'SYN-FIN',detailRef:'S1',authorityLevel:'TYPICAL_STANDARD',supportingComponentId:'H',supportedComponentId:'G',supportedEnd:'EP1',entryFace:'BEAM_WEB_COPED',jointLocalFrame:{originMm:{x:2000,y:0,z:0},xj:[0,1,0],yj:[-1,0,0],zj:[0,0,1]},resolvedGeometry:{setbackMm:10,cope:null},designForces:{basis:'PENDING_HOLD',showOnGaPlan:false,governingCombo:null,shearKn:null,axialKn:null,momentKnm:null},overrides:null,holdIds:[],status:'PROVISIONAL_DEFAULT_HOLD'}];
 return d;
}
test('source groups and gross MTO from physical cuts, independent plate volume, explicit density',()=>{
 let d=detailFixture();assert(validatePinnedV21(schema,d).valid);assert.equal(structuralTemplateGroups(d)[0].instances.length,1);
 let q=buildStructuralTakeoff(d);assert.equal(q.summary.physicalPieces,2);assert.equal(q.summary.knownRolledGrossKg,70);assert.equal(q.summary.grossSteelSubtotalEstimate,null);
 q=buildStructuralTakeoff(d,{densityKgM3:7850});assert.equal(q.summary.knownBoltCount,2);assert.equal(q.summary.knownDeclaredLinearWeldMm,320);
 assert(Math.abs(q.summary.knownSteelPlateGrossVolumeM3-0.0001536)<1e-12);assert(Math.abs(q.summary.grossSteelSubtotalEstimate-(70+0.0001536*7850))<1e-10);
 assert.equal(q.referenceIds.length,1);assert.equal(q.status,'PROVISIONAL_NOT_PROCUREMENT');
});
test('group edit is staged, preserves original and issues explicit hold, no resistance gain',()=>{
 const d=detailFixture(),q=stageTypicalTemplateEdit(d,'SYN-FIN',{parts:{P:{thicknessMm:12}}});
 assert.equal(d.ConnectionTemplates[0].parts[0].thicknessMm,8);assert.equal(q.document.ConnectionTemplates[0].parts[0].thicknessMm,12);assert.equal(q.instanceCount,1);assert.equal(q.document.Connections[0].status,'PROVISIONAL_DEFAULT_HOLD');assert.equal(q.document.HoldLedger[0].status,'OPEN_HOLD');assert(q.document.Connections[0].holdIds.includes(q.holdId));assert.equal(q.designStatus,'NOT_EVALUATED');assert(validatePinnedV21(schema,q.document).valid);
 assert.throws(()=>stageTypicalTemplateEdit(d,'SYN-FIN',{boltGroups:{B:{firstBoltXjMm:1000}}}),/hole outside/);
 assert.throws(()=>stageTypicalTemplateEdit(d,'SYN-FIN',{boltGroups:{B:{holeDiameterMm:8}}}),/smaller than bolt/);
});
test('unknown per-instance override held, no duplicated typical quantity',()=>{
 const d=detailFixture();d.Connections[0].overrides={unsupportedGeometry:1};const q=buildStructuralTakeoff(d,{densityKgM3:7850});assert.equal(q.summary.steelPlatePieces,0);assert.equal(q.summary.knownBoltCount,0);assert.equal(q.summary.grossSteelSubtotalEstimate,null);assert.equal(q.holds.length,1);
});
test('all-around weld held and source diagram represents part/hole data only',()=>{
 const d=detailFixture();d.ConnectionTemplates[0].welds[0].allAround=true;
 const m=buildStructuralTakeoff(d);assert.equal(m.welds[0].declaredTotalMm,null);assert(m.holds.some(h=>h.reason.includes('perimeter')));
 const g=buildStructuralDetailSheet(d);assert.equal(g.receipt.structuralInstances,1);assert.equal(g.receipt.details[0].holesRendered,2);assert.equal(g.receipt.status,'NOT_EVALUATED');assert.match(g.svg,/NOT FOR CONSTRUCTION/);assert.match(sourceMtoCSV(m),/DECLARED_NOT_EFFECTIVE/);
});
