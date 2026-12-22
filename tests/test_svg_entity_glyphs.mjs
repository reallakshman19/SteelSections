import assert from "node:assert/strict";
import { findSpatialEntity, spatialGlyphs, packLinesForSlice } from "../web/workbench-spatial.mjs";

const shared = "SHARED";
const model = {
  members: [{id:shared}],
  joint_ports: [{id:shared,xyz_m:[0,0,0]},{id:"unresolved"}],
  supports: [{id:shared,xyz_m:[0,0,0]}],
  interface_loads: [{id:"L2",xyz_m:[4,3,2],actions_by_case:{D:{FY:-25}}},{id:"bad",xyz_m:[NaN,0,0]}],
};
assert.deepEqual(spatialGlyphs(model).map(({kind,id,xyz}) => [kind,id,xyz]), [
  ["joint_ports",shared,[0,0,0]],["supports",shared,[0,0,0]],["interface_loads","L2",[4,3,2]],
]);
assert.equal(findSpatialEntity(model,shared,"supports").entity,model.supports[0]);
assert.equal(findSpatialEntity(model,shared,"members").entity,model.members[0]);
assert.equal(findSpatialEntity(model,shared,"foundations"),null);
const lines = [
  {id:shared, kind:"foundation", a:[0,0,0], b:[1,0,0]},
  {id:shared, kind:"steel", a:[0,0,0], b:[0,1,0]},
  {id:shared, kind:"brace", a:[0,1,0], b:[0,1,1]},
];
const packed = packLinesForSlice(lines,{axis:"Z",station:0,tol:.05});
assert.deepEqual(packed.idList,[shared,shared]);
assert.deepEqual(packed.kindList,["foundations","members"]);
assert.deepEqual(Array.from(packed.entityIdx),[0,1,1]);
const oversize = {...model,joint_ports:Array.from({length:50000},(_,i)=>({id:"P"+i,xyz_m:[0,0,i]}))};
assert.deepEqual(spatialGlyphs(oversize),[]);
assert.equal(findSpatialEntity(oversize,"P49999","joint_ports").entity.xyz_m[2],49999);
console.log("Typed overlapping IDs, exact declared geometry, unlocated suppression, 50k glyph cap and exact lookup: PASS");
