import assert from 'node:assert/strict';
import {test} from 'node:test';
import fs from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {readPipeReactionSource,pipeLoadOnSteel,previewPipeReactionImport,applyPipeReactionImport,defaultPipeCase} from '../web/workbench-pipe-reactions.mjs';
import {createWorkbenchStore} from '../web/workbench-store.mjs';
const sourceFile=(type='json',status='current')=>{
  const fileName='source-'+status+'.'+type,bytes=fs.readFileSync(new URL('./fixtures/pipe-reactions/'+fileName+(type==='json'?'.gz':''),import.meta.url)),text=(type==='json'?gunzipSync(bytes):bytes).toString('utf8');
  return {text,fileName,sha256:createHash('sha256').update(text).digest('hex')};
};
const read=(type,status)=>{const f=sourceFile(type,status);return readPipeReactionSource(f.text,f);};
const m={id:'BEAM-1',xi_m:0,yi_m:0,zi_m:0,xj_m:2,yj_m:0,zj_m:0};
const base={schema:'steel-sections/workbench-v2',members:[m],metadata:{include_self_weight:true},interface_loads:[],load_combinations:null};
const opts=(src,over={})=>({axes:'zup-x',confirmed:true,caseMappings:[{source:'OPE1',target:defaultPipeCase(src,'OPE1')}],nodeMappings:[{node:'N1',member:m.id,end:'i',station:'1000',kind:'anchor',reference:'interface',offset:['100','200','300']}],...over});
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-9, a+' != '+b);

