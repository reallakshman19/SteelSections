import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {parseStructuralXml} from '../web/uxml/structural-xml.mjs';
import {stageStructuralDraft} from '../web/uxml/structural-draft.mjs';
import {buildSourceGA,sourceTOS} from '../web/uxml/structural-ga.mjs';
import {createWorkbenchStore,createEmptyWorkbench} from '../web/workbench-store.mjs';
import {inspectRawWorkbench} from '../web/workbench-raw-contract.mjs';
const source=()=>parseStructuralXml(readFileSync(new URL('../data/examples/UXML_structural_small_v21.uxml',import.meta.url),'utf8'));
export function declaredFixture(){const d=source();d.GridSystem.xGrids=[{label:'1',coordMm:0,source:'DERIVED_FROM_COLUMNS'},{label:'2',coordMm:4000,source:'DERIVED_FROM_COLUMNS'}];d.GridSystem.yGrids=[{label:'A',coordMm:0,source:'DERIVED_FROM_COLUMNS'},{label:'B',coordMm:3000,source:'DERIVED_FROM_COLUMNS'}];d.GridSystem.levels=[{id:'L0',name:'Draft beam tier',nominalZMm:0,actualTosMm:50,referenceKind:'STEEL_TIER'}];d.Nodes=[{id:'J1',pointMm:{x:2000,y:0,z:0},gridRef:'Mid',levelId:'L0',nodeKind:'BEAM_TO_BEAM',primaryMemberId:'H',incomingEnds:[{componentId:'G',end:'EP1',entryFace:'BEAM_WEB_COPED',arrivalAngleDeg:90}]}];d.DrawingContract.sheets=[{sheetNo:'GA',title:'Source sample',paperSize:'A3_LANDSCAPE',views:[{viewId:'P1',kind:'PLAN',levelId:'L0',scale:'1:50',callouts:[]}]}];return d}
const stage=(d,topology='declared_nodes')=>stageStructuralDraft(d,{codeBasis:'EUROCODE_EN1993_EN1992',topology});
test('reviewed declared node geometry creates 2 physical marks, 3 segments and 4 ports; zero supports and explicit hold',()=>{
 const q=stage(declaredFixture());assert.equal(q.physicalMembers,2);assert.equal(q.analyticalSegments,3);assert.equal(q.ports,4);assert.equal(q.referenceOnly,1);assert.equal(q.sourceLengthMm,7000);assert.equal(q.analysisReady,false);
 assert.equal(q.model.supports.length,0);assert.equal(q.model.interface_loads.length,0);assert(q.model.joint_ports.every(p=>p.connection_kind==='uxml_unresolved'));
 assert.equal(q.model.metadata.include_self_weight,false);assert.equal(q.model.metadata.uxml_geometry_draft.status,'UNRESOLVED_STRUCTURAL_INTENT');assert.deepEqual(inspectRawWorkbench(q.model),[]);
 assert.equal(q.model.members.filter(m=>m.physical_span_id==='uxml-member:H').length,2);
 const old=createEmptyWorkbench('Old'),store=createWorkbenchStore(old);store.applyCanonicalEdit(q.model,'uxml_geometry_draft');assert(store.canUndo());store.undo();assert.deepEqual(store.getModel(),old);
});
test('geometry-only import creates independent component endpoints and no auto-join',()=>{
 const q=stage(declaredFixture(),'independent');assert.equal(q.analyticalSegments,2);assert.equal(q.ports,4);assert.equal(new Set(q.model.members.flatMap(m=>[m.ni_port,m.nj_port])).size,4);assert.equal(q.model.supports.length,0);
});
test('explicit code, uniform source grade and exact incoming end required',()=>{
 assert.throws(()=>stageStructuralDraft(declaredFixture(),{topology:'declared_nodes'}),/explicit project code/);
 const d=declaredFixture();d.Components[1].material='S275';assert.throws(()=>stage(d),/mixed grades/);
 const e=declaredFixture();e.Nodes[0].pointMm.x=2100;assert.throws(()=>stage(e),/incoming endpoint misses node/);
});
test('source GA uses source grid and verified centroidal contour; no assumed analysis',()=>{
 const d=declaredFixture(),g=buildSourceGA(d);assert.equal(g.receipt.physicalMarks,2);assert.equal(g.receipt.analysis,'NOT_RUN');assert.equal(g.receipt.views[0].derivedMaxTosMm,50);assert.match(g.svg,/NOT FOR CONSTRUCTION/);assert.match(g.svg,/4000/);assert.match(g.svg,/3000/);
 const m={insertionPoint:'CENTROID',startMm:[0,0,10],endMm:[100,0,10],localFrame:{memberAxis:[1,0,0],majorAxis:[0,0,1],webPlaneAxis:[0,-1,0]}};
 assert.equal(sourceTOS(m,{profileShape:'I_SECTION',D_mm:100,B_mm:50}),35);assert.equal(sourceTOS({...m,insertionPoint:'TOP-CENTRE'},{profileShape:'I_SECTION',D_mm:100,B_mm:50}),null);assert.equal(sourceTOS(m,{profileShape:'ANGLE',D_mm:100,B_mm:50}),null);
});
