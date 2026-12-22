import assert from "node:assert/strict";
import { createEmptyWorkbench, createWorkbenchStore } from "../web/workbench-store.mjs";
const flags = () => Array(6).fill(false);
const mk = (i) => ({
  id: `M${i}`, ni_port: `N${i}`, nj_port: `N${i+1}`,
  xi_m: i, yi_m: 0, zi_m: 0, xj_m: i+1, yj_m: 0, zj_m: 0,
  section: "UB 203x133x25", role: "beam", rotation_deg: 0, releases_i: flags(),
  releases_j: flags(), pinned: false, provenance: { source: "test" },
});
const model = createEmptyWorkbench();
model.members = Array.from({length: 50000}, (_,i) => mk(i));
const store = createWorkbenchStore(model);
const original = store.getModel();
const target = 25111, id = original.members[target].id;
const notifications = [];
store.subscribe(x=>notifications.push(x));
const sourceClone = globalThis.structuredClone;
const deepCloned = [];
globalThis.structuredClone = (v) => {deepCloned.push(v); return sourceClone(v);};
const patch={role:"brace",rotation_deg:90,releases_i:flags(),releases_j:flags()};
patch.releases_j[5] = true;
const changed = store.updateMember(id,patch);
patch.releases_j[5] = false;
assert.equal(changed.releases_j[5], true);
assert.equal(deepCloned.length, 1);
assert.equal(deepCloned[0], patch);
assert.equal(original.members[target].role, "beam");
assert.equal(original.members[target].rotation_deg, 0);
assert.equal(store.getModel().revision, 2);
assert.equal(store.getModel().joint_ports, original.joint_ports);
assert.notEqual(store.getModel().members, original.members);
assert.equal(store.getModel().members[49999], original.members[49999]);
assert.deepEqual(notifications.at(-1).memberChange,{index:target,before:original.members[target],after:changed});
assert.ok(store.undo());
assert.equal(deepCloned.length, 1, "undo does not deep clone");
assert.deepEqual(store.getModel(),original);
assert.deepEqual(notifications.at(-1).memberChange,{index:target,before:changed,after:original.members[target]});
assert.ok(store.redo());
assert.equal(deepCloned.length, 1, "redo does not deep clone");
assert.equal(store.getModel().members[target],changed);
assert.equal(store.getModel().revision,2);
const last = store.getModel();
const count = notifications.length;
assert.throws(()=>store.updateMember(id,{releases_i:[true,false,false,false,false,false],
  releases_j:[true,false,false,false,false,true]}),/Double axial/);
assert.equal(store.getModel(),last);
assert.equal(notifications.length,count);
assert.ok(store.undo());
store.updateMember(id,{rotation_deg:15});
assert.equal(store.canRedo(),false,"branching clears redo");
globalThis.structuredClone=sourceClone;

// Interleave full model mutations with deltas; exact revisions and custody
// must return in both directions. Deletion and load paths remain full swaps.
const s=createWorkbenchStore();
s.buildSectionArray({id:"A1",template_id:"Goalpost",plane:"XY",parameters:{height_m:3,width_m:2}},[0,5]);
const t=s.getModel().members[0].id;
const atBuild=sourceClone(s.getModel());
s.updateMember(t,{rotation_deg:45});
const atEdit=sourceClone(s.getModel());
s.deleteEntity(t);
const atDelete=sourceClone(s.getModel());
assert.ok(s.undo());assert.deepEqual(s.getModel(),atEdit);
assert.ok(s.undo());assert.deepEqual(s.getModel(),atBuild);
assert.ok(s.redo());assert.deepEqual(s.getModel(),atEdit);
assert.ok(s.redo());assert.deepEqual(s.getModel(),atDelete);
assert.ok(s.undo());
const legacy=sourceClone(s.getModel());
delete legacy.revision;
s.replaceModel(legacy);
s.updateMember(t,{rotation_deg:10});
assert.ok(s.undo());
assert.deepEqual(s.getModel(),legacy);
assert.equal(Object.hasOwn(s.getModel(),"revision"),false);
for (let i=0;i<43;i++) s.updateMember(t,{rotation_deg:i});
let undos=0;
while(s.undo()) undos++;
assert.equal(undos,40);
console.log("50k structural sharing, reversible history, mixed edits, branch and invalid-edit guards: PASS");
