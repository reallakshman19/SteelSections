import test from 'node:test';import assert from 'node:assert/strict';
import {createEmptyWorkbench,createWorkbenchStore} from '../web/workbench-store.mjs';
import {SUPPORT_TEMPLATE_SCHEMA,validateSupportCatalogue,instantiateSupportTemplate,applySupportDetails,criterionResult,readSupportCatalogue,saveSupportCatalogue,removeSupportCatalogue} from '../web/workbench-support-templates.mjs';
const make=()=>{
 const m=createEmptyWorkbench("Example support");
 m.members.push({id:"M",section:"test"});
 return {schema:SUPPORT_TEMPLATE_SCHEMA,templates:[{id:"t",label:"Example",family:"Test",source:"Generic sample",basis:"No capacity claim",model:m,criteria:[
  {id:"span",label:"Span",kind:"number",unit:"mm",min:100,max:500,requirement:"Generic reference range"},
  {id:"stop",label:"Stop",kind:"choice",options:["Absent","Present"],allowed:["Absent"],requirement:"Generic condition"},
  {id:"plate",label:"Plate",kind:"text",requirement:"Record geometry"}
 ]}]};
};
test("catalogue local roundtrip; independent snapshots and undo",()=>{
 const raw=make(), map=new Map(),local={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};
 saveSupportCatalogue(raw,local);const got=readSupportCatalogue(local);assert.deepEqual(got,raw);
 const a=instantiateSupportTemplate(got.templates[0]),b=instantiateSupportTemplate(got.templates[0]);
 a.members[0].section="edited";assert.equal(b.members[0].section,"test");assert.deepEqual(b.metadata.support_template_detail.actual,{});
 const s=createWorkbenchStore(createEmptyWorkbench());s.applyCanonicalEdit(b,"support_template_load");assert.equal(s.getModel().members.length,1);s.undo();assert.equal(s.getModel().members.length,0);
 removeSupportCatalogue(local);assert.equal(readSupportCatalogue(local),null);
});
test("boundaries, blank vs zero, choices, manual local detail without changes to model",()=>{
 const t=make().templates[0], [n,c,f]=t.criteria;
 assert.equal(criterionResult(n,""),"NOT ENTERED");assert.equal(criterionResult(n,0),"OUTSIDE DECLARED LIMIT");
 assert.equal(criterionResult(n,100),"WITHIN DECLARED LIMIT");assert.equal(criterionResult(n,500),"WITHIN DECLARED LIMIT");assert.equal(criterionResult(n,500.1),"OUTSIDE DECLARED LIMIT");
 assert.equal(criterionResult(n,"100"),"INVALID");assert.equal(criterionResult(c,"Present"),"DECLARED CONDITION NOT MET");assert.equal(criterionResult(c,"Absent"),"DECLARED CONDITION MET");assert.equal(criterionResult(f,"plate 6 mm"),"RECORDED · NOT EVALUATED");
 const m=instantiateSupportTemplate(t),a=applySupportDetails(m,{span:500,stop:"Present",plate:"site detail"});
 assert.deepEqual(a.metadata.support_template_detail.actual,{span:500,stop:"Present",plate:"site detail"});
 const scrub=x=>{const z=structuredClone(x);delete z.metadata.support_template_detail;return z;};assert.deepEqual(scrub(a),scrub(m));
 assert.throws(()=>applySupportDetails(m,{span:NaN}));assert.throws(()=>applySupportDetails(m,{stop:"unknown"}));
 assert.deepEqual(applySupportDetails(a,{span:""}).metadata.support_template_detail.actual,{});
});
test("invalid or duplicate catalogue rejected before storage change",()=>{
 const a=make(),b=make();b.templates.push(b.templates[0]);assert.throws(()=>validateSupportCatalogue(b));
 const c=make();c.templates[0].criteria[0].min=501;assert.throws(()=>validateSupportCatalogue(c));
 const d=make();d.templates[0].criteria[0].id="__proto__";assert.throws(()=>validateSupportCatalogue(d)); assert.throws(()=>validateSupportCatalogue({schema:SUPPORT_TEMPLATE_SCHEMA,templates:[]}));
 const map=new Map(),s={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)};saveSupportCatalogue(a,s); assert.throws(()=>saveSupportCatalogue(b,s));assert.deepEqual(readSupportCatalogue(s),a);
});
