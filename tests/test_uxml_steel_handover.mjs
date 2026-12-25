import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parseSectionCatalogue} from '../web/db-catalog.mjs';
import {buildSteelHandover,steelHandoverCSV,steelFramingPlanSVG} from '../web/uxml/structural-steel.mjs';
const model=()=>JSON.parse(readFileSync(new URL('./fixtures/shear-frame-cantilever.json',import.meta.url),'utf8')).model;
const sections=parseSectionCatalogue(readFileSync(new URL('../data/bs_sections_catalog.csv',import.meta.url),'utf8'));
const basis='Local nodal member-end forces [Fx,Fy,Fz,Mx,My,Mz] i then j; member-on-node sign opposite; not cut actions.';
const station=(x,f,n,m)=>({x_m:x,fraction:f,local:{N_compression_kn:n,Fy_kn:-2,Fz_kn:0,Mx_torsion_knm:0,My_knm:0,Mz_knm:m},
 section:{N_compression_kn:n,Vy_kn:-2,Vz_kn:0,T_knm:0,M_major_knm:m,M_minor_knm:0}});
function bound(m){return {model:structuredClone(m),payload:{input_sha256:'identity-test',hashes:{canonical_sha256:'identity-test'},result:{analysis_method:'LINEAR TEST FIXTURE',frame_analysis_status:'PASS',steel_design:{status:'REVIEW',members:{M:{Status:'REVIEW','Gov. UR':.5,'Gov. Combo':'C'}}},
 combination_factors:{ULS:{C:{D:1}},SLS:{S:{D:1}}},equilibrium_by_combo:{C:{status:'PASS'},S:{status:'PASS'}},member_end_action_basis:basis,
 member_local_end_actions:{C:{M:[1,-2,0,0,0,-4,-1,2,0,0,0,0]},S:{M:[.5,-1,0,0,0,-2,-.5,1,0,0,0,0]}},
 members:{M:{L_m:2,combo_forces:{C:{F_comp_kn:999,Mx_knm:999,signed_station_actions:[station(0,0,1,-4),station(1,.5,1,-2),station(2,1,1,0)]}}}}}}}}
