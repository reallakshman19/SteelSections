import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {parseReviewedLoadSchedule,stageReviewedLoadSchedule,assertReviewedLoadSchedule,reviewedLoadHeader,describeReviewedLoad} from '../web/workbench-reviewed-load-plan.mjs';
import {createMemberLoad,editMemberLoad,memberLoadDraft} from '../web/workbench-load-editor.mjs';
import {saveMemberLineLoad} from '../web/workbench-line-loads.mjs';
import {createWorkbenchStore} from '../web/workbench-store.mjs';

const fixture=()=>JSON.parse(fs.readFileSync(new URL('../data/examples/T2_Mixed_Sleeper_Corridor_EC3.json',import.meta.url)));
const pointId='L_GANTRY',member='G_BM',lineId='REVIEWED-L1';
const entries=(kind,operation,memberId,loadId,fields,cases)=>[
  ...Object.entries(fields).map(([f,v])=>[kind,operation,memberId,loadId,f,'',String(v)]),
  ...Object.entries(cases).flatMap(([c,v])=>Object.entries(v).map(([f,a])=>[kind,operation,memberId,loadId,f,c,String(a)]))
];
const intensities={start_x_kn_m:1.25,start_y_kn_m:-2.5,start_z_kn_m:0,end_x_kn_m:-.75,end_y_kn_m:-3.5,end_z_kn_m:1.75};
const line=()=>entries('line','add',member,lineId,{axes:'local',start_mm:120,end_mm:2500},{D:intensities});
const point=()=>entries('point','edit',member,pointId,{axes:'global',from_end:'j',station_mm:1250,name:'Reviewed gantry action',action_reference:'interface',ecc_z_mm:-45},{D:{fy_kn:-17.25,mx_knm:-2}});
const schedule=(m,rows=[...point(),...line()])=>reviewedLoadHeader(m.project_id).replace('source\t\n','source\tMeasured action schedule R7\n')+rows.map(r=>r.join('\t')).join('\n');
const mutate=(rows,pred,fn)=>rows.map(r=>pred(r)?fn([...r]):[...r]);
const error=(rows,pattern)=>{const m=fixture(),snapshot=structuredClone(m);assert.throws(()=>stageReviewedLoadSchedule(m,schedule(m,rows)),pattern);assert.deepEqual(m,snapshot);};

