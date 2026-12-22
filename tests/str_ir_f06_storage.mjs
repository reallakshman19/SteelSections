// STR-IR-F06 deterministic storage transaction/fallback falsifiers.
// Run: node --test tests/str_ir_f06_storage.mjs
import assert from 'node:assert/strict';
import {test} from 'node:test';
let version=0;
const fresh=()=>import(`../web/local-store.mjs?f06-${++version}`);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const workbench={schema:'steel-sections/workbench-v2',project_id:'W1',members:[{id:'M1'}],array_defs:[]};
const project={tag:'P1',input:{support_type:'Goalpost'},design:{code_basis:'BS5950_BS8110_LEGACY'}};
const custom={name:'TEST-UC',shape:'UC',D_mm:200,B_mm:200,t_mm:9,T_mm:15,area_cm2:78.1,Ixx_cm4:5696,Iyy_cm4:2003,Zxx_cm3:570,Zyy_cm3:200,Sxx_cm3:643,Syy_cm3:310,rx_cm:8.54,ry_cm:5.07,J_cm4:59.3,mass_kg_m:61.3};
function noIDB(){Object.defineProperty(globalThis,'indexedDB',{configurable:true,writable:true,value:undefined});}
function deniedGetter(){Object.defineProperty(globalThis,'indexedDB',{configurable:true,get(){throw new DOMException('restricted origin','SecurityError');}});}
function dbHarness(){
  const stores=new Map([['projects',new Map()],['workbench_models',new Map()],['custom_sections',new Map()]]);
  const pending=[];let closed=0;let failOnRequest=false;let blocked=false;
  const db={close(){closed++;},transaction(name,mode){
    const tx={error:null,mode,abort(){tx.error=new DOMException('controlled abort','AbortError');tx.onabort?.();},objectStore(){
      const store=stores.get(name);
      const request=(action)=>{
        if(failOnRequest)throw new DOMException('controlled quota','QuotaExceededError');
        const req={result:undefined,error:null};
        pending.push({tx,req,success(){req.result=action.preview();req.onsuccess?.();},commit(){action.apply();tx.oncomplete?.();},abort(){tx.abort();},error(){req.error=new DOMException('controlled request error','QuotaExceededError');req.onerror?.();tx.abort();}});
        return req;
      };
      const key=r=>r.id??r.tag??r.name;
      return {put(r){const snap=structuredClone(r);return request({preview:()=>key(r),apply:()=>store.set(key(r),snap)});},get(k){return request({preview:()=>structuredClone(store.get(k)),apply:()=>{}});},getAll(){return request({preview:()=>structuredClone([...store.values()]),apply:()=>{}});},delete(k){return request({preview:()=>undefined,apply:()=>store.delete(k)});}};
    }};return tx;
  }};
  const api={open(){const req={result:db};queueMicrotask(()=>{if(blocked){req.onblocked?.();queueMicrotask(()=>req.onsuccess?.());}else req.onsuccess?.();});return req;}};
  Object.defineProperty(globalThis,'indexedDB',{configurable:true,writable:true,value:api});
  return {stores,pending,closed:()=>closed,quota(v){failOnRequest=v;},blocked(v){blocked=v;}};
}
async function finish(h,p){await tick();const q=h.pending.shift();assert.ok(q,'transaction issued');q.success();q.commit();return p;}
const cases=[
  {label:'workbench',store:'workbench_models',key:'W1',save:(m,r=workbench)=>m.saveWorkbenchLocal('W1',r),list:m=>m.listWorkbenchesLocal(),del:m=>m.deleteWorkbenchLocal('W1')},
  {label:'template',store:'projects',key:'P1',save:m=>m.saveProjectLocal('P1',project),list:m=>m.listProjectsLocal(),del:m=>m.deleteProjectLocal('P1')},
  {label:'custom section',store:'custom_sections',key:'TEST-UC',save:m=>m.saveCustomSectionLocal(custom),list:m=>m.listCustomSectionsLocal(),del:m=>m.deleteCustomSectionLocal('TEST-UC')},
];
for(const c of cases){
  test(`${c.label}: request success is not commit; only completion yields IndexedDB receipt`,async()=>{
    const h=dbHarness(),m=await fresh();let settled=false;const p=c.save(m).then(r=>{settled=true;return r});
    await tick();const q=h.pending.shift();assert.equal(h.closed(),0);q.success();await tick();assert.equal(settled,false);assert.equal(h.stores.get(c.store).size,0);q.commit();
    const rec=await p;assert.equal(rec.storage_scope,'indexeddb');assert.equal(h.stores.get(c.store).size,1);assert.equal(h.closed(),1);assert.ok(!JSON.stringify(rec).includes('storage_scope'));
    const list=await finish(h,c.list(m));assert.equal(list.storage_scope,'indexeddb');assert.equal(list[0].storage_scope,'indexeddb');assert.ok(!JSON.stringify(list[0]).includes('storage_scope'));
    const d=c.del(m);await tick();const del=h.pending.shift();del.success();await tick();assert.equal(h.stores.get(c.store).size,1);del.commit();await d;assert.equal(h.stores.get(c.store).size,0);
  });
  test(`${c.label}: abort after request success rejects, preserves earlier committed record`,async()=>{
    const h=dbHarness(),m=await fresh();const first=await finish(h,c.save(m));
    const write=c.save(m);const outcome=assert.rejects(write,/controlled abort|transaction aborted/i);await tick();const q=h.pending.shift();q.success();q.abort();await outcome;
    assert.deepEqual(h.stores.get(c.store).get(c.key),JSON.parse(JSON.stringify(first)));assert.equal(h.closed(),2);
  });
  test(`${c.label}: request error and synchronous quota throw reject with no false durable receipt`,async()=>{
    const h=dbHarness(),m=await fresh();let p=c.save(m);const failed=assert.rejects(p,/controlled request error/);await tick();h.pending.shift().error();await failed;
    h.quota(true);await assert.rejects(c.save(m),/controlled quota/);assert.equal(h.stores.get(c.store).size,0);assert.equal(h.closed(),2);
  });
  test(`${c.label}: aborted delete preserves committed record; failed read does not masquerade as empty`,async()=>{
    const h=dbHarness(),m=await fresh();await finish(h,c.save(m));
    const deletion=c.del(m);const failed=assert.rejects(deletion,/controlled abort/);await tick();const q=h.pending.shift();q.success();q.abort();await failed;assert.equal(h.stores.get(c.store).size,1);
    const reading=c.list(m);const readFailed=assert.rejects(reading,/controlled request error/);await tick();h.pending.shift().error();await readFailed;
    const list=await finish(h,c.list(m));assert.equal(list.length,1);assert.equal(list[0].storage_scope,'indexeddb');
  });
  test(`${c.label}: absent or denied IndexedDB is explicitly temporary and fresh module loses it`,async()=>{
    noIDB();let m=await fresh();const r=await c.save(m);assert.equal(r.storage_scope,'temporary');assert.match(r.storage_reason,/unavailable/i);const list=await c.list(m);assert.equal(list.storage_scope,'temporary');assert.equal(list[0].storage_scope,'temporary');assert.equal((await c.list(await fresh())).length,0);
    await c.del(m);assert.equal((await c.list(m)).length,0);deniedGetter();m=await fresh();assert.equal((await c.save(m)).storage_scope,'temporary');assert.match((await c.list(m)).storage_reason,/restricted origin/);
  });
}
test('temporary working snapshot stays visible when access returns; discard cannot delete older durable snapshot',async()=>{
  const h=dbHarness(),api=globalThis.indexedDB,m=await fresh();await finish(h,m.saveWorkbenchLocal('W1',{...workbench,members:[{id:'ORIGINAL'}]}));
  noIDB();const draft={...workbench,members:[{id:'TEMP'}]};const temp=await m.saveWorkbenchLocal('W1',draft);assert.equal(temp.storage_scope,'temporary');draft.members.push({id:'MUTATED'});assert.equal((await m.loadWorkbenchLocal('W1')).model.members.length,1);
  Object.defineProperty(globalThis,'indexedDB',{configurable:true,writable:true,value:api});
  let list=await finish(h,m.listWorkbenchesLocal());assert.equal(list[0].storage_scope,'temporary');assert.equal(list[0].model.members[0].id,'TEMP');
  await m.deleteWorkbenchLocal('W1');list=await finish(h,m.listWorkbenchesLocal());assert.equal(list[0].storage_scope,'indexeddb');assert.equal(list[0].model.members[0].id,'ORIGINAL');
  noIDB();await m.saveWorkbenchLocal('W1',{...workbench,members:[{id:'TEMP2'}]});Object.defineProperty(globalThis,'indexedDB',{configurable:true,writable:true,value:api});
  await finish(h,m.saveWorkbenchLocal('W1',{...workbench,members:[{id:'COMMITTED'}]}));list=await finish(h,m.listWorkbenchesLocal());assert.equal(list[0].storage_scope,'indexeddb');assert.equal(list[0].model.members[0].id,'COMMITTED');
});
test('blocked open resolves temporary and closes late connection',async()=>{
  const h=dbHarness();h.blocked(true);const m=await fresh();const receipt=await m.saveWorkbenchLocal('W1',workbench);assert.equal(receipt.storage_scope,'temporary');assert.match(receipt.storage_reason,/blocked/);await tick();assert.equal(h.closed(),1);
});
