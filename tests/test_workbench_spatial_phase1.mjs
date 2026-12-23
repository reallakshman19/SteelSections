import test from "node:test";
import assert from "node:assert/strict";
import {
  cameraAxes,
  cssDeltaToSvg,
  zoomAroundPoint,
  isWorkplaneEdgeOn,
  spatialGlyphs,
  supportGlyphKind,
  memberReleaseEnds,
  memberLocalAxes,
} from "../web/workbench-spatial.mjs";

test("cssDeltaToSvg converts CSS drag deltas using SVG CTM scale", () => {
  assert.deepEqual(cssDeltaToSvg(20, -10, { a: 2, d: 0.5 }), [10, -20]);
  assert.deepEqual(cssDeltaToSvg(15, 30, null), [15, 30]);
  assert.deepEqual(cssDeltaToSvg(15, 30, { a: 0, d: NaN }), [15, 30]);
});

test("zoomAroundPoint keeps the screen point under the cursor fixed", () => {
  const W = 900, H = 520;
  const zoom = 1.5, nextZoom = 3.0;
  const pan = [40, -25];
  const sx = 680, sy = 140;
  // Recover world-projected offset u = (sx - W/2 - pan[0]) / zoom
  const u = (sx - W * 0.5 - pan[0]) / zoom;
  const v = (sy - H * 0.5 - pan[1]) / zoom;
  const nextPan = zoomAroundPoint(pan, zoom, nextZoom, sx, sy, W, H);
  const sxAfter = u * nextZoom + W * 0.5 + nextPan[0];
  const syAfter = v * nextZoom + H * 0.5 + nextPan[1];
  assert.ok(Math.abs(sxAfter - sx) < 1e-9);
  assert.ok(Math.abs(syAfter - sy) < 1e-9);
});

test("isWorkplaneEdgeOn detects parallel views for XZ, XY, and YZ planes", () => {
  const front = cameraAxes(0, 0);
  const left = cameraAxes(90, 0);
  const top = cameraAxes(0, 90);
  const iso = cameraAxes(35, 25);

  assert.equal(isWorkplaneEdgeOn(front, "XZ"), true);
  assert.equal(isWorkplaneEdgeOn(front, "YZ"), true);
  assert.equal(isWorkplaneEdgeOn(front, "XY"), false);

  assert.equal(isWorkplaneEdgeOn(left, "YZ"), false);
  assert.equal(isWorkplaneEdgeOn(left, "XY"), true);
  assert.equal(isWorkplaneEdgeOn(left, "XZ"), true);

  assert.equal(isWorkplaneEdgeOn(top, "XZ"), false);
  assert.equal(isWorkplaneEdgeOn(top, "XY"), true);

  assert.equal(isWorkplaneEdgeOn(iso, "XZ"), false);
  assert.equal(isWorkplaneEdgeOn(iso, "XY"), false);
  assert.equal(isWorkplaneEdgeOn(iso, "YZ"), false);
});

test("spatialGlyphs applies GLYPH_LIMIT after slice filtering", () => {
  // 250 ports spread across 25 Z stations (10 ports per station)
  const ports = [];
  for (let z = 0; z < 25; z++) {
    for (let x = 0; x < 10; x++) {
      ports.push({ id: `P_${z}_${x}`, xyz_m: [x, 0, z * 2] });
    }
  }
  const model = { joint_ports: ports, supports: [], interface_loads: [] };
  // Unfiltered exceeds 180 -> suppressed
  assert.deepEqual(spatialGlyphs(model), []);
  assert.deepEqual(spatialGlyphs(model, { axis: "all", station: 0, tol: 0.05 }), []);
  // Sliced to Z=4 has only 10 ports -> visible
  const sliced = spatialGlyphs(model, { axis: "Z", station: 4, tol: 0.05 });
  assert.equal(sliced.length, 10);
  assert.ok(sliced.every((g) => g.xyz[2] === 4));
  // Sliced to Y=0 still has 250 > 180 -> suppressed
  assert.deepEqual(spatialGlyphs(model, { axis: "Y", station: 0, tol: 0.05 }), []);
});

test("supportGlyphKind distinguishes fixed, pinned, guided, and unspecified", () => {
  assert.equal(supportGlyphKind({ restraint_6dof: [true, true, true, true, true, true] }), "fixed");
  assert.equal(supportGlyphKind({ restraint_6dof: [true, true, true, false, false, false] }), "pinned");
  assert.equal(supportGlyphKind({ restraint_6dof: [false, true, true, false, false, false] }), "guided");
  assert.equal(supportGlyphKind({ restraint_6dof: [true, true, true, true, false, false] }), "guided");
  assert.equal(supportGlyphKind({}), "unspecified");
  assert.equal(supportGlyphKind(null), "unspecified");
});

test("memberReleaseEnds detects bending releases without false positives on torsion-only", () => {
  assert.deepEqual(memberReleaseEnds({ releases_i: [false, false, false, false, true, true], releases_j: [false, false, false, false, false, false] }), { i: true, j: false });
  assert.deepEqual(memberReleaseEnds({ releases_i: [false, false, false, true, false, false], releases_j: [false, false, false, false, false, true] }), { i: false, j: true });
  assert.deepEqual(memberReleaseEnds({ pinned: true }), { i: true, j: true });
  assert.deepEqual(memberReleaseEnds({}), { i: false, j: false });
});

