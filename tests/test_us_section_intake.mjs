import test from "node:test";
import assert from "node:assert/strict";
import {webcrypto} from "node:crypto";
import {readFile} from "node:fs/promises";
import {parseCsv,parseInterimCsv,loadInterimCsv,HEADER,NOT_SUPPLIED} from "../web/us-section-intake.mjs";
globalThis.crypto??=webcrypto;
test("case-sensitive RFC CSV parsing and malformed quoting",()=>{
 assert.deepEqual(parseCsv('B,b\r\n"10","7.21"\r\n'),[["B","b"],["10","7.21"]]);
 assert.deepEqual(parseCsv('a,b\n"one, two","a""b"\n'),[["a","b"],["one, two",'a"b']]);
 assert.throws(()=>parseCsv('"broken'),/Unclosed/);
 assert.throws(()=>parseInterimCsv(HEADER.map(x=>x.toLowerCase()).join(",")),/case-sensitive/);
 assert.throws(()=>parseInterimCsv(HEADER.join(",")+"\n"),/coverage/);
 assert.ok(NOT_SUPPLIED.includes("kdes"));
});
test("wrong source bytes cannot qualify",async()=>{
 await assert.rejects(()=>loadInterimCsv(new Uint8Array(0)),/byte length/);
 await assert.rejects(()=>loadInterimCsv(new Uint8Array(270885)),/checksum/);
});
test("actual source replay when exact public reference is provided",{skip:!process.env.STR_INTERIM_CSV},async()=>{
 const b=await readFile(process.env.STR_INTERIM_CSV);
 const r=await loadInterimCsv(b);
 assert.equal(r.catalogue.size,2299);
 const h=r.catalogue.get("HSS34X10X1");
 assert.equal(h.properties.B.si_value,254);
 assert.equal(h.properties.b.si_value,183.134);
 assert.equal(h.material_grade,null);
 assert.equal(h.eligibility,"INTERIM_REFERENCE_ONLY");
 const w=r.catalogue.get("W44X408");
 assert.equal(w.properties.Sx.source_value,1730);
 assert.equal(w.properties.Zx.source_value,2000);
 assert.equal(w.properties.Sx.si_value,1730*25.4**3);
 const angle=[...r.catalogue.values()].filter(x=>x.family==="2L");
 assert.equal(angle.length,639);assert.ok(angle.every(x=>x.properties.J===null));
 let bad=Buffer.from(b);bad[bad.length-1]^=1;await assert.rejects(()=>loadInterimCsv(bad),/checksum/);
});
