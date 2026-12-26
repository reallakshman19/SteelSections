import test from 'node:test';import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {buildSteelHandover,steelDeclaredDetailsSVG,steelFramingPlanSVG,steelHandoverCSV} from '../web/uxml/structural-steel.mjs';
import {buildCivilQuantities,trenchQuantity,civilQuantityCSV} from '../web/uxml/structural-quantity.mjs';
import {TRENCH_SHELL_BENCHMARKS} from '../web/trench-shell-panel.mjs';
import {buildWorkbenchRichUxml,restoreWorkbenchRichUxml} from '../web/uxml/workbench-exchange.mjs';
import {buildCurrentHandover,readHandoverAttachment} from '../web/uxml/uxml-handover.mjs';
import {parseStructuralXml,writeStructuralXml} from '../web/uxml/structural-xml.mjs';
import {buildSourceGA} from '../web/uxml/structural-ga.mjs';
const load=name=>JSON.parse(readFileSync(new URL('../data/examples/'+name+'.json',import.meta.url),'utf8'));
const near=(a,b)=>assert(Math.abs(a-b)<1e-9,JSON.stringify([a,b]));
test('R22 actual two-ply gross geometry and bolt count once; edited ply, no invented density',()=>{
 const m=load('R22_eccentric_bolt');let x=buildSteelHandover(m,[],null,{detailDensityKgM3:7850});
 const q=x.declaredDetails;assert.equal(q.details.length,1,JSON.stringify(q.holds));assert.equal(q.summary.knownPlateCount,2);assert.equal(q.summary.knownBoltCount,4);
 near(q.summary.knownPlateGrossVolumeM3,2*160*160*10/1e9);near(q.summary.knownPlateMassKg,2*160*160*10/1e9*7850);
 assert.equal(q.items.find(v=>v.kind==='BOLT').massKg,null);assert.equal(x.members.every(v=>v.cutLengthM===null),true);
 const svg=steelDeclaredDetailsSVG(x);assert.equal([...svg.matchAll(/data-bolt=/g)].length,8);assert.match(svg,/common bolts/);assert.match(steelHandoverCSV(x,'detail-mto'),/DECLARED_GEOMETRY_PROVISIONAL_NOT_PROCUREMENT/);
 m.design_opts.joint_connection_checks[0].plate_plies[1].thickness_mm=15;x=buildSteelHandover(m,[],null,{detailDensityKgM3:7850});near(x.declaredDetails.summary.knownPlateGrossVolumeM3,160*160*25/1e9);assert.equal(x.declaredDetails.summary.knownBoltCount,4);
 assert.equal(buildSteelHandover(m).declaredDetails.summary.knownPlateMassKg,null);
 m.members[0].rotation_deg=30;x=buildSteelHandover(m);assert.equal(x.declaredDetails.items.length,0);assert.match(JSON.stringify(x.declaredDetails.holds),/stale/);
});
test('R22 effective weld length and geometry distinct from deposition; overlaps and duplicate port groups held',()=>{
 const m=load('R22_eccentric_weld'),x=buildSteelHandover(m);
 assert.equal(x.declaredDetails.summary.knownEffectiveLineMm,240);assert.equal(x.declaredDetails.summary.knownPlateCount,0);assert.equal([...steelDeclaredDetailsSVG(x).matchAll(/data-weld=/g)].length,2);
 m.design_opts.joint_connection_checks[0].segments_uv_mm.push([-40,-50,-40,50]);assert.equal(buildSteelHandover(m).declaredDetails.items.length,0);
 const b=load('R22_eccentric_bolt'),s=b.design_opts.joint_connection_checks[0];b.design_opts.joint_connection_checks.push({...s,member_id:'M',end:'j'});assert.equal(buildSteelHandover(b).declaredDetails.items.length,0);
});
test('saved exact R20 physical concrete and four layers per region, area/spacing not cut or mass',()=>{
 const b=structuredClone(TRENCH_SHELL_BENCHMARKS.detailing),q=trenchQuantity(b);
 near(q.summary.grossConcreteM3,2*1.7*.3+2*2*.25*2);
 assert.equal(q.rebar.length,12);near(q.summary.layoutReferenceLengthM,(2*1.7+2*2*2)*4*1000/300);
 assert(q.rebar.every(r=>r.massKg===null&&r.count===null&&r.cutLengthM===null));const wall=q.rebar.filter(r=>r.id==='left');assert.equal(wall[0].faceConvention,'OUTSIDE');
 b.shell.rc_combined.reinforcement.x.positive.spacing_mm=150;const edited=trenchQuantity(b);near(edited.summary.layoutReferenceLengthM,q.summary.layoutReferenceLengthM+(2*1.7+2*2*2)*1000/300);
 const model=load('R19_coupled_stability');model.metadata.trench_shell_review=b;const r=buildCivilQuantities(model);
 assert.equal(r.summary.separateTrenchConcreteM3,q.summary.grossConcreteM3);assert(r.summary.knownGrossFrameConcreteM3>0);assert.match(civilQuantityCSV(r),/LAYOUT_INTENSITY_ONLY_NOT_BAR_SCHEDULE/);
});
test('independent pad and sleeper quantities, no invented bar schedules or duplicate pedestal',()=>{
 const m={foundations:[{id:'F',B_m:2,L_m:3,h_m:.5,center_xz_m:[0,0],pedestal_m:.4,pedestal_h_m:.5,support_ids:['A'],rebar_layout:{bar_x_mm:16,spacing_x_mm:200}}],supports:[{id:'A',foundation_id:'F',xyz_m:[0,0,0]}],sleepers:[{id:'S',sleeper_type:'ground_winkler_rc',p1_xyz_m:[0,0,0],p2_xyz_m:[3,0,0],width_m:.4,depth_m:.3}]};
 let r=buildCivilQuantities(m);near(r.summary.knownGrossFrameConcreteM3,3+.08+.36);near(r.rebar[0].referenceLengthM,30);assert.equal(r.rebar[0].count,null);
 m.foundations[0].support_ids.push('A');r=buildCivilQuantities(m);assert.equal(r.concrete.some(q=>q.kind==='PEDESTALS'),false);
});
test('level-specific projection and support IDs; no top tier ghost in lower level',()=>{
 const m=load('R22_eccentric_bolt'),r=buildSteelHandover(m);
 const a=structuredClone(r.members[0]);a.id='UP';a.span='UP';a.mark='UP';a.a=[0,2,0];a.b=[2,2,0];r.members.push(a);
 const svg=steelFramingPlanSVG(r);assert.match(svg,/PLAN EL 2000 mm/);assert.match(svg,/PLAN EL 0 mm/);assert.match(svg,/ELEVATION Z-Y/);
 const lower=svg.slice(svg.indexOf('PLAN EL 0 mm'),svg.indexOf('ELEVATION X-Y'));assert(!lower.includes('data-member-id="UP"'));assert.match(lower,/data-support-id=/);
});
test('current archive includes independently verified optional geometry attachments and exact model',async()=>{
 const m=load('R22_eccentric_bolt'),x=await buildWorkbenchRichUxml(m,[],null),pkg=await buildCurrentHandover({modelXml:writeStructuralXml(x.document),density:7850});
 const files=pkg.manifest.entries.map(v=>v.path);for(const name of ['drawings/analytical-level-ga.svg','drawings/declared-connections.svg','mto/declared-connection-receipt.json','mto/civil-receipt.json'])assert(files.includes(name),JSON.stringify(files));
 const q=await readHandoverAttachment(pkg.bytes,'mto/declared-connection-receipt.json');assert.equal(q.verification,'SHA256_VERIFIED_HISTORICAL_ATTACHMENT');
 assert.equal(JSON.parse(new TextDecoder().decode(q.bytes)).summary.knownBoltCount,4);
 const restored=await restoreWorkbenchRichUxml(parseStructuralXml(pkg.modelXml));assert.equal(restored.state,'EXACT_INPUT_RESTORED');assert.deepEqual(restored.model,m);
});
