import assert from 'node:assert/strict';
import {test} from 'node:test';
import {actualActionCases,stageSeparateCaseFactors} from '../web/workbench-combination-register.mjs';
const model={interface_loads:[{actions_by_case:{station_1:{FY:-4},OPE:{FY:0}}},{actions_by_case:{station_1:{FY:2},station_2:{FY:-9}}}]};
const opts={model,cases:actualActionCases(model),ulsFactor:'1',slsFactor:'0.8'};
test('actual case enumeration retains explicit zero and deduplicates; separate editable groups stage without changing model',()=>{
 const before=JSON.stringify(model),rows=stageSeparateCaseFactors(opts);assert.equal(rows.length,6);assert.deepEqual(rows[0],{group:'ULS',name:'ULS_OPE',caseName:'OPE',factor:1});assert.deepEqual(rows.at(-1),{group:'SLS',name:'SLS_station_2',caseName:'station_2',factor:.8});assert.equal(JSON.stringify(model),before);
});
test('factors explicit, selected cases only, no implicit defaults or unknown cases',()=>{
 assert.equal(stageSeparateCaseFactors({...opts,cases:['OPE'],slsFactor:''}).length,1);
 for(const params of [{ulsFactor:'',slsFactor:''},{ulsFactor:0},{ulsFactor:'Infinity'},{ulsFactor:'0x1'},{ulsFactor:true},{cases:['D']},{cases:[]},{cases:['OPE','OPE']}])assert.throws(()=>stageSeparateCaseFactors({...opts,...params}));
});
test('staging idempotent with identical rows, conflict atomic and no overriding user-authored rows',()=>{
 const rows=stageSeparateCaseFactors(opts);assert.deepEqual(stageSeparateCaseFactors({...opts,existingRows:rows}),[]);const conflict=[{...rows[0],factor:2}];assert.throws(()=>stageSeparateCaseFactors({...opts,existingRows:conflict}),/already exists/);assert.equal(conflict[0].factor,2);
});