test('actual current production CSV and JSON preserve complete vectors and hold partial, free and range rows',()=>{
  for(const type of ['csv','json']){
    const s=read(type);assert.equal(s.fingerprint,'1c45cdcd');assert.equal(s.rows.length,16);
    assert.equal(s.rows.filter(r=>!r.reasons.length).length,3);
    assert.equal(s.rows.filter(r=>!r.reasons.length).map(r=>r.caseId).sort().join(','),'HYD,OPE1,SUS');
    const a=s.rows.find(r=>r.node==='N1'&&r.caseId==='OPE1');assert.deepEqual(a.raw,[0,0,566.6792181749885,0,-566679.218174988,0]);
    assert.ok(s.rows.find(r=>r.node==='N2'&&r.caseId==='OPE1').reasons.some(x=>x.includes('blank')));
    assert.ok(s.rows.find(r=>r.node==='N1'&&r.caseId==='EXP').reasons.some(x=>x.includes('range')));
    assert.ok(s.rows.find(r=>r.node==='N1'&&r.caseId==='OPE2').reasons.some(x=>x.includes('not CALCULATED')));
  }
  assert.equal(read('json').rows.find(r=>r.node==='N1').sourceTag,'ANCHOR');
  assert.equal(read('csv').ignored,8);
});
test('actual stale source exports cannot import identical old vectors',()=>{
  for(const type of ['csv','json']){
    const s=read(type,'stale');assert.equal(s.freshness,'STALE');assert.equal(s.rows.filter(r=>!r.reasons.length).length,0);
    assert.throws(()=>previewPipeReactionImport(base,s,opts(s)),/stale or incomplete/);
  }
});
test('reverse support action once, proper right-handed rotations for force and moment, complete zeros',()=>{
  const raw=[1000,-2000,3000,4000000,-5000000,6000000];
  assert.deepEqual(pipeLoadOnSteel(raw,'zup-x'),[-1,-3,-2,-4,-6,-5]);
  assert.deepEqual(pipeLoadOnSteel(raw,'zup-z'),[2,-3,-1,5,-6,-4]);
  assert.deepEqual(pipeLoadOnSteel(raw,'zup-negx'),[1,-3,2,4,-6,5]);
  assert.deepEqual(pipeLoadOnSteel(raw,'zup-negz'),[-2,-3,1,-5,-6,4]);
  assert.deepEqual(pipeLoadOnSteel([0,-0,0,0,0,0],'zup-x'),[0,0,0,0,0,0]);
  for(const v of [[1,2,3,4,5],[1,2,3,4,5,null],[1,2,3,4,5,Infinity]])assert.throws(()=>pipeLoadOnSteel(v,'zup-x'),/six concurrent/);
  assert.throws(()=>pipeLoadOnSteel(raw,'reflection'),/right-handed/);
});
test('preview and canonical register transport once; JSON/CSV actions equal; source provenance, no factor/weight change',()=>{
  const original=JSON.stringify(base);
  for(const type of ['json','csv']){
    const src=read(type),o=opts(src),p=previewPipeReactionImport(base,src,o);
    const r=p.receiptRows[0];near(r.loadOnSteel_kN_kNm[1],-.5666792181749885);near(r.loadOnSteel_kN_kNm[5],-.566679218174988);
    near(r.targetMoment_kNm[0],.3*.5666792181749885);near(r.targetMoment_kNm[2],-.566679218174988-.1*.5666792181749885);
    const next=applyPipeReactionImport(base,src,o);assert.equal(JSON.stringify(base),original);
    assert.equal(next.load_combinations,null);assert.equal(next.metadata.include_self_weight,true);
    assert.deepEqual(next.interface_loads[0].eccentricity_xyz_m,[.1,.2,.3]);
    assert.deepEqual(next.interface_loads[0].actions_by_case[o.caseMappings[0].target],{FX:0,FY:-.5666792181749885,FZ:0,MX:0,MY:0,MZ:-.566679218174988});
    assert.equal(next.metadata.pipe_reaction_imports[0].source.sha256,src.sha256);
    assert.equal(next.metadata.pipe_reaction_imports[0].sourceAudit.held,13);assert.equal(next.metadata.pipe_reaction_imports[0].sourceAudit.eligibleNotMapped.length,2);
    assert.deepEqual(next,JSON.parse(JSON.stringify(next)));
    const target=opts(src,{nodeMappings:[{...o.nodeMappings[0],reference:'target',offset:['0','0','0']}]});
    assert.deepEqual(previewPipeReactionImport(base,src,target).receiptRows[0].targetMoment_kNm,[0,0,-.566679218174988]);
  }
});
test('exact node/member, no proximity or duplicate, no missing offsets, no target transport ambiguity',()=>{
  const s=read('json'),o=opts(s),map=o.nodeMappings[0];
  for(const [over,re] of [[{node:'n1'},/No source vector/],[{member:'beam-1'},/No exact member/],[{node:'N2'},/blank/],[{offset:['0','','0']},/explicit/],
    [{reference:'target'},/noncoincident/],[{station:'2001'},/outside/],[{kind:''},/interface type/]]){
    assert.throws(()=>previewPipeReactionImport(base,s,{...o,nodeMappings:[{...map,...over}]}),re);
  }
  assert.throws(()=>previewPipeReactionImport(base,s,{...o,nodeMappings:[map,map]}),/exactly once/);
  assert.throws(()=>previewPipeReactionImport(base,s,{...o,confirmed:false}),/Confirm/);
  assert.throws(()=>previewPipeReactionImport(base,s,{...o,caseMappings:[{source:'OPE1',target:'D'}]}),/dedicated PCD_/);
  assert.throws(()=>previewPipeReactionImport(base,s,{...o,caseMappings:[{source:'OPE1',target:'PCD_X'},{source:'SUS',target:'PCD_X'}]}),/distinct/);
  const next=applyPipeReactionImport(base,s,o);
  assert.throws(()=>applyPipeReactionImport(next,read('csv'),opts(s)),/already imported/);
});
test('malformed, mixed and duplicated CSV rows held; blank versus zero exact',()=>{
  const f=sourceFile('csv'),lines=f.text.trimEnd().split(/\r?\n/u),line=lines[1];
  let src=readPipeReactionSource(f.text+'\n'+line+'\n',f);
  assert.equal(src.rows.filter(r=>r.node==='N1'&&r.caseId==='SUS').length,2);
  assert.ok(src.rows.filter(r=>r.node==='N1'&&r.caseId==='SUS').every(r=>r.reasons.some(m=>m.includes('Duplicate'))));
  assert.throws(()=>readPipeReactionSource(f.text+'\n'+line.replace('1c45cdcd','aaaaaaaa')+'\n',f),/Mixed/);
  assert.throws(()=>readPipeReactionSource(f.text.replace('supportOnPipe_Fx_N','MISSING'),f),/exact/);
  const j=sourceFile('json'),x=JSON.parse(j.text);x.cases.OPE1.nodeReactions.N1[0]=null;
  src=readPipeReactionSource(JSON.stringify(x),j);assert.ok(src.rows.find(r=>r.node==='N1'&&r.caseId==='OPE1').reasons.some(m=>m.includes('blank')));
  x.cases.OPE1.nodeReactions.N1[0]=0;src=readPipeReactionSource(JSON.stringify(x),j);assert.equal(src.rows.find(r=>r.node==='N1'&&r.caseId==='OPE1').reasons.length,0);
});
test('three source absolute states retain one physical load and independent cases in one undo transaction',()=>{
  const s=read('json'),o=opts(s,{caseMappings:['SUS','OPE1','HYD'].map(source=>({source,target:defaultPipeCase(s,source)}))});
  const next=applyPipeReactionImport(base,s,o);
  assert.equal(next.interface_loads.length,1);assert.equal(Object.keys(next.interface_loads[0].actions_by_case).length,3);
  const store=createWorkbenchStore(base);const before=structuredClone(store.getModel());store.applyCanonicalEdit(next,'import_pipe_reactions');
  assert.equal(store.getModel().metadata.pipe_reaction_imports[0].rows.length,3);
  const committed=structuredClone(store.getModel());store.undo();assert.deepEqual(store.getModel(),before);store.redo();assert.deepEqual(store.getModel(),committed);
});