test('mixed signed load edits equal native operations; one canonical transaction/undo/redo; source model retains all other scope',()=>{
  const m=fixture(),tsv=schedule(m),native=memberLoadDraft(m,member,pointId,'j');
  native.label='Reviewed gantry action';native.station_mm=1250;native.action_reference='interface';native.eccentricity_xyz_mm[2]=-45;
  native.actions_by_case.D.FY=-17.25;native.actions_by_case.D.MX=-2;
  const baseline=saveMemberLineLoad(editMemberLoad(m,member,pointId,native),member,{id:lineId,start_mm:120,end_mm:2500,axes:'local',actions_by_case:{D:{start_kn_m:[1.25,-2.5,0],end_kn_m:[-.75,-3.5,1.75]}}});
  const s=stageReviewedLoadSchedule(m,tsv);assert.deepEqual(s.next,baseline);
  assert.equal(s.source,'Measured action schedule R7');assert.equal(s.changes.length,2);assert.equal(s.base,m);
  assert.match(describeReviewedLoad(m,s.changes[0],s.changes[0].after),/-17.25 kN/);
  assert.match(describeReviewedLoad(m,s.changes[1],s.changes[1].after),/-3.5/);
  const store=createWorkbenchStore(m);store.applyCanonicalEdit(assertReviewedLoadSchedule(s,m,tsv,true).next,s.reason);
  const after=store.getModel();assert.deepEqual(after.member_line_loads,baseline.member_line_loads);
  assert.deepEqual(after.interface_loads,baseline.interface_loads);
  for(const k of ['members','supports','joint_ports','load_combinations','metadata'])assert.deepEqual(after[k],m[k]);
  store.undo();assert.deepEqual(store.getModel(),m);store.redo();assert.deepEqual(store.getModel(),after);
});
test('multi-member add of point and line, and named line edit retain distinct exact station mappings',()=>{
  const m=fixture(),p=entries('point','add','G_CL','R7-P1',{axes:'global',from_end:'i',station_mm:400,name:'New point',interface_kind:'shoe',action_reference:'target',ecc_x_mm:0,ecc_y_mm:0,ecc_z_mm:0},{W:{fz_kn:-4}});
  const s=stageReviewedLoadSchedule(m,schedule(m,[...p,...line()]));const np=s.next.interface_loads.at(-1);
  assert.equal(np.target_id,'G_CL');assert.deepEqual(np.actions_by_case,{W:{FZ:-4}});
  assert.equal(s.next.member_line_loads[0].member_id,member);
  const edit=entries('line','edit',member,lineId,{axes:'global',start_mm:600,end_mm:1800},{W:{...intensities,end_y_kn_m:-10}});
  const s2=stageReviewedLoadSchedule(s.next,schedule(s.next,edit));
  assert.equal(s2.next.member_line_loads.length,1);assert.equal(s2.next.member_line_loads[0].axes,'global');
  assert.deepEqual(s2.next.member_line_loads[0].actions_by_case.D,s.next.member_line_loads[0].actions_by_case.D);
  assert.equal(s2.next.member_line_loads[0].actions_by_case.W.end_kn_m[1],-10);
});
test('project/source/header and changed model, schedule or raw draft require review',()=>{
  const m=fixture(),tsv=schedule(m),stage=stageReviewedLoadSchedule(m,tsv);
  for(const [bad,pattern] of [[tsv.replace(m.project_id,'OTHER'),/project/],[tsv.replace('Measured action schedule R7',''),/source/],[tsv.replace('member_id\tload_id','member\tload_id'),/headings/]])
    assert.throws(()=>parseReviewedLoadSchedule(bad,m),pattern);
  for(const [model,source,editable] of [[structuredClone(m),tsv,true],[m,tsv+'\n',true],[m,tsv,false]])
    assert.throws(()=>assertReviewedLoadSchedule(stage,model,source,editable),/changed/);
});
test('reject duplicate field and conflicting exact ID mapping atomically',()=>{
  const rows=[...point(),...line()];error([...rows,rows[0]],/Duplicate field/);
  error([...rows,['line','add','G_CL',lineId,'axes','','local']],/cannot change/);
  error([...rows,['point','add',member,lineId,'axes','','global']],/cannot change/);
});
test('reject missing or wrong members, existing ID collisions and cross-member named edit',()=>{
  error(mutate(line(),r=>r[0]==='line',r=>{r[2]='MISSING';return r}),/Exact member/);
  error(mutate(line(),r=>r[0]==='line',r=>{r[3]=pointId;return r}),/unique/);
  error(mutate(point(),r=>r[0]==='point',r=>{r[2]='G_CL';return r}),/not found/);
  error(mutate(line(),r=>r[0]==='line',r=>{r[1]='edit';return r}),/not found/);
});
test('reject missing explicit bounds, unknown unit columns, out-of-span and nonpositive stations',()=>{
  error(line().filter(r=>r[4]!=='start_mm'),/Missing explicit field/);
  error(mutate(line(),r=>r[4]==='start_mm',r=>{r[4]='start_m';return r}),/Unknown geometry/);
  error(mutate(line(),r=>r[4]==='end_mm',r=>{r[6]='999999999';return r}),/interval/);
  error(mutate(line(),r=>r[4]==='end_mm',r=>{r[6]='120';return r}),/interval/);
  error(mutate(point(),r=>r[4]==='station_mm',r=>{r[6]='-10';return r}),/outside/);
  error(mutate(point(),r=>r[4]==='from_end',r=>{r[6]='left';return r}),/origin/);
});
test('reject unsupported axes, missing case vector components, malformed values and reserved cases',()=>{
  error(mutate(point(),r=>r[4]==='axes',r=>{r[6]='local';return r}),/must be global/);
  error(mutate(line(),r=>r[4]==='axes',r=>{r[6]='projected';return r}),/axes/);
  error(line().filter(r=>r[4]!=='end_z_kn_m'),/Missing explicit field/);
  for(const value of ['','NaN','1e-999','2 kN','0x1','Infinity'])error(mutate(line(),r=>r[4]==='start_y_kn_m',r=>{r[6]=value;return r}),/explicit|nonblank|small|signed values/);
  error(mutate(point(),r=>r[4]==='fy_kn',r=>{r[5]='ENVW_TEST';return r}),/nonreserved/);
  error(mutate(point(),r=>r[4]==='fy_kn',r=>{r[4]='fy_n';return r}),/Unknown case/);
});
test('new point requires all eccentricity fields and at least one supplied signed action',()=>{
  const m=fixture(),f={axes:'global',from_end:'i',station_mm:500,name:'P',interface_kind:'shoe',action_reference:'target',ecc_x_mm:0,ecc_y_mm:0,ecc_z_mm:0};
  const p=entries('point','add',member,'R7-P',f,{D:{fx_kn:0}}),s=stageReviewedLoadSchedule(m,schedule(m,p));
  assert.deepEqual(s.next.interface_loads.at(-1),createMemberLoad(m,member,{id:'R7-P',label:'P',end:'i',station_mm:500,interface_kind:'shoe',action_reference:'target',eccentricity_xyz_mm:[0,0,0],actions_by_case:{D:{FX:0}}}).interface_loads.at(-1));
  error(p.filter(r=>r[4]!=='ecc_z_mm'),/Missing explicit field/);
  error(p.filter(r=>r[4]!=='fx_kn'),/at least one/);
});
