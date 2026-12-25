import test from "node:test";import assert from "node:assert/strict";import fs from "node:fs";
import {stageIsolatedPads,stageLinkedGroundSleeper,availableSiteSupports} from "../web/workbench-site-detail.mjs";
import {createWorkbenchStore} from "../web/workbench-store.mjs";
const model=()=>JSON.parse(fs.readFileSync("tests/fixtures/shear-frame-cantilever.json","utf8")).model;
const pad={B_m:1.5,L_m:1.5,h_m:.4,pedestal_m:.4,pedestal_h_m:.4,overburden_m:0,soil_gamma_kn_m3:18,fcu_mpa:35,fy_mpa:460,cover_mm:50,reference:"Independent synthetic geometry",q_allow_kpa:150,mu_soil:null};
test("actual exact support gets only user-declared isolated pad with no automatic structural changes",()=>{
 const m=model(),s=m.supports[0],before=JSON.stringify(m),r=stageIsolatedPads(m,{supportIds:[s.id],input:pad});
 assert.equal(r.ids.length,1);const x=r.model.foundations.at(-1);
 assert.deepEqual(x.center_xz_m,[s.xyz_m[0],s.xyz_m[2]]);assert.equal(x.q_allow_kpa,150);assert.equal(x.mu_soil,null);assert.equal(x.rebar_layout,null);
 assert.deepEqual(r.model.supports[0],{...s,foundation_id:x.id});assert.deepEqual(r.model.interface_loads,m.interface_loads);assert.equal(JSON.stringify(m),before);
 assert.ok(r.warnings.some(x=>x.includes("sliding not evaluated")));assert.equal(availableSiteSupports(r.model).length,0);
 assert.throws(()=>stageIsolatedPads(r.model,{supportIds:[s.id],input:pad}),/already has/);
 assert.throws(()=>stageIsolatedPads(m,{supportIds:[s.id],input:{...pad,B_m:null}}),/explicit positive/);
 const store=createWorkbenchStore(m);store.applyCanonicalEdit(r.model,"create_site_geometry");assert.ok(store.undo());assert.equal(JSON.stringify(store.getModel()),before);
});
test("linked ground sleeper is an explicit geometry record, not assumed support reaction transfer",()=>{
 const m=model(),s=m.supports[0],r=stageLinkedGroundSleeper(m,{supportId:s.id,input:{length_m:2,width_m:.4,depth_m:.35,below_support_m:.175,axis:"X",fcu_mpa:35,fy_mpa:460,cover_mm:40,reference:"Synthetic source"}});
 const x=r.model.sleepers.at(-1);assert.deepEqual(x.p1_xyz_m,[s.xyz_m[0]-1,s.xyz_m[1]-.175,s.xyz_m[2]]);assert.equal(x.soil_k_kn_m3,null);
 assert.deepEqual(r.model.supports[0],{...s,sleeper_id:x.id});assert.deepEqual(r.model.interface_loads,m.interface_loads);assert.ok(r.warnings[0].includes("NOT_EVALUATED"));
});
