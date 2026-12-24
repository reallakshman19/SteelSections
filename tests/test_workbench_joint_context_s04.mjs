import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {jointMemberAxes,incidentJointEnds,jointEndOwnership,planJointBendingBatch,jointCapacityContext,jointDofText} from '../web/workbench-joint-editor.mjs';
import {createWorkbenchStore,createEmptyWorkbench} from '../web/workbench-store.mjs';
const reference=JSON.parse(fs.readFileSync(new URL('./fixtures/joint-local-axes-reference.json',import.meta.url)));
const rackBytes=fs.readFileSync(new URL('../data/examples/T1_2Tier_Rack_BS5950.json',import.meta.url));
const rack=JSON.parse(rackBytes);
const make=(i,j,rotation=0)=>({id:'M',ni_port:'I',nj_port:'J',xi_m:i[0],yi_m:i[1],zi_m:i[2],xj_m:j[0],yj_m:j[1],zj_m:j[2],rotation_deg:rotation,rotated_90:false});
const six=(...released)=>[0,1,2,3,4,5].map(i=>released.includes(i));
const vec=(actual,expected)=>assert.ok(actual.every((v,i)=>Math.abs(v-expected[i])<1e-12),JSON.stringify({actual,expected}));
const checkAxes=(a,ref)=>{assert.ok(a);for(let i=0;i<3;i++)vec([a.x,a.y,a.z][i],ref[i]);};
test('actual upstream solver reference 32 orientations and all 5 ends of the exact industrial rack',()=>{
  assert.equal(createHash('sha256').update(rackBytes).digest('hex'),reference.five_end_fixture_sha256);
  assert.equal(reference.solver_version,'3.3.0');
  assert.equal(reference.orientation_fixtures.length,32);
  for(const f of reference.orientation_fixtures)checkAxes(jointMemberAxes(make(f.i,f.j,f.rotation_deg)),f.local_to_global_unit_axes);
  const ends=incidentJointEnds(rack,reference.joint);
  assert.equal(ends.length,5);
  for(const f of reference.actual_connected_ends){
    const r=ends.find(e=>e.member.id===f.member&&e.end===f.end);assert.ok(r);
    checkAxes(jointMemberAxes(r.member),f.local_to_global_unit_axes);
    assert.deepEqual(r.release,f.stored_release);
    // rotated_90 is a property swap, not a second geometric rotation.
    checkAxes(jointMemberAxes({...r.member,rotated_90:!r.member.rotated_90}),f.local_to_global_unit_axes);
  }
});
test('near tolerance and ambiguous axes explicitly unavailable rather than wrong triad',()=>{
  for(const m of [make([1e8,0,0],[1e8+.001,2,0]),make([0,1e8,0],[2,1e8+.001,0]),make([0,0,0],[0,0,0]),make([0,0,0],[1,0,0],NaN),make([0,0,0],[1e-14,2,0])])assert.equal(jointMemberAxes(m),null);
  checkAxes(jointMemberAxes(make([0,0,0],[0,-2,0])),[[0,-1,0],[1,0,0],[0,0,1]]);
});
function independentFixture(){
  const p={I:[0,0,0],J:[2,0,0],K:[0,2,0],Z:[0,0,2]};
  const m=(id,a,b,override={})=>({...make(p[a],p[b]),id,ni_port:a,nj_port:b,section:'UB 203x133x25',role:'beam',pinned:false,releases_i:six(),releases_j:six(),...override});
  return {...createEmptyWorkbench(),joint_ports:Object.entries(p).map(([id,xyz_m])=>({id,xyz_m,connection_kind:'rigid',releases_6dof:six()})),
    members:[m('A','I','J',{releases_i:six(1,3)}),m('B','K','I',{releases_j:six(2)}),m('C','I','Z')],
    design_opts:{joint_connection_checks:[{member_id:'A',end:'i',port_id:'I',reference:'Existing detail'}]},interface_loads:[{id:'unchanged',target_type:'port',target_id:'I'}]};
}
test('multi-end preview is pure, preserves each translation/torsion and exact opposite end, one undo',()=>{
  const model=independentFixture(),raw=JSON.stringify(model);
  const p=planJointBendingBatch(model,{portId:'I',mode:'pin',targetEnds:[{memberId:'A',end:'i'},{memberId:'B',end:'j'}]});
  assert.equal(JSON.stringify(model),raw);assert.equal(p.changed,2);
  assert.deepEqual(p.rows.map(r=>r.after),[six(1,3,4,5),six(2,4,5)]);
  assert.deepEqual(p.model.members[0].releases_j,model.members[0].releases_j);
  assert.deepEqual(p.model.members[2],model.members[2]);assert.deepEqual(p.model.design_opts,model.design_opts);
  assert.deepEqual(p.model.interface_loads,model.interface_loads);assert.deepEqual(p.model.joint_ports,model.joint_ports);
  const s=createWorkbenchStore(model),before=JSON.stringify(s.getModel());
  s.applyCanonicalEdit(p.model,'joint_batch_release');const after=JSON.stringify(s.getModel());
  assert.equal(s.undo(),true);assert.equal(JSON.stringify(s.getModel()),before);assert.equal(s.redo(),true);assert.equal(JSON.stringify(s.getModel()),after);
});
test('linked array station holds edits; exact actual rack editable only after explicit detach/owned override',()=>{
  const ends=incidentJointEnds(rack,reference.joint);
  const row=ends.find(e=>e.member.id==='RACK1_S2__BEAM_T1');
  assert.equal(jointEndOwnership(rack,row.member).editable,false);
  assert.throws(()=>planJointBendingBatch(rack,{portId:reference.joint,mode:'pin',targetEnds:[{memberId:row.member.id,end:row.end}]}),/Linked array station/);
  const detached=structuredClone(rack);detached.array_instances.find(i=>i.id==='RACK1_S2').detached=true;
  const selection=[row,...ends.filter(e=>e.member.id==='RACK1_S2__COL_L2')].map(r=>({memberId:r.member.id,end:r.end}));
  const preview=planJointBendingBatch(detached,{portId:reference.joint,mode:'pin',targetEnds:selection});
  assert.equal(preview.changed,2);assert.deepEqual(preview.model.array_instances,detached.array_instances);
  const owned=structuredClone(rack);owned.array_instances.find(i=>i.id==='RACK1_S2').override_ownership={[row.member.id]:'instance_override'};
  assert.equal(jointEndOwnership(owned,row.member).editable,true);
});
test('invalid target, legacy pin, duplicate exact end and unsupported port hold whole transaction',()=>{
  const m=independentFixture(),good={memberId:'A',end:'i'},bad={memberId:'B',end:'i'};
  const raw=JSON.stringify(m);
  for(const targetEnds of [[good,bad],[good,good]])assert.throws(()=>planJointBendingBatch(m,{portId:'I',mode:'pin',targetEnds}));
  assert.equal(JSON.stringify(m),raw);
  const pinned=structuredClone(m);pinned.members[1].pinned=true;
  assert.throws(()=>planJointBendingBatch(pinned,{portId:'I',mode:'pin',targetEnds:[good,{memberId:'B',end:'j'}]}),/Legacy axial/);
  const semi=structuredClone(m);semi.joint_ports[0].stiffness_6dof={RX:20};
  assert.throws(()=>planJointBendingBatch(semi,{portId:'I',mode:'pin',targetEnds:[good]}),/port-level stiffness/);
});
test('last flexible port release closure requires explicit intent; no-op stays unchanged',()=>{
  const m=independentFixture();m.members[0].releases_i=six(4);m.members[1].releases_j=six(5);m.joint_ports[0].connection_kind='pinned';
  const o={portId:'I',mode:'rigid',targetEnds:[{memberId:'A',end:'i'},{memberId:'B',end:'j'}]};
  assert.throws(()=>planJointBendingBatch(m,o),/explicit confirmation/);
  const p=planJointBendingBatch(m,{...o,confirmRigid:true});assert.equal(p.model.joint_ports[0].connection_kind,'rigid');assert.equal(p.changed,2);
  assert.equal(planJointBendingBatch(p.model,o).changed,0);
  assert.throws(()=>planJointBendingBatch(p.model,{...o,confirmRigid:true}),/only when closing/);
});
test('exact capacity source is distinct from end mechanics; only current solved component record reported',()=>{
  const m=independentFixture(),a=m.members[0],spec={member_id:'A',end:'i',port_id:'I',section:a.section,code_basis:m.code_basis,rotation_deg:0,rotated_90:false,axis_xyz:[1,0,0],plane:'x',offset_nuv_mm:[0,0,0],reference:'Test weld source',type:'weld'};
  m.design_opts.joint_connection_checks=[spec];
  assert.equal(jointCapacityContext(m,'I',a,'i').status,'NOT_EVALUATED');
  assert.equal(jointCapacityContext(m,'I',a,'i').freshness,'NO_CURRENT_RESULT');
  const result={component_design:{joint_connections:{checks:[{member_id:'A',end:'i',port_id:'I',status:'REVIEW',cases:{U:{status:'REVIEW',ur:.35}}}]}}};
  assert.equal(jointCapacityContext(m,'I',a,'i',result).status,'REVIEW');
  assert.equal(jointCapacityContext(m,'I',a,'i',result).cases[0].ur,.35);
  assert.equal(jointCapacityContext(m,'I',{...a,rotation_deg:45},'i',result).freshness,'RECONFIRM_REQUIRED');
  assert.equal(jointCapacityContext(m,'I',m.members[1],'j',result).status,'NOT_EVALUATED');
  const stale=structuredClone(result);stale.component_design.joint_connections.checks[0]={member_id:'A',end:'i',status:'NOT_EVALUATED',reason:'Binding changed'};
  assert.equal(jointCapacityContext(m,'I',a,'i',stale).status,'NOT_EVALUATED');
  m.design_opts.joint_connection_checks.push({...spec});
  assert.equal(jointCapacityContext(m,'I',a,'i',result).freshness,'RECONFIRM_REQUIRED');
  assert.deepEqual(jointDofText(six(1,4)),['Retained','Released','Retained','Retained','Released','Retained']);
});
