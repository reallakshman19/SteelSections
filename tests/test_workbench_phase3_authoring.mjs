import { test } from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parseSectionCatalogue} from '../web/db-catalog.mjs';
import {
  stationPresetsForLength,
  roundStationMm,
  flangeEccentricityMm,
  createEquallySpacedMemberLoads,
  createMemberLoad,
} from '../web/workbench-load-editor.mjs';
import {
  applyAxisLock,
  formatDrawDelta,
  checkVerticalBeamHint,
  findMemberMidpointAndPerpSnaps,
} from '../web/workbench-canvas-authoring.mjs';
import { planBayBracing } from '../web/workbench-canvas-geometry.mjs';

const SECTIONS = [
  { name: 'UB 203x133x25', section_type: 'UB', mass_kg_m: 25.1, D_mm: 203.2, B_mm: 133.2 },
  { name: 'UC 152x152x30', section_type: 'UC', mass_kg_m: 30.0, D_mm: 157.6, B_mm: 152.9 },
  { name: 'CHS 88.9x5.0', section_type: 'CHS', mass_kg_m: 10.3, D_mm: 88.9, B_mm: 88.9 },
];

function bayModel() {
  return {
    schema: 'steel-sections/workbench-v2',
    project_id: 'phase3-test',
    code_basis: 'BS5950_BS8110_LEGACY',
    grade: 'S275',
    joint_ports: [
      { id: 'P1', xyz_m: [0, 0, 0], connection_kind: 'rigid' },
      { id: 'P2', xyz_m: [4, 0, 0], connection_kind: 'rigid' },
      { id: 'P3', xyz_m: [4, 3, 0], connection_kind: 'rigid' },
      { id: 'P4', xyz_m: [0, 3, 0], connection_kind: 'rigid' },
    ],
    members: [
      { id: 'C1', ni_port: 'P1', nj_port: 'P4', xi_m: 0, yi_m: 0, zi_m: 0, xj_m: 0, yj_m: 3, zj_m: 0, section: 'UC 152x152x30', role: 'column', rotation_deg: 0, pinned: false, releases_i: [false,false,false,false,false,false], releases_j: [false,false,false,false,false,false] },
      { id: 'C2', ni_port: 'P2', nj_port: 'P3', xi_m: 4, yi_m: 0, zi_m: 0, xj_m: 4, yj_m: 3, zj_m: 0, section: 'UC 152x152x30', role: 'column', rotation_deg: 0, pinned: false, releases_i: [false,false,false,false,false,false], releases_j: [false,false,false,false,false,false] },
      { id: 'B1', ni_port: 'P4', nj_port: 'P3', xi_m: 0, yi_m: 3, zi_m: 0, xj_m: 4, yj_m: 3, zj_m: 0, section: 'UB 203x133x25', role: 'beam', rotation_deg: 0, pinned: false, releases_i: [false,false,false,false,false,false], releases_j: [false,false,false,false,false,false] },
    ],
    supports: [],
    interface_loads: [],
    array_defs: [],
    array_instances: [],
    metadata: {},
  };
}

test('stationPresetsForLength and roundStationMm compute exact mm values', () => {
  assert.deepEqual(stationPresetsForLength(4000), { L2: 2000, L3: 4000 / 3, L4: 1000 });
  assert.equal(roundStationMm(1234, 50, 4000), 1250);
  assert.equal(roundStationMm(1234, 100, 4000), 1200);
  assert.equal(roundStationMm(3990, 100, 4000), 4000);
  assert.throws(()=>roundStationMm(-5,50,500),/outside/);
  assert.throws(()=>roundStationMm(520,50,500),/outside/);
  assert.throws(()=>roundStationMm(528,50,530),/Rounded station is outside/);
});

