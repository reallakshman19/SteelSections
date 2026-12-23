import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
import {parseSectionCatalogue} from '../web/db-catalog.mjs';
import {readPublishedSupplement,readPublishedSupplementR02,validatePublishedSupplementR02,publishedBindings,validateSavedBindings,PUBLISHED_SHA256_R01,PUBLISHED_SHA256_R02,elasticReferenceName} from '../web/published-supplement.mjs';
import {buildWorkbenchSchedules} from '../web/workbench-report-schedule.mjs';
if(!globalThis.crypto)globalThis.crypto=webcrypto;
const locked=parseSectionCatalogue(readFileSync(new URL('../data/bs_sections_catalog.csv',import.meta.url),'utf8'));
const fetcher=async url=>{const a=readFileSync(url);return {ok:true,arrayBuffer:async()=>a.buffer.slice(a.byteOffset,a.byteOffset+a.byteLength)}};
const old=await readPublishedSupplement(locked,fetcher),added=await readPublishedSupplementR02([...locked,...old],fetcher),all=[...locked,...old,...added];
assert.equal(locked.length,89);assert.equal(old.length,6);assert.equal(added.length,3);assert.equal(added.filter(r=>elasticReferenceName(r.name)).length,2);
let expected={[old[0].name]:PUBLISHED_SHA256_R01,...Object.fromEntries(added.map(r=>[r.name,PUBLISHED_SHA256_R02]))};assert.deepEqual(publishedBindings(Object.keys(expected),all),Object.fromEntries(Object.entries(expected).sort()));validateSavedBindings(Object.keys(expected),expected);
assert.throws(()=>validateSavedBindings(Object.keys(expected),{...expected,[added[0].name]:PUBLISHED_SHA256_R01}),/Stale/);
assert.throws(()=>publishedBindings([added[0].name],[{...added[0],supplement_sha256:PUBLISHED_SHA256_R01}]),/unavailable/);
const doc=JSON.parse(readFileSync(new URL('../data/published_supplement_r02.json',import.meta.url)));
for(const change of [r=>r.J=0,r=>r.elastic_reference_only=false,r=>r.u=.85,r=>r.section_type='UC2']){const x=structuredClone(doc);change(x.records[1]);assert.throws(()=>validatePublishedSupplementR02(x,all.slice(0,95)));}
await assert.rejects(readPublishedSupplementR02(locked,async()=>({ok:true,arrayBuffer:async()=>new Uint8Array([1]).buffer})),/hash mismatch/);
console.log('R01/R02 mixed immutable identity, three distinct source rows, stale digest/tamper/maturity falsifiers passed');
