import test from "node:test";
import assert from "node:assert/strict";
import {createWorkbenchStore} from "../web/workbench-store.mjs";
import {
  adjacentFamilySection,
  planMemberSplit,
  planBatchMemberReleases,
  planBatchMemberRotation,
  selectSimilarMembers,
  planCopyJointReleases,
  planBayBracing,
} from "../web/workbench-canvas-geometry.mjs";

test("explicit whole-model replacement preserves line load custody through undo and redo", () => {
  const previous = sampleModel();
  previous.member_line_loads = [{id:"W-1",member_id:"M3",axes:"global",start_ratio:0,end_ratio:1,
    actions_by_case:{D:{start_kn_m:[0,-3,0],end_kn_m:[0,-3,0]}}}];
  const replacement = sampleModel();
  replacement.project_id = "STAAD-rebuild";
  replacement.member_line_loads = [{...previous.member_line_loads[0],id:"STAAD-1-1",start_ratio:0.25}];
  const store = createWorkbenchStore(previous);
  assert.throws(() => store.applyCanonicalEdit(replacement, "member_edit"), /Line-load records/);
  store.replaceModel(replacement,"load",{undoable:true});
  assert.equal(store.getModel().project_id,"STAAD-rebuild");
  assert.deepEqual(store.getModel().member_line_loads,replacement.member_line_loads);
  assert.equal(store.undo(),true);
  assert.deepEqual(store.getModel(),previous);
  assert.equal(store.redo(),true);
  assert.deepEqual(store.getModel().member_line_loads,replacement.member_line_loads);
});

function sampleModel() {
  return {
    schema: "steel-sections/workbench-v2",
    project_id: "P2-TEST",
    code_basis: "BS5950_BS8110_LEGACY",
    grade: "S275",
    joint_ports: [
      { id: "P1", xyz_m: [0, 0, 0], connection_kind: "rigid" },
      { id: "P2", xyz_m: [4, 0, 0], connection_kind: "rigid" },
      { id: "P3", xyz_m: [0, 3, 0], connection_kind: "rigid" },
      { id: "P4", xyz_m: [4, 3, 0], connection_kind: "rigid" },
    ],
    members: [
      { id: "M1", ni_port: "P1", nj_port: "P3", xi_m: 0, yi_m: 0, zi_m: 0, xj_m: 0, yj_m: 3, zj_m: 0, section: "UC 152x152x30", role: "column", rotation_deg: 0, releases_i: [false,false,false,false,false,false], releases_j: [false,false,false,false,false,false] },
      { id: "M2", ni_port: "P2", nj_port: "P4", xi_m: 4, yi_m: 0, zi_m: 0, xj_m: 4, yj_m: 3, zj_m: 0, section: "UC 152x152x30", role: "column", rotation_deg: 270, releases_i: [false,false,false,false,false,false], releases_j: [false,false,false,false,false,false] },
      { id: "M3", ni_port: "P3", nj_port: "P4", xi_m: 0, yi_m: 3, zi_m: 0, xj_m: 4, yj_m: 3, zj_m: 0, section: "UB 203x133x25", role: "beam", rotation_deg: 0, releases_i: [false,false,false,false,true,true], releases_j: [false,false,false,false,false,false] },
    ],
    supports: [
      { id: "S1", port_id: "P1", xyz_m: [0, 0, 0], restraint_6dof: [true,true,true,true,true,true] },
    ],
    interface_loads: [
      { id: "PL-1", label: "Pipe A", target_type: "member", target_id: "M3", station_ratio: 0.75, xyz_m: [3, 3, 0], action_reference: "target", eccentricity_xyz_m: [0,0,0], actions_by_case: { D: { FY: -15 } } },
    ],
    array_defs: [],
    array_instances: [],
    design_opts: {
      joint_connection_checks: [
        { member_id: "M3", end: "i", port_id: "P3", type: "weld", plane_normal: "x", offset_mm: [0,0,0], geometry: [[0,0,0,100]], parameters: { leg_mm: 6 }, resistance_reference: "BS5950", bearing_parts: [{ part: "web", u_pos: 100 }] },
      ],
    },
    metadata: {},
  };
}

