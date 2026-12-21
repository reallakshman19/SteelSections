// Actual production pure geometry functions, not a mock DOM.
import {cameraAxes,projectPoint,sceneLines,projectedScene} from "../web/workbench-spatial.mjs";
import assert from "node:assert/strict";
import fs from "node:fs";
import {performance} from "node:perf_hooks";
const model=JSON.parse(fs.readFileSync(process.argv[2]));
const lines=sceneLines(model);
assert.equal(lines.filter(x=>x.kind==="steel"||x.kind==="brace").length,model.members.length);
assert.ok(lines.length>model.members.length,"foundation geometry required");
const p=[2,3,5];
assert.deepEqual(projectPoint(p,cameraAxes(0,0)),[2,-3,5]);
const top=projectPoint(p,cameraAxes(0,90));
assert.ok(Math.abs(top[1]-5)<1e-10);
for(const view of [[0,0],[35,25],[90,0],[0,90],[-90,0],[180,0]]) {
 const axes=cameraAxes(...view);const full=projectedScene(lines,axes,900,520);
 assert.ok(full.length>0);assert.ok(full.every(x=>x.a.every(Number.isFinite)&&x.b.every(Number.isFinite)));
 assert.ok(projectedScene(lines,axes,900,520,100,[90000,90000]).length===0,"offscreen culling");
}
const t=[];
for(let i=0;i<40;i++){let start=performance.now();projectedScene(lines,cameraAxes(i*2,25),900,520,2);t.push(performance.now()-start);}
t.sort((a,b)=>a-b);
console.log(JSON.stringify({members:model.members.length,scene_lines:lines.length,projection_only_p95_ms:t[37],sample_count:t.length,views:6,culling:"PASS"}));
