import test from "node:test";
import assert from "node:assert/strict";
import {parseSourceDraft,populateSourceDraft} from "../web/workbench-source-draft.mjs";
import {exactMemberSet} from "../web/workbench-member-selection.mjs";
const schema={FX:{kind:"number",allowBlank:true},FX2:{kind:"number"},direction:{kind:"choice",choices:["i","j"]},excluded:{kind:"boolean"},geometry:{kind:"lines"}};
const t=(s)=>"target\tM1\n"+s;
test("source target, signed actions, blank and geometry rows remain distinct",()=>{
  const x=parseSourceDraft(t("FX\t-1.25e2\nFX2\t0\ndirection\tj\nexcluded\tfalse\ngeometry\t-1,0;2,3\nsource\tD-01"),"M1",schema);
  assert.deepEqual(x.entries,[["FX","-125"],["FX2","0"],["direction","j"],["excluded",false],["geometry","-1,0\n2,3"]]);
  assert.equal(x.source,"D-01");assert.deepEqual(parseSourceDraft(t("FX\t"),"M1",schema).entries,[["FX",""]]);
});
test("wrong target, duplicates, unknown names, missing explicit values, infinity and coercions are rejected",()=>{
 for(const [s,re] of [["target\tM2\nFX\t1",/target/],[t("FX\t1\nFX\t2"),/Duplicate/],[t("hack\t1"),/Unknown/],[t("FX2\t"),/Explicit/],[t("FX\tInfinity"),/finite/],[t("FX\t1e-400"),/finite/],[t("FX\t0x10"),/finite/],[t("direction\tx"),/option/],[t("excluded\t1"),/true or false/],[t("FX\t1\textra"),/two tab/]])assert.throws(()=>parseSourceDraft(s,"M1",schema),re);
});
test("source population checks revision and every actual control before changing any value",()=>{
 const a={isConnected:true,value:"old"},b={isConnected:true,value:"old",disabled:true};
 const fields={FX:{...schema.FX,control:a},FX2:{...schema.FX2,control:b}};
 assert.throws(()=>populateSourceDraft(t("FX\t1"),"M1",fields,()=>false),/changed/);
 assert.throws(()=>populateSourceDraft(t("FX\t1\nFX2\t2"),"M1",fields,()=>true),/editable/);
 assert.equal(a.value,"old");
 b.disabled=false;populateSourceDraft(t("FX\t+2\nFX2\t0"),"M1",fields,()=>true);
 assert.equal(a.value,"2");assert.equal(b.value,"0");
});
test("exact member set never treats a prefix as a match or drops unknown IDs silently",()=>{
 assert.deepEqual(exactMemberSet("M1\nM1\n M12 \nM2",[{id:"M1"},{id:"M12"},{id:"M22"}]),{ids:["M1","M12"],missing:["M2"]});
});
