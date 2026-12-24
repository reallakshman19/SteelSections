import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {inspectRawWorkbench,assertRawWorkbench,previewRawRepair,applyRawRepair} from '../web/workbench-raw-contract.mjs';
import {matchingWorkbenchResult,createWorkbenchReportHTML,buildWorkbenchSchedules} from '../web/workbench-report-schedule.mjs';
import {inspectWorkbenchHealth} from '../web/workbench-health.mjs';
const base=()=>JSON.parse(readFileSync(new URL('./fixtures/pipe-reactions/reviewed-wall-model.json',import.meta.url)));
test('F02 raw model findings, native-compatible critical paths and no implicit repair',()=>{
 const valid=base();assert.deepEqual(inspectRawWorkbench(valid),[]);
 for(const [mutate,path] of [
  [m=>delete m.supports[0].restraint_6dof,'$/supports/0/restraint_6dof'],
  [m=>m.supports[0].restraint_6dof=null,'$/supports/0/restraint_6dof'],
  [m=>delete m.grade,'$/grade'],[m=>delete m.code_basis,'$/code_basis'],
  [m=>delete m.units,'$/units'],[m=>delete m.axes,'$/axes'],
  [m=>m.interface_loads[0].actions_by_case.PCD_1c45cdcd_SUS.FY=true,'$/interface_loads/0/actions_by_case/PCD_1c45cdcd_SUS/FY'],
  [m=>m.interface_loads[0].actions_by_case.PCD_1c45cdcd_SUS.FY='-8','$/interface_loads/0/actions_by_case/PCD_1c45cdcd_SUS/FY'],
  [m=>delete m.interface_loads[0].action_reference,'$/interface_loads/0/action_reference'],
  [m=>m.load_combinations.ULS.ULS_PCD_1c45cdcd_SUS.PCD_1c45cdcd_SUS=true,'$/load_combinations/ULS/ULS_PCD_1c45cdcd_SUS/PCD_1c45cdcd_SUS'],
 ]){const raw=structuredClone(valid);mutate(raw);const before=structuredClone(raw);assert.ok(inspectRawWorkbench(raw).some(x=>x.path===path));assert.throws(()=>assertRawWorkbench(raw),/Raw workbench input HOLD/);assert.deepEqual(raw,before);}
});
test('legacy repair requires reviewed proposed values, change diff, approval and reason',()=>{
 const valid=base(),old=structuredClone(valid);delete old.supports[0].restraint_6dof;delete old.grade;
 const pending=structuredClone(old);pending.grade=valid.grade;
 assert.throws(()=>previewRawRepair(old,pending),/restraint_6dof/);
 const changes=previewRawRepair(old,valid);assert.equal(changes.length,2);
 assert.ok(changes.every(c=>c.before.missing===true));
 assert.throws(()=>applyRawRepair(old,valid,{confirmed:false,reason:'test'}),/reason/);
 const applied=applyRawRepair(old,valid,{confirmed:true,reason:'Reviewed fixture restraint and grade'});
 assert.deepEqual(inspectRawWorkbench(applied),[]);assert.deepEqual(applied.metadata.raw_input_repairs[0].changes,changes);
 assert.equal(old.grade,undefined);
 assert.ok(inspectWorkbenchHealth(old).issues.some(i=>i.code==='RAW_INPUT_HOLD'));
 const bound={model:old,payload:{result:{overall_status:'REVIEW'},input_sha256:'synthetic'}};
 assert.equal(matchingWorkbenchResult(old,bound),null);
 assert.match(createWorkbenchReportHTML(old,buildWorkbenchSchedules(old),bound,null),/Raw input HOLD/);
});