test('reported end and station vectors preserve distinct bases and original signs',()=>{
 const m=model(),r=buildSteelHandover(m,sections,bound(m));assert.equal(r.endActions.length,4);assert.equal(r.stationActions.length,3);
 assert.equal(r.endActions[0].nodalMemberEndActions.Fy_kn,-2);assert.equal(r.endActions[0].memberOnNodeActions.Fy_kn,2);
 assert.deepEqual(Object.keys(r.endActions[0].nodalMemberEndActions),['Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm']);
 assert.equal(r.endActions[1].end,'j');assert.equal(r.endActions[2].group,'SLS');assert.equal(r.stationActions[0].localCut.N_compression_kn,1);assert.equal(r.stationActions[0].sectionCut.M_major_knm,-4);
 assert.equal(r.stationActions[1].stationM,1);assert.equal(r.stationActions[0].basis.includes('Not nodal end actions'),true);
 assert.equal(r.stationActions.some(s=>s.group==='SLS'),false);
 assert.equal(r.members[0].steelCheck.ur,.5);assert.equal(r.members[0].cutLengthM,null);assert.equal(r.resultInputSha256,'identity-test');
 assert.match(steelHandoverCSV(r,'actions'),/"NODAL_MEMBER_END","i","A","","","","1","","-2","0","0","0","-4"/);
 assert.match(steelHandoverCSV(r,'actions'),/"SAMPLED_MEMBER_CUT","","","0","0","NOT_REPORTED","","1","-2"/);
});
test('geometry centreline mass uses verified source row; cut and hardware quantities remain unprovided',()=>{
 const m=model();m.members[0].provenance={source_mark:'B-101'};const report=buildSteelHandover(m,sections);
 const row=sections.find(r=>r.name===m.members[0].section);
 assert.equal(report.members[0].mark,'B-101');assert.equal(report.members[0].markBasis,'SOURCE_MEMBER_MARK');
 assert.equal(report.members[0].length,2);assert.equal(report.members[0].mass,2*row.mass_kg_m);assert.equal(report.quantityTotals.knownMass,2*row.mass_kg_m);
 assert.equal(report.physicalSpans.length,1);assert.equal(report.physicalSpans[0].cutLengthM,null);assert.equal(report.endActions.length,0);
 assert.equal(report.takeoff[0].identity,'Locked catalogue');assert.match(steelFramingPlanSVG(report),/DRAFT \/ NOT FOR FABRICATION/);assert.match(steelFramingPlanSVG(report),/B-101/);
 assert.match(steelHandoverCSV(report,'mto'),/Known centreline length/);
 const unknown=buildSteelHandover(m,[]);assert.equal(unknown.members[0].mass,null);assert.equal(unknown.quantityTotals.completeMass,false);
 assert(unknown.holds.some(h=>h.category==='QUANTITY'));
});
test('stale, mismatched, malformed, and bounded source demands remain explicit holds',()=>{
 const m=model(),b=bound(m);m.grade='S355';let r=buildSteelHandover(m,sections,b);assert.equal(r.status,'GEOMETRY_ONLY_NOT_RUN_OR_STALE');assert.equal(r.endActions.length,0);
 const q=bound(m);q.payload.hashes.canonical_sha256='other';assert.equal(buildSteelHandover(m,sections,q).endActions.length,0);
 const x=bound(m);x.payload.result.member_local_end_actions.C.M.pop();x.payload.result.members.M.combo_forces.C.signed_station_actions[0].local={};x.payload.result.equilibrium_by_combo.S.status='FAIL';
 r=buildSteelHandover(m,sections,x);assert.equal(r.endActions.length,2);assert.equal(r.endActions[0].status,'REVIEW_DIAGNOSTIC');assert.equal(r.stationActions.length,2);assert.equal(r.actionCoverage.invalidStationRows,1);
 assert(r.holds.some(h=>h.category==='END_ACTION'&&h.comboId==='C'));
 let t=buildSteelHandover(m,sections,bound(m),{maxActionRows:1});assert.equal(t.endActions.length,0);assert.equal(t.stationActions.length,1);assert.equal(t.actionCoverage.endRowsWithheldBudget,4);assert.equal(t.actionCoverage.stationRowsWithheldBudget,2);assert(t.holds.some(h=>h.category==='ACTION_BUDGET'));
 const w=bound(m);w.payload.result.member_end_action_basis='unknown basis';assert.equal(buildSteelHandover(m,sections,w).endActions.length,0);
});
test('physical split spans counted once and formula injection safely escaped in CSV',()=>{
 const m=model(),seg=m.members[0];seg.provenance={source_mark:'=FORMULA()'};seg.physical_span_id='SPAN';
 const newP={...structuredClone(m.joint_ports[1]),id:'MID',xyz_m:[1,0,0]};m.joint_ports.push(newP);
 const clone=structuredClone(seg);seg.nj_port='MID';seg.xj_m=1;clone.id='M2';clone.ni_port='MID';clone.xi_m=1;m.members.push(clone);
 const r=buildSteelHandover(m,sections);assert.equal(r.physicalSpans.length,1);assert.equal(r.physicalSpans[0].length,2);assert.equal(r.takeoff[0].spans,1);assert.equal(r.takeoff[0].segments,2);
 assert.match(steelHandoverCSV(r,'members'),/"'=FORMULA\(\)"/);
 assert(r.connections.some(c=>c.scope==='INTERNAL_JOINT'&&c.portId==='MID'&&c.reportedResistanceStatus==='NOT_EVALUATED'));
});
test('support connection and terminal end are separate and no steel capacity is invented',()=>{
 const r=buildSteelHandover(model(),sections);assert.equal(r.connections.length,2);assert.equal(r.connections[0].scope,'SUPPORT_INTERFACE');assert.equal(r.connections[0].supportId,'SA');
 assert.equal(r.connections[1].scope,'TERMINAL_END');assert.equal(r.connections[0].reportedResistanceStatus,'NOT_EVALUATED');assert.equal(r.connections[0].faceCases.length,0);
 assert.match(steelHandoverCSV(r,'connections'),/SUPPORT_INTERFACE/);
});
test('internal connection face actions retain exact N/U/V frame and held capacity',()=>{
 const m=model(),seg=m.members[0],other=structuredClone(seg);
 const port={...structuredClone(m.joint_ports[1]),id:'NEXT',xyz_m:[3,0,0]};
 m.joint_ports.push(port);Object.assign(other,{id:'M2',ni_port:'B',xi_m:2,nj_port:'NEXT',xj_m:3});m.members.push(other);
 const def={member_id:'M',end:'j',port_id:'B',section:seg.section,code_basis:m.code_basis,rotation_deg:0,rotated_90:false,type:'bolt',plane:'x',offset_nuv_mm:[0,15,0],axis_xyz:[1,0,0],reference:'SOURCE-DETAIL-1'};
 m.design_opts.joint_connection_checks=[def];
 const b=bound(m);b.payload.result.component_design={joint_connections:{checks:[{member_id:'M',end:'j',port_id:'B',status:'NOT_EVALUATED',type:'bolt',reference:'SOURCE-DETAIL-1',plane:'x',offset_nuv_mm:[0,15,0],
  basis:'Member-on-connection at explicit face; F in kN, M in kNm. Plane axes normal/u/v; positive normal toward member for x face.',
  cases:{C:{face_actions:[1,-2,3,4,-5,6],status:'NOT_EVALUATED',reason:'Bearing check held',joint_balance:{status:'PASS'},ur:null}}}]}};
 const r=buildSteelHandover(m,sections,b),conn=r.connections.find(c=>c.memberId==='M'&&c.end==='j');
 assert(conn);assert.equal(r.status,'SOURCE_BOUND_STEEL_HANDOVER_NOT_DESIGN_APPROVAL');assert.equal(conn.scope,'INTERNAL_JOINT');assert.equal(conn.reportedResistanceStatus,'NOT_EVALUATED');
 assert.deepEqual(conn.faceCases[0].faceActionsNUV,[1,-2,3,4,-5,6]);assert.equal(conn.faceCases[0].resistanceScreenUR,null);assert.deepEqual(conn.faceCases[0].offsetNUVmm,[0,15,0]);
 assert.equal(conn.declaredPhysicalDefinitions[0].reference,'SOURCE-DETAIL-1');
 def.reconfirm_required=true;const changed=bound(m);changed.payload.result.component_design=b.payload.result.component_design;
 const held=buildSteelHandover(m,sections,changed).connections.find(c=>c.memberId==='M'&&c.end==='j');
 assert.equal(held.faceCases.length,0);assert.equal(held.sourceFreshness,'RECONFIRM_REQUIRED');
});

