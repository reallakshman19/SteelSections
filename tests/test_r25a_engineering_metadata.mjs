import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';import {execFileSync} from 'node:child_process';import {createHash} from 'node:crypto';import {gunzipSync} from 'node:zlib';
import {buildWorkbenchRichUxml,restoreWorkbenchRichUxml} from '../web/uxml/workbench-exchange.mjs';
import {parseStructuralXml,writeStructuralXml,V21} from '../web/uxml/structural-xml.mjs';
import {runExchangeTask} from '../web/uxml/workbench-exchange-worker.mjs';
import {buildCurrentHandover,readHandoverAttachment} from '../web/uxml/uxml-handover.mjs';
import {openUxmlZip,buildUxmlZip} from '../web/uxml/uxml-transport.mjs';
import {inspectStructuralDocument} from '../web/uxml/structural-contract.mjs';
import {v21ToV1Rich,restoreUneditedV21} from '../web/uxml/structural-compat.mjs';
const native=JSON.parse(execFileSync('python',['-B','-c',`
import sys,json,copy
sys.path.insert(0,'tests')
from pathlib import Path
from core.solve_api import solve_json
from core.workbench_modal_3d import solve_modal_3d
from core.trench_rc_review_witness import review_witness_benchmark
from test_r20_rc_detailing import GEOMETRY,SHELL,declar,run
model=json.loads(Path('data/examples/T1_2Tier_Rack_BS5950.json').read_text());model['foundations']=[]
for s in model['supports']:s['foundation_id']=None
options={'method':'modal_spectrum_3d','combination':'U1','subdivisions':4,'use_aisc_gross_web':False,'shear_areas':{},'modal':{'formulation':'euler_bernoulli','member_station_masses':[],'include_steel_mass':True,'additional_masses':{},'source':'Explicit synthetic steel-only source sensitivity','mode_count':60,'participation_target':.9,'spectra':{'X':[[0,1],[100,1]],'Y':[[0,2],[100,2]],'Z':[[0,3],[100,3]]},'damping_ratio':.05,'modal_combination':'CQC','directional_combination':'100/30'}}
g=copy.deepcopy(GEOMETRY);s=copy.deepcopy(SHELL);shell=run(g,s,declar(g,s));modal=solve_modal_3d(model,options);w=review_witness_benchmark()
frames=[]
for fn in ('R19_coupled_stability.json','R22_eccentric_bolt.json','R23_ASCE_orthogonal_rack.json'):
 m=json.loads((Path('data/examples')/fn).read_text())
 if fn.startswith('R23'):
  from test_r23_asce_directional import applied,generate_project_directional
  m=applied(m,generate_project_directional(m,m['metadata']['r23_directional_draft']))
 frames.append({'model':m,'payload':json.loads(solve_json(json.dumps(m)))})
from test_us_h3_combined import model as h3model,bind_combined
from test_us_demand_integrity import paired_model
low=h3model(40);bind_combined(low);bad=paired_model(True)
for m in (low,bad):frames.append({'model':m,'payload':json.loads(solve_json(json.dumps(m)))})
print(json.dumps({'model':model,'payload':json.loads(solve_json(json.dumps(model))),'studies':[{'model':model,'receipt':r,'options':q} for r,q in [(modal,options),(shell,shell['inputs']),(w,w['inputs'])]],'frames':frames},allow_nan=False))
`],{encoding:'utf8',maxBuffer:64*1024*1024}));
const stable=v=>JSON.stringify(v,(_,q)=>q&&typeof q==='object'&&!Array.isArray(q)?Object.fromEntries(Object.keys(q).sort().map(k=>[k,q[k]])):q);
const sha=v=>createHash('sha256').update(stable(v)).digest('hex');const equal=(a,b)=>assert.equal(stable(a),stable(b));const bound=({model,payload})=>({model,payload});const h=d=>d.Header.steelSectionsAnalysisExchange;const decoded=x=>JSON.parse(new TextDecoder().decode(x));
const round=x=>parseStructuralXml(writeStructuralXml(x,{compactAttributes:true}));
function sourceField(d,row){const x=h(d).run,details=d.Components.flatMap(c=>c.derived?.steelSectionsPhysicalMember?.memberResults??[]);if(row.storage==='RUN_FIELD')return x[row.key];if(row.storage==='ENGINEERING_RECORD')return x.engineeringRecords[row.key];if(row.field==='members')return Object.fromEntries(details.filter(v=>v.member!==null).map(v=>[v.id,v.member]));if(row.field==='steel_design')return {...x.engineeringRecords.steel_design_rollup,members:Object.fromEntries(details.filter(v=>v.steelCheck!==null).map(v=>[v.id,v.steelCheck]))};if(row.field==='member_local_end_actions')return Object.fromEntries(row.caseIds.map(k=>[k,Object.fromEntries(details.filter(d=>Object.hasOwn(d.endActions,k)).map(d=>[d.id,d.endActions[k]]))]));throw Error('Unknown source field '+row.field);}

