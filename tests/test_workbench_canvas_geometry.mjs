import test from 'node:test';
import assert from 'node:assert/strict';
import {planPortMove,planSectionReassignment} from '../web/workbench-canvas-geometry.mjs';
import {PUBLISHED_SHA256_R01} from '../web/published-supplement.mjs';
const P=(id,xyz_m)=>({id,xyz_m});
const M=(id,i,j,ax,bx,ay=2,by=2)=>({id,ni_port:i,nj_port:j,xi_m:ax,xj_m:bx,yi_m:ay,yj_m:by,zi_m:0,zj_m:0,
  section:'UB',role:'beam',rotation_deg:17,physical_span_id:id,Le_x_m:4});
const L=(id,type,target,xyz_m,station_ratio)=>({id,target_type:type,target_id:target,xyz_m,station_ratio,
  action_reference:'interface',eccentricity_xyz_m:[0,.04,0],actions_by_case:{T:{FY:-12}}});
const make=()=>({schema:'steel-sections/workbench-v2',
  joint_ports:[P('A',[9,2,0]),P('B',[11,2,0]),P('C',[11,4,0]),P('D',[12,2,0])],
  members:[M('M','A','B',9,11),M('N','B','C',11,11,2,4)],
  interface_loads:[L('pipe','member','M',[9.5,2,0],.25),L('node','port','B',[11,2,0],null)],
  grid:{},supports:[]});
test('move shared ID atomically, retain 500 mm local distance and separate coincident port',()=>{
  const m=make(),initial=structuredClone(m);
  const r=planPortMove(m,{portId:'B',xyzM:[12,2,0],loadDatum:'member-i'});
  assert.deepEqual(r.memberIds,['M','N']);
  assert.deepEqual(r.loadIds,['pipe','node']);
  assert.deepEqual(r.model.interface_loads[0].xyz_m,[9.5,2,0]);
  assert.equal(r.model.interface_loads[0].station_ratio,1/6);
  assert.deepEqual(r.model.interface_loads[1].xyz_m,[12,2,0]);
  assert.equal(r.model.members[1].xi_m,12);
  assert.equal(r.model.members[1].ni_port,'B');
  assert.equal(r.model.members[0].rotation_deg,17);
  assert.equal(r.model.members[0].physical_span_id,'M');
  assert.match(r.warnings.join(' '),/unjoined/);
  assert.deepEqual(m,initial);
});
test('movement with datum is deliberate and invalid station is never clamped',()=>{
  const m=make();
  assert.throws(()=>planPortMove(m,{portId:'B',xyzM:[10,2,0]}),/datum|choose/i);
  assert.throws(()=>planPortMove(m,{portId:'B',xyzM:[10,2,0],loadDatum:'member-j'}),/out of span/);
  const move=(d)=>planPortMove(m,{portId:'B',xyzM:[12,2,0],loadDatum:d}).model.interface_loads[0];
  assert.deepEqual(move('member-j').xyz_m,[10.5,2,0]);
  assert.deepEqual(move('fraction').xyz_m,[9.75,2,0]);
  assert.throws(()=>planPortMove(m,{portId:'A',xyzM:[11,2,0],loadDatum:'member-i'}),/length/);
});
test('attached support and multi-piece physical span cannot move by generic port operation',()=>{
  const m=make();m.supports=[{port_id:'B',foundation_id:'pad'}];
  const action={portId:'B',xyzM:[12,2,0],loadDatum:'fraction'};
  assert.throws(()=>planPortMove(m,action),/foundation/);
  m.supports=[];m.members[1].physical_span_id='M';
  assert.throws(()=>planPortMove(m,action),/Segmented physical span/);
});
test('linked array ownership rejects generic edit; resolved detached station is editable',()=>{
  const m=make();
  m.array_defs=[{id:'DEF'}];m.array_instances=[{id:'ST',array_def_id:'DEF',detached:false}];
  for(const item of [...m.members,...m.joint_ports.slice(0,3)])
    item.provenance={array_instance_id:'ST',array_def_id:'DEF'};
  const action={portId:'B',xyzM:[12,2,0],loadDatum:'fraction'};
  assert.throws(()=>planPortMove(m,action),/Linked array/);
  m.array_instances[0].detached=true;
  assert.deepEqual(planPortMove(m,action).memberIds,['M','N']);
});
test('atomic multi-member section change with verified Published R01 binding and preserved signed loads',()=>{
  const m=make(),name='SUP-R01 | CHS 76.1x5 | Celsius 355';
  const sections=[{name,published_supplement:true,supplement_sha256:PUBLISHED_SHA256_R01},{name:'UB'}];
  const opt={memberIds:['M','N'],sections,section:name};
  assert.throws(()=>planSectionReassignment(m,opt),/binding/);
  const r=planSectionReassignment(m,{...opt,sectionBinding:PUBLISHED_SHA256_R01}).model;
  assert.deepEqual(r.interface_loads,m.interface_loads);
  assert.equal(r.members[0].rotation_deg,17);
  assert.deepEqual(r.metadata.published_section_bindings,{[name]:PUBLISHED_SHA256_R01});
  const old=planSectionReassignment(r,{...opt,section:'UB'}).model;
  assert.equal(old.metadata.published_section_bindings,undefined);
  assert.throws(()=>planSectionReassignment(m,{...opt,section:'typo'}),/catalogue/);
});
test('physical stub receipt cannot silently survive host geometry or section change',()=>{
 const m=make();m.metadata={physical_stubs:{P:{host_id:"M"}}};
 assert.throws(()=>planPortMove(m,{portId:"B",xyzM:[12,2,0],loadDatum:"fraction"}),/Physical-stub/);
 assert.throws(()=>planSectionReassignment(m,{memberIds:["M"],section:"PFC",sections:[{name:"PFC"}]}),/Physical-stub/);
});
