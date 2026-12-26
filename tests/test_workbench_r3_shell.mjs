import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,existsSync} from 'node:fs';
import {features,findFeatures,featureContext,workflow} from '../web/workbench-feature-registry.mjs';
import {createLatestRequest,createRecovery} from '../web/workbench-ui-shell.mjs';
const panel=readFileSync(new URL('../web/workbench-panel.mjs',import.meta.url),'utf8');
const sw=readFileSync(new URL('../web/sw.js',import.meta.url),'utf8');
test('28 existing panel hosts and unique identifiers, grouped 2/8/4/4/3/7',()=>{
 assert.deepEqual(workflow.map(x=>x[2].length),[2,8,4,4,3,7]);
 assert.equal(new Set(features.map(f=>f.id)).size,28);
 for(const f of features)assert.ok(panel.includes('data-wb="'+f.id+'"'),f.id);
});
test('context routes and search aliases always resolve registered real tools',()=>{
 const ids=new Set(features.map(x=>x.id));
 for(const k of ['members','joint_ports','supports','interface_loads','foundations','sleepers',null])for(const id of featureContext(k))assert.ok(ids.has(id));
 assert.equal(findFeatures('point load')[0].id,'member-loads-box');
 assert.equal(findFeatures('civil footing')[0].id,'uxml-civil-panel');
 assert.equal(findFeatures('  ').length,28);
 assert.equal(findFeatures('no such feature').length,0);
});
test('example and additional benchmark files retained and exist',()=>{
 const choices=[...panel.matchAll(/<option value="((?:T[123]_|US_|AUDIT_)[^"]+)"/g)].map(x=>x[1]);
 assert.equal(new Set(choices).size,20);
 for(const id of choices)assert.ok(existsSync(new URL('../data/examples/'+id+'.json',import.meta.url)),id);
 const extra=[...panel.matchAll(/(R\d+[A-Z]?_[\w]+\.json)/g)].map(x=>x[1]);
 assert.equal(new Set(extra).size,11);
 for(const f of extra)assert.ok(existsSync(new URL('../data/examples/'+f,import.meta.url)),f);
});
test('newer request wins and dirty input or canonical change invalidates pending replacement',()=>{
 let model={},raw='',rev=0;
 const c=createLatestRequest(()=>[model,raw,rev]);const a=c.begin(),b=c.begin();
 assert.equal(c.current(a),false);assert.equal(c.current(b),true);
 raw='unapplied edit';assert.equal(c.current(b),false);
 const d=c.begin();model={};assert.equal(c.current(d),false);
 const e=c.begin();rev++;assert.equal(c.current(e),false);
 const f=c.begin();c.invalidate();assert.equal(c.current(f),false);
});
test('recovery preserves exact canonical example and raw text independently',()=>{
 const raw=readFileSync(new URL('../data/examples/T3_Equipment_Combined_Footing_Plate2D_EC3.json',import.meta.url),'utf8');
 const m=JSON.parse(raw),r=createRecovery();r.save(m,raw+'\n');
 m.members.length=0;const old=r.take();assert.deepEqual(old.model,JSON.parse(raw));
 assert.equal(old.raw,raw+'\n');assert.equal(r.take(),null);
});
test('all extracted and deferred modules in offline shell',()=>{
 for(const f of ['workbench-r3.css','workbench-feature-registry.mjs','workbench-ui-shell.mjs','uxml/structural-panel.mjs','uxml/structural-civil-panel.mjs','uxml/structural-steel-panel.mjs'])assert.ok(sw.includes('"./'+f+'"'),f);
});

import {quickRoutes,toolOrder} from '../web/workbench-quick-routes.mjs';
test('context-first route order is stable, exact, reversible and excludes single-entity editing for multi-selection',()=>{
 const ids=new Set(features.map(x=>x.id));
 for(const kind of ['members','joint_ports','supports','interface_loads','foundations','sleepers',null])for(const id of quickRoutes(kind,1))assert.ok(ids.has(id),id);
 const context=quickRoutes("members",1);
 const order=(id,group,contextFirst=true)=>toolOrder({id,group,active:"inspector-box",stage:"model",context,contextFirst});
 assert.ok(order("physical-stub-box","loads")<order("arrays-box","model"));
 assert.ok(order("physical-stub-box","loads",false)>order("arrays-box","model",false));
 assert.ok(order("inspector-box","model")<order("physical-stub-box","loads"));
 assert.ok(!quickRoutes("members",3).includes("physical-stub-box"));
 assert.ok(!quickRoutes("members",3).includes("attach-box"));
});
test('three R4 modules load on real routes, remain offline cached, and use original model operations',()=>{
 for(const path of ["uxml/workbench-exchange-panel.mjs","workbench-environmental-wind.mjs","workbench-environmental-seismic.mjs"]){
  assert.ok(panel.includes('import("./'+path+'")'),path);
  assert.ok(sw.includes('"./'+path+'"'),path);
  assert.ok(!panel.split('\n').some(l=>l.startsWith("import ")&&l.includes("./"+path)),path);
 }
 assert.ok(panel.includes('currentExchange.invoke("invalidatePreview")'));
 assert.ok(panel.includes('environmentalWind.invoke("refresh")'));
 assert.ok(panel.includes('environmentalSeismic.open()'));
});
