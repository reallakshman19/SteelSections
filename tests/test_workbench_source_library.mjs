import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {webcrypto,createHash} from "node:crypto";
import {SOURCE_FEATURES,canonicalRecordJSON,makeSourceRecord,reviewSourceRecord,recordKey} from "../web/workbench-source-record-core.mjs";
import {makeSourceLibrary,readSourceLibrary} from "../web/workbench-source-library.mjs";
globalThis.crypto??=webcrypto;
const actual=name=>JSON.parse(readFileSync(new URL("../data/examples/"+name+".json",import.meta.url)));
const m=actual("T2_Mixed_Sleeper_Corridor_EC3");
const other=actual("T3_Equipment_Combined_Footing_Plate2D_EC3");
const load=m.interface_loads.find(l=>l.target_type==="member"),target=load.target_id+"/"+load.id;
const source="R7 explicit point-action register review";
const tsv="target\t"+target+"\r\nsource\t"+source+"\r\nD_FY\t-22.500\r\nD_MX\t0\r\n";
const sha=value=>createHash("sha256").update(value).digest("hex");
const record=()=>makeSourceRecord(m,"member-point-load",target,tsv,source);
const bundle=async()=>makeSourceLibrary(m,[await record()]);
const review=(b,model=m)=>readSourceLibrary(JSON.stringify(b),model);
const resign=b=>{const {library_sha256,...rest}=b;return {...rest,library_sha256:sha(canonicalRecordJSON(rest))};};
test("real project point source retains exact original TSV lexical bytes and independent SHA-256",async()=>{
  const r=await record();assert.equal(r.tsv,tsv);assert.equal(r.source_sha256,sha(tsv));
  assert.equal(r.model_sha256,sha(canonicalRecordJSON(m)));assert.equal(r.model_revision,m.revision);
  assert.equal(r.project,m.project_id);assert.equal(await reviewSourceRecord(r,m,r.feature,target),"current");
  assert.equal(recordKey(m,r.feature,target),"steelsections-workbench-record:"+JSON.stringify([m.project_id,r.feature,target]));
});
test("portable envelope round-trip retains record bytes, source reference and model digest",async()=>{
  const b=await bundle(),rows=await review(b);
  assert.equal(rows.length,1);assert.deepEqual(rows[0].record,b.records[0]);assert.equal(rows[0].revision,"current");
  assert.equal(b.library_sha256,resign(b).library_sha256);
});
test("same revision with changed engineering input is stale even when revision number stays unchanged",async()=>{
  const changed=structuredClone(m);changed.members[0].rotation_deg=(changed.members[0].rotation_deg??0)+90;
  const rows=await review(await bundle(),changed);assert.equal(rows[0].revision,"stale");assert.equal(rows[0].record.model_revision,changed.revision);
});
test("changed model revision is stale and imported record retains original revision and hash",async()=>{
  const changed=structuredClone(m);changed.revision+=1;const b=await bundle(),rows=await review(b,changed);
  assert.equal(rows[0].revision,"stale");assert.deepEqual(rows[0].record,b.records[0]);
});
test("real other engineering project cannot load or import exact source record",async()=>{
  const b=await bundle();await assert.rejects(()=>review(b,other),/project/);
  await assert.rejects(()=>reviewSourceRecord(b.records[0],other,"member-point-load",target),/integrity/);
});
test("missing project identity cannot create portable namespace",async()=>{
  const anonymous=structuredClone(m);delete anonymous.project_id;
  await assert.rejects(()=>makeSourceLibrary(anonymous,[]),/project ID/);
});
test("duplicate exact editor/target records rejected, including same valid source",async()=>{
  const r=await record();await assert.rejects(()=>makeSourceLibrary(m,[r,r]),/Duplicate exact/);
});
test("unsupported portable adapter rejected without narrowing legacy source-record API",async()=>{
  const r=await makeSourceRecord(m,"future-feature",target,tsv,source);
  assert.equal(await reviewSourceRecord(r,m,"future-feature",target),"current");
  await assert.rejects(()=>makeSourceLibrary(m,[r]),/Unsupported portable/);
});
test("bundle altered without recomputing envelope digest rejected",async()=>{
  const b=await bundle();b.records[0].saved_at="2020-01-01T00:00:00.000Z";
  await assert.rejects(()=>review(b),/library integrity/);
});
test("changed source text rejected even when envelope digest is recomputed",async()=>{
  const b=await bundle();b.records[0].tsv=b.records[0].tsv.replace("-22.500","-22500");
  await assert.rejects(()=>review(resign(b)),/integrity/);
});
test("target metadata mismatch rejected even with valid source and envelope digests",async()=>{
  const b=await bundle();b.records[0].target=m.members.find(x=>x.id!==load.target_id).id+"/"+load.id;
  await assert.rejects(()=>review(resign(b)),/metadata/);
});
test("document reference metadata mismatch rejected independently of source SHA",async()=>{
  const b=await bundle();b.records[0].source="Different source document";
  await assert.rejects(()=>review(resign(b)),/metadata/);
});
test("forged applied status is rejected, never presented as engineering receipt",async()=>{
  const b=await bundle();b.records[0].status="applied";
  await assert.rejects(()=>review(resign(b)),/integrity/);
});
test("malformed JSON, unknown library schema and invalid digest format rejected",async()=>{
  await assert.rejects(()=>readSourceLibrary("{",m),/JSON/);
  const b=await bundle();await assert.rejects(()=>review({...b,schema:"workbench-source-library/2"}),/schema/);
  b.records[0].model_sha256="not-sha";await assert.rejects(()=>review(resign(b)),/integrity/);
});
test("legacy R6 record without model revision remains portable and still reviews by model hash",async()=>{
  const r=await record();delete r.model_revision;
  const b=await makeSourceLibrary(m,[r]);assert.equal((await review(b))[0].revision,"current");
});
test("reported model revision incompatible with identical model hash rejected",async()=>{
  const b=await bundle();b.records[0].model_revision+=1;
  await assert.rejects(()=>review(resign(b)),/revision conflicts/);
});
test("duplicate engineering field rows rejected even if source digest is recomputed",async()=>{
  const b=await bundle(),r=b.records[0];r.tsv+="D_FY\t-25\r\n";r.source_sha256=sha(r.tsv);
  await assert.rejects(()=>review(resign(b)),/Duplicate/);
});
test("six registered source adapters are distinct and explicitly listed",()=>{
  assert.equal(new Set(SOURCE_FEATURES).size,6);
  assert.deepEqual([...SOURCE_FEATURES].sort(),["foundation-reinforcement","joint-connection","member-point-load","native-line-load","physical-stub","sleeper-reinforcement"]);
});
