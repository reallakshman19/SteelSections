import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { parseSectionCatalogue } from "../web/db-catalog.mjs";
const original=readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8");
const rows=parseSectionCatalogue(original),head=original.split(/\r?\n/)[0].split(",");
const csvCell=x=>x==null?"":'"'+String(x).replaceAll('"','""')+'"';
function csv(r,process){const h=[...head,"forming_process"];return h.join(",")+"\n"+h.map(k=>csvCell(k==="forming_process"?process:r[k])).join(",")+"\n";}
test("only family-nonapplicable values may be null",()=>{for(const r of rows.filter(s=>["CHS","SHS","RHS","EA"].includes(s.section_type))){
 const n={...r,u:null,x:null};if(r.section_type==="EA"){n.Sxx=null;n.Syy=null}
 assert.deepEqual(parseSectionCatalogue(csv(n,"hot-finished"))[0],n);
 assert.throws(()=>parseSectionCatalogue(csv({...n,J:null},"hot-finished")),/Invalid J/);
 assert.throws(()=>parseSectionCatalogue(csv(n,"cold-formed")),/Cold-formed/);
}});
test("UB/UC/PFC keep positive required LTB fields and all rows unchanged",()=>{
 for(const r of rows.filter(s=>["UB","UC","PFC"].includes(s.section_type))){
 assert.throws(()=>parseSectionCatalogue(csv({...r,u:null},"hot-rolled")),/Invalid u/);
 assert.throws(()=>parseSectionCatalogue(csv({...r,x:0},"hot-rolled")),/Invalid x/);}
 assert.equal(parseSectionCatalogue(original).length,89);
});
