import {test} from 'node:test';
import assert from 'node:assert/strict';
import {memberStation, memberLoadDraft, createMemberLoad, editMemberLoad, deleteMemberLoad, duplicateMemberLoad}
  from '../web/workbench-load-editor.mjs';

const forward={id:'BEAM.1',xi_m:9,yi_m:7,zi_m:-1,xj_m:11, yj_m:7,zj_m:-1};
const reverse={...forward,id:'BEAM.2',xi_m:11,xj_m:9};
const diagonal={id:'3D',xi_m:4,yi_m:-2,zi_m:7,xj_m:7,yj_m:2,zj_m:19};
const model={schema:'steel-sections/workbench-v2',project_id:'local witnesses',members:[forward,reverse,diagonal],
  load_combinations:{ULS:{'Uses Process':{Process:1.2}},SLS:{Service:{T:1}}},interface_loads:[
    {id:'other-target',label:'at port',target_type:'port',target_id:'P1',xyz_m:[9,7,-1],actions_by_case:{D:{FY:-9}}}
  ]};
const mk = (id,station_mm,opts={}) => ({id,label:'Pipe '+id,end:'i',station_mm,interface_kind:'shoe',
  action_reference:'interface', eccentricity_xyz_mm:[0,40,-20],actions_by_case:{T:{FY:-10,FX:0},H:{FY:-18}},...opts});

test('500 / 1560 mm from i: distinct named loads and exact model XYZ without changing global origin',()=>{
  const first=createMemberLoad(model,forward.id,mk('P-A',500));
  const next=createMemberLoad(first,forward.id,mk('P-B',1560));
  assert.deepEqual(next.interface_loads.map(l=>l.id),['other-target','P-A','P-B']);
  assert.deepEqual(next.interface_loads[1].xyz_m,[9.5,7,-1]);
  assert.deepEqual(next.interface_loads[2].xyz_m,[10.56,7,-1]);
  assert.deepEqual(next.interface_loads[2].eccentricity_xyz_m,[0,.04,-.02]);
  assert.deepEqual(next.interface_loads[2].actions_by_case,{T:{FY:-10,FX:0},H:{FY:-18}});
  assert.equal(model.interface_loads.length,1);
  assert.equal(first.interface_loads.length,2);
  assert.notEqual(next.members,model.members);
});
test('i/j basis, reversed endpoints, and oblique geometry independently match hand coordinates',()=>{
  assert.deepEqual(memberStation(reverse,'i',500).xyz_m,[10.5,7,-1]);
  assert.deepEqual(memberStation(reverse,'j',1560).xyz_m,[10.56,7,-1]);
  assert.deepEqual(memberStation(diagonal,'i',6500).xyz_m,[5.5,0,13]); // 3–4–12, length 13m
  assert.deepEqual(memberStation(diagonal,'j',6500).xyz_m,[5.5,0,13]);
  assert.deepEqual(memberStation(diagonal,'j',0).xyz_m,[7,2,19]);
  assert.deepEqual(memberStation(diagonal,'j',13000).xyz_m,[4,-2,7]);
});
test('edit/duplicate/delete identify one load even at unchanged common station; other targets stay untouched',()=>{
  const a=createMemberLoad(model,forward.id,mk('A',500));
  const edited=editMemberLoad(a,forward.id,'A',mk('A',500,{label:'edited',actions_by_case:{T:{FY:-16}}}));
  const dup=duplicateMemberLoad(edited,forward.id,'A',mk('B',500,{action_reference:'target'}));
  const next=editMemberLoad(dup,forward.id,'B',mk('B',1560,{actions_by_case:{T:{FY:-27}}}));
  assert.deepEqual(next.interface_loads[1],edited.interface_loads[1]);
  assert.deepEqual(dup.interface_loads[1].xyz_m,dup.interface_loads[2].xyz_m);
  assert.equal(next.interface_loads[2].actions_by_case.T.FY,-27);
  assert.deepEqual(deleteMemberLoad(next,forward.id,'B'),edited);
  assert.throws(()=>deleteMemberLoad(next,reverse.id,'A'),/no longer attached/);
  assert.throws(()=>createMemberLoad(a,reverse.id,mk('A',500)),/already exists/);
  assert.throws(()=>editMemberLoad(a,forward.id,'A',mk('RENAMED',500)),/immutable/);
});
test('unsafe drafts fail atomically, no coercing blank, unknown keys, booleans, infinities or partial offset',()=>{
  const start=JSON.stringify(model);
  const reject = [
    [mk('A',''),/explicit finite/], [mk('A',true),/explicit finite/], [mk('A','  '),/explicit finite/],
    [mk('A','0xff'),/explicit finite/], [mk('A',-0.01),/outside/], [mk('A',2000.001),/outside/],
    [mk('A',30,{end:'global X'}),/origin/], [mk('A',30,{action_reference:''}),/reference/],
    [mk('A',30,{interface_kind:'generic'}),/interface/], [mk('A',30,{eccentricity_xyz_mm:[0,'',0]}),/explicit finite/],
    [mk('A',30,{eccentricity_xyz_mm:[0,,0]}),/all three/], [mk('A',30,{actions_by_case:{T:{}}}),/explicit signed/],
    [mk('A',30,{actions_by_case:{T:{FY:''}}}),/explicit finite/], [mk('A',30,{actions_by_case:{T:{FY:Infinity}}}),/explicit finite/],
    [mk('A',30,{actions_by_case:{T:{Fy:-10}}}),/Unsupported/], [mk('A',30,{actions_by_case:{'  ':{FY:0}}}),/Case name/],
    [mk('A',30,{typoDatum:'target'}),/Unsupported/]
  ];
  for(const [draft,error] of reject) assert.throws(()=>createMemberLoad(model,forward.id,draft),error);
  assert.equal(JSON.stringify(model),start);
});
test('custom case in a combination cannot disappear when its last declaration is deleted or edited',()=>{
  const a=createMemberLoad(model,forward.id,mk('A',500,{actions_by_case:{Process:{FY:-10}}}));
  assert.throws(()=>deleteMemberLoad(a,forward.id,'A'),/Uses Process/);
  assert.throws(()=>editMemberLoad(a,forward.id,'A',mk('A',500)),/Uses Process/);
  const b=createMemberLoad(a,reverse.id,mk('B',500,{actions_by_case:{Process:{FY:-15}}}));
  assert.deepEqual(deleteMemberLoad(b,forward.id,'A').interface_loads.map(l=>l.id),['other-target','B']);
});
test('JSON save/reopen retains action datum, offset, signed 6-DOF and independent member placement',()=>{
  const rows=mk('P-A',501.23456,{actions_by_case:{T:{FX:3,FY:-14,FZ:-2,MX:1,MY:-4,MZ:0}}});
  const sample=createMemberLoad(model,reverse.id,rows);
  const reopened=JSON.parse(JSON.stringify(sample));
  assert.deepEqual(reopened,sample);
  const draft=memberLoadDraft(reopened,reverse.id,'P-A','j');
  const renamed=editMemberLoad(reopened,reverse.id,'P-A',{...draft,label:'new label'});
  const a=sample.interface_loads.at(-1),b=renamed.interface_loads.at(-1);
  assert.equal(a.station_ratio,b.station_ratio);
  assert.deepEqual(a.xyz_m,b.xyz_m);
  assert.deepEqual(a.actions_by_case,b.actions_by_case);
});