test('verified rolled flange datum transports a 10 kN axial action by exactly 101.6 mm once', () => {
  const model=bayModel(), beam=model.members[2];
  const csv=readFileSync(new URL('../data/bs_sections_catalog.csv',import.meta.url),'utf8');
  const row=parseSectionCatalogue(csv).find(r=>r.name===beam.section);
  assert.ok(row);
  const dims={h_mm:row.D*1000,b_mm:row.B*1000,sectionName:row.name,family:row.section_type,source:'repository-catalogue',faceBasis:'rolled-symmetric-centreline'};
  const top=flangeEccentricityMm(dims,'top',beam);
  assert.deepEqual(top,[0,101.6,0]);
  assert.deepEqual(flangeEccentricityMm(dims,'bottom',beam),[0,-101.6,0]);
  assert.deepEqual(flangeEccentricityMm(dims,'top',{...beam,xj_m:0,zj_m:-4}),top);
  const load=createMemberLoad(model,'B1',{id:'AX',label:'Axial at flange',end:'i',station_mm:500,interface_kind:'shoe',
    action_reference:'interface',eccentricity_xyz_mm:top,actions_by_case:{D:{FX:10}}}).interface_loads[0];
  assert.deepEqual(load.eccentricity_xyz_m,[0,0.1016,0]);
  assert.equal(load.actions_by_case.D.MZ,undefined); // canonical raw interface action
  assert.ok(Math.abs(-load.eccentricity_xyz_m[1]*load.actions_by_case.D.FX - (-1.016))<1e-14); // independent r×F
  for(const bad of [{...beam,rotated_90:true},{...beam,rotation_deg:undefined},{...beam,rotation_deg:90},{...beam,rotation_deg:0.1},{...beam,yj_m:3.000001},{...beam,xj_m:0,yj_m:4},{...beam,section:'UC 152x152x30'}])
    assert.throws(()=>flangeEccentricityMm(dims,'top',bad),/measured global/);
  for(const bad of [null,{...dims,source:'custom'},{...dims,b_mm:undefined},{...dims,family:'EA'},{...dims,h_mm:'203.2'}])
    assert.throws(()=>flangeEccentricityMm(bad,'top',beam),/Verified rolled/);
});

test('createEquallySpacedMemberLoads creates N atomic interior or fixed-spacing loads', () => {
  const m = bayModel();
  const r1 = createEquallySpacedMemberLoads(m, 'B1', {
    count: 3,
    mode: 'interior',
    action_reference: 'interface',
    eccentricity_xyz_mm: [0, 101.6, 0],
    actions_by_case: { D: { FY: -12 } },
  });
  assert.equal(r1.loadIds.length, 3);
  assert.deepEqual(r1.stationsMm, [1000, 2000, 3000]);
  assert.equal(r1.model.interface_loads.length, 3);
  assert.deepEqual(r1.model.interface_loads[1].xyz_m, [2, 3, 0]);
  assert.equal(m.interface_loads.length, 0);

  const r2 = createEquallySpacedMemberLoads(r1.model, 'B1', {
    count: 4,
    mode: 'fixed-spacing',
    startMm: 500,
    spacingMm: 800,
    actions_by_case: { T: { FX: 5 } },
  });
  assert.deepEqual(r2.stationsMm, [500, 1300, 2100, 2900]);
  assert.equal(r2.model.interface_loads.length, 7);

  assert.throws(() => createEquallySpacedMemberLoads(m, 'B1', {
    count: 5,
    mode: 'fixed-spacing',
    startMm: 500,
    spacingMm: 1000,
    actions_by_case: { D: { FY: -5 } },
  }), /exceed member length/);
});

test('repeat retains exact distinct stations, all signed components, custom case and explicit zeros', () => {
  const model=bayModel();
  Object.assign(model.members[2],{xi_m:.1,xj_m:.6});
  const options={count:3,mode:'fixed-spacing',startMm:499.9988,spacingMm:.0006,
    actions_by_case:{D:{FX:0,FY:-1,FZ:2,MX:-3,MY:0,MZ:4},'Hydro alt':{MZ:0}},action_reference:'interface',eccentricity_xyz_mm:[0,-101.6,0]};
  const r=createEquallySpacedMemberLoads(model,'B1',options);
  assert.ok(r.stationsMm.every((s,k)=>Math.abs(s-[499.9988,499.9994,500][k])<1e-12));
  assert.equal(new Set(r.model.interface_loads.map(x=>x.station_ratio)).size,3);
  assert.equal(r.model.interface_loads.at(-1).station_ratio,1);
  assert.deepEqual(r.model.interface_loads.at(-1).xyz_m,[.6,3,0]);
  assert.ok(r.model.interface_loads.every(x=>x.action_reference==='interface'&&x.eccentricity_xyz_m[1]===-.1016));
  for(const row of r.model.interface_loads)assert.deepEqual(row.actions_by_case,options.actions_by_case);
  assert.throws(()=>createEquallySpacedMemberLoads(model,'B1',{...options,startMm:-.0001,spacingMm:100}),/outside|before/);
  assert.throws(()=>createEquallySpacedMemberLoads(model,'B1',{...options,startMm:499.99881}),/exceed/);
  assert.throws(()=>createEquallySpacedMemberLoads(model,'B1',{...options,startMm:''}),/explicit finite/);
  assert.throws(()=>createEquallySpacedMemberLoads(model,'B1',{...options,startMm:250,spacingMm:1e-20}),/distinct/);
  assert.equal(model.interface_loads.length,0);
});

