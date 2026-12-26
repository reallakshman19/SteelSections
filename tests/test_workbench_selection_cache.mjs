import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseSectionCatalogue } from "../web/db-catalog.mjs";
import { caseSectionRows } from "../web/case-catalog.mjs";
import { canvasSectionRows } from "../web/workbench-canvas-authoring.mjs";
import { validatePublishedSupplement,validatePublishedSupplementR02,validateUSReference,reservedPublishedName } from "../web/published-supplement.mjs";
import { createCanvasSectionChoices,memoizeCatalogueSources,selectedProjectedPath,createLatestMemberIndex,createLatestLoadIndex } from "../web/workbench-selection-cache.mjs";
import { cameraAxes,sceneLines,projectedScene } from "../web/workbench-spatial.mjs";

const data=name=>readFileSync(new URL("../data/"+name,import.meta.url),"utf8");
const fixture=name=>JSON.parse(data(name));
const base=parseSectionCatalogue(data("bs_sections_catalog.csv"));
const published=validatePublishedSupplement(fixture("published_supplement_r01.json"),base);
const pilot=validatePublishedSupplementR02(fixture("published_supplement_r02.json"),[...base,...published]);
const us=validateUSReference(fixture("published_us_reference_r01.json"),[...base,...published,...pilot]);
const t1=fixture("examples/T1_2Tier_Rack_BS5950.json");
const t3=fixture("examples/T3_Equipment_Combined_Footing_Plate2D_EC3.json");
const empty=[];
const assembler=(base,published,pilot,us,custom)=>caseSectionRows([...base,...published,...pilot,...us],custom.filter(c=>!reservedPublishedName(c.name)),[]);

test("source catalogue identity is reused only for the current source revisions",()=>{
  const get=memoizeCatalogueSources(assembler);
  const original=get(base,published,pilot,empty,empty);
  assert.strictEqual(get(base,published,pilot,empty,empty),original);
  assert.deepEqual(original,assembler(base,published,pilot,empty,empty));
  const replacement=base.slice();
  assert.notStrictEqual(get(replacement,published,pilot,empty,empty),original);
});

test("asynchronous R01 and R02 loading exposes every source-bound identity",()=>{
  const get=memoizeCatalogueSources(assembler);
  const first=get(base,empty,empty,empty,empty);
  const second=get(base,published,empty,empty,empty);
  const third=get(base,published,pilot,empty,empty);
  assert.equal(second.length-first.length,published.length);
  assert.equal(third.length-second.length,pilot.length);
  for(const row of [...published,...pilot])assert.strictEqual(third.find(r=>r.name===row.name),row);
  assert.ok(third.filter(r=>r.published_supplement).every(r=>r.supplement_sha256));
});

test("US reference activation and withdrawal never retain stale catalogue eligibility",()=>{
  const get=memoizeCatalogueSources(assembler);
  const noUS=get(base,published,pilot,empty,empty);
  const withUS=get(base,published,pilot,us,empty);
  assert.equal(withUS.length-noUS.length,us.length);
  assert.deepEqual(get(base,published,pilot,empty,empty),noUS);
  assert.ok(us.every(row=>withUS.includes(row)&&!noUS.includes(row)));
});

test("browser library updates replace obsolete local rows and cannot mask published identity",()=>{
  const get=memoizeCatalogueSources(assembler);
  const local=[{...base[0],name:"Cache test — exact source copy"},published[0]];
  const initial=get(base,published,pilot,empty,local);
  const replacement=[{...base[1],name:local[0].name}];
  const current=get(base,published,pilot,empty,replacement);
  assert.equal(initial.find(r=>r.name===local[0].name).A,base[0].A);
  assert.equal(current.find(r=>r.name===local[0].name).A,base[1].A);
  assert.strictEqual(current.find(r=>r.name===published[0].name),published[0]);
  assert.deepEqual(get(base,published,pilot,empty,empty),assembler(base,published,pilot,empty,empty));
});

test("actual T1 and T3 model changes invalidate selection choices without modifying canonical records",()=>{
  const catalogue=assembler(base,published,pilot,empty,empty),getChoices=createCanvasSectionChoices();
  const before=JSON.stringify([t1,t3,catalogue]),a=getChoices(catalogue,t1);
  assert.strictEqual(a,getChoices(catalogue,t1));
  const b=getChoices(catalogue,t3);
  assert.notStrictEqual(a,b);
  for(const [choice,model] of [[a,t1],[b,t3]])assert.deepEqual(choice,canvasSectionRows(catalogue,model).filter(r=>!r.conflict));
  assert.equal(JSON.stringify([t1,t3,catalogue]),before);
});

