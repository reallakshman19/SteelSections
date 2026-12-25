import {test} from "node:test";
import assert from "node:assert/strict";
import {normalizeLabelConfig,filterLabelLinks,placeOverlayLabels,OVERLAY_PRESETS} from "../web/workbench-overlay-config.mjs";
import {resultOverlayModes,resultOverlayCombinations} from "../web/workbench-results-explorer.mjs";
const l=(kind,field)=>({target:{kind,field}});
test("presets are independent view-only label groups; undefined fields are not invented",()=>{
 const links=[l("members","section"),l("members","rotation_deg"),{...l("members","release_Ryi"),value:true},l("joint_ports","id"),l("interface_loads","signed_action"),l("interface_loads","source_pressure")];
 const c=normalizeLabelConfig(OVERLAY_PRESETS.loads);
 assert.deepEqual(filterLabelLinks(links,c),links.slice(4));
 assert.deepEqual(filterLabelLinks(links,normalizeLabelConfig(),true),[links[0],...links.slice(2)]);
 assert.deepEqual(normalizeLabelConfig({groups:["unknown","loads"],scope:"bad",font:99,density:999}),{groups:["loads"],scope:"selected",font:11,density:48});
 assert.equal(OVERLAY_PRESETS.strength.mode,"utilization");assert.equal(OVERLAY_PRESETS.service.mode,"deflection");
});
test("bounded packing respects visible viewport, independent font and density, and collision",()=>{
 const input=Array.from({length:120},(_,i)=>({id:i,anchor:i===0?[-20,30]:[450,250]}));
 for(const font of [9,11,13]){
  const rows=placeOverlayLabels(input,900,600,font,24);
  assert(rows.length>0&&rows.length<=24);assert(!rows.some(x=>x.id===0));
  for(const [i,a]of rows.entries()){
   assert(a.x>=5&&a.y>=5&&a.x+a.w<=895&&a.y+a.h<=595);
   assert(a.h===font+9);
   for(const b of rows.slice(i+1))assert(a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y);
  }
 }
 assert.deepEqual(placeOverlayLabels(input,80,20,13,24),[]);
});
test("result choices expose only real available methods and real named combinations",()=>{
 const r={steel_design:{members:{M1:{}}},reactions:{},node_displacements_all:{},combination_factors:{ULS:{U:{}},SLS:{S:{}}}};
 assert.deepEqual(resultOverlayModes(null),[["off","Off"]]);
 assert.deepEqual(resultOverlayModes(r).map(x=>x[0]),["off","utilization_heat","utilization","ur","reactions","deflection","displacement","reaction-values"]);
 assert.deepEqual(resultOverlayCombinations(r,"deflection"),[{group:"SLS",combo:"S"}]);
 assert.deepEqual(resultOverlayCombinations(r,"reactions"),[{group:"ULS",combo:"U"},{group:"SLS",combo:"S"}]);
});

test("dense projected action cues are bounded, deterministic and selected-first without changing exact actions",async()=>{
 const {layoutLoadCues}=await import("../web/workbench-overlay-config.mjs");
 const rows=Array.from({length:40},(_,i)=>{
  const x=i<12?100+i*.6:i>28?735+(i-28)*.6:120+(i-12)*45;
  const y=320+x*.12;
  return {id:"udl-"+i,tip:[x,y],tail:[x,y-43],forceText:"udl-"+i+" · LOAD 4.003 kN",momentText:i%7===0?"Input M (0, 0, -3) kN·m":"",priority:i===9?2:1,action:{FY:-4.003}};
 });
 const copy=JSON.stringify(rows),out=layoutLoadCues(rows,900,520),again=layoutLoadCues(rows,900,520);
 assert.equal(out.visible,40);assert(out.shown.length<40&&out.shown.length>4);assert(out.shown.some(x=>x.id==="udl-9"));assert.deepEqual(out,again);assert.equal(JSON.stringify(rows),copy);
 const labels=out.shown.flatMap(x=>[x.forceLabel,x.momentLabel].filter(Boolean));
 assert(labels.length>0&&labels.length<40);
 for(const [i,a] of labels.entries()){
  assert(a.x>=4&&a.y>=4&&a.x+a.w<=896&&a.y+a.h<=516);
  for(const b of labels.slice(i+1))assert(a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y);
 }
 const spaced=rows.slice(0,2).map((r,i)=>({...r,tip:[200+i*400,350],tail:[200+i*400,307]}));assert.equal(layoutLoadCues(spaced,900,520).shown.length,2);
 assert.equal(layoutLoadCues(rows,900,520,{density:5}).shown.length,5);
 assert.deepEqual(layoutLoadCues([],900,520),{visible:0,shown:[]});
});
test("code profile presentation makes US workspace preview explicit and never changes applicability",async()=>{
 const {codeBasisDisplay}=await import("../web/design-fields.mjs");
 assert.match(codeBasisDisplay("AISC360_ASCE7_ACI318"),/AISC 360-22.*ASCE 7-22.*ACI 318-19.*preview/);
 assert.match(codeBasisDisplay("AISC360_ASCE7_ACI318","single"),/unavailable/);
 assert.match(codeBasisDisplay("BS5950_BS8110_LEGACY"),/legacy screening/);
 assert.match(codeBasisDisplay("EUROCODE_EN1993_EN1992"),/scoped screening/);
 assert.match(codeBasisDisplay("UNKNOWN"),/unverified profile/);
});