test('actual native source frame fields all accounted; exact signed values and source digests through ordinary XML',async()=>{
 for(const f of [native,...native.frames]){const a=await buildWorkbenchRichUxml(f.model,[],bound(f),{detailBudgetBytes:32*1024*1024});const d=round(a.document),x=h(d).run,m=x.engineeringMetadata;assert.equal(x.state,'CURRENT_SOURCE_BOUND');assert.equal(m.frame.state,'NATIVE_CONTRACT_IDENTIFIED_AT_EXPORT');assert.equal(m.frame.methodClass,'FINITE_ELEMENT_FRAME');assert.equal(m.frame.sourceResultDigest,sha(f.payload.result));assert.equal(m.frame.inputSha256,f.payload.input_sha256);assert.equal(m.frame.clauseBindingStatus,'EXACT_NATIVE_INPUT_ID_MATCH');assert.equal(m.frame.sourceFields.length,Object.keys(f.payload.result).length+1);
  for(const r of m.frame.sourceFields){const actual=r.field==='$clause_registry'?f.payload.clause_registry:f.payload.result[r.field];assert.equal(r.sourceDigest,sha(actual));assert.equal(r.state,'INCLUDED',r.field);equal(sourceField(d,r),actual);}
  assert.equal(m.frame.envelopeFields.length,Object.keys(f.payload).length-2);for(const r of m.frame.envelopeFields)equal(x.engineeringRecords[r.key],f.payload[r.field]);
  const restored=await restoreWorkbenchRichUxml(d);assert.equal(restored.historicalIntegrity.state,'HISTORICAL_CONTENT_CONSISTENT');assert.equal(restored.localSolveRequired,true);assert.ok(!Object.hasOwn(restored,'result'));equal(restored.model,f.model);
  assert.equal(a.receipt.coverage.includedMemberDetails,f.model.members.length);assert.equal(a.receipt.coverage.unavailableMemberDetails,0);
 }
});

test('actual signed lower-bound witness and nonnumeric unbalanced failure retain exact semantics',async()=>{const low=native.frames.at(-2),bad=native.frames.at(-1);const d=round((await buildWorkbenchRichUxml(low.model,[],bound(low))).document),a=h(d).run.clauseRegistry.receipts.find(x=>x.check_id==='US.H3C');assert.equal(a.ratio_kind,'SAMPLED_LOWER_BOUND');const raw=d.Components.flatMap(c=>c.derived.steelSectionsPhysicalMember.memberResults)[0].steelCheck.additional_member_case_checks['G2-ULS'].H3C;assert.equal(raw['Gov. UR is lower bound'],true);assert.ok(raw.enclosure.upper_bound_ur>=raw.enclosure.lower_bound_ur);const b=round((await buildWorkbenchRichUxml(bad.model,[],bound(bad))).document),row=h(b).run.clauseRegistry.receipts.find(x=>x.check_id==='US.H1'&&x.combo_id==='UNBALANCED');assert.equal(row.utilization,null);assert.equal(row.status,'FAIL');assert.ok(row.diagnostic_utilization>0);assert.equal(row.demand_integrity_status,'PHYSICAL_EQUILIBRIUM_FAIL');});

