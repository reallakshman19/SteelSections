/** Actual native-result registry, scoped index performance (not browser paint). */
import fs from 'node:fs';
import {performance} from 'node:perf_hooks';
import {clauseSelectionIndex,clauseSelection} from '../web/workbench-clause-explorer.mjs';
import assert from 'node:assert/strict';
const input=process.argv[2];if(!input)throw Error('Supply actual solved registry JSON');
const reg=JSON.parse(fs.readFileSync(input,'utf8'));
const idx=clauseSelectionIndex(reg);
const receipts=Array.from(idx.receipts.values()).filter(r=>r.evaluation==="EVALUATED");
assert(receipts.length>0);
const cold=[],warm=[];
for(let i=0;i<30;i++){
 const r=receipts[(i*97)%receipts.length],sel={kind:"receipt",id:r.receipt_id};
 // New object identity triggers a complete index rebuild. The underlying
 // actual receipt/input data and selected ID remain identical.
 const same=Object.assign({},reg);
 let t=performance.now();const a=clauseSelection(clauseSelectionIndex(same),sel);cold.push(performance.now()-t);
 t=performance.now();const b=clauseSelection(clauseSelectionIndex(reg),sel);warm.push(performance.now()-t);
 assert.deepEqual([...a.inputIds],[...b.inputIds]);assert.deepEqual([...a.receiptIds],[...b.receiptIds]);
}
const stats=a=>{const sorted=a.slice().sort((x,y)=>x-y);return {median_ms:sorted[14],p95_ms:sorted[28],max_ms:sorted.at(-1)}};
console.log(JSON.stringify({method:"actual solved registry, cold rebuild versus cached index + identical selection (no browser paint)",input,receipts:reg.receipts.length,pairs:30,cold, warm,cold_stats:stats(cold),cached_stats:stats(warm)},null,2));
