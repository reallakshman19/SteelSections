import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { parseSectionCatalogue, readCataloguePart } from "../web/db-catalog.mjs";
import { catalogueChoices } from "../web/design-fields.mjs";

const raw = readFileSync(new URL("../data/bs_sections_catalog.csv", import.meta.url),"utf8");
const bytes = name => readFileSync(new URL("../data/"+name, import.meta.url),"utf8");
const getPart = part => readCataloguePart(part, async url => ({
  ok:true, text:async () => bytes(url.pathname.split("/").at(-1))
}));

test("all static section fields equal native row-for-row", () => {
  const p=spawnSync(process.env.PYTHON||"python",["-c", "import json; from dataclasses import asdict; from core.bs_sections import BS_SECTIONS; print(json.dumps([asdict(s) for s in BS_SECTIONS.values()]))"],{encoding:"utf8"});
  assert.equal(p.status,0,p.stderr);
  const parsed=parseSectionCatalogue(raw);
  const expected=JSON.parse(p.stdout);
  assert.ok(expected.length>80);
  assert.deepEqual(parsed,expected);
  assert.deepEqual(parseSectionCatalogue(raw.replaceAll("\n","\r\n")),expected);
});

test("quotes and multiline provenance roundtrip; malformed values rejected", () => {
  const firstLines=raw.split("\n");
  const source=firstLines[1].replace("SCI P363 rolled-section properties",'"SCI P363, ""rolled""\nsection properties"');
  assert.equal(parseSectionCatalogue(firstLines[0]+"\n"+source)[0].source,'SCI P363, "rolled"\nsection properties');
  const duplicate=firstLines.slice(0,2).join("\n");
  assert.throws(()=>parseSectionCatalogue(duplicate+"\n"+firstLines[1]), /Duplicate/);
  assert.throws(()=>parseSectionCatalogue(duplicate.replace(",23.0,",",0x17,")), /Invalid mass/);
  assert.throws(()=>parseSectionCatalogue(duplicate.replace(",23.0,",",999,")), /geometry inconsistency/);
  assert.throws(()=>parseSectionCatalogue(duplicate.replace(",23.0,",',"' )), /Unclosed/);
});

test("catalogue choices do not enable resistance paths just because data exists", async () => {
  const cat={materials:await getPart("materials"),anchors:await getPart("anchors")};
  const data={code_basis:"BS5950_BS8110_LEGACY",grade:"S275",baseplate:{bolt_grade:"8.8"}};
  const before=JSON.stringify(data);
  assert.equal(catalogueChoices("code_basis",[],data,cat).find(x=>x.value.includes("AISC")).supported,false);
  assert.equal(catalogueChoices("grade",[],data,cat).find(x=>x.value==="Grade 50").supported,false);
  assert.equal(catalogueChoices("bolt_grade",[],data,cat).find(x=>x.value==="10.9").supported,false);
  assert.deepEqual(catalogueChoices("bolt_grade",[],data,cat).filter(x=>x.supported).map(x=>x.value),["4.6","8.8"]);
  assert.deepEqual(catalogueChoices("grade",[],{code_basis:"EUROCODE_EN1993_EN1992"},cat)
    .filter(x=>x.supported).map(x=>x.value).sort(),["S235","S275","S355"]);
  assert.equal(JSON.stringify(data),before);
});

test("catalogue HTTP and schema failures stay specific to resource", async () => {
  await assert.rejects(readCataloguePart("sections", async()=>({ok:false,status:404})),/bs_sections_catalog.csv unavailable/);
  await assert.rejects(readCataloguePart("materials", async()=>({ok:true,text:async()=>'{"schema":"other"}'})),/schema/);
  await assert.rejects(readCataloguePart("anchors", async()=>({ok:true,text:async()=>bytes("anchors_eta_catalog.json").replace('"hef_max_mm": 160.0','"hef_max_mm": 2.0')})),/ETA/);
  assert.ok((await getPart("sections")).length>80);
});
