import test from "node:test";
import assert from "node:assert/strict";
import {cameraAxes,loadForceCue} from "../web/workbench-spatial.mjs";
import {createEmptyWorkbench,createWorkbenchStore} from "../web/workbench-store.mjs";

test("direction cue displays case only, projected direction and raw interface point",()=>{
  const load={xyz_m:[5,1,0],action_reference:"interface",eccentricity_xyz_m:[.0772,0,.02],actions_by_case:{D:{FY:-10},W:{FX:5},E:{MZ:2}}};
  const front=cameraAxes(0,0),down=loadForceCue(load,"D",front);
  assert.equal(down.magnitude,10);assert.ok(Math.abs(down.unit[0])<1e-12);assert.equal(down.unit[1],1);
  assert.deepEqual(down.point,[5.0772,1,.02]);
  const target=loadForceCue({...load,action_reference:"target"},"W",front);
  assert.deepEqual(target.point,[5,1,0]);assert.equal(target.unit[0],1);
  assert.equal(loadForceCue(load,"E",front),null);assert.equal(loadForceCue(load,"none",front),null);
  assert.equal(loadForceCue(load,"D",cameraAxes(0,90)).unit,null);
});
test("coordinate-only exact authoring does not join a coincident port; explicit ID does",()=>{
  const store=createWorkbenchStore(createEmptyWorkbench());
  const m=store.addMemberFromCoordsOrPorts([4,0,0],[6,0,0],{explicitPortsOnly:true});
  const n=store.addMemberFromCoordsOrPorts([4,0,0],[4,1,0],{explicitPortsOnly:true});
  assert.notEqual(m.ni_port,n.ni_port);
  const join=store.addMemberFromCoordsOrPorts(m.ni_port,[4,0,1],{explicitPortsOnly:true});
  assert.equal(join.ni_port,m.ni_port);
  assert.equal(store.getModel().joint_ports.length,5);
  assert.ok(store.undo());assert.equal(store.getModel().members.length,2);
  assert.ok(store.redo());assert.equal(store.getModel().members.length,3);
});

test('S02 applied-action glyph displays moment-only named case without fabricating force',async()=>{
  const {loadActionCue}=await import('../web/workbench-spatial.mjs');
  const axes=cameraAxes(0,0),load={xyz_m:[1,2,3],eccentricity_xyz_m:[0,.1,0],action_reference:'interface',actions_by_case:{M:{MZ:-2,MX:0},F:{FY:-5},EMPTY:{FY:0}}};
  const moment=loadActionCue(load,'M',axes);assert.deepEqual(moment.moments,[0,null,-2]);assert.equal(moment.magnitude,0);assert.equal(moment.unit,null);assert.deepEqual(moment.point,[1,2.1,3]);
  assert.equal(loadActionCue(load,'absent',axes),null);assert.equal(loadActionCue(load,'EMPTY',axes),null);
  assert.equal(loadActionCue(load,'F',axes).magnitude,5);
});
