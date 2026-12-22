import assert from "node:assert/strict";
import fs from "node:fs";
import { ARRAY_SECTION_LIMIT, arraySectionDetails, collectArraySections } from "../web/array-section-picker.mjs";

const csv = fs.readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8");
const actualRows = csv.trim().split(/\r?\n/).slice(1).map(line => {
  const [name,section_type,mass,D,B] = line.split(",");
  return {name,section_type,mass_kg_m:Number(mass),D:Number(D),B:Number(B),source:"SCI P363 rolled-section properties"};
});
const db = collectArraySections(actualRows);
assert.ok(db.length >= 50 && db.length <= ARRAY_SECTION_LIMIT);
const known = db.find(r=>r.name==="UC 152x152x23");
assert.deepEqual([known.family,known.mass_kg_m,known.D,known.B],["UC",23,0.1524,0.1522]);
assert.match(arraySectionDetails(known),/UC · 23 kg\/m · 152 × 152 mm · Catalogue: SCI P363/);
assert.ok(db.some(row=>row.family==="UB") && db.some(row=>row.family==="CHS"));
const sameNameCustom = {...known,source:"OWNER UNKNOWN",mass_kg_m:77};
const model = collectArraySections(
  [...actualRows,{...sameNameCustom,custom:true},{name:"Local bespoke X",section_type:"RHS",custom:true}],
  [sameNameCustom,{name:"Saved custom Y",section_type:"UB"}],
);
assert.equal(model.find(r=>r.name===known.name).mass_kg_m,77);
assert.match(arraySectionDetails(model.find(r=>r.name===known.name)),/Workbench custom.*unverified/);
assert.match(arraySectionDetails(model.find(r=>r.name==="Local bespoke X")),/not imported into this Workbench/);
assert.equal(collectArraySections(undefined,[{name:"  saved exact custom  ",section_type:"UC"}])[0].name,"  saved exact custom  ");
assert.deepEqual(collectArraySections([],[]),[]);
assert.equal(collectArraySections([{name:"bad family",section_type:"x-project-only"}])[0].family,"OTHER");
console.log(JSON.stringify({catalogueRows:db.length,families:[...new Set(db.map(row=>row.family))],customPrecedence:true,unavailableRetainsCustomName:true,boundedOptions:ARRAY_SECTION_LIMIT}));