test("conflicting case-owned catalogue names are excluded after snapshot replacement and restored on Undo",()=>{
  const catalogue=assembler(base,published,pilot,empty,empty),getChoices=createCanvasSectionChoices();
  const original=getChoices(catalogue,t1);
  const conflict={...t1,custom_sections:[...t1.custom_sections,{...base[0]}]};
  const changed=getChoices(catalogue,conflict);
  assert.ok(original.some(r=>r.name===base[0].name));
  assert.ok(!changed.some(r=>r.name===base[0].name));
  assert.deepEqual(getChoices(catalogue,t1),original);
});

test("same canonical model sees new catalogue rows and never invents absent entries",()=>{
  const getChoices=createCanvasSectionChoices();
  const initial=getChoices(base,t3);
  const combined=assembler(base,published,pilot,us,empty);
  const later=getChoices(combined,t3);
  assert.notStrictEqual(later,initial);
  assert.deepEqual(later,canvasSectionRows(combined,t3).filter(r=>!r.conflict));
  assert.ok(us.every(r=>later.some(q=>q.name===r.name&&q.supplement_sha256===r.supplement_sha256)));
  assert.ok(!later.some(r=>r.name==="Non-existent R7 section"));
});

test("selection-only paths preserve actual rack projection and exact coincident entity identities",()=>{
  const members=t1.members;
  const indices=new Map(members.map((m,i)=>[m.id,i]));
  const lines=projectedScene(sceneLines(t1).filter(l=>indices.has(l.id)),cameraAxes(0,0),900,520);
  const segments=lines.map(l=>`M${l.a[0].toFixed(1)},${l.a[1].toFixed(1)}L${l.b[0].toFixed(1)},${l.b[1].toFixed(1)}`);
  const entities=lines.map(l=>indices.get(l.id));
  const selected=new Set([1,3,8,15,20]);
  const expected=segments.filter((_,i)=>selected.has(entities[i]));
  assert.equal(selectedProjectedPath(segments,entities,selected,false).path,expected.join(""));
  const unique=[...new Set(expected)];
  assert.deepEqual(selectedProjectedPath(segments,entities,selected,true),{path:unique.join(""),omitted:expected.length-unique.length});
  const all=new Set(entities),allUnique=[...new Set(segments)];assert.ok(allUnique.length<segments.length);
  assert.deepEqual(selectedProjectedPath(segments,entities,all,true),{path:allUnique.join(""),omitted:segments.length-allUnique.length});
  assert.deepEqual(selectedProjectedPath(segments,entities,new Set(),true),{path:"",omitted:0});
  assert.equal(lines.length,segments.length);
});

test("R8 exact member cache indexes actual rack records and invalidates on model replacement or undo",()=>{
  const byId = createLatestMemberIndex();
  const snapshot = byId(t1.members);
  assert.strictEqual(snapshot, byId(t1.members));
  for(const row of t1.members) assert.strictEqual(snapshot.get(row.id), row);
  assert.equal(snapshot.has(t1.members[0].id+"-not-a-member"), false);
  const replacement = byId(t3.members);
  assert.notStrictEqual(snapshot, replacement);
  assert.deepEqual([...replacement.keys()], t3.members.map(m=>m.id));
  for(const row of t3.members) assert.strictEqual(replacement.get(row.id), row);
  assert.deepEqual([...byId(t1.members).keys()], [...snapshot.keys()]);
  const m=t1.members[0], duplicate={...m,section:"Another row"};
  assert.strictEqual(byId([m,duplicate]).get(m.id),m); // matches prior find semantics
});

test("R8 current source load lookup preserves exact target, first matching ID and canonical source order",()=>{
  const latest = createLatestLoadIndex();
  for(const model of [t1,t3,t1]) {
    const lookup=latest(model.interface_loads);
    for(const member of model.members) {
      assert.deepEqual(lookup.byMember.get(member.id)??[],model.interface_loads.filter(l=>l.target_type==="member"&&l.target_id===member.id));
    }
    for(const source of model.interface_loads) assert.strictEqual(lookup.byId.get(source.id),model.interface_loads.find(l=>l.id===source.id));
    assert.strictEqual(latest(model.interface_loads).byMember,lookup.byMember);
  }
  const first=t1.interface_loads[0],second={...first,target_type:"node"};
  assert.strictEqual(latest([first,second]).byId.get(first.id),first);
  assert.equal(latest([]).byId.size,0);
});
