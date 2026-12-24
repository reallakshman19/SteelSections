import test from "node:test";
import assert from "node:assert/strict";
import {reviewedFloorDistribution} from "../web/environmental-floor-distribution.mjs";
const reference={baseShearKN:388.55625,exponent:1.35,direction:"+X",floors:[
  {id:"1",heightM:3,weightKN:345,inherentM:-.054,accidentalM:.45},
  {id:"2",heightM:6,weightKN:345,inherentM:-.01,accidentalM:.45},
  {id:"R",heightM:9,weightKN:345,inherentM:.017,accidentalM:.45}]};
test("Bentley IBC T 1.2 reviewed floor distribution; no coefficient inference",()=>{
 const r=reviewedFloorDistribution(reference),F=[48.839,124.497,215.220],M=[19.312,54.739,100.544];
 assert.equal(r.scope,"REVIEWED_FLOOR_DISTRIBUTION_ONLY_NOT_CODE_OR_DIAPHRAGM_QUALIFIED");
 assert.ok(Math.abs(r.totalForceKN-reference.baseShearKN)<1e-10);
 for(let i=0;i<3;i++){assert.ok(Math.abs((r.rows[i].forceKN-F[i])/F[i])<.005);assert.ok(Math.abs((r.rows[i].torsionMyKNm-M[i])/M[i])<.005);}
 assert.ok(Math.abs(r.overturningMzKNm+2830.479576277035)<1e-9);
 for(const d of ["-X","+Z","-Z"]){const rev=reviewedFloorDistribution({...reference,direction:d});assert.equal(Math.sign(rev.totalForceKN),d[0]==="+"?1:-1);assert.equal(Math.sign(rev.totalTorsionMyKNm),d==="+Z"||d==="-X"?-1:1);}
});
test("Reject missing, ambiguous, invalid and unreviewable parameters",()=>{
 for(const bad of [{...reference,baseShearKN:0},{...reference,exponent:NaN},{...reference,direction:"Y"},{...reference,floors:[reference.floors[0],reference.floors[0]]},{...reference,floors:[{...reference.floors[0],accidentalM:undefined}]}])assert.throws(()=>reviewedFloorDistribution(bad));
});