test('equilibrium PASS is not a frame PASS: signed loose CSV retains separate verdict and reuse disposition',()=>{
 const m=model(),positive=bound(m),negative=bound(m);negative.payload.result.frame_analysis_status='FAIL';negative.payload.result.steel_design.status='FAIL';
 const a=buildSteelHandover(m,sections,positive),b=buildSteelHandover(m,sections,negative);
 assert.deepEqual(a.endActions.map(x=>x.nodalMemberEndActions),b.endActions.map(x=>x.nodalMemberEndActions));
 assert.deepEqual(a.stationActions.map(x=>x.localCut),b.stationActions.map(x=>x.localCut));
 assert(b.endActions.every(x=>x.equilibriumStatus==='PASS'&&x.status==='REVIEW_DIAGNOSTIC'&&x.frameAnalysisStatus==='FAIL'));
 assert(a.endActions.every(x=>x.status==='REPORTED_CONCURRENT'));
 const reviewed=bound(m);reviewed.payload.result.frame_analysis_status='REVIEW';assert(buildSteelHandover(m,sections,reviewed).endActions.every(x=>x.reuseDisposition==='REVIEW_ONLY_NOT_DESIGN_APPROVAL'));
 assert.match(steelHandoverCSV(a,'actions'),/"PASS","REVIEW","REVIEW_ONLY_NOT_DESIGN_APPROVAL"/);
 assert.match(steelHandoverCSV(b,'actions'),/"FAIL","FAIL","DIAGNOSTIC_ONLY_FRAME_OR_EQUILIBRIUM_NOT_PASS"/);
 assert.notEqual(steelHandoverCSV(a,'actions'),steelHandoverCSV(b,'actions'));
});

test("omitted actual load case remains diagnostic in loose Steel CSV even with identical signed actions",()=>{
 const m=model(),a=bound(m),b=bound(m);b.payload.result.load_case_coverage={omitted_from_all:["L"],policy:"LEGACY_GENERATED_POLICY",design_basis_status:"HOLD_INCOMPLETE_ACTION_COVERAGE"};
 const r=buildSteelHandover(m,sections,b);assert.deepEqual(r.endActions.map(x=>x.nodalMemberEndActions),buildSteelHandover(m,sections,a).endActions.map(x=>x.nodalMemberEndActions));assert(r.endActions.every(x=>x.reuseDisposition==="DIAGNOSTIC_ONLY_LOAD_BASIS_UNQUALIFIED"));assert.match(steelHandoverCSV(r,"actions"),/HOLD_INCOMPLETE_ACTION_COVERAGE/);
});
test("coupled study keeps original steel demand and explicitly prevents coupled resistance attribution",()=>{const m=model(),b=bound(m);b.payload.result.coupled_sleeper_studies={SL:{status:"REVIEW_ONLY"}};const r=buildSteelHandover(m,sections,b);assert.equal(r.resultBasis,"RIGID_REFERENCE_ONLY_COUPLED_STUDY");assert(r.endActions.every(c=>c.status==="REVIEW_DIAGNOSTIC"&&c.reuseDisposition==="DIAGNOSTIC_ONLY_RIGID_REFERENCE_COUPLED_STUDY"));assert.equal(r.endActions[0].nodalMemberEndActions.Fy_kn,-2);assert.match(r.members[0].steelCheck.scope,/Rigid reference/);});