test("adjacentFamilySection steps heavier/lighter within same family and respects boundaries", () => {
  const catalog = [
    { name: "UB 203x133x25", section_type: "UB", mass_kg_m: 25.1 },
    { name: "UB 203x133x30", section_type: "UB", mass_kg_m: 30.0 },
    { name: "UB 254x146x31", section_type: "UB", mass_kg_m: 31.1 },
    { name: "UC 152x152x30", section_type: "UC", mass_kg_m: 30.0 },
    { name: "UB 203x133x28", section_type: "UB", mass_kg_m: 28.0, conflict: true },
  ];
  assert.equal(adjacentFamilySection(catalog, "UB 203x133x25", 1)?.name, "UB 203x133x30");
  assert.equal(adjacentFamilySection(catalog, "UB 203x133x25", -1), null);
  assert.equal(adjacentFamilySection(catalog, "UB 203x133x30", -1)?.name, "UB 203x133x25");
  assert.equal(adjacentFamilySection(catalog, "UB 203x133x30", 1)?.name, "UB 254x146x31");
  assert.equal(adjacentFamilySection(catalog, "UB 254x146x31", 1), null);
});

test("planMemberSplit splits at midspan and remaps member loads to exact segment and XYZ", () => {
  const m = sampleModel();
  const r = planMemberSplit(m, { memberId: "M3", mode: "midspan" });
  assert.equal(r.memberIds.length, 2);
  assert.equal(r.portIds.length, 1);
  const splitPort = r.model.joint_ports.find((p) => p.id === r.portIds[0]);
  assert.deepEqual(splitPort.xyz_m, [2, 3, 0]);
  // PL-1 was at ratio 0.75 (x=3 m) -> falls in second segment (x=2..4 m) at local ratio 0.5
  const ld = r.model.interface_loads.find((l) => l.id === "PL-1");
  assert.equal(ld.target_id, r.memberIds[1]);
  assert.ok(Math.abs(ld.station_ratio - 0.5) < 1e-9);
  assert.deepEqual(ld.xyz_m, [3, 3, 0]);
  // Original i-end release preserved on first segment; internal split node is continuous
  const seg0 = r.model.members.find((x) => x.id === r.memberIds[0]);
  const seg1 = r.model.members.find((x) => x.id === r.memberIds[1]);
  assert.equal(seg0.releases_i[4], true);
  assert.equal(seg0.releases_j[4], false);
  assert.equal(seg1.releases_i[4], false);
  // Rejects too-short split distance
  assert.throws(() => planMemberSplit(m, { memberId: "M3", mode: "distance", distanceMm: 10 }), /20 mm/);
});

test("planBatchMemberReleases and planBatchMemberRotation update multiple members atomically", () => {
  const m = sampleModel();
  const rRel = planBatchMemberReleases(m, { memberIds: ["M1", "M2"], mode: "pin-both" });
  for (const id of ["M1", "M2"]) {
    const mm = rRel.model.members.find((x) => x.id === id);
    assert.deepEqual(mm.releases_i.slice(4), [true, true]);
    assert.deepEqual(mm.releases_j.slice(4), [true, true]);
    assert.notEqual(mm.pinned, true);
  }
  const rRot = planBatchMemberRotation(rRel.model, { memberIds: ["M1", "M2"], deltaDeg: 90 });
  assert.equal(rRot.model.members.find((x) => x.id === "M1").rotation_deg, 90);
  assert.equal(rRot.model.members.find((x) => x.id === "M2").rotation_deg, 0);
});

test("selectSimilarMembers filters by section, role, elevation, and failing utilization", () => {
  const m = sampleModel();
  assert.deepEqual(selectSimilarMembers(m, "M1", "section"), ["M1", "M2"]);
  assert.deepEqual(selectSimilarMembers(m, "M1", "role"), ["M1", "M2"]);
  assert.deepEqual(selectSimilarMembers(m, "M3", "elevation"), ["M3"]);
  const uMap = new Map([["M1", "pass"], ["M2", "fail"], ["M3", "fail"]]);
  assert.deepEqual(selectSimilarMembers(m, "M1", "failing", uMap), ["M2", "M3"]);
});

