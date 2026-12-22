import {test} from "node:test";
import assert from "node:assert/strict";
import {createEmptyWorkbench, createWorkbenchStore} from "../web/workbench-store.mjs";
import {incidentJointEnds, patchJointEndReleases} from "../web/workbench-joint-editor.mjs";

const xyz = {P:[0,0,0], X:[3,0,0], Y:[0,2,0], B:[0,0,-2], C:[0,0,2], Fold:[0,0,0]};
const six = (...yes)=>[0,1,2,3,4,5].map(i=>yes.includes(i));
const makePort = id=>({id,xyz_m:xyz[id],connection_kind:"welded_moment", releases_6dof:six(), spec:"Existing specification", stiffness_6dof:null});
const member = (id,a,b,over={})=>({
  id,ni_port:a,nj_port:b,xi_m:xyz[a][0],yi_m:xyz[a][1],zi_m:xyz[a][2],
  xj_m:xyz[b][0],yj_m:xyz[b][1],zj_m:xyz[b][2],
  releases_i:six(),releases_j:six(),pinned:false,role:"beam",section:"UB 203x133x25",...over,
});
function fixture() {
  return {
    ...createEmptyWorkbench(),joint_ports:Object.keys(xyz).map(makePort),
    members:[member("Arm","P","X",{releases_i:six(1),releases_j:six(4)}),member("Upright","Y","P"),
      member("Cross","B","C"), member("Coincident but disconnected","Fold","C")],
    interface_loads:[{id:"loads-unchanged",target_type:"port",target_id:"P"}],
    design_opts:{joint_connection_checks:[{member_id:"Arm",end:"i",port_id:"P",type:"bolt",bolts_uv_mm:[[10,20]],reference:"Declared capacity",
      bearing_parts:[{name:"connected plate",u_pos:22}],bearing_context:{port_kind:"welded_moment",marker:"retain signed geometry"}}]},
  };
}
const amend = (m,vars={})=>patchJointEndReleases(m,{portId:"P",memberId:"Arm",end:"i",rotations:[false,true,true],...vars});

test("topological connectivity, not intersection or coincidence; exact end identification",()=>{
  const m=fixture();
  assert.deepEqual(incidentJointEnds(m,"P").map(r=>[r.member.id,r.end,r.otherPortId]),[["Arm","i","X"],["Upright","j","Y"]]);
  assert.throws(()=>amend(m,{memberId:"Cross"}),/exact port/);
  assert.throws(()=>amend(m,{end:"j"}),/exact port/);
  assert.throws(()=>amend(m,{memberId:"Coincident but disconnected"}),/exact port/);
});
test("i and j changes preserve other end, translations, loads and registered capacity",()=>{
  const m=fixture();const signed=JSON.stringify(m);
  const out=amend(m);
  assert.deepEqual(out.members[0].releases_i,six(1,4,5));
  assert.deepEqual(out.members[0].releases_j,six(4));
  assert.deepEqual(out.members[1],m.members[1]);
  assert.deepEqual(out.joint_ports,m.joint_ports);
  assert.deepEqual(out.interface_loads,m.interface_loads);
  assert.deepEqual(out.design_opts,m.design_opts);
  assert.equal(JSON.stringify(m),signed);
  const j=amend(m,{memberId:"Upright",end:"j",rotations:[true,false,true]});
  assert.deepEqual(j.members[1].releases_i,six());
  assert.deepEqual(j.members[1].releases_j,six(3,5));
});
test("closing final release requires explicit intent change and preserves original bearing receipt",()=>{
  const m=fixture();
  m.members[0].releases_i=six(4);
  m.joint_ports[0].connection_kind="major_pin";
  m.design_opts.joint_connection_checks[0].bearing_context.port_kind="major_pin";
  assert.throws(()=>amend(m,{rotations:[false,false,false]}),/last supported release/);
  const out=amend(m,{rotations:[false,false,false],setPortRigid:true});
  assert.equal(out.joint_ports[0].connection_kind,"rigid");
  assert.equal(out.joint_ports[0].spec,m.joint_ports[0].spec);
  assert.equal(out.design_opts.joint_connection_checks[0].bearing_context.port_kind,"major_pin");
  assert.throws(()=>amend(m,{setPortRigid:true}),/only be changed/);
});
test("legacy axial-only pin and unsupported port edits never get rewritten",()=>{
  for (const portPatch of [{stiffness_6dof:{RX:10}},{eccentric_offset_xyz_m:[0,0,1]},
    {releases_6dof:six(4)},{connection_kind:"semi_rigid"}]) {
    const m=fixture();Object.assign(m.joint_ports[0],portPatch);
    assert.throws(()=>amend(m),/port-level stiffness/);
  }
  const m=fixture(); m.members[0].pinned=true;
  assert.deepEqual(incidentJointEnds(m,"P")[0].release,six(3,4,5));
  assert.throws(()=>amend(m),/legacy axial-only/);
  const n=fixture(); n.members[0].releases_j=six(3);
  assert.throws(()=>amend(n,{rotations:[true,false,false]}),/both ends/i);
});
test("bad geometry, invalid flag or ambiguous identity rejected without a draft edit",()=>{
  for (const morph of [m=>m.members[0].xi_m=1,
    m=>m.members[0].releases_i={bad:true}, m=>m.members.push({...m.members[0]})]) {
    const m=fixture();morph(m); const bytes=JSON.stringify(m);
    assert.throws(()=>amend(m));
    assert.equal(JSON.stringify(m),bytes);
  }
});
test("canonical store event invalidates and undo restores exact old snapshot",()=>{
  const m=fixture();
  const store=createWorkbenchStore(m);
  const events=[];store.subscribe(({reason})=>events.push(reason));
  const before=JSON.stringify(store.getModel());
  store.applyCanonicalEdit(amend(store.getModel()),"joint_end_release");
  assert.equal(events[0],"joint_end_release");
  assert.deepEqual(store.getModel().members[0].releases_i,six(1,4,5));
  assert.equal(store.undo(),true);
  assert.equal(JSON.stringify(store.getModel()),before);
  assert.equal(store.redo(),true);
  assert.deepEqual(store.getModel().members[0].releases_i,six(1,4,5));
});
