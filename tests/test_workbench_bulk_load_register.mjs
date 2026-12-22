import assert from 'node:assert/strict';
import {test} from 'node:test';
import {BULK_LOAD_COLUMNS as HEAD,BULK_LOAD_TEMPLATE,parseBulkLoadRegister,validateBulkLoadRegister,applyBulkLoadRegister}
  from '../web/workbench-bulk-load-register.mjs';
import {editMemberLoad,memberLoadDraft} from '../web/workbench-load-editor.mjs';
const m={id:'BEAM-1',xi_m:9,yi_m:3,zi_m:-1,xj_m:11,yj_m:3,zj_m:-1};
const model={schema:'steel-sections/workbench-v2',members:[m],load_combinations:{ULS:{ULS1:{T:1.5}},SLS:{SLS1:{T:1}}},
  interface_loads:[{id:'existing',target_type:'port',target_id:'joint',actions_by_case:{T:{FY:-1}}}]};
const data=(over={})=>({member_id:m.id,load_id:'P-A',load_name:'Pipe A, "process"',from_end:'i',station_mm:'500',
  interface_kind:'shoe',action_reference:'interface',ecc_x_mm:'0',ecc_y_mm:'40',ecc_z_mm:'-20',
  case:'T',FX:'3',FY:'-14',FZ:'-2',MX:'1',MY:'-4',MZ:'0',...over});
const row=(over={},line=2)=>({line,values:data(over)});
const csv=v=>String(v).includes('"')||String(v).includes(',')?'"'+String(v).replaceAll('"','""')+'"':v;

