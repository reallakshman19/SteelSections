import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {buildWorkbenchSchedules,createWorkbenchReportHTML,matchingWorkbenchResult} from '../web/workbench-report-schedule.mjs';
import {resultReviewRows,resolveFullResultEnvelope,workbenchResultBody,resultOverlayModes} from '../web/workbench-results-explorer.mjs';
import {parseSectionCatalogue} from '../web/db-catalog.mjs';
const base=()=>JSON.parse(readFileSync(new URL('./fixtures/pipe-reactions/reviewed-wall-model.json',import.meta.url)));
const db=parseSectionCatalogue(readFileSync(new URL('../data/bs_sections_catalog.csv',import.meta.url),'utf8'));
test('F03 exact modeled wall support is inventoried when solver component is unassessed',()=>{
 const m=base(),r={steel_design:{status:'REVIEW',members:{[m.members[0].id]:{Status:'REVIEW','Gov. UR':.18}}},component_design:{status:'NOT_EVALUATED'}};
 const row=resultReviewRows(m,r).find(x=>x.id===m.supports[0].id);
 assert.equal(row.status,'NOT_EVALUATED');assert.equal(row.scope,'Support / host');assert.match(row.warning,/No baseplate or foundation inferred/);
});
test('F05 duplicate port in either order and duplicate member IDs in distinct spans withhold ambiguous MTO',()=>{
 for(const order of ['first','last']){const m=base(),p={...m.joint_ports[0],xyz_m:[99,0,0]};if(order==='first')m.joint_ports.unshift(p);else m.joint_ports.push(p);const s=buildWorkbenchSchedules(m,db);assert.equal(s.totals.verifiedSpans,0);assert.equal(s.totals.knownMass,0);assert.equal(s.totals.completeMass,false);assert.match(s.totals.topologyHold,/Duplicate/);assert.match(s.members[0].geometry,/Duplicate port ID/);}
 const m=base();m.members.push({...m.members[0],physical_span_id:'Other'});const s=buildWorkbenchSchedules(m,db);assert.equal(s.totals.verifiedSpans,0);assert.equal(s.totals.knownMass,0);
});
test('F04 report contains entire governing and exception inventories at 301, 600 and 1000 rows, hard failure first',()=>{
 for(const n of [301,600,1000]){
  const m=base();m.interface_loads=[];delete m.metadata.pipe_reaction_imports;m.load_combinations=null;
  m.members=Array.from({length:n},(_,i)=>({...m.members[0],id:'M-'+i,physical_span_id:'M-'+i}));
  const steel=Object.fromEntries(m.members.map((x,i)=>[x.id,{Status:i===n-1?'FAIL':'REVIEW','Gov. UR':i===n-1?null:0.3,'Gov. Combo':'U',...(i===n-1?{resistance_limit:{reason:'No residual capacity'}}:{})}]));
  const payload={input_sha256:'fixture',hashes:{canonical_sha256:'fixture'},result:{analysis_status:'FAIL',steel_design:{status:'FAIL',members:steel},component_design:{status:'NOT_EVALUATED'}}};
  const rows=resultReviewRows(m,payload.result);assert.equal(rows[0].id,'M-'+(n-1));assert.equal(rows[0].ur,null);
  const html=createWorkbenchReportHTML(m,buildWorkbenchSchedules(m,db),{model:m,payload},null);
  const block=html.split('<h3>Member screening: governing checks reported by solver</h3>')[1].split('<h3>Exhausted bending')[0];
  assert.ok(block.includes('M-'+(n-1)));assert.ok(block.includes('No residual capacity'));assert.ok(!block.includes('First 300'));assert.equal((block.match(/<tr>/g)||[]).length,n+1);
 }
});
test('streamed export hydrates complete result only after verifying blob SHA and input identity',async()=>{
 const payload={input_sha256:'fixture',hashes:{canonical_sha256:'fixture'},result:{steel_design:{members:{last:{Status:'FAIL'}}}}};
 const body=JSON.stringify(payload),blob=new Blob([body],{type:'application/json'}),raw={input_sha256:'fixture',hashes:payload.hashes,result:{steel_design:{member_count:1}},resultExport:{blob,bytes:blob.size,sha256:createHash('sha256').update(body).digest('hex')}};
 assert.equal(workbenchResultBody(raw),raw.result);
 const full=await resolveFullResultEnvelope(raw);assert.deepEqual(full,payload);
 assert.equal(workbenchResultBody(raw),full.result);assert.deepEqual(resultOverlayModes(workbenchResultBody(raw)),resultOverlayModes(payload.result));
 const bad={...raw,resultExport:{...raw.resultExport,sha256:'f'.repeat(64)}};await assert.rejects(resolveFullResultEnvelope(bad),/SHA-256/);
 const mismatch={...raw,input_sha256:'other'};await assert.rejects(resolveFullResultEnvelope(mismatch),/exact solved input/);
});
