import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {signedFaceActions,connectionFaceBasis,parsePlateOutline,validateEffectiveGeometry,existingBoltCentres,signedBaseplateReaction,baseplateAxes,planBaseplateDetail,baseplateHost} from '../web/workbench-connection-detail.mjs';
import {createWorkbenchStore} from '../web/workbench-store.mjs';
const ref=JSON.parse(fs.readFileSync(new URL('./fixtures/connection-detail-reference.json',import.meta.url)));
const controlled=JSON.parse(fs.readFileSync(new URL('./fixtures/joint-s04-controlled.json',import.meta.url)));
const rack=JSON.parse(fs.readFileSync(new URL('../data/examples/T1_2Tier_Rack_BS5950.json',import.meta.url)));
const near=(a,b)=>assert.ok(Math.abs(a-b)<=1e-10*Math.max(1,Math.abs(b)),JSON.stringify({a,b}));
test('36 source-bound actual signed face vectors reproduce the existing solver mapping only once',()=>{
 assert.equal(ref.face_reference_cases.length,36);
 for(const f of ref.face_reference_cases){
   const r=signedFaceActions(f.local_nodal_member_actions,f.end,f.plane_normal,f.offset_nuv_mm);
   r.forEach((v,i)=>near(v,f.signed_member_on_face_kN_kNm[i]));
 }
 assert.throws(()=>signedFaceActions([1,2,3,4,5,6],'i','x',[0,0,0]),/twelve-component/);
 assert.throws(()=>signedFaceActions(Array(12).fill(0),'i','x',[0,'',0]),/explicit/);
});
test('exact face origin, global right handed axes at i/j and all plane permutations',()=>{
 const i=connectionFaceBasis(controlled,'M2','i','x',[100,-40,25]);
 assert.deepEqual(i.n,[1,0,0]);assert.deepEqual(i.u,[0,1,0]);assert.deepEqual(i.v,[0,0,1]);assert.deepEqual(i.origin_xyz_m,[2.1,-.04,.025]);
 const j=connectionFaceBasis(controlled,'M1','j','x',[100,-40,25]);
 j.n.forEach((v,k)=>near(v,[-1,0,0][k]));j.v.forEach((v,k)=>near(v,[0,0,-1][k]));j.origin_xyz_m.forEach((v,k)=>near(v,[1.9,-.04,-.025][k]));
 const side=connectionFaceBasis(controlled,'M2','i','y',[10,20,30]);assert.deepEqual(side.origin_xyz_m,[2.03,.01,.02]);
 assert.throws(()=>connectionFaceBasis(controlled,'M1','i','x',[0,0,0]),/non-baseplate internal/);
 assert.throws(()=>connectionFaceBasis(controlled,'M1','j','unknown',[0,0,0]),/exact member/);
});
test('documented optional outline and actual effective rows validate geometry; no guessed plate or bolt positions',()=>{
 assert.equal(parsePlateOutline(['','','',''],''),null);
 assert.throws(()=>parsePlateOutline(['-10','10','',''],'P'),/all four/);
 assert.throws(()=>parsePlateOutline(['-10','10','-20','20'],''),/reference/);
 const bounds=parsePlateOutline(['-100','100','-80','80'],'Drawing A');
 assert.deepEqual(validateEffectiveGeometry([['-100','0','100','0']],'weld',bounds),[[-100,0,100,0]]);
 assert.throws(()=>validateEffectiveGeometry([[0,0,0,0]],'weld',bounds),/Zero-length/);
 assert.throws(()=>validateEffectiveGeometry([[1,2],[1,2]],'bolt',bounds),/Duplicate/);
 assert.throws(()=>validateEffectiveGeometry([[0,0,1,1],[1,1,0,0]],'weld',bounds),/Duplicate/);
 assert.throws(()=>validateEffectiveGeometry([[101,0]],'bolt',bounds),/outside documented/);
 assert.throws(()=>validateEffectiveGeometry([[1,'']],'bolt'),/explicit finite/);
});
test('existing 4/6 parametric anchor centre layout exact reference, invalid arbitrary count/edge held',()=>{
 for(const r of ref.existing_anchor_layouts){
   const x=existingBoltCentres(r.B_mm,r.L_mm,r.explicit_test_edge_mm,r.explicit_test_count);
   assert.equal(x.length,r.actual_existing_solver_anchor_centres_mm.length);
   x.forEach((v,i)=>v.forEach((a,j)=>near(a,r.actual_existing_solver_anchor_centres_mm[i][j])));
 }
 assert.throws(()=>existingBoltCentres(460,460,45,8),/4 or 6/);assert.throws(()=>existingBoltCentres(460,460,240,4),/positive pitches/);
});
test('six actual existing plate orientation/roll mappings from named support reaction',()=>{
 for(const f of ref.existing_plate_basis_fixtures){
   const a=signedBaseplateReaction(ref.rack_support_on_structure_reaction,f.orientation,false,f.rotation_deg);
   for(const [k,v]of Object.entries(a))near(v,f.actual_existing_mapping[k]);
   const axes=baseplateAxes(f.orientation,false,f.rotation_deg),force=[ref.rack_support_on_structure_reaction.Fx_kn,ref.rack_support_on_structure_reaction.Fy_kn,ref.rack_support_on_structure_reaction.Fz_kn],moment=[ref.rack_support_on_structure_reaction.Mx_knm,ref.rack_support_on_structure_reaction.My_knm,ref.rack_support_on_structure_reaction.Mz_knm];
   const dot=(x,y)=>x.reduce((s,v,i)=>s+v*y[i],0);near(dot(axes.x,force),a.Vx_signed_kn);near(dot(axes.y,force),a.Vy_signed_kn);near(dot(axes.n,force),a.normal_signed_kn);near(dot(axes.n,moment),a.T_signed_knm);
 }
 assert.throws(()=>signedBaseplateReaction({Fx_kn:1},'floor_post'),/six/);
 assert.throws(()=>signedBaseplateReaction(ref.rack_support_on_structure_reaction,'floor_post',true,30),/conflicting/);
});
test('partial source plate does not silently insert legacy defaults or arbitrary anchor geometry',()=>{
 const support=rack.supports.find(s=>s.id===ref.source_baseplate_examples[0].support);
 assert.equal(support.baseplate.n_bolts,undefined);assert.equal(support.baseplate.edge_dist_mm,undefined);assert.ok(baseplateHost(rack,support));
 const p=planBaseplateDetail(rack,support.id,{plate_B_mm:'460',plate_L_mm:'460',plate_t_mm:'18',n_bolts:'',edge_dist_mm:''});
 assert.equal(p.centres,null);assert.ok(p.missing.includes('n_bolts'));assert.ok(p.missing.includes('edge_dist_mm'));
 assert.deepEqual(p.model.supports.find(s=>s.id===support.id).baseplate,support.baseplate);
 const q=planBaseplateDetail(rack,support.id,{plate_B_mm:'500',plate_L_mm:'460',plate_t_mm:'20',n_bolts:'6',edge_dist_mm:'50',bolt_dia:'M24',bolt_grade:'8.8',detail_reference:'Controlled explicit plate layout'});
 assert.equal(q.centres.length,6);
 const after=q.model.supports.find(s=>s.id===support.id);assert.equal(after.baseplate.anchor_axial_k_kn_m,support.baseplate.anchor_axial_k_kn_m);assert.deepEqual(after.restraint_6dof,support.restraint_6dof);
 assert.deepEqual(q.model.members,rack.members);assert.deepEqual(q.model.interface_loads,rack.interface_loads);assert.deepEqual(q.model.design_opts,rack.design_opts);
 const store=createWorkbenchStore(rack),before=JSON.stringify(store.getModel());store.applyCanonicalEdit(q.model,'baseplate_detail_reviewed');const edited=JSON.stringify(store.getModel());store.undo();assert.equal(JSON.stringify(store.getModel()),before);store.redo();assert.equal(JSON.stringify(store.getModel()),edited);
 assert.throws(()=>planBaseplateDetail(rack,support.id,{plate_B_mm:'500',plate_L_mm:'460',plate_t_mm:'20',n_bolts:'8'}),/4 or 6/);
 assert.throws(()=>planBaseplateDetail(rack,support.id,{plate_B_mm:'500',plate_L_mm:'460',plate_t_mm:'20',edge_dist_mm:'240'}),/positive plate pitches/);
});