test('applyAxisLock, formatDrawDelta, and checkVerticalBeamHint', () => {
  assert.deepEqual(applyAxisLock([1, 2, 3], [4.5, 5.2, -1], 'X'), [4.5, 2, 3]);
  assert.deepEqual(applyAxisLock([1, 2, 3], [4.5, 5.2, -1], 'Y'), [1, 5.2, 3]);
  assert.deepEqual(applyAxisLock([1, 2, 3], [4.5, 5.2, -1], 'Z'), [1, 2, -1]);

  const d = formatDrawDelta([0, 0, 0], [3, 4, 0]);
  assert.equal(d.lengthMm, 5000);
  assert.equal(d.label, 'L=5000 mm (ΔX 3000, ΔY 4000, ΔZ 0)');

  assert.ok(checkVerticalBeamHint([0, 0, 0], [0, 3, 0], 'beam'));
  assert.equal(checkVerticalBeamHint([0, 0, 0], [0, 3, 0], 'column'), null);
  assert.equal(checkVerticalBeamHint([0, 3, 0], [4, 3, 0], 'beam'), null);
});

test('findMemberMidpointAndPerpSnaps detects midpoint and perpendicular foot', () => {
  const members = bayModel().members;
  // Simple orthographic XY projection: x -> x*100, y -> 400 - y*100
  const proj = ([x, y]) => [x * 100, 400 - y * 100];
  // Midpoint of B1 is (2, 3, 0) -> screen (200, 100)
  const mid = findMemberMidpointAndPerpSnaps(members, null, proj, 202, 101, 11);
  assert.equal(mid.kind, 'midpoint');
  assert.equal(mid.memberId, 'B1');
  assert.deepEqual(mid.xyz, [2, 3, 0]);

  // Perpendicular foot from (1, 0, 0) onto B1 is (1, 3, 0) -> screen (100, 100)
  const perp = findMemberMidpointAndPerpSnaps(members, [1, 0, 0], proj, 101, 102, 11);
  assert.equal(perp.kind, 'perpendicular');
  assert.equal(perp.memberId, 'B1');
  assert.deepEqual(perp.xyz, [1, 3, 0]);
  assert.equal(perp.distanceMm, 1000);
});

test('planBayBracing builds atomic X-brace, K-brace, and 45-degree knee braces', () => {
  const m = bayModel();

  const xRes = planBayBracing(m, { portIds: ['P1', 'P2', 'P3', 'P4'], pattern: 'x-brace', section: 'CHS 88.9x5.0', sections: SECTIONS });
  assert.equal(xRes.memberIds.length, 2);
  assert.equal(xRes.model.members.length, 5);
  assert.ok(xRes.model.members.slice(3).every(b => b.role === 'brace' && b.pinned === false && b.releases_i[3] === false && b.releases_j[3] === false && b.releases_i.slice(4).every(Boolean) && b.releases_j.slice(4).every(Boolean)));

  const kRes = planBayBracing(m, { portIds: ['P1', 'P2', 'P3', 'P4'], pattern: 'k-brace', section: 'CHS 88.9x5.0', sections: SECTIONS });
  assert.equal(kRes.portIds.length, 1);
  assert.equal(kRes.memberIds.length, 2);
  // B1 split into 2 segments + 2 columns + 2 chevron braces = 6 members
  assert.equal(kRes.model.members.length, 6);
  const apex = kRes.model.joint_ports.find(p => p.id === kRes.portIds[0]);
  assert.deepEqual(apex.xyz_m, [2, 3, 0]);

  const replay={portIds:['P1','P2','P3','P4'],section:'CHS 88.9x5.0',sections:SECTIONS};
  assert.throws(()=>planBayBracing(xRes.model,{...replay,pattern:'x-brace'}),/already carries/);
  const missing=structuredClone(m);missing.members=missing.members.filter(r=>r.id!=='B1');
  assert.throws(()=>planBayBracing(missing,{...replay,pattern:'k-brace'}),/upper chord/);
  const nodal=structuredClone(m);nodal.metadata={...nodal.metadata,include_self_weight:true};
  assert.throws(()=>planBayBracing(nodal,{...replay,pattern:'knee-brace'}),/nodal self-weight/);
  m.metadata={...m.metadata,include_self_weight:false};
  const kneeRes = planBayBracing(m, { portIds: ['P1', 'P2', 'P3', 'P4'], pattern: 'knee-brace', section: 'CHS 88.9x5.0', sections: SECTIONS, kneeOffsetMm: 600 });
  assert.equal(kneeRes.portIds.length, 4);
  assert.equal(kneeRes.memberIds.length, 2);
  // 2 columns split into 4 + 1 beam split twice into 3 + 2 knee braces = 9 members
  assert.equal(kneeRes.model.members.length, 9);
  for (const bid of kneeRes.memberIds) {
    const bm = kneeRes.model.members.find(x => x.id === bid);
    const lenMm = Math.round(Math.hypot(bm.xj_m - bm.xi_m, bm.yj_m - bm.yi_m, bm.zj_m - bm.zi_m) * 1000);
    assert.equal(lenMm, Math.round(600 * Math.SQRT2));
  }
});
