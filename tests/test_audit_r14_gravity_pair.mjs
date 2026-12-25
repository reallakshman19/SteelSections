import test from "node:test";import assert from "node:assert/strict";
import {stageReviewedGravityPair,gravityPairMatches} from "../web/workbench-combination-register.mjs";
import {loadCoverageNotice} from "../web/workbench-result-metrics.mjs";
const model={members:[{}],interface_loads:[{actions_by_case:{D:{FY:-1},L:{FY:-3},W:{FX:4}}}],member_line_loads:[]};
for(const [code,d,l,id] of [["BS5950_BS8110_LEGACY",1.4,1.6,"BS5950_GRAVITY_DL"],["EUROCODE_EN1993_EN1992",1.35,1.5,"EN1990_EQ610_GRAVITY_DL"]])test(code+" scoped source pair is staged, does not overwrite model or other cases",()=>{
 const before=JSON.stringify(model),o={model,codeBasis:code,includeSteelWeight:false,confirmed:true},r=stageReviewedGravityPair(o);
 assert.deepEqual(r.rows.map(x=>x.factor),[d,l,1,1]);assert.deepEqual(r.receipt.other_active_cases,["W"]);assert.equal(JSON.stringify(model),before);
 const combos={ULS:{[id+"_ULS"]:{D:d,L:l}},SLS:{[id+"_SLS"]:{D:1,L:1}}};assert.equal(gravityPairMatches(r.receipt,code,combos),true);assert.equal(gravityPairMatches({...r.receipt,rows:[]},code,combos),false);
 combos.ULS[id+"_ULS"].L=2;assert.equal(gravityPairMatches(r.receipt,code,combos),false);
 assert.deepEqual(stageReviewedGravityPair({...o,existingRows:r.rows}).rows,[]);assert.throws(()=>stageReviewedGravityPair({...o,existingRows:[{...r.rows[0],factor:99}]}),/conflicting/);assert.throws(()=>stageReviewedGravityPair({...o,confirmed:false}));
});
test("load basis diagnostics carry missing exact cases without removing reviewable output",()=>{
 assert.match(loadCoverageNotice({omitted_from_all:["L"],policy:"LEGACY_GENERATED_POLICY"}),/excluded actual load cases L/);
 assert.match(loadCoverageNotice({omitted_from_all:[],policy:"LEGACY_GENERATED_POLICY"}),/not code-qualified/);
 assert.equal(loadCoverageNotice({omitted_from_all:[],policy:"EXPLICIT_PROJECT_REGISTER"}),"");
});