test('Excel TSV, BOM, reordered headers and quoted CSV round-trip exact columns and IDs',()=>{
  const template=parseBulkLoadRegister(BULK_LOAD_TEMPLATE);
  assert.equal(template.delimiter,'\t'); assert.equal(template.rows.length,2);
  assert.equal(template.rows[0].values.station_mm,'500');
  assert.equal(template.rows[1].values.station_mm,'1560');
  assert.equal(template.rows[0].values.FX,'');
  const h=[...HEAD].reverse();
  const text='\uFEFF'+h.join(',')+'\r\n'+h.map(k=>csv(data()[k])).join(',')+'\r\n';
  const parsed=parseBulkLoadRegister(text);
  assert.deepEqual(parsed.rows[0].values,data());
  assert.equal(parsed.rows[0].values.load_name,'Pipe A, "process"');
  assert.throws(()=>parseBulkLoadRegister(text.replace('station_mm','station_m')),/exact template/);
  assert.throws(()=>parseBulkLoadRegister(HEAD.join(',')+'\n"not closed'),/Unclosed/);
  const held=parseBulkLoadRegister(HEAD.join(',')+'\n'+HEAD.map(k=>csv(data()[k])).join(',')+',extra');
  assert.deepEqual(held.rows[0].unmapped,['extra']); assert.match(held.rows[0].shapeError,/received 18/);
  assert.equal(validateBulkLoadRegister(model,held.rows).validIndices.length,0);
});
test('500 and 1560 mm on one nonzero-origin beam; persisted coordinates and signed actions; independent edit after reopen',()=>{
  const rows=[row(),row({load_id:'P-B',load_name:'Pipe B',station_mm:'1560',action_reference:'target'},3)];
  const next=applyBulkLoadRegister(model,rows,[0,1]);
  assert.deepEqual(next.interface_loads.slice(1).map(x=>x.xyz_m),[[9.5,3,-1],[10.56,3,-1]]);
  assert.deepEqual(next.interface_loads[1].actions_by_case.T,{FX:3,FY:-14,FZ:-2,MX:1,MY:-4,MZ:0});
  assert.deepEqual(next.interface_loads[1].eccentricity_xyz_m,[0,.04,-.02]);
  assert.deepEqual(next.interface_loads[0],model.interface_loads[0]);
  const reopened=JSON.parse(JSON.stringify(next)); assert.deepEqual(next,reopened);
  const edited=editMemberLoad(reopened,m.id,'P-B',{...memberLoadDraft(reopened,m.id,'P-B'),actions_by_case:{T:{FY:-27}}});
  assert.equal(edited.interface_loads[2].actions_by_case.T.FY,-27);
  assert.deepEqual(edited.interface_loads[1],next.interface_loads[1]);
  assert.equal(model.interface_loads.length,1);
});
test('same ID consolidates different cases and complementary component rows only when geometry and datum match',()=>{
  const rows=[
    row({FX:'',FY:'-14',FZ:'',MX:'',MY:'',MZ:''}),
    row({from_end:'j',station_mm:'1500',FX:'3',FY:'',FZ:'',MX:'',MY:'',MZ:''},3),
    row({case:'H',FX:'',FY:'-21',FZ:'',MX:'',MY:'',MZ:''},4)
  ];
  assert.deepEqual(validateBulkLoadRegister(model,rows).validIndices,[0,1,2]);
  assert.match(validateBulkLoadRegister(model,rows).rows[2].warnings[0],/nonzero combination/);
  const a=applyBulkLoadRegister(model,rows,[2,1,0]).interface_loads.at(-1);
  assert.deepEqual(a.actions_by_case,{T:{FY:-14,FX:3},H:{FY:-21}});
  const before=JSON.stringify(model);
  assert.throws(()=>applyBulkLoadRegister(model,rows,[0,2]),/every valid row belonging to named load/);
  assert.throws(()=>applyBulkLoadRegister(model,rows,[0]),/every valid row belonging to named load/);
  assert.equal(JSON.stringify(model),before);
  const other=row({load_id:"P-independent",load_name:"Independent",station_mm:"1560"},5);
  const all=[...rows,other];
  assert.deepEqual(applyBulkLoadRegister(model,all,[3]).interface_loads.at(-1).id,"P-independent");
  assert.deepEqual(applyBulkLoadRegister(model,all,[0,1,2]).interface_loads.at(-1).actions_by_case,{T:{FY:-14,FX:3},H:{FY:-21}});
});
test('held groups report ambiguous identity, conflicting component and repeat; existing and wrong target held, valid selection stays independent',()=>{
  const rows=[row(),row({station_mm:'501'},3),row({load_id:'repeat'},4),row({load_id:'repeat'},5),
    row({load_id:'conflict'},6),row({load_id:'conflict',FX:'4'},7),
    row({load_id:'existing'},8),row({load_id:'typo',member_id:'beam-1'},9),
    row({load_id:'okay'},10),row({load_id:'bad',ecc_x_mm:''},11)];
  const reported=validateBulkLoadRegister(model,rows);
  assert.deepEqual(reported.validIndices,[8]);
  assert.match(reported.rows[0].errors.join(' '),/Ambiguous/);
  assert.match(reported.rows[2].errors.join(' '),/Duplicate/);
  assert.match(reported.rows[4].errors.join(' '),/Conflicting/);
  assert.match(reported.rows[6].errors.join(' '),/already exists/);
  assert.match(reported.rows[7].errors.join(' '),/No exact member/);
  assert.match(reported.rows[9].errors.join(' '),/explicit finite/);
  const before=JSON.stringify(model);
  assert.throws(()=>applyBulkLoadRegister(model,rows,[8,9]),/held row/);
  assert.throws(()=>applyBulkLoadRegister(model,rows,[8,8]),/selection/);
  assert.throws(()=>applyBulkLoadRegister(model,rows,[]),/Select at least/);
  assert.equal(JSON.stringify(model),before);
  assert.equal(applyBulkLoadRegister(model,rows,[8]).interface_loads.at(-1).id,'okay');
  rows[1]=row({load_id:'new-id'},3);
  assert.ok(validateBulkLoadRegister(model,rows).validIndices.includes(0));
});
test('explicit values only: numeric coercion, missing datum, inconsistent offset and ambiguous target rejected',()=>{
  for(const over of [{station_mm:' '},{station_mm:'-0.1'},{station_mm:'2001'},{station_mm:'1e-999'},
    {FX:true},{FY:'three'},{ecc_z_mm:' '},{action_reference:''},{from_end:''},{case:''},
    {FX:'',FY:'',FZ:'',MX:'',MY:'',MZ:''}]){
    assert.equal(validateBulkLoadRegister(model,[row(over)]).validIndices.length,0);
  }
  assert.match(validateBulkLoadRegister({...model,members:[m,{...m}]},[row()]).errors[0].messages[0],/Ambiguous model member/);
});
test('300 distinct loads validate and append in one transaction without rewriting another load',()=>{
  const rows=Array.from({length:300},(_,i)=>row({load_id:'PIPE-'+i,load_name:'Pipe '+i,station_mm:String(500+i)},i+2));
  const begin=performance.now();
  const validation=validateBulkLoadRegister(model,rows);
  const next=applyBulkLoadRegister(model,rows,validation.validIndices);
  console.log('300 validate + apply (ms):',Math.round(performance.now()-begin));
  assert.equal(validation.validIndices.length,300);assert.equal(next.interface_loads.length,301);
  assert.equal(next.interface_loads.at(-1).id,'PIPE-299');
  assert.equal(next.interface_loads.at(-1).xyz_m[0],9.799);
  assert.equal(model.interface_loads.length,1);
});
