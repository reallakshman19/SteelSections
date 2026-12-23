import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {readGenericSupportShapes} from '../web/generic-support-shapes.mjs';
import {parseSectionCatalogue} from '../web/db-catalog.mjs';
import {generateParametricShape,listParametricRecipes,planParametricStudy,applyParametricCandidate} from '../web/workbench-parametric-study.mjs';
const cat=await readGenericSupportShapes(async()=>new Response(readFileSync(new URL('../data/generic_support_shapes_r01.json',import.meta.url))),"R01");
const sectionRows=parseSectionCatalogue(readFileSync(new URL('../data/bs_sections_catalog.csv',import.meta.url),'utf8'));
const shape=(o={})=>generateParametricShape(cat,{shapeId:'FLOOR_L',params:{H_mm:2400,L_mm:3000},sections:{post:'UC 203x203x46',beam:'UB 254x146x31'},sectionRows,originMm:[9000,2000,4000],direction:'Z-',restraint:'fixed',...o});
function loaded(){
 const a=shape(), id=a.memberIds[1];
 a.model.interface_loads.push(...[['i',.2],['j',.8],['p',.5]].map(([k,t])=>({id:k,label:k,target_type:'member',target_id:id,
  xyz_m:[9,4.4,4-3*t],station_ratio:t,actions_by_case:{T:{FY:-12},H:{MY:1}},eccentricity_xyz_m:[0,.02,0],action_reference:'interface'})));
 a.model.interface_loads.push({id:'port',target_type:'port',target_id:a.portIds[0],xyz_m:[9,2,4],actions_by_case:{D:{FY:-1}}});
 return a;
}
const docs={'i':'member-i','j':'member-j','p':'fraction',port:'follow-port'};
const plan=(m,id,variants,policies=docs)=>planParametricStudy(cat,m,{recipeId:id,variants,sectionRows,loadDatumById:policies,revision:7});
test('H/L at nonzero origin signed Z; independent .6m i/j and half-span loads retain signed fields and IDs',()=>{
 const {model,recipeId}=loaded(), before=structuredClone(model);
 const s=plan(model,recipeId,[{id:'expanded',H_mm:3000,L_mm:4000}]); const r=s.rows[0];
 assert.equal(r.error,null);
 const xs=r.model.interface_loads.map(x=>x.xyz_m.map(v=>Number(v.toFixed(8))));
 assert.deepEqual(xs,[[9,5,3.4],[9,5,.6],[9,5,2],[9,2,4]]);
 assert.deepEqual(r.model.members.map(m=>m.id),model.members.map(m=>m.id));
 assert.deepEqual(r.model.members.map(m=>m.physical_span_id),model.members.map(m=>m.physical_span_id));
 assert.deepEqual(r.model.interface_loads.map(l=>l.actions_by_case),model.interface_loads.map(l=>l.actions_by_case));
 assert.deepEqual(model,before);
 r.model.interface_loads.length=0;
 const next=applyParametricCandidate(s,{candidateId:'expanded',model,revision:7});
 assert.equal(next.interface_loads.length,4);
 assert.equal(listParametricRecipes(JSON.parse(JSON.stringify(next)))[0].params.H_mm,3000);
 assert.throws(()=>applyParametricCandidate(s,{candidateId:'expanded',model,revision:7}),/already applied/);
});
test('holds unsupported inputs, missing datum, invalid dimensions and shortening without clamp',()=>{
 const {model,recipeId}=loaded();
 const p=plan(model,recipeId,[{id:'short',L_mm:500},{id:'units',L_mm:'5000'},{id:'bad',O_mm:80},{id:'good',L_mm:3500}]);
 assert.match(p.rows[0].error,/outside/);
 assert.match(p.rows[1].error,/between/);
 assert.match(p.rows[2].error,/not supported/);
 assert.equal(p.rows[3].error,null);
 assert.match(plan(model,recipeId,[{id:'missing',L_mm:3500}],{}).rows[0].error,/datum/);
 assert.throws(()=>applyParametricCandidate(p,{candidateId:'good',model,revision:8}),/stale/);
 model.project_id='edited-in-place';
 assert.throws(()=>applyParametricCandidate(p,{candidateId:'good',model,revision:7}),/stale/);
});
test('holds detached/edited generated member and cross-recipe attachments',()=>{
 const {model,recipeId}=shape();
 model.members[0].rotation_deg=5;
 assert.throws(()=>plan(model,recipeId,[{id:'x',H_mm:2900}],{}),/drift/);
 const a=shape();
 a.model.members.push({...a.model.members[0],id:'foreign member'});
 assert.throws(()=>plan(a.model,a.recipeId,[{id:'x',H_mm:2900}],{}),/attachment/);
});
test('all nine repository shape maps regenerate through trusted generator; O only when present',()=>{
 for(const raw of cat.shapes){
  const names={post:'UC 203x203x46',beam:'UB 254x146x31',brace:'EA 75x75x8'};
  const mid=Object.fromEntries(raw.parameters.map(p=>[p.id,(p.min+p.max)/2]));
  const scope=raw.parameters.some(p=>p.id==='O_mm')?'O_mm':raw.parameters[0].id;
  const a=shape({shapeId:raw.id,params:mid,sections:Object.fromEntries(raw.sectionRoles.map(r=>[r.id,names[r.id]]))});
  const p=plan(a.model,a.recipeId,[{id:'x',[scope]:mid[scope]*1.05}],{});
  assert.equal(p.rows[0].error,null,raw.id+': '+p.rows[0].error);
  assert.deepEqual(p.rows[0].model.members.map(m=>m.id),a.memberIds);
 }
});
test('role-specific section variant changes only named role and retains other member source and load identity',()=>{
 const {model,recipeId}=loaded();
 const r=plan(model,recipeId,[{id:'section',sections:{beam:'UB 203x133x25'}},
  {id:'outside-role',sections:{brace:'EA 75x75x8'}},{id:'unknown',sections:{beam:'UNKNOWN'}}]).rows;
 assert.equal(r[0].error,null);
 assert.deepEqual(r[0].model.members.map(x=>x.section),['UC 203x203x46','UB 203x133x25']);
 assert.deepEqual(r[0].model.members[0].provenance.section_identity,model.members[0].provenance.section_identity);
 assert.equal(r[0].model.members[1].provenance.section_identity.name,'UB 203x133x25');
 assert.deepEqual(r[0].model.interface_loads.map(x=>x.id),model.interface_loads.map(x=>x.id));
 assert.match(r[1].error,/active recipe role/);
 assert.match(r[2].error,/unavailable/);
});
test('current baseline is a solveable comparison row, not applicable, and Workbench JSON reopen preserves identity',async()=>{
 const {createWorkbenchStore}=await import('../web/workbench-store.mjs');
 const x=loaded(), store=createWorkbenchStore(JSON.parse(JSON.stringify(x.model))), model=store.getModel();
 const p=plan(model,x.recipeId,[{id:'baseline'},{id:'variant',H_mm:3000,L_mm:4000}]);
 assert.equal(p.rows[0].baseline,true);assert.deepEqual(p.rows[0].model,model);
 assert.ok(Math.abs(p.rows[0].steelMassKg-(2.4*46.1+3*31.1))<1e-10);
 assert.throws(()=>applyParametricCandidate(p,{candidateId:'baseline',model,revision:7}),/valid planned/);
 assert.equal(p.rows[1].baseline,false);
});
test('owned physical stub and joint-check geometry hold, and published binding follows actual selected role',async()=>{
 const a=shape();a.model.metadata.physical_stubs={userStub:{host_id:a.memberIds[0]}};
 assert.throws(()=>plan(a.model,a.recipeId,[{id:'x',H_mm:3000}],{}),/physical stub/);
 delete a.model.metadata.physical_stubs;
 a.model.design_opts={...a.model.design_opts,joint_connection_checks:[{member_id:a.memberIds[0]}]};
 assert.throws(()=>plan(a.model,a.recipeId,[{id:'x',H_mm:3000}],{}),/joint assessment/);
});
test('versioned published binding follows exact selected role, then clears on reverting to a locked role',async()=>{
 const {validatePublishedSupplement}=await import('../web/published-supplement.mjs');
 const raw=JSON.parse(readFileSync(new URL('../data/published_supplement_r01.json',import.meta.url),'utf8'));
 const pub=validatePublishedSupplement(raw,sectionRows)[0], rows=[...sectionRows,pub], a=shape();
 const perform=(model,name)=>planParametricStudy(cat,model,{recipeId:a.recipeId,revision:1,sectionRows:rows,variants:[{id:'change',sections:{beam:name}}]});
 const p=perform(a.model,pub.name);
 assert.equal(p.rows[0].error,null);
 const added=applyParametricCandidate(p,{candidateId:'change',model:a.model,revision:1});
 assert.deepEqual(added.metadata.published_section_bindings,{[pub.name]:pub.supplement_sha256});
 const reverted=perform(added,'UB 254x146x31').rows[0];
 assert.equal(reverted.error,null);
 assert.equal(reverted.model.metadata.published_section_bindings,undefined);
});

test('constant overhang endpoint stays at candidate endpoint after translation roundoff, physical shorten still held',()=>{
 const a=shape({shapeId:'OVERHUNG_GOALPOST',params:{H_mm:500,L_mm:100,O_mm:175},originMm:[175,0,0],direction:'X+'});
 const member=a.model.members.find(m=>m.id.endsWith('-far_overhang'));
 assert.ok(member);a.model.interface_loads.push({id:'TIP',label:'TIP',target_type:'member',target_id:member.id,xyz_m:[member.xj_m,member.yj_m,member.zj_m],station_ratio:1,actions_by_case:{D:{FY:-1}}});
 const p=plan(a.model,a.recipeId,[{id:'translated',L_mm:475},{id:'short',L_mm:475,O_mm:174.999}],{TIP:'member-i'});
 assert.equal(p.rows[0].error,null);const r=p.rows[0].model,m=r.members.find(x=>x.id===member.id);assert.equal(r.interface_loads[0].station_ratio,1);assert.deepEqual(r.interface_loads[0].xyz_m,[m.xj_m,m.yj_m,m.zj_m]);assert.match(p.rows[1].error,/outside/);
});