test('actual modal/RC shell and nonnumeric R17 witness losslessly transported; separate unsigned and benchmark-only classes',async()=>{const a=await runExchangeTask({kind:'export',model:native.model,sections:[],bound:bound(native),studies:native.studies});assert.equal(a.receipt.coverage.engineeringMetadata.includedStudies,3);assert.equal(gunzipSync(a.gzip).toString('utf8'),a.xml);const d=parseStructuralXml(a.xml),run=h(d).run,meta=run.engineeringMetadata;
 for(const row of meta.studies){const orig=native.studies.find(s=>s.receipt.schema===row.schema);assert.equal(row.receiptDigest,sha(orig.receipt));equal(run.independentStudies[row.id].receipt,orig.receipt);equal(run.independentStudies[row.id].options,orig.options);}
 const modal=meta.studies.find(s=>s.id==='modal-spectrum');assert.equal(modal.actionSemantics,'UNSIGNED_INDEPENDENT_PEAKS_NOT_CONCURRENT_ACTIONS');const r=run.independentStudies['modal-spectrum'].receipt;assert.ok(r.directional_peak.support_peak_kn_knm);assert.equal(r.spectrum_qualification,'HOLD_INSUFFICIENT_PARTICIPATION');
 const shell=run.independentStudies['trench-shell'].receipt;assert.equal(shell.rc_detailing.status,'FAIL_BOUNDED_DETAILING_SCREEN');assert.equal(shell.rc_detailing.source.source_sha256,'306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e');assert.ok(shell.soil_contact.length);
 const w=run.independentStudies['rc-validation-witness'].receipt.response.regions.mixed.combined_rc;assert.equal(w.status,'FAIL_DIRECTIONAL_P_M_SCREEN');assert.ok(Math.abs(w.max_individual_PM_ratio-.8)<1e-10);assert.equal(w.failure_witness.max_individual_PM_ratio,null);assert.equal(w.held_witness.max_individual_PM_ratio,null);assert.equal(meta.studies.find(x=>x.id==='rc-validation-witness').state,'INCLUDED_INDEPENDENT_BENCHMARK_AT_EXPORT');
 const p=await buildCurrentHandover({modelXml:a.xml});const model=await runExchangeTask({kind:'restore',xml:p.bytes});assert.equal(model.historicalIntegrity.state,'HISTORICAL_ATTACHMENTS_DEFERRED');assert.equal(model.localSolveRequired,true);equal(model.model,native.model);const att=await readHandoverAttachment(p.bytes,'analysis/independent-studies.json');assert.equal(att.semanticVerification,'MODEL_INDEX_SEMANTIC_SHA256_VERIFIED');equal(decoded(att.bytes),run.independentStudies);
 // Even an archive with fresh transport hashes cannot substitute an altered historical field against the original model semantic index.
 const z=await openUxmlZip(p.bytes),entries=[];for(const entry of z.manifest.entries){let data=await z.readEntry(entry.path);if(entry.path==='analysis/independent-studies.json'){const v=decoded(data);v['rc-validation-witness'].receipt.response.regions.mixed.combined_rc.failure_witness.max_individual_PM_ratio=0;data=JSON.stringify(v);}entries.push({...entry,bytes:data});}const altered=await buildUxmlZip(entries,z.manifest.metadata);await assert.rejects(()=>readHandoverAttachment(altered.bytes,'analysis/independent-studies.json'),/semantic digest/);
});

test('zero budget, projected actual member subset, stale source and malformed modal lease stay explicit',async()=>{let p=structuredClone(native.payload),m=native.model,first=m.members[0].id;p.result.members=Object.fromEntries(Object.entries(p.result.members).filter(([id])=>id===first));p.result.steel_design.members=Object.fromEntries(Object.entries(p.result.steel_design.members).filter(([id])=>id===first));for(const k of Object.keys(p.result.member_local_end_actions))p.result.member_local_end_actions[k]=Object.fromEntries(Object.entries(p.result.member_local_end_actions[k]).filter(([id])=>id===first));
 const subset=await buildWorkbenchRichUxml(m,[],{model:m,payload:p});assert.equal(subset.receipt.coverage.includedMemberDetails,1);assert.equal(subset.receipt.coverage.unavailableMemberDetails,m.members.length-1);assert.equal(subset.receipt.coverage.includedCompleteMemberDetails,1);assert.equal((await restoreWorkbenchRichUxml(round(subset.document))).historicalIntegrity.state,'HISTORICAL_CONTENT_CONSISTENT_PARTIAL');
 const zero=await buildWorkbenchRichUxml(m,[],bound(native),{detailBudgetBytes:0,studies:native.studies});assert.equal(zero.receipt.coverage.includedMemberDetails,0);assert.equal(zero.receipt.coverage.withheldMemberDetails,m.members.length);assert.equal(zero.receipt.coverage.engineeringMetadata.includedStudies,0);assert.ok(zero.receipt.coverage.engineeringMetadata.withheldFields>0);assert.equal((await restoreWorkbenchRichUxml(round(zero.document))).historicalIntegrity.state,'HISTORICAL_CONTENT_CONSISTENT_PARTIAL');
 const edited=structuredClone(m);edited.metadata.title='Edited input';const stale=await buildWorkbenchRichUxml(edited,[],bound(native),{studies:native.studies});assert.equal(stale.receipt.state,'NOT_RUN_OR_STALE');assert.equal(h(stale.document).run.engineeringMetadata.studies.length,3);assert.ok(h(stale.document).run.engineeringMetadata.studies.every(x=>x.state==='STALE_OR_UNKNOWN_STUDY_SOURCE'));
 const bad=structuredClone(native.studies[0]);const peak=Object.values(bad.receipt.directional_peak.member_end_peak_local_kn_knm)[0];peak[0]=-1;const refused=await buildWorkbenchRichUxml(m,[],null,{studies:[bad]});assert.equal(h(refused.document).run.engineeringMetadata.studies[0].state,'MODAL_INPUT_OR_UNSIGNED_PEAK_MISMATCH');
});

