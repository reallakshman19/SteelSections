import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {readGenericSupportShapes} from '../web/generic-support-shapes.mjs';
import {createEmptyWorkbench,createWorkbenchStore} from '../web/workbench-store.mjs';
import {parseSectionCatalogue} from '../web/db-catalog.mjs';
import {BULK_LOAD_COLUMNS,parseBulkLoadRegister} from '../web/workbench-bulk-load-register.mjs';
import {BUILD_PRESET_SCHEMA,loadBuildPresets,saveBuildPreset,validateBuildPreset,planBuildCalculation,serializeBuildRows} from '../web/workbench-build-calculate.mjs';
const cat=await readGenericSupportShapes(async()=>new Response(readFileSync(new URL('../data/generic_support_shapes_r02.json',import.meta.url))));
const sectionRows=parseSectionCatalogue(readFileSync(new URL('../data/bs_sections_catalog.csv',import.meta.url),'utf8'));
const model=createEmptyWorkbench();
const preset={schema:BUILD_PRESET_SCHEMA,name:'Explicit comparison',grade:'S275',code_basis:'BS5950_BS8110_LEGACY',method:'linear',analysis:{elastic_modulus_mpa:200000,poisson_ratio:.3,gravity_m_s2:9.81,cantilever_deflection_ratio:150,portal_deflection_ratio:200},include_self_weight:false,uls_factor:1,sls_factor:1};
const shapeOptions={shapeId:'OVERHEAD_T',params:{H_mm:800,L_mm:1800},sections:{post:'UB 203x133x25',beam:'UB 203x133x25'},originMm:[2000,3000,0],direction:'X+',restraint:'fixed',sectionRows};
const row=(member,id,station,caseName,fy,fx='')=>[member,id,id,'i',station,'shoe','target',0,0,0,caseName,fx,fy,'','','',''].join('\t');
const header=BULK_LOAD_COLUMNS.join('\t')+'\n';
const good=header+[row('left_arm','L1',500,'D',-4),row('right_arm','L2',300,'T',0,2),row('right_arm','L2',300,'W',-1)].join('\n');
const plan=(extra={})=>planBuildCalculation({model,catalogue:cat,shapeOptions,registerText:good,preset,...extra});
test('one-card exact stable member aliases, signed zero, separate explicit cases and single undo',()=>{
 const before=structuredClone(model),p=plan();assert.equal(p.ready,true);assert.deepEqual(model,before);
 assert.equal(p.model.members.length,3);assert.equal(p.model.supports.length,1);assert.equal(p.model.interface_loads.length,2);
 assert.deepEqual(p.model.interface_loads[0].xyz_m,[1.6,2.2,0]);assert.equal(p.model.interface_loads[1].actions_by_case.T.FY,0);
 assert.deepEqual(p.model.load_combinations,{ULS:{ULS_D:{D:1},ULS_T:{T:1},ULS_W:{W:1}},SLS:{SLS_D:{D:1},SLS_T:{T:1},SLS_W:{W:1}}});
 assert.equal(p.model.analysis.elastic_modulus_mpa,200000);assert.equal(p.model.metadata.include_self_weight,false);
 assert.equal(p.model.metadata.parametric_recipes[0].loadDatumById.L1,'member-i');
 const store=createWorkbenchStore(model);store.applyCanonicalEdit(p.model,'build_calculate_support');assert.equal(store.getModel().members.length,3);store.undo();assert.equal(store.getModel().members.length,0);assert.equal(store.getModel().interface_loads.length,0);
});
test('invalid or conflicting row blocks whole candidate; no partial named load, no source substitution',()=>{
 for(const bad of [header+row('beam','L1',100,'T',-1),good+'\n'+row('right_arm','L2',300,'T',-5,2),good+'\n'+row('left_arm','L3',100000,'D',-1)]){
  const p=plan({registerText:bad});assert.equal(p.ready,false);assert.ok(p.errors.length);assert.equal(p.model,undefined);assert.equal(model.members.length,0);
 }
 const existing=plan().model;assert.throws(()=>plan({model:existing}),/blank support/);
 assert.throws(()=>plan({preset:{...preset,uls_factor:''}}),/explicit/);
 assert.throws(()=>plan({registerText:''}),/Paste actual/);
});
test('self-weight-only basis requires explicit confirmation and separate real D check',()=>{
 assert.throws(()=>plan({registerText:'',preset:{...preset,include_self_weight:true}}),/explicitly choose/);
 const only=plan({registerText:'',preset:{...preset,include_self_weight:true},allowSelfWeightOnly:true});
 assert.equal(only.ready,true);assert.deepEqual(only.cases,['D']);
 assert.deepEqual(only.model.load_combinations,{ULS:{ULS_D:{D:1}},SLS:{SLS_D:{D:1}}});
});
test('preset validation, explicit replace, storage and no hidden factors',()=>{
 const mem=new Map(),store={getItem:k=>mem.get(k)??null,setItem:(k,v)=>mem.set(k,v)};
 assert.deepEqual(loadBuildPresets(store),[]);
 assert.equal(saveBuildPreset(store,preset).length,1);assert.throws(()=>saveBuildPreset(store,{...preset,grade:'S355'}),/exists/);
 saveBuildPreset(store,{...preset,grade:'S355'},{replace:true});assert.equal(loadBuildPresets(store)[0].grade,'S355');
 assert.throws(()=>validateBuildPreset({...preset,include_self_weight:null}),/explicit/);
 assert.throws(()=>validateBuildPreset({...preset,uls_factor:0}),/nonzero/);
 assert.throws(()=>validateBuildPreset({...preset,analysis:{...preset.analysis,elastic_modulus_mpa:' '}}),/explicit/);
});
test('editing one row cannot silently pad another short malformed source record',()=>{
 const raw=header+row('left_arm','L1',500,'D',-4)+'\nleft_arm\tL2\tL2';
 const rows=parseBulkLoadRegister(raw).rows;assert.ok(rows[1].shapeError);
 rows[0].values.FY='-5';
 const again=parseBulkLoadRegister(serializeBuildRows(rows)).rows;assert.ok(again[1].shapeError);assert.equal(again[0].values.FY,'-5');
});
