import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {parseSectionCatalogue} from "../web/db-catalog.mjs";
import {readPublishedSupplement,validatePublishedSupplement,publishedBindings,validateSavedBindings,PUBLISHED_SHA256_R01} from "../web/published-supplement.mjs";
import {copyCaseSections} from "../web/case-catalog.mjs";
const locked=parseSectionCatalogue(readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8"));
const bytes=readFileSync(new URL("../data/published_supplement_r01.json",import.meta.url));
const data=JSON.parse(bytes);
test("separate exact immutable batch and explicit null",async()=>{
 const rows=await readPublishedSupplement(locked,async()=>({ok:true,arrayBuffer:async()=>new Uint8Array(bytes).buffer}));
 assert.equal(rows.length,6);assert.equal(locked.length,89);
 assert.deepEqual(publishedBindings([],rows),{});
 for(const r of rows){assert.equal(r.u,null);assert.equal(r.x,null);assert.equal(r.supplement_sha256,PUBLISHED_SHA256_R01);
   assert.deepEqual(publishedBindings([r.name],rows),{[r.name]:PUBLISHED_SHA256_R01});assert.throws(()=>copyCaseSections([r]),/Published section/);
   assert.throws(()=>validateSavedBindings([r.name],{[r.name]:"stale"}),/Stale/);}
});
test("positive process gate, collision, and hash mismatch",async()=>{
 for(const p of ["","unknown","cold-formed","hot-finished/cold"]){const d=structuredClone(data);d.records[0].forming_process=p;assert.throws(()=>validatePublishedSupplement(d,locked),/process/)}
 const dup=structuredClone(data);dup.records.push(dup.records[0]);assert.throws(()=>validatePublishedSupplement(dup,locked),/Duplicate/);
 const cold=structuredClone(data);cold.records[0].product_standard="EN 10219";assert.throws(()=>validatePublishedSupplement(cold,locked),/process/);
 await assert.rejects(readPublishedSupplement(locked,async()=>({ok:true,arrayBuffer:async()=>new Uint8Array([1]).buffer})),/hash mismatch/);
});