test('explicit imported case staging adds D only once per state and refuses blank factors or conflicts',async()=>{
  const {stagePipeCaseFactors}=await import('../web/workbench-combination-register.mjs');
  const s=read('json'),o=opts(s,{caseMappings:['SUS','OPE1','HYD'].map(source=>({source,target:defaultPipeCase(s,source)}))});
  const model=applyPipeReactionImport(base,s,o);
  const request={model,ulsFactor:'1.5',slsFactor:'1',steelUlsFactor:'1.2',steelSlsFactor:'1',includeSteelWeight:true};
  const rows=stagePipeCaseFactors(request);assert.equal(rows.length,12);
  assert.equal(rows.filter(r=>r.caseName==='D').length,6);
  assert.deepEqual(stagePipeCaseFactors({...request,existingRows:rows}),[]);
  assert.equal(stagePipeCaseFactors({...request,includeSteelWeight:false}).length,6);
  assert.throws(()=>stagePipeCaseFactors({...request,steelUlsFactor:''}),/explicit positive/);
  assert.throws(()=>stagePipeCaseFactors({...request,ulsFactor:'-1'}),/explicit positive/);
  assert.throws(()=>stagePipeCaseFactors({...request,existingRows:rows,ulsFactor:'1.3'}),/already exists/);
  assert.equal(model.load_combinations,null);
});

test('additional reviewed source nodes use same source case basis, different active job and omitted cases held',()=>{
  const f=sourceFile('json'),x=JSON.parse(f.text),original=x.raw.readiness.geometry.nodes[0];
  x.raw.readiness.geometry.nodes.push({...original,id:'N3',x:1000});
  for(const c of Object.values(x.cases))if(c.nodeReactions.N1)c.nodeReactions.N3=[...c.nodeReactions.N1];
  let s=readPipeReactionSource(JSON.stringify(x),f);
  const o=opts(s,{caseMappings:['SUS','OPE1'].map(source=>({source,target:defaultPipeCase(s,source)}))});
  const first=applyPipeReactionImport(base,s,o);
  const mapped={...o,nodeMappings:[{...o.nodeMappings[0],node:'N3',station:'1500'}]};
  const second=applyPipeReactionImport(first,s,mapped);
  assert.equal(second.interface_loads.length,2);assert.equal(second.metadata.pipe_reaction_imports.length,2);
  assert.throws(()=>applyPipeReactionImport(first,s,{...mapped,caseMappings:[o.caseMappings[0]]}),/same complete selected/);
  x.identity.inputFingerprint='01234567';s=readPipeReactionSource(JSON.stringify(x),f);
  assert.throws(()=>applyPipeReactionImport(first,s,opts(s)),/different source job/);
});
test('300 exact mapped nodes in one receipt with signed six actions; no automatic coverage inference',()=>{
  const f=sourceFile('json'),x=JSON.parse(f.text),n=x.raw.readiness.geometry.nodes[0],c=x.cases.OPE1;
  x.cases={OPE1:c};
  for(let i=0;i<300;i++){const id='FIX-'+i;x.raw.readiness.geometry.nodes.push({...n,id,x:i});c.nodeReactions[id]=[1000,-2000,3000,4000000,-5000000,6000000];}
  const s=readPipeReactionSource(JSON.stringify(x),f),o=opts(s);
  const mappings=Array.from({length:300},(_,i)=>({...o.nodeMappings[0],node:'FIX-'+i,station:String(i)}));
  const after=applyPipeReactionImport(base,s,{...o,nodeMappings:mappings});
  assert.equal(after.interface_loads.length,300);assert.deepEqual(after.interface_loads.at(-1).actions_by_case[o.caseMappings[0].target],{FX:-1,FY:-3,FZ:-2,MX:-4,MY:-6,MZ:-5});
  assert.equal(after.metadata.pipe_reaction_imports[0].rows.length,300);
  assert.equal(after.load_combinations,null);assert.equal(base.interface_loads.length,0);
});