test("memberLocalAxes matches core/spatial_axes.py convention", () => {
  const approx = (a, b) => a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < 1e-9, `${v} != ${b[i]}`));

  // Horizontal beam along +X: x=[1,0,0], y=[0,1,0], z=[0,0,1]
  const beam = memberLocalAxes([0, 0, 0], [3, 0, 0], 0);
  approx(beam.x, [1, 0, 0]);
  approx(beam.y, [0, 1, 0]);
  approx(beam.z, [0, 0, 1]);

  // Vertical column along +Y: x=[0,1,0], z=[0,0,1], y=cross(z,x)=[-1,0,0]
  const col0 = memberLocalAxes([0, 0, 0], [0, 4, 0], 0);
  approx(col0.x, [0, 1, 0]);
  approx(col0.y, [-1, 0, 0]);
  approx(col0.z, [0, 0, 1]);

  // Vertical column rotated 90 deg about +x: y_rot = z0 = [0,0,1], z_rot = -y0 = [1,0,0]
  const col90 = memberLocalAxes([0, 0, 0], [0, 4, 0], 90);
  approx(col90.x, [0, 1, 0]);
  approx(col90.y, [0, 0, 1]);
  approx(col90.z, [1, 0, 0]);
});

import {
  workplaneGridSegments,
  memberFlangeSegments,
  formatMemberHoverSummary,
} from "../web/workbench-spatial.mjs";

test("workplaneGridSegments generates plane-aligned grid at exact offsetM", () => {
  const gXZ = workplaneGridSegments("XZ", 3.5, { min: [0, 0, 0], max: [6, 3, 4] }, 1);
  assert.ok(gXZ.segments.length >= 4);
  assert.ok(gXZ.segments.every(([a, b]) => a[1] === 3.5 && b[1] === 3.5));

  const gXY = workplaneGridSegments("XY", -1.25, null, 1);
  assert.ok(gXY.segments.every(([a, b]) => a[2] === -1.25 && b[2] === -1.25));

  const gYZ = workplaneGridSegments("YZ", 2.0, null, 1);
  assert.ok(gYZ.segments.every(([a, b]) => a[0] === 2.0 && b[0] === 2.0));
});

test("memberFlangeSegments offsets flanges along local y and respects rotation_deg", () => {
  const beam0 = { section:"UB test", xi_m: 0, yi_m: 0, zi_m: 0, xj_m: 4, yj_m: 0, zj_m: 0, rotation_deg: 0 };
  const dims={h_mm:200,b_mm:100,family:"UB",sectionName:"UB test",faceBasis:"rolled-symmetric-centreline",source:"repository-catalogue"};
  assert.deepEqual(memberFlangeSegments(beam0),[]);
  assert.deepEqual(memberFlangeSegments(beam0,{...dims,family:"EA"}),[]);
  assert.deepEqual(memberFlangeSegments({...beam0,rotated_90:true},dims),[]);
  assert.deepEqual(memberFlangeSegments(beam0,{...dims,sectionName:"UB other"}),[]);
  const segs0 = memberFlangeSegments(beam0, dims);
  assert.equal(segs0.length, 8); // 2 flange lines + 6 flange width ticks
  // Top flange at y = +0.1 m, bottom flange at y = -0.1 m
  assert.ok(Math.abs(segs0[0][0][1] - 0.1) < 1e-9);
  assert.ok(Math.abs(segs0[1][0][1] + 0.1) < 1e-9);

  // Rotated 90 deg: local y moves to +Z, so flange lines sit at z = +/-0.1 m
  const beam90 = { ...beam0, rotation_deg: 90 };
  const segs90 = memberFlangeSegments(beam90, dims);
  assert.ok(Math.abs(segs90[0][0][2] - 0.1) < 1e-9);
  assert.ok(Math.abs(segs90[1][0][2] + 0.1) < 1e-9);
});

test("formatMemberHoverSummary reports ID, section, length, and solved UR when present", () => {
  const m = { id: "M4", section: "UB 203x133x25", xi_m: 0, yi_m: 0, zi_m: 0, xj_m: 3, yj_m: 0, zj_m: 0 };
  assert.equal(formatMemberHoverSummary(m, null), "M4 · UB 203x133x25 · L 3000 mm");
  const solved = { steel_design: { members: { M4: { "Gov. UR": 0.842, Status: "PASS" } } } };
  assert.equal(formatMemberHoverSummary(m, solved), "M4 · UB 203x133x25 · L 3000 mm · UR 0.84 (PASS)");
  const lb = { steel_design: { members: { M4: { "Gov. UR": 1.12, Status: "FAIL", "Gov. UR is lower bound": true } } } };
  assert.equal(formatMemberHoverSummary(m, lb), "M4 · UB 203x133x25 · L 3000 mm · UR ≥ 1.12 (FAIL)");
});
