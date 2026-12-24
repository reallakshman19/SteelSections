import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {parseSectionCatalogue} from "../web/db-catalog.mjs";
import {validatePublishedSupplement,validatePublishedSupplementR02} from "../web/published-supplement.mjs";
import {catalogueEligibility, catalogueCells, filterCatalogue} from "../web/section-catalogue-table.mjs";
import {buildWorkbenchSchedules, compiledEdgeCount, workbenchSnapshotDigest, canonicalWorkbenchJSON,createWorkbenchReportHTML} from "../web/workbench-report-schedule.mjs";
import {studyCoverage,studySummary} from "../web/workbench-study-panel.mjs";
const read=f=>readFileSync(new URL("../data/"+f,import.meta.url),"utf8");
const locked=parseSectionCatalogue(read("bs_sections_catalog.csv"));
const r01=validatePublishedSupplement(JSON.parse(read("published_supplement_r01.json")),locked);
const rows=[...locked,...r01,...validatePublishedSupplementR02(JSON.parse(read("published_supplement_r02.json")),[...locked,...r01])];
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,`${a} != ${b}`);
const actual=n=>JSON.parse(read("examples/"+n+".json"));
const split=()=>({schema:"steel-sections/workbench-v2",units:"kN-m-deg",axes:{X:"transverse",Y:"vertical",Z:"longitudinal"},grade:"S275",code_basis:"BS5950_BS8110_LEGACY",load_combinations:null,members:[
 {id:"M1",physical_span_id:"span",role:"beam",section:"UC 203x203x46",ni_port:"A",nj_port:"B",xi_m:0,yi_m:0,zi_m:0,xj_m:1,yj_m:0,zj_m:0},
 {id:"M2",physical_span_id:"span",role:"beam",section:"UC 203x203x46",ni_port:"C",nj_port:"B",xi_m:3,yi_m:0,zi_m:0,xj_m:1,yj_m:0,zj_m:0}
],joint_ports:[{id:"A",xyz_m:[0,0,0]},{id:"B",xyz_m:[1,0,0]},{id:"C",xyz_m:[3,0,0]}]});
test("actual 98 immutable catalogue records: source eligibility separate from carrier family",()=>{
 const before=JSON.stringify(rows);assert.equal(filterCatalogue(rows,"","","locked").length,89);
 assert.equal(filterCatalogue(rows,"","","published").length,7);
 const elastic=filterCatalogue(rows,"","","elastic");assert.equal(elastic.length,2);
 assert.ok(elastic.every(r=>catalogueEligibility(r).includes("no steel resistance")));
 assert.equal(filterCatalogue(rows,"HEA","UC","elastic").length,1);
 const angle=rows.find(r=>r.nominal_designation==="EA 80x80x10");
 assert.match(catalogueEligibility(angle),/existing solver scope/);
 assert.equal(catalogueCells({...angle,J:null})[9],"—");
 assert.equal(JSON.stringify(rows),before);
});
test("actual exact shared port chain accepts reversed segment; coincident independent IDs held",()=>{
 const m=split();const valid=buildWorkbenchSchedules(m,rows);assert.equal(valid.totals.verifiedSpans,1);close(valid.totals.knownMass,138.3);
 m.joint_ports.push({id:"B2",xyz_m:[1,0,0]});m.members[1].nj_port="B2";
 const before=JSON.stringify(m),bad=buildWorkbenchSchedules(m,rows);
 assert.equal(bad.totals.spans,1);assert.equal(bad.totals.verifiedSpans,0);assert.equal(bad.totals.segments,2);assert.equal(bad.physicalSpans[0].length,null);assert.equal(bad.physicalSpans[0].mass,null);assert.equal(bad.totals.completeMass,false);assert.match(bad.physicalSpans[0].warning,/independent ports/);assert.equal(JSON.stringify(m),before);
});
test("actual T1/T2/T3 physical quantities unchanged",()=>{
 for(const [name,length,mass,n] of [["T1_2Tier_Rack_BS5950",125.6,4268.385,36],["T2_Mixed_Sleeper_Corridor_EC3",11,494.7,3],["T3_Equipment_Combined_Footing_Plate2D_EC3",34.433275663,1313.4831482107,10]]){
  const s=buildWorkbenchSchedules(actual(name),rows);close(s.totals.knownLength,length);close(s.totals.knownMass,mass);assert.equal(s.totals.verifiedSpans,n);assert.equal(s.totals.segments,n);
 }
});
test("compiled subedges require exact bound source, not inferred from canonical members",()=>{
 const m=split(),payload={input_sha256:"source",result:{fe_compiled_edges:{M1:[["A","K"],["K","B"]],M2:[["C","B"]]}}},bound={model:structuredClone(m),payload};
 assert.equal(compiledEdgeCount(m,bound),3);assert.equal(compiledEdgeCount({...m,revision:2},bound),null);
 delete payload.result.fe_compiled_edges.M1;assert.equal(compiledEdgeCount(m,bound),null);
});
test("exact sorted JSON digest independent of key order, changed content same revision differs",async()=>{
 const m=actual("T1_2Tier_Rack_BS5950"),digest=await workbenchSnapshotDigest(m);
 assert.equal(digest,createHash("sha256").update(canonicalWorkbenchJSON(m)).digest("hex"));
 const reverse=Object.fromEntries(Object.entries(m).reverse());assert.equal(await workbenchSnapshotDigest(reverse),digest);
 const edited=structuredClone(m);edited.interface_loads[0].label="edited";
 assert.notEqual(await workbenchSnapshotDigest(edited),digest);
 const html=createWorkbenchReportHTML(m,buildWorkbenchSchedules(m,rows),null,null,{snapshotDigest:digest});
 assert.match(html,/href="#schedule-physicalSpans"/);assert.match(html,/id="schedule-takeoff"/);assert.match(html,/Results withheld/);
});
test("study ranking separates solver success from failed criteria, missing coverage and held proposals",()=>{
 const reviewed={status:"SOLVED",summary:{frame:"REVIEW",steel:"REVIEW",components:"REVIEW",equilibrium:"PASS"},localReceipt:{x:{status:"MEETS_ENTERED_LIMIT"}}};
 assert.equal(studyCoverage(reviewed).rank,0);
 assert.equal(studyCoverage({...reviewed,summary:{...reviewed.summary,components:"NOT_EVALUATED"}}).rank,1);
 assert.equal(studyCoverage({...reviewed,localReceipt:{x:{status:"ABOVE_ENTERED_MAXIMUM"}}}).rank,2);
 assert.equal(studyCoverage({...reviewed,summary:{...reviewed.summary,frame:"FAIL"}}).rank,2);
 assert.equal(studyCoverage({...reviewed,status:"HELD"}).rank,3);
 const m=split();m.joint_ports.push({id:"B2",xyz_m:[1,0,0]});m.members[1].nj_port="B2";
 assert.equal(studySummary({},m,rows).mass,null);
});
