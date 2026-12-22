import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parseSectionCatalogue} from '../web/db-catalog.mjs';
import {generateJointTemplate,jointTemplateBasis,sameJointTemplateBasis,renderJointTemplates} from '../web/workbench-joint-templates.mjs';
const sections=parseSectionCatalogue(readFileSync(new URL('../data/bs_sections_catalog.csv',import.meta.url),'utf8'));
const U='UC 203x203x46', B='UB 254x146x37';
function fixture({section=U,end='i',plane='x',offset=[0,0,0],swap=false,roll=0}={}) {
  const model={code_basis:'EUROCODE_EN1993_EN1992',grade:'S275',supports:[],custom_sections:[],
    joint_ports:[{id:'A',xyz_m:[0,0,0]},{id:'B',xyz_m:[1,2,3]},{id:'C',xyz_m:[0,2,1]}],
    members:[{id:'M',section,rotation_deg:roll,rotated_90:swap,ni_port:'A',nj_port:'B',
      xi_m:0,yi_m:0,zi_m:0,xj_m:1,yj_m:2,zj_m:3},
    {id:'N',section:B,ni_port:'B',nj_port:'A'}]};
  return {model,member:model.members[0],end,plane,sections,offset};
}
const round=r=>r.map(row=>row.map(x=>Number(x.toFixed(8))));
const grid={u:{min:-65,max:65,count:3,first:15,pitch:50},v:{min:-55,max:70,count:2,first:15,pitch:85}};
const welded=o=>round(generateJointTemplate(o,'weld').rows);
test('exact UC source geometry, bounded straight web, and face j transform',()=>{
  const i=[[-96.1,-101.8,-96.1,101.8],[-77.9,0,77.9,0],[96.1,-101.8,96.1,101.8]];
  assert.deepEqual(welded(fixture()),i);
  assert.deepEqual(welded(fixture({end:'j'})),i.map(([u,v,a,b])=>[u,-v||0,a,-b||0]));
  assert.match(jointTemplateBasis(fixture()).section.root_source,/British Steel/);
});
test('exact UB source, 90° physical swap; arbitrary roll is already encoded in face axes',()=>{
  const opts=fixture({section:B});
  const a=welded(opts), b=welded(fixture({section:B,roll:27,swap:true}));
  assert.deepEqual(b,a.map(([u,v,x,z])=>[-v||0,u,-z||0,x]));
  assert.deepEqual(welded(fixture({section:B,roll:27})),a);
  const r=sections.find(s=>s.name===B);
  assert.ok(Math.abs(a[1][2]-(r.D/2-r.T-r.root_radius_m)*1000)<1e-10);
});
test('transports nominal rows to explicitly shifted datum after end-local orientation',()=>{
  const a=welded(fixture({end:'j',swap:true}));
  assert.deepEqual(welded(fixture({end:'j',swap:true,offset:'0,17,-8'})),a.map(([u,v,x,y])=>[u-17,v+8,x-17,y+8]));
  assert.throws(()=>welded(fixture({offset:[3,0,0]})),/zero normal offset/);
  assert.throws(()=>welded(fixture({offset:'0,,0'})),/u offset is required/);
});
test('weld refuses unsupported family, side face, missing rolled root or source, custom section and support',()=>{
  for(const section of [sections.find(r=>r.section_type==='EA').name,sections.find(r=>r.section_type==='RHS').name]) assert.throws(()=>welded(fixture({section})),/sourced UB or UC/);
  assert.throws(()=>welded(fixture({plane:'z'})),/only on the x end face/);
  let x=fixture();x.sections=sections.map(r=>r.name===U?{...r,root_radius_m:null}:r);
  assert.throws(()=>welded(x),/sourced UB or UC/);
  x.sections=sections.map(r=>r.name===U?{...r,source_line:''}:r);
  assert.throws(()=>welded(x),/no traceable/);
  x=fixture();x.model.custom_sections.push({name:U});assert.throws(()=>welded(x),/custom section/);
  x=fixture();x.model.supports.push({port_id:'A'});assert.throws(()=>welded(x),/internal joint/);
  x=fixture();x.member='Wrong';assert.throws(()=>welded(x),/exact member/);
});
test('manual bolt array uses explicitly positioned centres, faces, and orientation with no geometry claims',()=>{
  assert.deepEqual(generateJointTemplate(fixture({end:'j',plane:'z',offset:[5,-2,8]}),'bolt',grid).rows,
    [[-50,-40],[0,-40],[50,-40],[-50,45],[0,45],[50,45]]);
  const one={min:-5,max:5,first:5,count:1,pitch:''};
  assert.deepEqual(generateJointTemplate(fixture(),'bolt',{u:one,v:one}).rows,[[0,0]]);
  assert.throws(()=>generateJointTemplate(fixture(),'bolt',{...grid,u:{...grid.u,first:16,pitch:60}}),/outside/);
  assert.throws(()=>generateJointTemplate(fixture(),'bolt',{...grid,u:{...grid.u,pitch:''}}),/pitch is required/);
  assert.throws(()=>generateJointTemplate(fixture(),'bolt',{u:{min:0,max:100,count:15,first:2,pitch:2},v:{min:0,max:100,count:15,first:2,pitch:2}}),/200 centres/);
});
test('basis becomes stale on exact source, end, rotation, datum, or same-object port edit',()=>{
  const o=fixture(), a=jointTemplateBasis(o);
  assert.ok(sameJointTemplateBasis(a,jointTemplateBasis(o)));
  for(const b of [fixture({end:'j'}),fixture({roll:1}),fixture({offset:[0,1,0]}),{...o,sections:sections.map(r=>r.name===U?{...r,source_line:"changed row"}:r)}]) {
    assert.ok(!sameJointTemplateBasis(a,jointTemplateBasis(b)));
  }
  o.model.joint_ports[0].xyz_m[1]=3;
  assert.ok(!sameJointTemplateBasis(a,jointTemplateBasis(o)));
});
test('renderer never writes model and calls the staging callback only with matching live binding',()=>{
  // Tiny DOM stand-in exercises actual public render/event contract; full desktop path
  // is exercised by the integrating panel.
  function el(tag) {return {tag,children:[],append(...x){this.children.push(...x);},replaceChildren(...x){this.children=x;},setAttribute(){},addEventListener(k,cb){this[k]=cb;}};}
  const host=el('host');host.ownerDocument={createElement:el};
  const opt=fixture();let live=opt, stages=[],messages=[];
  renderJointTemplates(host,{...opt,getCurrent:()=>live,onStage:(...a)=>stages.push(a),onStatus:m=>messages.push(m)});
  assert.equal(stages.length,0);
  const weld=host.children[0].children.find(e=>e.tag==='button');
  assert.ok(weld);const before=JSON.stringify(opt.model);
  weld.click();
  assert.equal(stages.length,1);assert.equal(stages[0][0],'weld');
  assert.equal(JSON.stringify(opt.model),before);
  live=fixture({roll:30});
  weld.click();
  assert.equal(stages.length,1);assert.match(messages.at(-1),/changed.*Refresh/);
});
