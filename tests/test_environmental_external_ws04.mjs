import test from "node:test";
import assert from "node:assert/strict";
import {sourceText,sourceFixture,externalFixture} from "./fixtures/external-environmental-ws04.mjs";
import {externalTransferIssues,externalPairIssues,planExternalPair,planExternalTransfer,removeExternalTransfer,removeExternalPair,EXT_KEY,EXT_PAIR_KEY} from "../web/environmental-external-actions.mjs";
import {environmentalWindIssues} from "../web/environmental-wind.mjs";
import {environmentalSeismicIssues} from "../web/environmental-seismic.mjs";
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-10,a+" != "+b);
test("WS04 original source-neutral six signed actions, right-handed axes, single moment transport and valid pair",()=>{
 const c=externalFixture();assert.deepEqual(externalTransferIssues(c.model,{requireCombinations:true}),[]);assert.deepEqual(externalPairIssues(c.model),[]);
 assert.deepEqual(environmentalWindIssues(c.model,{requireCombinations:true}),[]);assert.deepEqual(environmentalSeismicIssues(c.model,{requireCombinations:true}),[]);
 const l=c.plan.generated_rows[0],w=l.actions_by_case[c.W];near(w.FX,-.1);near(w.FY,-3);near(w.FZ,-2);near(w.MX,.496);near(w.MY,.176);near(w.MZ,-.285);
 assert.equal(l.action_reference,"target");assert.deepEqual(l.eccentricity_xyz_m,[0,0,0]);
});
test("WS04 strict original source rejects duplicate JSON keys, range, missing or incomplete source support",()=>{
 assert.throws(()=>sourceFixture(sourceText.replace('"source_id":','"source_id":"dup","source_id":')),/Duplicate source JSON key/);
 for(const mutate of [s=>s.source_reviewed=false,s=>s.cases[0].semantics="RANGE",s=>s.cases[0].actions[0].six_actions.pop(),s=>s.supports.push(structuredClone(s.supports[0])),s=>s.cases[0].physical_input.direction_source_xyz=[1,1,0],s=>s.units.force="lb"]){
  const s=JSON.parse(sourceText);mutate(s);assert.throws(()=>sourceFixture(JSON.stringify(s)));
 }
});
test("WS04 preview requires every source mapping; tampered action, geometry, source, mixed original study hold",()=>{
 const c=externalFixture();
 assert.throws(()=>planExternalTransfer(c.direct,{...c.args,mappings:[]}),/Map every/);
 for(const mutate of [m=>m.interface_loads.at(-1).actions_by_case[c.W].MY=99,m=>m.members[0].yj_m=4,m=>m.metadata[EXT_KEY][0].original_source.source_text=m.metadata[EXT_KEY][0].original_source.source_text.replace("Fixture-R1","Changed"),m=>m.metadata[EXT_KEY][0].mappings[0].offset_xyz_m=[0,0,0],m=>m.metadata[EXT_KEY][0].cases[0].load_level="STRENGTH"]){
  const m=structuredClone(c.model);mutate(m);assert.ok(externalTransferIssues(m).length);
 }
 const mixed=structuredClone(c.direct);mixed.interface_loads.push({id:"PCD-fixture",actions_by_case:{PCD_LEGACY:{FX:1}}});assert.throws(()=>planExternalTransfer(mixed,c.args),/separate source-neutral study/);
 assert.throws(()=>removeExternalTransfer(c.model,{confirmed:true,reason:"Review"}),/pairings first/);
 assert.throws(()=>removeExternalPair(c.model,c.W,"ENVW_DW",{confirmed:true,reason:"Review"}),/joint factor/);
});
test("WS04 joint combination requires disjoint named source/direct pairing and same event",()=>{
 const c=externalFixture({pair:false});assert.ok(externalTransferIssues(c.model,{requireCombinations:true}).length);assert.ok(environmentalWindIssues(c.model,{requireCombinations:true}).length);
 const a=externalFixture({pair:false,attached:true});assert.throws(()=>planExternalPair(a.model,{...a.options,externalCase:a.Q,directCase:"ENVS_DQ"}),/duplicate transferred/);
 assert.throws(()=>planExternalPair(c.model,{...c.options,externalCase:c.Q,directCase:"ENVW_DW"}),/Matching direct/);
 const m=structuredClone(c.model);m.metadata.environmental_wind_receipts[0].inputs.azimuth_deg=90;assert.throws(()=>planExternalPair(m,{...c.options,externalCase:c.W,directCase:"ENVW_DW"}),/direction/);
 const confirmed=externalFixture(),bad=structuredClone(confirmed.model);bad.metadata[EXT_PAIR_KEY][0].source_sha256="0".repeat(64);assert.ok(externalPairIssues(bad).length);
});
test("WS04 strength and service absolute source cases unity in matching group only",()=>{
 const s=JSON.parse(sourceText);s.cases[0].load_level="SERVICE";s.cases[1].load_level="STRENGTH";const c=externalFixture({pair:false,source:sourceFixture(JSON.stringify(s))});
 const m=c.model,W=c.W,Q=c.Q;m.load_combinations={ULS:{DW:{ENVW_DW:1},DQ:{ENVS_DQ:1},E:{[Q]:1}},SLS:{DW:{ENVW_DW:1},DQ:{ENVS_DQ:1},E:{[W]:1}}};
 assert.deepEqual(externalTransferIssues(m,{requireCombinations:true}),[]);
 m.load_combinations.ULS.E[Q]=1.2;assert.ok(externalTransferIssues(m,{requireCombinations:true}).length);
});
