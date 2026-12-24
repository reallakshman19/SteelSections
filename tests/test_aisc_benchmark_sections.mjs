import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {readAiscBenchmarkCSV,mergeAiscProjectSections,isAiscReference} from "../web/aisc-benchmark-sections.mjs";
const manifest=JSON.parse(fs.readFileSync(new URL("../data/aisc_benchmark_manifest.json",import.meta.url)));
test("Reject wrong source and protect project identities",async()=>{
  assert.equal(Object.keys(manifest.row_sha256).length,13);
  assert.equal(isAiscReference("AISC-V16 | W16X40"),true);
  assert.equal(isAiscReference("UB 254x146x31"),false);
  await assert.rejects(readAiscBenchmarkCSV(new TextEncoder().encode("changed").buffer,manifest),/hash mismatch/);
  const initial={custom_sections:[{name:"existing"}]};const r={name:"AISC-V16 | W16X40",Ixx:1};
  const next=mergeAiscProjectSections(initial,[r]);assert.equal(initial.custom_sections.length,1);
  assert.equal(mergeAiscProjectSections(next,[r]).custom_sections.length,2);
  assert.throws(()=>mergeAiscProjectSections(next,[{...r,Ixx:2}]),/Conflicting/);
});
test("Actual supplied AISC source", {skip:!process.env.AISC_BENCHMARK_CSV},async()=>{
  const b=fs.readFileSync(process.env.AISC_BENCHMARK_CSV),r=await readAiscBenchmarkCSV(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),manifest);
  assert.equal(r.length,13);assert.equal(r.find(x=>x.nominal_designation==="W16X40").Zxx,64.7*.0254**3);
  fs.writeFileSync(process.env.AISC_BENCHMARK_JSON??"/tmp/aisc-source-rows.json",JSON.stringify(r));
});
test("Synthetic conversion test, not a production source identity",async()=>{
  const names=manifest.source_fields,vals=["W","W-SYNTH","W-SYNTH",...names.slice(3).map(()=>"2")];
  vals[names.indexOf("Sx")]="3";vals[names.indexOf("Zx")]="5";
  const bytes=new TextEncoder().encode(names.join(",")+"\n"+vals.join(",")+"\n");
  const sha=async v=>Buffer.from(await crypto.subtle.digest("SHA-256",v)).toString("hex");
  const pin={...manifest,source_csv_sha256:await sha(bytes),row_sha256:{"W-SYNTH":await sha(new TextEncoder().encode(JSON.stringify(vals)))}};
  const [r]=await readAiscBenchmarkCSV(bytes.buffer,pin);
  assert.equal(r.Zxx,3*.0254**3);assert.equal(r.Sxx,5*.0254**3);
  assert.equal(r.mass_kg_m,2*.45359237/.3048);
});
