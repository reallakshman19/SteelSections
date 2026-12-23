import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {test} from 'node:test';
import {readGenericSupportShapes,generateGenericSupportShape,validateGenericSupportShapes,GENERIC_SUPPORT_R01_SHA256,GENERIC_SUPPORT_SHA256} from '../web/generic-support-shapes.mjs';
import {generateParametricShape,planParametricStudy,applyParametricCandidate} from '../web/workbench-parametric-study.mjs';
import {parseSectionCatalogue} from '../web/db-catalog.mjs';
const bytes=rev=>readFileSync(new URL('../data/generic_support_shapes_'+rev.toLowerCase()+'.json',import.meta.url));
const legacy=await readGenericSupportShapes(async()=>new Response(bytes('R01')),'R01');
const cat=await readGenericSupportShapes(async u=>{assert.ok(u.pathname.endsWith('generic_support_shapes_r02.json'));return new Response(bytes('R02'));});
const sectionRows=parseSectionCatalogue(readFileSync(new URL('../data/bs_sections_catalog.csv',import.meta.url),'utf8'));
const roleNames={post:'UC 152x152x30',beam:'UB 203x133x25',brace:'EA 75x75x8'};
const setup=(shapeId,extra={})=>{
 const s=cat.shapes.find(x=>x.id===shapeId);
 const defaults={H_mm:700,L_mm:1300,O_mm:200,S_mm:400};
 return {shapeId,params:Object.fromEntries(s.parameters.map(p=>[p.id,defaults[p.id]])),sections:Object.fromEntries(s.sectionRoles.map(r=>[r.id,roleNames[r.id]])),sectionRows,restraint:'fixed',...(s.explicitBraceEnds?{braceEndIntent:'rigid'}:{}),...extra};
};
const gen=(id,opts)=>generateGenericSupportShape(cat,setup(id,opts));
const shapes=['OVERHEAD_T','FLOOR_CHAIR','OVERHEAD_CHAIR','TWO_HOST_SPAN','BRACED_WALL_ARM','DOUBLE_BRACED_WALL_ARM'];
test('R02 preserves every R01 shape and reference byte-semantically; strict digest, legacy recipe migration',async()=>{
 for(const s of legacy.shapes)assert.deepEqual(cat.shapes.find(q=>q.id===s.id),s);
 for(const r of legacy.references)assert.deepEqual(cat.references.find(q=>q.id===r.id),r);
 await assert.rejects(readGenericSupportShapes(async()=>new Response(bytes('R01'))),/does not match R02/);
 const old=generateParametricShape(legacy,setup('FLOOR_L'));
 assert.equal(old.model.metadata.parametric_recipes[0].catalogueSha256,GENERIC_SUPPORT_R01_SHA256);
 const study=planParametricStudy(cat,old.model,{recipeId:old.recipeId,variants:[{id:'new',H_mm:800}],sectionRows,revision:1});
 assert.equal(study.rows[0].error,null);
 const next=applyParametricCandidate(study,{candidateId:'new',model:old.model,revision:1});
 assert.equal(next.metadata.parametric_recipes[0].catalogueSha256,GENERIC_SUPPORT_SHA256);
 assert.equal(next.metadata.parametric_recipes[0].sourceRef,'GENERIC-R01');
 assert.deepEqual(next.members.map(q=>q.id),old.model.members.map(q=>q.id));
});
test('six new profiles have explicit exact shape, hosts and no hidden load/capacity data',()=>{
 const expected={
  OVERHEAD_T:[[[0,0,0],[0,-.7,0],[-.65,-.7,0],[.65,-.7,0]],3,1],
  FLOOR_CHAIR:[[[0,0,0],[0,.7,0],[1.3,.7,0]],2,2],
  OVERHEAD_CHAIR:[[[0,0,0],[0,-.7,0],[1.3,-.7,0]],2,2],
  TWO_HOST_SPAN:[[[0,0,0],[1.3,0,0]],1,2],
  BRACED_WALL_ARM:[[[0,0,0],[1.3,0,0],[1.5,0,0],[0,-.7,0]],3,2],
  DOUBLE_BRACED_WALL_ARM:[[[0,0,-.2],[1.3,0,-.2],[1.5,0,-.2],[0,-.7,-.2],[0,0,.2],[1.3,0,.2],[1.5,0,.2],[0,-.7,.2]],6,4],
 };
 for(const id of shapes){
  const {model}=gen(id);const [coords,mc,sc]=expected[id];
  assert.deepEqual(model.joint_ports.map(p=>p.xyz_m),coords);
  assert.equal(model.members.length,mc);assert.equal(model.supports.length,sc);
  assert.ok(model.supports.every(s=>s.restraint_6dof.every(Boolean)&&!Object.keys(s.baseplate).length));
  assert.ok(model.members.every(m=>m.provenance.catalogue_sha256===GENERIC_SUPPORT_SHA256&&m.provenance.section_identity.reference));
  assert.deepEqual(model.interface_loads,[]);assert.deepEqual(model.design_opts,{});
 }
 const b=gen('DOUBLE_BRACED_WALL_ARM',{direction:'Z-',originMm:[1000,2000,3000]}).model;
 assert.deepEqual(b.joint_ports.map(p=>p.xyz_m),[[.8,2,3],[.8,2,1.7],[.8,2,1.5],[.8,1.3,3],[1.2,2,3],[1.2,2,1.7],[1.2,2,1.5],[1.2,1.3,3]]);
 assert.equal(new Set(b.members.map(m=>m.physical_span_id)).size,4);
 assert.ok(b.members.every(m=>Math.sign(m.xi_m-1)===Math.sign(m.xj_m-1)),'independent arms must not secretly tie');
 assert.equal(gen('DOUBLE_BRACED_WALL_ARM',{restraint:'geometry-only'}).model.supports.length,0);
});
test('brace intent is explicit, rigid or actual bending release; invalid dimensions and overlapping hosts fail',()=>{
 for(const shapeId of ['BRACED_WALL_ARM','DOUBLE_BRACED_WALL_ARM']){
  assert.throws(()=>gen(shapeId,{braceEndIntent:undefined}),/explicit brace/);
  assert.throws(()=>gen(shapeId,{braceEndIntent:'implicit'}),/explicit brace/);
  for(const intent of ['rigid','bending-pinned']){
   const {model}=gen(shapeId,{braceEndIntent:intent});
   const brace=model.members.filter(m=>m.role==='brace');
   assert.ok(brace.every(m=>!m.pinned&&m.provenance.brace_end_intent===intent));
   assert.ok(brace.every(m=>m.releases_i[4]=== (intent==='bending-pinned')&&m.releases_j[5]=== (intent==='bending-pinned')));
   assert.ok(brace.every(m=>m.releases_i.slice(0,4).every(x=>!x)));
  }
 }
 assert.throws(()=>gen('DOUBLE_BRACED_WALL_ARM',{params:{H_mm:700,L_mm:1300,O_mm:200,S_mm:0}}),/Arm centreline separation/);
 const invalid=structuredClone(cat);invalid.shapes.find(x=>x.id==='DOUBLE_BRACED_WALL_ARM').hosts=invalid.shapes.find(x=>x.id==='DOUBLE_BRACED_WALL_ARM').hosts.slice(0,2);
 assert.throws(()=>validateGenericSupportShapes(invalid),/component must have a declared host/);
 const corrupt=structuredClone(cat);delete corrupt.shapes.find(x=>x.id==='DOUBLE_BRACED_WALL_ARM').componentMode;
 assert.throws(()=>validateGenericSupportShapes(corrupt),/connected analytical graph/);
});
test('double independent S and O changes preserve identities, explicit brace intent and section bindings',()=>{
 const built=generateParametricShape(cat,setup('DOUBLE_BRACED_WALL_ARM',{braceEndIntent:'bending-pinned'}));
 const study=planParametricStudy(cat,built.model,{recipeId:built.recipeId,variants:[{id:'expand',S_mm:600,O_mm:300}],sectionRows,revision:1});
 assert.equal(study.rows[0].error,null);
 const next=applyParametricCandidate(study,{candidateId:'expand',model:built.model,revision:1});
 assert.deepEqual(next.members.map(x=>x.id),built.model.members.map(x=>x.id));
 assert.equal(next.metadata.parametric_recipes[0].params.S_mm,600);
 assert.ok(next.members.filter(x=>x.role==='brace').every(x=>x.releases_i[4]&&x.releases_j[5]));
 assert.deepEqual(next.joint_ports.map(x=>x.xyz_m[2]),[-.3,-.3,-.3,-.3,.3,.3,.3,.3]);
});
test('all six R02 profiles enter actual Python contract',()=>{
 const states=shapes.map(id=>gen(id).model);
 const p=spawnSync(process.env.PYTHON||'python',['-c',`
import json,sys
from core.workbench_schema import ProjectModel,validate_solve_ready
from core.workbench_validation import validate_contract
for raw in json.load(sys.stdin):
 m=ProjectModel.from_dict(raw)
 assert validate_contract(m)==[],validate_contract(m)
 assert all(x.section in validate_solve_ready(m)['sections'] for x in m.members)
`],{input:JSON.stringify(states),encoding:'utf8'});
 assert.equal(p.status,0,p.stdout+p.stderr);
});
