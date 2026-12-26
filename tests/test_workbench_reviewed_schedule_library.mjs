import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash,webcrypto} from 'node:crypto';
import {canonicalRecordJSON} from '../web/workbench-source-record-core.mjs';
import {stageReviewedLoadSchedule} from '../web/workbench-reviewed-load-plan.mjs';
import {makeSavedSchedule,validateSavedSchedule,previewSavedSchedule,retainedTargetMapping,scheduleRecordKey,savedScheduleNames,readSavedSchedule,writeSavedSchedule,deleteSavedSchedule} from '../web/workbench-reviewed-schedule-library.mjs';
import {reviewedLoadDraftInputNotice} from '../web/workbench-reviewed-load-schedule.mjs';
globalThis.crypto??=webcrypto;
const fixture=name=>JSON.parse(readFileSync(new URL('../data/examples/'+name+'.json',import.meta.url)));
const fixtureT2=()=>fixture('T2_Mixed_Sleeper_Corridor_EC3');
const fixtureT3=()=>fixture('T3_Equipment_Combined_Footing_Plate2D_EC3');
const name='Reviewed corridor operation A',lineId='R8-NEW-LINE',pointId='L_GANTRY',member='G_BM';
const sha=v=>createHash('sha256').update(v).digest('hex');
const resign=r=>{const {record_sha256,...body}=r;return {...body,record_sha256:sha(canonicalRecordJSON(body))};};
const lineRows=(m=member,id=lineId)=>[
  ['axes','','local'],['start_mm','','120.0'],['end_mm','','2000.00'],
  ...[['start_x_kn_m','D','0'],['start_y_kn_m','D','-2.50'],['start_z_kn_m','D','-0.125'],
       ['end_x_kn_m','D','1.25'],['end_y_kn_m','D','-3.50'],['end_z_kn_m','D','0']]].map(r=>['line','add',m,id,...r]);
const pointRows=()=>[['axes','','global'],['from_end','','j'],['station_mm','','1250'],['name','','Reviewed gantry "action"'],['ecc_z_mm','','-45.5'],['fy_kn','D','-17.25'],['mx_knm','D','0']].map(r=>['point','edit',member,pointId,...r]);
const quote=v=>/["\t\r\n]/.test(v)?'"'+v.replaceAll('"','""')+'"':v;
function tsv(m,rows=[...pointRows(),...lineRows()]){
  return ['project\t'+m.project_id,'source\t'+quote('T2 authored gantry schedule "A"'),
    'kind\toperation\tmember_id\tload_id\tfield\tcase\tvalue',
    ...rows.map(r=>r.map(quote).join('\t'))].join('\r\n')+'\r\n';
}
async function record(m=fixtureT2(),rows=[...pointRows(),...lineRows()],n=name){
  const source=tsv(m,rows);return makeSavedSchedule(stageReviewedLoadSchedule(m,source),m,source,true,n);
}
// In-memory storage contract fixture for atomic-write/cross-tab fault tests.
// Actual browser localStorage round trips are separately replayed.
function storage(){const m=new Map();return {get length(){return m.size;},key:i=>[...m.keys()][i]??null,getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)};}

