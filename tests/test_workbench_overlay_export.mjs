import {test} from "node:test";
import assert from "node:assert/strict";
import {annotationIdentity,annotationLines,wrapAnnotation} from "../web/workbench-overlay-export.mjs";
const a="a".repeat(64),b="b".repeat(64),c="c".repeat(64);
test("exact solved snapshot identity keeps model, solver input and result bytes distinct",()=>{
 const r=annotationIdentity({projectId:"P<&",revision:6,modelDigest:a,inputDigest:b,resultDigest:c,resultCurrent:true,mode:"station",metric:"Vy (kN)",caseLabel:"ULS U1",scaleLabel:"signed fixed ±10 kN",slice:"X=1",theme:"dark"});
 assert.equal(r.state,"CURRENT SOLVED RESULT");assert.equal(r.model_sha256,a);assert.equal(r.input_sha256,b);assert.equal(r.result_sha256,c);assert.equal(r.mode,"station");assert.ok(annotationLines(r).some(s=>s.includes("signed fixed ±10 kN")));
});
test("missing digest or stale result never presents a current result identity",()=>{
 for(const input of [{resultCurrent:false},{resultCurrent:true,resultDigest:"bad"},{resultCurrent:true,pendingDraft:true}]){
  const r=annotationIdentity({mode:"joint-face",metric:"Fu",inputDigest:a,resultDigest:b,...input});assert.notEqual(r.state,"CURRENT SOLVED RESULT");assert.equal(r.mode,"off");assert.equal(r.case_label,null);assert.ok(!annotationLines(r).some(s=>s.includes("Result JSON SHA")));
 }
});
test("bounded annotation wraps long source IDs and SHA without losing any bytes",()=>{
 const rows=wrapAnnotation("Label "+a+" "+b,30);assert.ok(rows.every(x=>x.length<=30));assert.equal(rows.join("").replaceAll(" ",""),"Label"+a+b);
});