test('decimal endpoints on translated 400 mm beam accept roundoff only, not physical overrun',()=>{
  const beam={...forward,xi_m:.175,xj_m:.575,yi_m:.5,yj_m:.5,zi_m:0,zj_m:0};
  assert.equal(Math.hypot(.575-.175)*1000,399.99999999999994);
  assert.deepEqual(memberStation(beam,'i',400).xyz_m,[.575,.5,0]);
  assert.deepEqual(memberStation(beam,'j',400).xyz_m,[.175,.5,0]);
  assert.equal(memberStation(beam,'i',400).station_ratio,1);
  assert.equal(memberStation(beam,'j',400).station_ratio,0);
  const above={...beam,xj_m:.5750000000000001};
  assert.equal(memberStation(above,'i',400).station_ratio,1);
  assert.equal(memberStation(above,'j',400).station_ratio,0);
  assert.throws(()=>memberStation(beam,'i',400.000001),/outside/);
  assert.throws(()=>memberStation(beam,'j',-.000000000001),/outside/);
  assert.notEqual(memberStation(beam,'i',399.999).station_ratio,1);
});

test('S02 preview preserves signed supplied vs blank values and translates interface actions once',async()=>{
  const {memberLoadActionPreview}=await import('../web/workbench-load-editor.mjs');
  const materialized=createMemberLoad(model,forward.id,mk('PREVIEW',500,{
    eccentricity_xyz_mm:[100,200,300],actions_by_case:{UPLIFT:{FX:10,FY:-20,FZ:30,MX:-1,MY:2,MZ:0},MOMENT:{MZ:-3}}}));
  const row=materialized.interface_loads.at(-1),before=JSON.stringify(materialized);
  const a=memberLoadActionPreview(row,'UPLIFT');
  assert.deepEqual(a.supplied,[10,-20,30,-1,2,0]);
  assert.deepEqual(a.force_kn,[10,-20,30]);
  for(const [got,want] of a.offset_moment_knm.map((v,i)=>[v,[12,0,-4][i]]))assert.ok(Math.abs(got-want)<1e-12);
  for(const [got,want] of a.target_moment_knm.map((v,i)=>[v,[11,2,-4][i]]))assert.ok(Math.abs(got-want)<1e-12);
  assert.deepEqual(a.action_xyz_m,[9.6,7.2,-.7]);
  const b=memberLoadActionPreview({...row,action_reference:'target'},'UPLIFT');
  assert.deepEqual(b.offset_moment_knm,[0,0,0]);assert.deepEqual(b.target_moment_knm,[-1,2,0]);assert.deepEqual(b.action_xyz_m,row.xyz_m);
  const m=memberLoadActionPreview(row,'MOMENT');
  assert.deepEqual(m.supplied,[null,null,null,null,null,-3]);assert.deepEqual(m.target_moment_knm,[0,0,-3]);
  assert.equal(memberLoadActionPreview(row,'missing'),null);
  assert.equal(JSON.stringify(materialized),before);
});
