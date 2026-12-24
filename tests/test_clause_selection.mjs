import test from 'node:test';
import assert from 'node:assert/strict';
import {clauseSelectionIndex,clauseSelection,entityKey} from '../web/workbench-clause-explorer.mjs';
const ref=(id,owner_id,field)=>({input_id:id,owner_id,field,entity_kind:"members"});
const row=(id,entity_id,input_ids)=>({receipt_id:id,entity_id,input_ids,entity_kind:"members"});
test("same member and label do not create inferred dependencies",()=>{
 const registry={inputs:{a:ref("a","M","an_mm2"),b:ref("b","M","ag_mm2"),c:ref("c","N","an_mm2"),h:ref("h","M","H1 capacity")},receipts:[row("d2-net","M",["a"]),row("d2-gross","M",["b"]),row("h1","M",["h"]),row("other-net","N",["c"])]};
 const index=clauseSelectionIndex(registry),sel=clauseSelection(index,{kind:"input",id:"a"});
 assert.deepEqual([...sel.receiptIds],["d2-net"]);assert.deepEqual([...sel.entities],[entityKey("members","M")]);
 const back=clauseSelection(index,{kind:"receipt",id:"h1"});assert.deepEqual([...back.inputIds],["h"]);
 assert.equal(clauseSelection(index,{kind:"input",id:"missing"}).receiptIds.size,0);
 assert.equal(clauseSelection(index,{kind:"receipt",id:"old-result"}).inputIds.size,0);
});
test("unresolved references and repeated receipt IDs are rejected",()=>{
 assert.throws(()=>clauseSelectionIndex({inputs:{},receipts:[row("bad","M",["missing"])]}),/Unresolved/);
 assert.throws(()=>clauseSelectionIndex({inputs:{},receipts:[row("same","M",[]),row("same","M",[])]}),/duplicate/);
});

test("identical member and footing tokens stay isolated by typed identity",()=>{
 const registry={inputs:{m:ref("m","P1","section"),f:{...ref("f","P1","depth_mm"),entity_kind:"foundations"}},receipts:[row("steel","P1",["m"]),{...row("footing","P1",["f"]),entity_kind:"foundations"}]};
 const i=clauseSelectionIndex(registry);
 assert.deepEqual(i.byEntity.get(entityKey("members","P1")),["steel"]);
 assert.deepEqual(i.byEntity.get(entityKey("foundations","P1")),["footing"]);
 assert.deepEqual([...clauseSelection(i,{kind:"input",id:"f"}).receiptIds],["footing"]);
 assert.deepEqual([...clauseSelection(i,{kind:"receipt",id:"footing"}).entities],[entityKey("foundations","P1")]);
});
