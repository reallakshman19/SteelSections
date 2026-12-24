import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {ENVIRONMENTAL_CONTRACT,ENVIRONMENTAL_REGISTRY_REVISION,ENVIRONMENTAL_META_KEY,ENVIRONMENTAL_PROFILES,getEnvironmentalProfile,parsePhysicalMagnitude,inspectEnvironmentalBasis,environmentalBasisState,recordEnvironmentalBasis} from "../web/environmental-code-profile.mjs";
import {createWorkbenchStore} from "../web/workbench-store.mjs";
const actual=JSON.parse(readFileSync(new URL("../data/examples/T1_2Tier_Rack_BS5950.json",import.meta.url),"utf8"));
const model=actual.model??actual;
const off=()=>({mode:"NOT_IN_SCOPE",value:null,unit:null,load_level:null,source_ref:null});
const approved=()=>({schema:ENVIRONMENTAL_CONTRACT,registry_revision:ENVIRONMENTAL_REGISTRY_REVISION,profile_id:"PROJECT_INPUT",edition:"Synthetic project basis R1",jurisdiction:"Synthetic project",amendments:"Not applicable: reviewed input only",authority_ref:"SYNTHETIC-WS01 authority (test only)",structure_class:"SELF_FOUNDED_RACK",project_id:model.project_id,resistance_basis:model.code_basis,wind:{mode:"APPROVED_INPUT",value:1.25,unit:"kPa",load_level:"SERVICE",source_ref:"Synthetic supplied pressure"},seismic:{mode:"APPROVED_INPUT",value:0.12,unit:"g",load_level:"PROJECT_DEFINED",source_ref:"Synthetic supplied equivalent-static acceleration"},review:{confirmed:true,note:"Synthetic review, no design approval"}});
test("all named code intents are explicitly unqualified; project-input mode is not code calculation",()=>{
  assert.equal(getEnvironmentalProfile("NOT_A_CODE"),null);
  assert.equal(ENVIRONMENTAL_PROFILES.filter(p=>p.qualification==="PROJECT_INPUT_ONLY").length,1);
  assert.equal(ENVIRONMENTAL_PROFILES.filter(p=>p.qualification==="UNQUALIFIED").length,6);
  assert.ok(ENVIRONMENTAL_PROFILES.every(Object.isFrozen));
});
test("strict magnitude parser preserves explicit zero and refuses blank, nonfinite, underflow, coercion",()=>{
  for(const [s,x] of [["0",0],["0.0",0],[".5",.5],["1.25e1",12.5]])assert.equal(parsePhysicalMagnitude(s),x);
  for(const s of [""," ","-1","NaN","Infinity","1e309","1e-999","1,2","0x20",true,1,null])assert.throws(()=>parsePhysicalMagnitude(s));
});
test("no change on record without confirmation, exact physical model on reviewed metadata record",()=>{
  const original=structuredClone(model),raw=approved();
  assert.equal(environmentalBasisState(model).status,"ABSENT");assert.deepEqual(inspectEnvironmentalBasis(raw,model),[]);
  assert.throws(()=>recordEnvironmentalBasis(model,raw),/confirmation/);
  const updated=recordEnvironmentalBasis(model,raw,{confirmed:true});assert.deepEqual(model,original);
  const expected=structuredClone(model);expected.metadata={...expected.metadata,[ENVIRONMENTAL_META_KEY]:raw};assert.deepEqual(updated,expected);
  assert.equal(environmentalBasisState(updated).status,"RECORDED_PROJECT_INPUT_ONLY");
  const store=createWorkbenchStore(model);store.applyCanonicalEdit(updated,"environmental_basis_reviewed");
  assert.deepEqual(store.getModel().metadata[ENVIRONMENTAL_META_KEY],raw);
  assert.equal(store.getModel().code_basis,model.code_basis);
  assert.deepEqual(store.getModel().interface_loads,model.interface_loads);
  assert.deepEqual(store.getModel().load_combinations,model.load_combinations);
  store.undo();assert.equal(store.getModel().metadata[ENVIRONMENTAL_META_KEY],undefined);
  store.redo();assert.deepEqual(store.getModel().metadata[ENVIRONMENTAL_META_KEY],raw);
});
test("invalid raw basis cannot be coerced or applied",()=>{
  for(const change of [
    b=>b.wind.value="1.25",b=>b.wind.value=true,b=>b.wind.value=null,b=>b.wind.value=Infinity,b=>b.wind.value=-1,
    b=>b.wind.unit="",b=>b.wind.load_level="",b=>b.wind.source_ref="",b=>b.wind.mode="",
    b=>b.seismic.value="0.12",b=>b.seismic.unit="kN",b=>b.authority_ref="",b=>b.structure_class="",
    b=>b.schema="future",b=>b.registry_revision="future",b=>b.profile_id="invented",b=>b.edition="",b=>b.wind.guessed_factor=1,b=>b.unrecognized_field=true,
    b=>b.project_id="wrong",b=>b.resistance_basis="wrong",b=>b.review.confirmed=1,b=>b.review.note=""
  ]){const b=approved();change(b);assert.ok(inspectEnvironmentalBasis(b,model).length);assert.throws(()=>recordEnvironmentalBasis(model,b,{confirmed:true}));}
});
test("explicit out-of-scope not zero, code intent without value stays HOLD, stale basis fails closed",()=>{
  const b=approved();b.wind=off();assert.deepEqual(inspectEnvironmentalBasis(b,model),[]);
  b.wind.value=0;assert.ok(inspectEnvironmentalBasis(b,model).length);
  b.wind={mode:"CODE_REQUESTED",value:null,unit:null,load_level:null,source_ref:"Synthetic code intent"};
  assert.ok(inspectEnvironmentalBasis(b,model).length);
  b.profile_id="ASCE_7_22";b.edition="ASCE/SEI 7-22";const next=recordEnvironmentalBasis(model,b,{confirmed:true});
  assert.equal(environmentalBasisState(next).status,"HOLD_UNQUALIFIED_PROFILE");
  assert.equal(environmentalBasisState({...next,code_basis:"different"}).status,"HOLD_INVALID_OR_STALE");
  b.wind.value=0;assert.ok(inspectEnvironmentalBasis(b,model).length);
  const c=approved();c.structure_class="OTHER_UNVERIFIED";assert.equal(environmentalBasisState(recordEnvironmentalBasis(model,c,{confirmed:true})).status,"HOLD_UNVERIFIED_CLASSIFICATION");
});