test("copy requires exact target and never installs physical resistance", () => {
  const m = sampleModel();
  const r = planCopyJointReleases(m, {
    sourceMemberId: "M3",
    sourceEnd: "i",
    targetEnds: [{ memberId: "M3", end: "j" }],
    includeConnectionCheck: true,
  });
  const m3 = r.model.members.find((x) => x.id === "M3");
  assert.deepEqual(m3.releases_j.slice(3), [false, true, true]);
  assert.notEqual(m3.pinned,true);
  assert.deepEqual(r.model.design_opts,m.design_opts);
  assert.deepEqual(r.connectionCandidates,[{status:'UNVERIFIED',sourceMemberId:'M3',sourceEnd:'i',sourcePortId:'P3',memberId:'M3',end:'j',portId:'P4'}]);
  m.design_opts.joint_connection_checks.push({member_id:'M3',end:'j',port_id:'P4',resistance_reference:'Verified existing'});
  const preserve=planCopyJointReleases(m,{sourceMemberId:'M3',sourceEnd:'i',targetEnds:[{memberId:'M3',end:'j'}],includeConnectionCheck:true});
  assert.deepEqual(preserve.model.design_opts,m.design_opts);
  assert.deepEqual(preserve.connectionCandidates,[]);
  assert.throws(()=>planCopyJointReleases(m,{sourceMemberId:'M3',sourceEnd:'i',targetEnds:[{memberId:'M2',end:'j'}]}),/different section/);
});

test('split holds legacy pins and vertical nodal weight; exact cut/near-cut action and external j connection are preserved',()=>{
 const m=sampleModel();
 m.members[2].pinned=true;
 const before=JSON.stringify(m);
 assert.throws(()=>planMemberSplit(m,{memberId:'M3'}),/legacy axial-only/i);
 assert.equal(JSON.stringify(m),before);
 m.members[2].pinned=false;
 assert.throws(()=>planMemberSplit(m,{memberId:'M1'}),/nodal self-weight/);
 m.interface_loads.push(
   {id:'cut',target_type:'member',target_id:'M3',xyz_m:[2,3,0],station_ratio:.5,action_reference:'interface',eccentricity_xyz_m:[0,.03,.07],actions_by_case:{T:{FY:-8,MX:2}}},
   {id:'near',target_type:'member',target_id:'M3',xyz_m:[2.0000000004,3,0],station_ratio:.5000000001,action_reference:'target',actions_by_case:{T:{FY:-1}}});
 m.design_opts.joint_connection_checks.push({member_id:'M3',end:'j',port_id:'P4',type:'bolt',parameters:{diameter_mm:20}});
 const s=planMemberSplit(m,{memberId:'M3'});
 assert.equal(s.model.interface_loads[1].target_type,'port');
 assert.deepEqual(s.model.interface_loads[1],{...m.interface_loads[1],target_type:'port',target_id:s.portIds[0],station_ratio:null});
 assert.equal(s.model.interface_loads[2].target_id,s.memberIds[1]);
 assert.deepEqual(s.model.interface_loads[2].xyz_m,m.interface_loads[2].xyz_m);
 const j=s.model.design_opts.joint_connection_checks.at(-1);
 assert.equal(j.reconfirm_required,true);assert.match(j.reconfirm_reason,/Reconfirm/);
 const {reconfirm_required,reconfirm_reason,...retained}=j;
 assert.deepEqual(retained,{...m.design_opts.joint_connection_checks.at(-1),member_id:s.memberIds[1]});
 for(const id of s.memberIds){
  const seg=s.model.members.find(x=>x.id===id);
  assert.deepEqual([seg.Le_x_m,seg.Le_y_m,seg.L_ltb_m,seg.provenance.physical_span_m],[4,4,4,4]);
 }
 assert.deepEqual(JSON.parse(JSON.stringify(s.model)),s.model);
});
test('batch bending pin preserves translations and torsion, refuses legacy pinned, and honours flexible port intent',()=>{
 const m=sampleModel();
 m.members[0].releases_i=[true,false,false,true,false,false];
 let x=planBatchMemberReleases(m,{memberIds:['M1'],mode:'pin-both'}).model.members[0];
 assert.deepEqual(x.releases_i,[true,false,false,true,true,true]);assert.deepEqual(x.releases_j,[false,false,false,false,true,true]);
 assert.notEqual(x.pinned,true);
 m.members[1].pinned=true;
 const before=JSON.stringify(m);
 assert.throws(()=>planBatchMemberReleases(m,{memberIds:['M1','M2'],mode:'fix-j'}),/legacy axial-only/i);
 assert.equal(JSON.stringify(m),before);
 m.members[1].pinned=false;
 m.joint_ports.find(p=>p.id==='P3').connection_kind='major_pin';
 assert.throws(()=>planBatchMemberReleases(m,{memberIds:['M3'],mode:'fix-i'}),/port intent/);
});
const bay={portIds:['P4','P1','P3','P2'],section:'EA',sections:[{name:'EA'}]};
test('X, K and knees create supported independent exact connections on a yaw-rotated rectangle',()=>{
 const m=sampleModel();m.metadata.include_self_weight=false;
 for(const p of m.joint_ports){const x=p.xyz_m[0];p.xyz_m=[9+.6*x,p.xyz_m[1]+2,7+.8*x];}
 for(const b of m.members)for(const e of ['i','j']){
   const p=m.joint_ports.find(x=>x.id===b['n'+e+'_port']);
   ['x','y','z'].forEach((k,i)=>b[k+e+'_m']=p.xyz_m[i]);
 }
 m.interface_loads=[];
 for(const pattern of ['x-brace','k-brace','knee-brace']){
  const r=planBayBracing(m,{...bay,pattern});
  assert.equal(r.memberIds.length,2);
  assert.equal(r.portIds.length,pattern==='x-brace'?0:pattern==='k-brace'?1:4);
  assert.throws(()=>planBayBracing(r.model,{...bay,pattern}),/already carries/);
  if(pattern==='k-brace') assert.equal(r.model.members.filter(x=>x.ni_port===r.portIds[0]||x.nj_port===r.portIds[0]).length,4);
  assert.ok(r.memberIds.every(id=>r.model.members.find(x=>x.id===id).pinned===false));
 }
});
test('nonplanar, skew, missing chord and repeated brace transactions are rejected',()=>{
 const m=sampleModel();
 m.joint_ports[3].xyz_m[2]=1;
 assert.throws(()=>planBayBracing(m,{...bay,pattern:'x-brace'}),/rectangular/);
 const k=sampleModel();k.members.pop();
 assert.throws(()=>planBayBracing(k,{...bay,pattern:'k-brace'}),/upper chord/);
 const l=sampleModel();l.joint_ports[3].xyz_m[0]=4.2;
 assert.throws(()=>planBayBracing(l,{...bay,pattern:'knee-brace'}),/right-angle/);
});