test('edited derived local frame is stale even when raw attributes and embedded model are unchanged',async()=>{const d=(await buildWorkbenchRichUxml(native.model)).document;d.Components[0].derived.steelSectionsPhysicalMember.localFrame.rollDeg+=10;assert.equal((await restoreWorkbenchRichUxml(round(d))).state,'STALE_GEOMETRY');});

test('historical result tamper flags integrity, never blocks exact source inputs or restores result as current',async()=>{const doc=(await buildWorkbenchRichUxml(native.model,[],bound(native),{studies:native.studies})).document;h(doc).run.independentStudies['rc-validation-witness'].receipt.response.regions.held_only.combined_rc.max_individual_PM_ratio=0;const r=await restoreWorkbenchRichUxml(round(doc));assert.equal(r.state,'EXACT_INPUT_RESTORED');assert.equal(r.historicalIntegrity.state,'HISTORICAL_METADATA_INCONSISTENT');assert.ok(r.historicalIntegrity.issues.some(x=>x.includes('rc-validation-witness')));assert.ok(!Object.hasOwn(r,'result'));equal(r.model,native.model);});

test('typed consumer historical MTO/loss accepted only in v2.1; native analysis header never restores current input',async()=>{const source=parseStructuralXml(fs.readFileSync(new URL('../data/examples/UXML_structural_detail_v21.uxml',import.meta.url),'utf8'));source.MtoSnapshot={grossSteelKg:877.908,rolledSteelKg:784.305,plateSteelKg:93.603,structuralBolts:40,declaredLinearWeldM:2.88};source.LossContract=[{kind:'DRAWING_QUALIFICATION',severity:'WARNING',message:'historical only'}];const d=round(source);equal(d.MtoSnapshot,source.MtoSnapshot);assert.ok(inspectStructuralDocument(d).issues.some(x=>x.code==='HISTORICAL_CONSUMER_MTO'));const v1=await v21ToV1Rich(d);const restored=await restoreUneditedV21(v1);equal(restored.document.MtoSnapshot,source.MtoSnapshot);equal(restored.document.LossContract,source.LossContract);
  d.Header.steelSectionsAnalysisExchange=h((await buildWorkbenchRichUxml(native.model)).document);assert.equal((await restoreWorkbenchRichUxml(d)).state,'NATIVE_DRAWING_REQUIRES_RECONCILIATION');const compat=await v21ToV1Rich(d);assert.equal((await restoreWorkbenchRichUxml(compat)).state,'NOT_PRESENT');
  for(const x of [{...source.MtoSnapshot,unknown:1},{...source.MtoSnapshot,structuralBolts:2.5},{...source.MtoSnapshot,grossSteelKg:-1}])assert.throws(()=>writeStructuralXml({...source,MtoSnapshot:x}),/historical MtoSnapshot/);
  assert.throws(()=>parseStructuralXml(writeStructuralXml(source).replace('</UXML>','<MtoSnapshot data=\'{}\'/></UXML>')),/duplicate section/);
});