test('real T2 exact lexical source, independent digest, revision, signed values and target witnesses',async()=>{
  const m=fixtureT2(),r=await record(m);
  assert.equal(r.tsv,tsv(m));assert.equal(r.source_sha256,sha(tsv(m)));
  assert.equal(r.model_sha256,sha(canonicalRecordJSON(m)));assert.equal(r.model_revision,m.revision);
  assert.equal(r.record_sha256,resign(r).record_sha256);assert.equal(r.status,'reviewed-draft-only');
  assert.equal(r.targets[0].before.id,pointId);assert.equal(r.targets[1].before,null);
  assert.deepEqual(r.targets[0].member,m.members.find(x=>x.id===member));
});
test('current source reuse is read-only preview exactly equal to direct R7 native domain plan',async()=>{
  const m=fixtureT2(),before=structuredClone(m),r=await record(m),p=await previewSavedSchedule(r,m);
  assert.equal(p.modelStatus,'current');assert.equal(p.tsv,r.tsv);
  assert.deepEqual(p.stage.next,stageReviewedLoadSchedule(m,r.tsv).next);
  assert.equal(p.comparisons.every(c=>!c.targetChanged&&!c.memberChanged&&!c.loadChanged),true);
  assert.deepEqual(m,before);
});
test('storage persists one exact project/name, with lexical bytes and record digest intact; no other-project name',async()=>{
  const m=fixtureT2(),s=storage(),r=await record(m);await writeSavedSchedule(s,r);
  const other=fixtureT3();assert.deepEqual(savedScheduleNames(s,other.project_id),[]);
  assert.deepEqual(savedScheduleNames(s,m.project_id),[name]);
  assert.deepEqual((await readSavedSchedule(s,m.project_id,name)).record,r);
  await assert.rejects(()=>previewSavedSchedule(r,other),/project/);
});
test('same-name overwrite requires explicit replacement bound to exact prior bytes',async()=>{
  const m=fixtureT2(),s=storage(),r=await record(m),key=await writeSavedSchedule(s,r),raw=s.getItem(key);
  await assert.rejects(()=>writeSavedSchedule(s,r,{expectedPrior:raw}),/explicitly replace/);
  await assert.rejects(()=>writeSavedSchedule(s,r,{replace:true,expectedPrior:'changed'}),/changed/);
  assert.equal(s.getItem(key),raw);
  await writeSavedSchedule(s,r,{replace:true,expectedPrior:raw});
});
test('revision and same-revision changes show stale/current member witness without inferring IDs',async()=>{
  const m=fixtureT2(),r=await record(m),changed=structuredClone(m);changed.revision++;
  assert.equal((await previewSavedSchedule(r,changed)).modelStatus,'stale');
  changed.revision=m.revision;changed.members.find(x=>x.id===member).rotation_deg=17;
  const p=await previewSavedSchedule(r,changed);assert.equal(p.modelStatus,'stale');assert.equal(p.comparisons.every(x=>x.memberChanged),true);
  assert.equal(p.stage.base,changed);
});
test('same-model SHA and forged revision conflict is rejected even if metadata hash is recomputed',async()=>{
  const m=fixtureT2(),r=await record(m);r.model_revision++;
  await assert.rejects(()=>previewSavedSchedule(resign(r),m),/revision conflict/);
});
test('modified source bytes, false applied status, and invalid JSON stored record rejected',async()=>{
  const m=fixtureT2(),s=storage(),r=await record(m),key=await writeSavedSchedule(s,r);
  const corrupted={...r,tsv:r.tsv.replace('-2.50','-250')};
  s.setItem(key,JSON.stringify(corrupted));
  await assert.rejects(()=>readSavedSchedule(s,m.project_id,name),/SHA-256/);
  await assert.rejects(()=>validateSavedSchedule(resign({...r,status:'applied'}),m.project_id,name),/schema/);
  s.setItem(key,'{');await assert.rejects(()=>readSavedSchedule(s,m.project_id,name),/JSON/);
});
test('modified target/source witnesses and target order rejected even with new valid digest',async()=>{
  const m=fixtureT2(),r=await record(m);
  await assert.rejects(()=>validateSavedSchedule(resign({...r,source:'Other document'}),m.project_id,name),/witnesses/);
  await assert.rejects(()=>validateSavedSchedule(resign({...r,targets:[...r.targets].reverse()}),m.project_id,name),/witnesses/);
  const bad=structuredClone(r);bad.targets[0].before.target_id='G_CL';
  await assert.rejects(()=>validateSavedSchedule(resign(bad),m.project_id,name),/load witness/);
});
test('wrong key/name and missing explicit project/name cannot save or open',async()=>{
  const m=fixtureT2(),s=storage(),r=await record(m);
  assert.throws(()=>scheduleRecordKey('',name),/explicit/);
  assert.throws(()=>scheduleRecordKey(m.project_id,' '+name),/explicit/);
  s.setItem(scheduleRecordKey(m.project_id,'otherName'),JSON.stringify(r));
  await assert.rejects(()=>readSavedSchedule(s,m.project_id,'otherName'),/name/);
});
test('explicit one-to-one add remap preserves source, operations, stations, units, signed cases and original bytes',async()=>{
  const m=fixtureT2(),r=await record(m,lineRows()),mapping=retainedTargetMapping(r);
  mapping[0].targetMemberId='G_CL';mapping[0].targetId='R8-REMAPPED';
  const p=await previewSavedSchedule(r,m,mapping);
  const line=p.stage.next.member_line_loads.at(-1);
  assert.equal(line.member_id,'G_CL');assert.equal(line.id,'R8-REMAPPED');assert.equal(line.axes,'local');
  assert.deepEqual(line.actions_by_case.D,{start_kn_m:[0,-2.5,-.125],end_kn_m:[1.25,-3.5,0]});
  assert.deepEqual(p.stage.next,stageReviewedLoadSchedule(m,tsv(m,lineRows('G_CL','R8-REMAPPED'))).next);
  assert.equal(p.comparisons[0].targetChanged,true);assert.equal(r.tsv,tsv(m,lineRows()));
  const derived=await makeSavedSchedule(p.stage,m,p.tsv,true,'Explicit approved map draft',p.origin);
  assert.deepEqual(derived.origin.mapping,mapping);
  const bad=structuredClone(derived);bad.origin.mapping[0].targetId='UNAPPROVED';
  await assert.rejects(()=>validateSavedSchedule(resign(bad),m.project_id,bad.name),/lineage/);
});
test('repeat add cannot silently overwrite existing ID; preview explicit new ID only',async()=>{
  const m=fixtureT2(),r=await record(m,lineRows()),first=(await previewSavedSchedule(r,m)).stage.next;
  await assert.rejects(()=>previewSavedSchedule(r,first),/unique/);
  const mapping=retainedTargetMapping(r);mapping[0].targetId='R8-SECOND-LINE';
  const p=await previewSavedSchedule(r,first,mapping);
  assert.equal(p.modelStatus,'stale');assert.equal(p.stage.next.member_line_loads.at(-1).id,'R8-SECOND-LINE');
  assert.equal(first.member_line_loads.length,(m.member_line_loads??[]).length+1);
});
test('partial mapping, duplicate target IDs, collapsed/split member relationships and wrong source rejected atomically',async()=>{
  const m=fixtureT2(),r=await record(m,[...lineRows(),...lineRows('G_CL','R8-COLUMN')]),before=structuredClone(m);
  await assert.rejects(()=>previewSavedSchedule(r,m,[]),/every exact/);
  const dup=retainedTargetMapping(r);dup[1].targetId=dup[0].targetId;
  await assert.rejects(()=>previewSavedSchedule(r,m,dup),/unique/);
  const collapse=retainedTargetMapping(r);collapse[1].targetMemberId=collapse[0].targetMemberId;
  await assert.rejects(()=>previewSavedSchedule(r,m,collapse),/one-to-one/i);
  const bad=retainedTargetMapping(r);bad[0].memberId='OTHER';
  await assert.rejects(()=>previewSavedSchedule(r,m,bad),/must match/);
  const mixed=await record(m),split=retainedTargetMapping(mixed);split[1].targetMemberId='G_CL';
  await assert.rejects(()=>previewSavedSchedule(mixed,m,split),/one-to-one/i);
  assert.deepEqual(m,before);
});
test('remap nonexistent member and exact named load to wrong owner cannot apply even with same signed values',async()=>{
  const m=fixtureT2(),r=await record(m,pointRows());
  const missing=retainedTargetMapping(r);missing[0].targetMemberId='MISSING';
  await assert.rejects(()=>previewSavedSchedule(r,m,missing),/Exact member/);
  const wrong=retainedTargetMapping(r);wrong[0].targetMemberId='G_CL';
  await assert.rejects(()=>previewSavedSchedule(r,m,wrong),/not found/);
});
test('stale preview/raw draft cannot be saved as a currently reviewed record',async()=>{
  const m=fixtureT2(),source=tsv(m),p=stageReviewedLoadSchedule(m,source);
  for(const [model,raw,editable] of [[structuredClone(m),source,true],[m,source+'\n',true],[m,source,false]])
    await assert.rejects(()=>makeSavedSchedule(p,model,raw,editable,name),/changed/);
});
test('concurrent storage changes and authorization callbacks prevent stale writes or deletion',async()=>{
  const m=fixtureT2(),s=storage(),r=await record(m),key=await writeSavedSchedule(s,r),prior=s.getItem(key);
  s.setItem(key,prior+' ');
  await assert.rejects(()=>writeSavedSchedule(s,r,{replace:true,expectedPrior:prior}),/changed/);
  assert.throws(()=>deleteSavedSchedule(s,key,prior),/changed/);
  await assert.rejects(()=>writeSavedSchedule(s,r,{replace:true,expectedPrior:s.getItem(key),assertCurrent:()=>{throw Error('authorization changed');}}),/authorization changed/);
  assert.equal(s.getItem(key),prior+' ');
  deleteSavedSchedule(s,key,s.getItem(key));assert.deepEqual(savedScheduleNames(s,m.project_id),[]);
});

test('successive textarea input events retain detached-source custody after active saved record is cleared',()=>{
  const first=reviewedLoadDraftInputNotice(false,{name:'saved draft'});
  assert.equal(first.detached,true);assert.match(first.message,/detached/);
  const second=reviewedLoadDraftInputNotice(first.detached,null);
  const third=reviewedLoadDraftInputNotice(second.detached,null);
  assert.deepEqual([second,third],[first,first]);
  assert.equal(reviewedLoadDraftInputNotice(false,null).detached,false);
  assert.equal(reviewedLoadDraftInputNotice(false,null).message,'Review exact targets before applying.');
});