test('F01 active source integrity, copy/edit fail atomically, history preserved, report held',async()=>{
  const {pipeCustodyIssues}=await import('../web/workbench-pipe-custody.mjs');
  const {captureAssembly}=await import('../web/workbench-assembly-library.mjs');
  const {matchingWorkbenchResult,createWorkbenchReportHTML,buildWorkbenchSchedules}=await import('../web/workbench-report-schedule.mjs');
  const {inspectWorkbenchHealth}=await import('../web/workbench-health.mjs');
  const raw=JSON.parse(fs.readFileSync(new URL('./fixtures/pipe-reactions/reviewed-wall-model.json',import.meta.url)));
  assert.deepEqual(pipeCustodyIssues(raw),[]);
  const member=raw.members[0];const store=createWorkbenchStore(raw);
  assert.throws(()=>captureAssembly(raw,{name:'Copied source',memberIds:[member.id],includeLoads:true,includeSupports:true}),/cannot be copied/);
  const edited=structuredClone(raw);edited.interface_loads[0].actions_by_case.PCD_1c45cdcd_SUS.FY*=2;
  assert.throws(()=>store.applyCanonicalEdit(edited),/source snapshot/);
  assert.deepEqual(store.getModel(),raw);assert.equal(store.canUndo(),false);
  assert.ok(inspectWorkbenchHealth(edited).issues.some(i=>i.code==='PIPE_SOURCE_CUSTODY'));
  const bound={model:edited,payload:{result:{overall_status:'REVIEW'},input_sha256:'synthetic'}};
  assert.equal(matchingWorkbenchResult(edited,bound),null);
  assert.match(createWorkbenchReportHTML(edited,buildWorkbenchSchedules(edited,[]),bound,''),/Source action reconciliation HOLD/);
  const copied=structuredClone(raw);copied.interface_loads.push({...structuredClone(copied.interface_loads[0]),id:'PCD-duplicate'});
  assert.ok(pipeCustodyIssues(copied).some(x=>x.detail.includes('exactly one original')));
  assert.throws(()=>store.applyCanonicalEdit(copied),/exactly one original/);
  const historyEdit=structuredClone(raw);historyEdit.metadata.pipe_reaction_imports[0].source.fileName='changed';
  assert.throws(()=>store.applyCanonicalEdit(historyEdit),/immutable/);
  const deletion=structuredClone(raw);deletion.interface_loads=[];deletion.load_combinations=null;
  store.applyCanonicalEdit(deletion);assert.deepEqual(pipeCustodyIssues(store.getModel()),[]);
  store.undo();assert.deepEqual(store.getModel(),raw);
  assert.deepEqual(pipeCustodyIssues(JSON.parse(JSON.stringify(raw))),[]);
});

test('full content digest prevents same-short-fingerprint source mixing and old ID reuse',async()=>{
  const {pipeCustodyIssues}=await import('../web/workbench-pipe-custody.mjs');
  const src=read('json'),o=opts(src);
  const model=applyPipeReactionImport(base,src,o);
  const mixed={...src,sha256:'f'.repeat(64),rows:src.rows.map(r=>({...r,node:'N3'}))};
  assert.throws(()=>applyPipeReactionImport(model,mixed,{...o,nodeMappings:[{...o.nodeMappings[0],node:'N3'}]}),/SHA-256/);
  const removed={...model,interface_loads:[]};
  const reimport=applyPipeReactionImport(removed,src,o);
  assert.match(reimport.interface_loads[0].id,/~R2$/);
  assert.deepEqual(pipeCustodyIssues(reimport),[]);
});

test('explicit what-if study has separate project and cases, original stays immutable and edited derivative is not source-verified',async()=>{
  const {createPipeHypotheticalScenario,pipeCustodyIssues}=await import('../web/workbench-pipe-custody.mjs');
  const raw=JSON.parse(fs.readFileSync(new URL('./fixtures/pipe-reactions/reviewed-wall-model.json',import.meta.url)));
  const frozen=structuredClone(raw);
  assert.throws(()=>createPipeHypotheticalScenario(raw,{reason:'test'}),/confirmation/);
  const study=createPipeHypotheticalScenario(raw,{reason:'Independent sensitivity study',confirmed:true});
  assert.deepEqual(raw,frozen);assert.ok(study.project_id.endsWith('-HYPOTHETICAL'));
  assert.ok(study.interface_loads[0].id.startsWith('HYP-PCD-'));
  assert.ok(study.interface_loads[0].label.startsWith('HYPOTHETICAL'));
  assert.deepEqual(study.metadata.pipe_hypothetical_scenario.original_receipts,raw.metadata.pipe_reaction_imports);
  assert.deepEqual(pipeCustodyIssues(study),[]);
  study.interface_loads[0].actions_by_case.HYP_PCD_1c45cdcd_SUS.FY*=2;
  assert.deepEqual(pipeCustodyIssues(study),[]);
  const mixed=structuredClone(study);mixed.interface_loads.push(raw.interface_loads[0]);assert.ok(pipeCustodyIssues(mixed).some(i=>i.detail.includes('do not mix')));
  const wrong=structuredClone(study);wrong.load_combinations.ULS.ULS_PCD_1c45cdcd_SUS.HYP_PCD_1c45cdcd_OPE1=1;
  assert.ok(pipeCustodyIssues(wrong).some(i=>i.detail.includes('separate explicit')));
});