test('copy directional release compares actual global released subspace, including reversed rolled members',()=>{
 const m={...sampleModel(),joint_ports:[],members:[],supports:[],interface_loads:[],design_opts:{joint_connection_checks:[]}};
 const add=(id,z,reverse)=>{const a=[reverse?2:0,0,z],b=[reverse?0:2,0,z];m.joint_ports.push({id:id+'i',xyz_m:a,connection_kind:'rigid'},{id:id+'j',xyz_m:b,connection_kind:'rigid'});m.members.push({id,ni_port:id+'i',nj_port:id+'j',xi_m:a[0],yi_m:a[1],zi_m:a[2],xj_m:b[0],yj_m:b[1],zj_m:b[2],section:'UB 203x133x25',role:'beam',rotation_deg:30,releases_i:[false,false,false,false,id==='S',false],releases_j:[false,false,false,false,false,false]})};
 add('S',0,false);add('T',3,true);add('F',6,false);
 const before=JSON.stringify(m),options={sourceMemberId:'S',sourceEnd:'i'};
 const positive=planCopyJointReleases(m,{...options,targetEnds:[{memberId:'F',end:'i'}]});assert.deepEqual(positive.model.members[2].releases_i,[false,false,false,false,true,false]);
 assert.throws(()=>planCopyJointReleases(m,{...options,targetEnds:[{memberId:'T',end:'j'}]}),/different physical released rotational axis/);
 assert.throws(()=>planCopyJointReleases(m,{...options,targetEnds:[{memberId:'F',end:'i'},{memberId:'T',end:'j'}]}),/different physical released rotational axis/);assert.equal(JSON.stringify(m),before);
 // With zero roll, reversal has only harmless axis sign changes. With two
 // bending releases at nonzero roll, the physical transverse subspace is identical.
 for(const row of m.members)row.rotation_deg=0;
 assert.equal(planCopyJointReleases(m,{...options,targetEnds:[{memberId:'T',end:'j'}]}).model.members[1].releases_j[4],true);
 for(const row of m.members)row.rotation_deg=30;m.members[0].releases_i[5]=true;
 assert.deepEqual(planCopyJointReleases(m,{...options,targetEnds:[{memberId:'T',end:'j'}]}).model.members[1].releases_j.slice(4),[true,true]);
});
