import {exactField,polyValue,bernstein} from "./member-diagram-fields.mjs";
import {isAiscReference} from "./aisc-benchmark-sections.mjs";
import {COMPONENT_MODES,componentLink} from "./workbench-component-overlay.mjs";
import {SIGNED_MODES,SIGNED_STYLES,signedColorBin,signedSourceLink} from "./workbench-signed-heatmap.mjs";
import {reportedURMetric,criticalURRows,urPaintLayers,urResultLink,UR_STYLES,UR_DEFAULT_BANDS,UR_METRICS,validateURBands,validateURRange} from "./workbench-ur-heatmap.mjs";
import {normalizeLabelConfig,filterLabelLinks,placeOverlayLabels,layoutLoadCues} from "./workbench-overlay-config.mjs";
import {modelOverlayLabels,overviewOverlayLabels,labelIdentity,labelCaption,compactLabelCaption} from "./workbench-overlay-links.mjs";
import { snapCanvasPlane, chooseProjectedPort, applyAxisLock, formatDrawDelta, findMemberMidpointAndPerpSnaps } from "./workbench-canvas-authoring.mjs";
import { selectedProjectedPath, createLatestLoadIndex } from "./workbench-selection-cache.mjs";
// Orthographic XYZ projection, batched 5-layer SVG paths, stable picking, workplane raycast & 5k+ optimization.
import { nodeTranslation, solvedReactions, utilizationFor, UTILIZATION_KEYS } from "./workbench-results-explorer.mjs";
import { memberHeatDatum, scopedMemberHeatDatum, heatFilterMatches, UR_STYLES as CLAUSE_UR_STYLES, placeHeatLabels, heatTitle } from "./workbench-utilization-overlay.mjs";
import {componentHeatData} from "./workbench-component-heat.mjs";
const NS = "http://www.w3.org/2000/svg";
const V = (x, y, z) => [x, y, z];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scaleVec = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const finite3 = (p) => Array.isArray(p) && p.length === 3 && Number.isFinite(p[0]) && Number.isFinite(p[1]) && Number.isFinite(p[2]);
const el = (tag, attrs = {}) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
};

const KIND_CODE = { foundation: 0, sleeper: 1, steel: 2, brace: 3 };
const POSES = {
  iso: [35, 25],
  rear_iso: [-145, 25],
  front: [0, 0],
  back: [180, 0],
  left: [90, 0],
  right: [-90, 0],
  top: [0, 90],
  bottom: [0, -90],
};

export function cameraAxes(yaw, pitch) {
  const a = (yaw * Math.PI) / 180;
  const b = (pitch * Math.PI) / 180;
  const ca = Math.cos(a), sa = Math.sin(a);
  const cb = Math.cos(b), sb = Math.sin(b);
  return {
    right: [ca, 0, -sa],
    up: [-sa * sb, cb, -ca * sb],
    depth: [sa * cb, sb, ca * cb],
  };
}

export function projectPoint(p, axes) {
  return [
    p[0] * axes.right[0] + p[1] * axes.right[1] + p[2] * axes.right[2],
    -(p[0] * axes.up[0] + p[1] * axes.up[1] + p[2] * axes.up[2]),
    p[0] * axes.depth[0] + p[1] * axes.depth[1] + p[2] * axes.depth[2],
  ];
}

export function cssDeltaToSvg(dx, dy, ctm) {
  const sx = ctm && Number.isFinite(ctm.a) && Math.abs(ctm.a) > 1e-6 ? ctm.a : 1;
  const sy = ctm && Number.isFinite(ctm.d) && Math.abs(ctm.d) > 1e-6 ? ctm.d : 1;
  return [dx / sx, dy / sy];
}

export function zoomAroundPoint(pan, zoom, nextZoom, sx, sy, width, height) {
  if (!Number.isFinite(zoom) || zoom <= 0 || !Number.isFinite(nextZoom) || nextZoom <= 0) return [pan[0], pan[1]];
  const k = nextZoom / zoom;
  return [
    (sx - width * 0.5) * (1 - k) + pan[0] * k,
    (sy - height * 0.5) * (1 - k) + pan[1] * k,
  ];
}

export function isWorkplaneEdgeOn(axes, plane = "XZ") {
  if (!axes?.depth) return false;
  const p = String(plane || "XZ").toUpperCase();
  const normIdx = p === "XY" ? 2 : p === "YZ" ? 0 : 1;
  return Math.abs(axes.depth[normIdx]) <= 1e-6;
}

export function supportGlyphKind(support) {
  const r = support?.restraint_6dof;
  if (!Array.isArray(r) || r.length !== 6 || r.some((v) => typeof v !== "boolean")) return "unspecified";
  if (r.every(Boolean)) return "fixed";
  if (r[0] && r[1] && r[2] && !r[3] && !r[4] && !r[5]) return "pinned";
  return "guided";
}

export function memberReleaseEnds(member) {
  if (!member) return { i: false, j: false };
  if (member.pinned === true) return { i: true, j: true };
  const hasBending = (flags) => Array.isArray(flags) && flags.length === 6 && Boolean(flags[4] || flags[5]);
  return { i: hasBending(member.releases_i), j: hasBending(member.releases_j) };
}

function cross3(a, b) {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
}

function norm3(v) {
  const len = Math.hypot(v[0], v[1], v[2]);
  return len > 0 ? [v[0] / len, v[1] / len, v[2] / len] : null;
}

// Matches core/spatial_axes.py: global Y vertical, local z horizontal at zero rotation.
export function memberLocalAxes(a, b, rotationDeg = 0) {
  if (!finite3(a) || !finite3(b)) return null;
  const x = norm3(sub(b, a));
  if (!x) return null;
  const horizontal = Math.hypot(x[0], x[2]);
  let z;
  if (horizontal <= 1e-12) {
    const seed = [0, 0, 1];
    const proj = dot(seed, x);
    z = norm3(sub(seed, scaleVec(x, proj)));
  } else {
    z = [-x[2] / horizontal, 0, x[0] / horizontal];
  }
  if (!z) return null;
  const y0 = norm3(cross3(z, x));
  if (!y0) return null;
  const z0 = cross3(x, y0);
  const rad = ((Number.isFinite(Number(rotationDeg)) ? Number(rotationDeg) : 0) * Math.PI) / 180;
  const c = Math.cos(rad), s = Math.sin(rad);
  return {
    x,
    y: add(scaleVec(y0, c), scaleVec(z0, s)),
    z: add(scaleVec(y0, -s), scaleVec(z0, c)),
  };
}

// The exact native local displacement field is transformed with the same
// verified member axes as the solver. An endpoint/interval mismatch holds the
// continuous shape and leaves only the separately labelled nodal chord.
export function recoveredWorldShape(result,member,combo,scale=1){
  const a=[member.xi_m,member.yi_m,member.zi_m],b=[member.xj_m,member.yj_m,member.zj_m],axis=memberLocalAxes(a,b,member.rotation_deg??0);
  if(!axis)return null;
  const fields=[0,1,2].map(i=>exactField(result,member.id,combo,"d",i));
  if(fields.some(f=>f.status!=="CONTINUOUS_LINEAR"))return null;
  const L=fields[0].L,base=sub(b,a),nodes=[nodeTranslation(result,member.ni_port,combo),nodeTranslation(result,member.nj_port,combo)];
  if(nodes.some(n=>!finite3(n)))return null;
  const rotate=v=>add(add(scaleVec(axis.x,v[0]/1000),scaleVec(axis.y,v[1]/1000)),scaleVec(axis.z,v[2]/1000));
  const world=(station,d)=>add(add(a,scaleVec(base,station/L)),scaleVec(rotate(d),scale));
  const disp=(cs,t)=>rotate(cs.map(c=>polyValue(c,t)));
  const near=(x,y)=>Math.hypot(...sub(x,y))<=1e-7+1e-8*Math.max(Math.hypot(...x),Math.hypot(...y));
  let prior=null;const paths=[];
  for(let i=0;i<fields[0].segments.length;i++){
    const segs=fields.map(f=>f.segments[i]);
    if(segs.some(s=>!s||s.x0!==segs[0].x0||s.x1!==segs[0].x1))return null;
    const {x0,x1}=segs[0],cs=segs.map(s=>s.c);
    if(!near(prior??nodes[0],disp(cs,0)))return null;
    prior=disp(cs,1);
    const degree=Math.max(...cs.map(c=>c.length-1));
    if(degree<=3){
      const bc=cs.map(c=>bernstein(c,3));
      paths.push({kind:"cubic",points:Array.from({length:4},(_,j)=>world(x0+(x1-x0)*j/3,bc.map(c=>c[j])))});
    }else{
      paths.push({kind:"samples",points:Array.from({length:25},(_,j)=>world(x0+(x1-x0)*j/24,cs.map(c=>polyValue(c,j/24))))});
    }
  }
  if(!prior||!near(prior,nodes[1])||paths.some(p=>!p.points.every(finite3)))return null;
  return paths;
}

export function workplaneGridSegments(plane = "XZ", offsetM = 0, bounds3d = null, stepM = 1) {
  const p = String(plane || "XZ").toUpperCase();
  const off = Number.isFinite(Number(offsetM)) ? Number(offsetM) : 0;
  const uIdx = p === "YZ" ? 2 : 0;
  const vIdx = p === "XY" ? 1 : p === "YZ" ? 1 : 2;
  const nIdx = p === "XY" ? 2 : p === "YZ" ? 0 : 1;
  const fallback = [-4, 4];
  const rawU = bounds3d ? [bounds3d.min[uIdx], bounds3d.max[uIdx]] : fallback;
  const rawV = bounds3d ? [bounds3d.min[vIdx], bounds3d.max[vIdx]] : fallback;
  const padU = Math.max(1, (rawU[1] - rawU[0]) * 0.15);
  const padV = Math.max(1, (rawV[1] - rawV[0]) * 0.15);
  const uMin = Math.floor(rawU[0] - padU), uMax = Math.ceil(rawU[1] + padU);
  const vMin = Math.floor(rawV[0] - padV), vMax = Math.ceil(rawV[1] + padV);
  const span = Math.max(uMax - uMin, vMax - vMin, 1);
  const minStep = Number.isFinite(Number(stepM)) && Number(stepM) > 0 ? Number(stepM) : 1;
  const rawStep = Math.max(minStep, span / 16);
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const norm = rawStep / mag;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag;
  const startU = Math.floor(uMin / step) * step;
  const endU = Math.ceil(uMax / step) * step;
  const startV = Math.floor(vMin / step) * step;
  const endV = Math.ceil(vMax / step) * step;
  const makePt = (u, v) => {
    const pt = [0, 0, 0];
    pt[uIdx] = u;
    pt[vIdx] = v;
    pt[nIdx] = off;
    return pt;
  };
  const segs = [];
  for (let u = startU, c = 0; u <= endU + step * 1e-6 && c < 30; u += step, c++) {
    segs.push([makePt(u, startV), makePt(u, endV)]);
  }
  for (let v = startV, c = 0; v <= endV + step * 1e-6 && c < 30; v += step, c++) {
    segs.push([makePt(startU, v), makePt(endU, v)]);
  }
  return { step, segments: segs, anchor: makePt(startU, startV) };
}

// Lightweight flange-orientation outline (two flange centrelines at +/-h/2 along local y,
// plus width ticks at +/-b/2 along local z) matching core/spatial_axes.py.
export function memberFlangeSegments(member, dims = null) {
  if (!member || member.rotated_90 || !dims ||
    !["UB","UC"].includes(dims.family) || dims.sectionName!==member.section ||
    !(dims.faceBasis==="rolled-symmetric-centreline"&&dims.source==="repository-catalogue" || isAiscReference(member.section)&&dims.faceBasis==="aisc-v16-elastic-centreline"&&dims.source==="pinned-project-aisc") ||
    !Number.isFinite(dims.h_mm) || dims.h_mm<=0 || !Number.isFinite(dims.b_mm) || dims.b_mm<=0) return [];
  const a = [member.xi_m, member.yi_m, member.zi_m];
  const b = [member.xj_m, member.yj_m, member.zj_m];
  const axes = memberLocalAxes(a, b, member.rotation_deg ?? 0);
  if (!axes) return [];
  const hM = dims.h_mm / 1000;
  const bM = dims.b_mm / 1000;
  const hy = scaleVec(axes.y, hM * 0.5);
  const hz = scaleVec(axes.z, bM * 0.5);
  const segs = [
    [add(a, hy), add(b, hy)],
    [sub(a, hy), sub(b, hy)],
  ];
  for (const t of [0.2, 0.5, 0.8]) {
    const mid = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
    const top = add(mid, hy);
    const bot = sub(mid, hy);
    segs.push([sub(top, hz), add(top, hz)], [sub(bot, hz), add(bot, hz)]);
  }
  return segs;
}

export function formatMemberHoverSummary(member, result = null) {
  if (!member) return "";
  const a = [member.xi_m, member.yi_m, member.zi_m];
  const b = [member.xj_m, member.yj_m, member.zj_m];
  const lenMm = finite3(a) && finite3(b) ? Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) * 1000 : NaN;
  const parts = [member.id, member.section || "section unset"];
  if (Number.isFinite(lenMm)) parts.push(`L ${Math.round(lenMm)} mm`);
  if (result) {
    const u = utilizationFor(result, member.id);
    if (u.ur !== null) parts.push(`UR ${u.lowerBound ? "≥ " : ""}${u.ur.toFixed(2)} (${u.status})`);
    else if (u.status) parts.push(u.status);
  }
  return parts.join(" · ");
}

function addBox(lines, id, kind, center, dx, dy, dz) {
  const v = [];
  for (const a of [-1, 1]) {
    for (const b of [-1, 1]) {
      for (const c of [-1, 1]) {
        v.push(add(center, add(scaleVec(dx, a), add(scaleVec(dy, b), scaleVec(dz, c)))));
      }
    }
  }
  const radius = Math.hypot(
    Math.hypot(dx[0], dx[1], dx[2]),
    Math.hypot(dy[0], dy[1], dy[2]),
    Math.hypot(dz[0], dz[1], dz[2])
  );
  let edgeIdx = 0;
  for (let i = 0; i < 8; i++) {
    for (const step of [1, 2, 4]) {
      if ((i & step) === 0) {
        // Mark bottom/plan outline diagonals & outer primary frame edges (first 4 edges) as overview-primary
        lines.push({ id, kind, a: v[i], b: v[i | step], boxRadius: radius, primary: edgeIdx < 2 });
        edgeIdx++;
      }
    }
  }
}

export function sceneLines(model) {
  const lines = [];
  for (const m of model?.members || []) {
    const a = V(m.xi_m, m.yi_m, m.zi_m);
    const b = V(m.xj_m, m.yj_m, m.zj_m);
    if (finite3(a) && finite3(b)) {
      lines.push({ id: m.id, kind: m.role === "brace" ? "brace" : "steel", a, b, boxRadius: 0, primary: true });
    }
  }
  const supports = new Map((model?.supports || []).map((s) => [s.id, s]));
  for (const f of model?.foundations || []) {
    const ss = (f.support_ids || []).map((id) => supports.get(id)).filter((s) => s && finite3(s.xyz_m));
    if (
      !ss.length ||
      !Array.isArray(f.center_xz_m) ||
      !f.center_xz_m.every(Number.isFinite) ||
      ss.some((s) => Math.abs(s.xyz_m[1] - ss[0].xyz_m[1]) > 1e-6) ||
      ![f.B_m, f.L_m, f.h_m, f.pedestal_m, f.pedestal_h_m].every((x) => Number.isFinite(x) && x > 0)
    ) {
      continue;
    }
    const y = ss[0].xyz_m[1];
    const [x, z] = f.center_xz_m;
    addBox(lines, f.id, "foundation", V(x, y - f.pedestal_h_m - f.h_m / 2, z), V(f.B_m / 2, 0, 0), V(0, f.h_m / 2, 0), V(0, 0, f.L_m / 2));
    for (const s of ss) {
      addBox(lines, f.id, "foundation", V(s.xyz_m[0], y - f.pedestal_h_m / 2, s.xyz_m[2]), V(f.pedestal_m / 2, 0, 0), V(0, f.pedestal_h_m / 2, 0), V(0, 0, f.pedestal_m / 2));
    }
  }
  for (const s of model?.sleepers || []) {
    const a = s.p1_xyz_m;
    const b = s.p2_xyz_m;
    if (!finite3(a) || !finite3(b)) continue;
    const d = sub(b, a);
    const h = Math.hypot(d[0], d[2]);
    if (h > 0 && Math.abs(d[1]) < 1e-6 && [s.width_m, s.depth_m].every((x) => Number.isFinite(x) && x > 0)) {
      addBox(lines, s.id, "sleeper", scaleVec(add(a, b), 0.5), scaleVec(d, 0.5), V(0, s.depth_m / 2, 0), V((-d[2] * s.width_m) / (2 * h), 0, (d[0] * s.width_m) / (2 * h)));
    } else {
      lines.push({ id: s.id, kind: "sleeper", a, b, boxRadius: 0, primary: true });
    }
  }
  return lines;
}

export function projectedScene(lines, axes, width, height, zoom = 1, pan = [0, 0]) {
  let lo0 = Infinity, lo1 = Infinity, hi0 = -Infinity, hi1 = -Infinity;
  const projected = lines.map((l) => {
    const a = projectPoint(l.a, axes);
    const b = projectPoint(l.b, axes);
    if (a[0] < lo0) lo0 = a[0];
    if (b[0] < lo0) lo0 = b[0];
    if (a[0] > hi0) hi0 = a[0];
    if (b[0] > hi0) hi0 = b[0];
    if (a[1] < lo1) lo1 = a[1];
    if (b[1] < lo1) lo1 = b[1];
    if (a[1] > hi1) hi1 = a[1];
    if (b[1] > hi1) hi1 = b[1];
    return { ...l, a, b };
  });
  if (!projected.length) return [];
  const s = zoom * Math.min((width - 46) / Math.max(0.01, hi0 - lo0), (height - 46) / Math.max(0.01, hi1 - lo1));
  const cx = (lo0 + hi0) * 0.5;
  const cy = (lo1 + hi1) * 0.5;
  const hw = width * 0.5 + pan[0];
  const hh = height * 0.5 + pan[1];
  const out = [];
  for (const l of projected) {
    const ax = (l.a[0] - cx) * s + hw;
    const ay = (l.a[1] - cy) * s + hh;
    const bx = (l.b[0] - cx) * s + hw;
    const by = (l.b[1] - cy) * s + hh;
    if (Math.max(ax, bx) >= -2 && Math.min(ax, bx) <= width + 2 && Math.max(ay, by) >= -2 && Math.min(ay, by) <= height + 2) {
      out.push({ ...l, a: [ax, ay, l.a[2]], b: [bx, by, l.b[2]] });
    }
  }
  return out;
}

export function screenToWorkplane(sx, sy, camera, width, height, plane = "XZ", offsetM = 0) {
  const { axes, s, cx, cy, pan } = camera;
  if (!Number.isFinite(s) || s <= 0) return null;
  const uCam = (sx - width * 0.5 - pan[0]) / s + cx;
  const vCam = -((sy - height * 0.5 - pan[1]) / s + cy);
  const p = String(plane || "XZ").toUpperCase();
  const normIdx = p === "XY" ? 2 : p === "YZ" ? 0 : 1;
  const denom = axes.depth[normIdx];
  if (Math.abs(denom) <= 1e-6) return null;
  const num = offsetM - uCam * axes.right[normIdx] - vCam * axes.up[normIdx];
  const t = num / denom;
  const r = [
    uCam * axes.right[0] + vCam * axes.up[0] + t * axes.depth[0],
    uCam * axes.right[1] + vCam * axes.up[1] + t * axes.depth[1],
    uCam * axes.right[2] + vCam * axes.up[2] + t * axes.depth[2],
  ];
  r[normIdx] = Number(offsetM);
  return r.map((x) => Math.round(x * 1e6) / 1e6);
}

function pointSegDist(px, py, ax, ay, bx, by) {
  const dx = bx - ax;
  const dy = by - ay;
  const den = dx * dx + dy * dy;
  const t = den > 0 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / den)) : 0;
  return Math.hypot(px - ax - t * dx, py - ay - t * dy);
}

function pointMatchesSlice(point, slice) {
  if (!slice?.axis || slice.axis === "all") return true;
  const coord = slice.axis === "X" ? 0 : slice.axis === "Y" ? 1 : 2;
  return Math.abs(point[coord] - Number(slice.station)) <= Number(slice.tol ?? 0.05);
}

function lineMatchesSlice(line, slice) {
  return pointMatchesSlice(line.a, slice) || pointMatchesSlice(line.b, slice);
}

const NAV_THRESHOLD_CSS_PX = 3;
const PRIMARY_BUTTON = 0;
const MIDDLE_BUTTON = 1;
const GLYPH_LIMIT = 180;
const GLYPH_COLLECTIONS = ["joint_ports", "supports", "interface_loads"];
const MODEL_COLLECTIONS = ["members", "foundations", "sleepers", ...GLYPH_COLLECTIONS];
const entityKindForLine = line => line.kind === "foundation" ? "foundations" : line.kind === "sleeper" ? "sleepers" : "members";
const entityKey = (kind, id) => kind + ":" + id;

export function findSpatialEntity(model, id, kind = null) {
  if (!id) return null;
  for (const group of kind ? MODEL_COLLECTIONS.filter(k => k === kind) : MODEL_COLLECTIONS) {
    const entity = model?.[group]?.find(row => row.id === id);
    if (entity) return { id, kind: group, entity };
  }
  return null;
}

// A displayed arrow is a direction cue, not a magnitude-scaled vector.
export function loadForceCue(load,caseId,axes) {
  const a=load?.actions_by_case?.[caseId];
  if (!a || !axes) return null;
  const f=[a.FX??0,a.FY??0,a.FZ??0];
  if(!finite3(f))return null;
  const magnitude=Math.hypot(...f);
  if(!magnitude)return null;
  const [x,y]=projectPoint(f,axes),projected=Math.hypot(x,y);
  const interfaceDatum=load.action_reference==="interface" && finite3(load.eccentricity_xyz_m);
  return {magnitude,unit:projected>magnitude*1e-6?[x/projected,y/projected]:null,
    point:interfaceDatum?add(load.xyz_m,load.eccentricity_xyz_m):load.xyz_m};
}

/** Case-specific visible applied-action cue; no force arrow is drawn for a
 * moment-only case, and no signed moment is inferred from components. */
export function loadActionCue(load,caseId,axes){
  const a=load?.actions_by_case?.[caseId];if(!a||!axes)return null;
  const moments=['MX','MY','MZ'].map(k=>a[k]??null);
  if(moments.some(v=>v!==null&&!Number.isFinite(v)))return null;
  const force=loadForceCue(load,caseId,axes);
  if(!force&&!moments.some(v=>v!==null&&v!==0))return null;
  const interfaceDatum=load.action_reference==="interface"&&finite3(load.eccentricity_xyz_m);
  return {...(force??{magnitude:0,unit:null,point:interfaceDatum?add(load.xyz_m,load.eccentricity_xyz_m):load.xyz_m}),moments};
}

export function spatialGlyphs(model, slice = null) {
  const sliced = Boolean(slice?.axis && slice.axis !== "all");
  if (!sliced && GLYPH_COLLECTIONS.reduce((n, kind) => n + (model?.[kind]?.length || 0), 0) > GLYPH_LIMIT) return [];
  const out = [];
  for (const kind of GLYPH_COLLECTIONS) {
    for (const entity of model?.[kind] || []) {
      if (!finite3(entity.xyz_m)) continue;
      if (sliced && !pointMatchesSlice(entity.xyz_m, slice)) continue;
      out.push({ id: entity.id, kind, xyz: entity.xyz_m });
      if (out.length > GLYPH_LIMIT) return [];
    }
  }
  return out;
}

export function packLinesForSlice(rawLines, slice) {
  const active = slice && slice.axis && slice.axis !== "all" ? rawLines.filter((l) => lineMatchesSlice(l, slice)) : rawLines;
  const n = active.length;
  const coords = new Float64Array(n * 6);
  const kinds = new Uint8Array(n);
  const boxRadius = new Float32Array(n);
  const primary = new Uint8Array(n);
  const entityIdx = new Int32Array(n);
  const idList = [];
  const kindList = [];
  const idToIdx = new Map();

  for (let i = 0; i < n; i++) {
    const l = active[i];
    const base = i * 6;
    coords[base] = l.a[0];
    coords[base + 1] = l.a[1];
    coords[base + 2] = l.a[2];
    coords[base + 3] = l.b[0];
    coords[base + 4] = l.b[1];
    coords[base + 5] = l.b[2];
    kinds[i] = KIND_CODE[l.kind] ?? 2;
    boxRadius[i] = l.boxRadius || 0;
    primary[i] = l.primary ? 1 : 0;
    const kind = entityKindForLine(l);
    const key = entityKey(kind, l.id);
    let ei = idToIdx.get(key);
    if (ei === undefined) {
      ei = idList.length;
      idList.push(l.id);
      kindList.push(kind);
      idToIdx.set(key, ei);
    }
    entityIdx[i] = ei;
  }
  return { count: n, coords, kinds, boxRadius, primary, entityIdx, idList, kindList, idToIdx, screenBuf: new Float32Array(n * 4) };
}

export function createSpatialView(host, optsOrOnSelect) {
  const opts = typeof optsOrOnSelect === "function" ? { onSelect: optsOrOnSelect } : (optsOrOnSelect || {});
  const onSelect = opts.onSelect || (() => {});
  const onMultiSelect = opts.onMultiSelect || null;
  const onLabelActivate=opts.onLabelActivate||(()=>{}), onLabelHover=opts.onLabelHover||(()=>{});
  const onContext = opts.onContext;
  const onHover = opts.onHover || (() => {});
  const onStatus = opts.onStatus || (() => {});
  const onResultSelect=opts.onResultSelect||null;
  const onViewChange = opts.onViewChange || (() => {});
  const getSectionDims = opts.getSectionDims || (() => null);
  const onWorkplaneClick = opts.onWorkplaneClick || (() => {});
  const onSectionDrop=opts.onSectionDrop;const onPortMove=opts.onPortMove;const onMemberPoint=opts.onMemberPoint;
  const W = Number(opts.width || 900);
  const H = Number(opts.height || 520);

  const svg = el("svg", {
    viewBox: `0 0 ${W} ${H}`,
    role: "img",
    "aria-label": "Orthographic XYZ structural model",
    width: "100%",
    "touch-action": "none",
  });
  svg.style.touchAction = "none";
  svg.style.userSelect = "none";
  svg.style.webkitUserSelect = "none";
  if (onContext) svg.setAttribute("tabindex", "0");

  const colors = { foundation: "#a59b8b", sleeper: "#b77932", steel: "#193e62", brace: "#15938b", selected: "#dc2626" };
  const viewportGroup = el("g", { "data-layer": "viewport" });
  viewportGroup.style.willChange = "transform";
  const paths = [];
  const layerOrder = ["foundation", "sleeper", "steel", "brace", "selected"];
  for (const k of layerOrder) {
    const p = el("path", {
      fill: "none",
      stroke: colors[k],
      "stroke-width": k === "selected" ? 4 : k === "steel" ? 2.4 : 1.5,
      "stroke-linecap": k === "selected" ? "round" : "butt",
    });
    paths.push(p);
    viewportGroup.append(p);
  }
  const resultLayer=el("g",{"data-layer":"result-overlay","pointer-events":"none"});
  let resultOverlay=null;
  let resultPaths={};
  let heatCandidates=[];
  const heatPointLayer=el("g",{"data-layer":"component-heat-markers","pointer-events":"none","aria-label":"Scoped connection markers at actual model points"});
  const heatLabelsLayer=el("g",{"data-layer":"utilization-labels","aria-label":"Current governing member utilization labels"});
  const heatCountLayer=el("text",{"data-layer":"utilization-label-count","pointer-events":"none",x:8,y:H-8,fill:"#26384a","font-weight":"600","paint-order":"stroke",stroke:"#fff","stroke-width":"3","visibility":"hidden"});
  function removeHeatLabels(){heatCandidates=[];heatPointLayer.replaceChildren();heatLabelsLayer.replaceChildren();heatCountLayer.textContent="";heatCountLayer.setAttribute("visibility","hidden");}

  function initResultLayer(mode){
    resultLayer.replaceChildren();
    resultPaths={};removeHeatLabels();
    paths[4].setAttribute("stroke",["utilization","ur","utilization_heat"].includes(mode)?"#81bce8":colors.selected);
    paths[4].setAttribute("stroke-width",["utilization","ur","utilization_heat"].includes(mode)?"7":"4");
    if(mode==="off"){resultLayer.remove();return;}
    resultLayer.setAttribute("data-overlay-mode",mode);
    resultLayer.setAttribute("aria-label",mode==="utilization_heat"?"Fixed-scale governing member utilization heat map; scope not design approval": mode==="deflection"?"Native recovered linear member curves where available; dashed nodal fallback for withheld fields":
      mode==="reactions"?"Signed global support force arrows":mode==="ur"?"Reported numerical steel UR with independent status patterns":SIGNED_MODES.includes(mode)?"Exact signed sample markers, no interpolated shape":COMPONENT_MODES.includes(mode)?"Exact component-specific result markers; joint face markers at canonical port":"Member utilization and review status");
    const styles=mode==="utilization_heat"?CLAUSE_UR_STYLES:mode==="utilization"?UTILIZATION_KEYS:mode==="ur"?UR_STYLES:SIGNED_MODES.includes(mode)||mode==="joint-face"?SIGNED_STYLES:COMPONENT_MODES.includes(mode)?{...UR_STYLES,...UTILIZATION_KEYS}:mode==="deflection"?
      {deflection:{stroke:"#6e41a5",dash:"5 4"},deflection_curve:{stroke:"#6e41a5",dash:"none"}}:{reactions:{stroke:"#2058a5",dash:"none"}};
    for(const [k,v]of (mode==="ur"?Object.entries(styles).sort(([a],[b])=>Number(["fail","review","lower"].includes(a))-Number(["fail","review","lower"].includes(b))):Object.entries(styles))){
      const path=el("path",{fill:"none",stroke:v.stroke,"stroke-dasharray":v.dash??"none","stroke-width":mode==="utilization_heat"?"3.2":mode==="ur"&&["review","lower"].includes(k)?"1.6":mode==="ur"&&k==="fail"?"3.6":"2.8","data-result-kind":k,...(mode==="utilization_heat"?{"vector-effect":"non-scaling-stroke"}:{})});
      resultPaths[k]=path;resultLayer.append(path);
    }
    if(["utilization","ur","utilization_heat",...SIGNED_MODES,...COMPONENT_MODES].includes(mode))viewportGroup.append(resultLayer);else viewportGroup.insertBefore(resultLayer,paths[4]);
  }
  function dropResultLayer(){
    if(resultOverlay){resultOverlay=null;initResultLayer("off");return true;}
    return false;
  }
  const workplaneGridLayer = el("g", { "data-layer": "workplane-grid", "pointer-events": "none", visibility: "hidden", "aria-label": "Active workplane reference grid" });
  const workplaneGridPath = el("path", { fill: "none", stroke: "#cbd5e1", "stroke-width": 0.9, "stroke-dasharray": "3 3" });
  const workplaneGridLabel = el("text", { "font-size": 10.5, "font-weight": 600, fill: "#64748b", stroke: "#ffffff", "stroke-width": 2.5, "paint-order": "stroke" });
  workplaneGridLayer.append(workplaneGridPath, workplaneGridLabel);
  svg.append(workplaneGridLayer, viewportGroup);

  // Single <g> overlay preserves exact count of 5 top-level <path> elements.
  const overlay = el("g", { "data-layer": "overlay" });
  const snapRing = el("circle", { r: 6, fill: "none", stroke: "#d97706", "stroke-width": 2, visibility: "hidden" });
  const startRing = el("circle", { r: 6, fill: "#2563eb", "fill-opacity": 0.25, stroke: "#2563eb", "stroke-width": 2, visibility: "hidden" });
  const previewLine = el("line", { stroke: "#2563eb", "stroke-width": 2, "stroke-dasharray": "6 4", visibility: "hidden" });
  const glyphLayer = el("g", { "data-layer": "entity-glyphs", "aria-label": "Canonical support, joint port and load location markers" });
  const loadCueCount=el("text",{"data-layer":"load-cue-count","pointer-events":"none",x:8,y:17,"font-size":11,"font-weight":"600",fill:"#715014",stroke:"#fff","paint-order":"stroke","stroke-width":"3",visibility:"hidden"});
  const lineLoadLayer=el("g",{"data-layer":"native-line-loads","aria-label":"Native member line loads, arrows are visual samples of intensity only","pointer-events":"none"});
  const physicalStubLayer=el("g",{"data-layer":"physical-stubs","aria-label":"Physical stub geometry condensed to equivalent analytical loads; not frame members","pointer-events":"none"});
  const authorDimensions=el("g",{"data-layer":"author-dimensions","pointer-events":"none","aria-label":"Selected member actual centreline length and endpoint grips"});
  overlay.append(lineLoadLayer,physicalStubLayer,glyphLayer,authorDimensions, previewLine, startRing, snapRing,heatPointLayer,heatLabelsLayer,heatCountLayer,loadCueCount);
  const labelLayer=el("g",{"data-layer":"interactive-input-labels","aria-label":"Selected entity input shortcuts"});
  const labelLeaderLayer=el("g",{"data-layer":"input-label-leaders","pointer-events":"none"});
  overlay.append(labelLeaderLayer,labelLayer);
  let labelsEnabled=false, labelNodes=[], labelSignature="", labelHighlight=null, occupiedInputLabels=[];
  const labelPreviews=new Map();
  let cachedLabelModel=null,cachedLabelKind=null,cachedLabelId=null,cachedLabelLinks=[];
  let labelConfig=normalizeLabelConfig(),labelCountModel=null,labelEntityCounts=new Map();
  function labelAnchor(kind,row){
    if(kind==="members")return [(row.xi_m+row.xj_m)/2,(row.yi_m+row.yj_m)/2,(row.zi_m+row.zj_m)/2];
    return row.xyz_m;
  }
  function labelVisible(kind,row){
    return kind==="members"?packed.idToIdx.has(entityKey("members",row.id)):finite3(row.xyz_m)&&pointMatchesSlice(row.xyz_m,sliceFilter);
  }
  function updateInputLabels(){
    const picked=findSpatialEntity(currentModel,selectedId,selectedKind);
    const enabled=labelsEnabled&&lastCamState&&(toolMode==="select"||toolMode==="move-port"&&selectedKind==="joint_ports");
    let candidates=[];
    const validCritical=row=>resultOverlay?.mode==="ur"?resultOverlay.critical.has(row.id):analysisResult&&["fail","review"].includes(utilizationFor(analysisResult,row.id).category);
    const resultLink=(kind,row)=>kind==="members"&&resultOverlay?.mode==="ur"&&resultOverlay.urRows.has(row.id)?urResultLink(row,resultOverlay.urRows.get(row.id)):null;
    const anchorFor=(kind,row)=>{
      if(!labelVisible(kind,row))return null;
      const center=labelAnchor(kind,row);if(!finite3(center))return null;
      const xy=projectWorldPoint(center,lastCamState);return xy[0]>=0&&xy[0]<=W&&xy[1]>=0&&xy[1]<=H?xy:null;
    };
    if(enabled&&toolMode==="select"&&labelConfig.groups.includes("results")&&resultOverlay?.signedState){
      const v=resultOverlay.signedState,selectedPort=selectedKind==="supports"?picked?.entity?.port_id:selectedKind==="joint_ports"?selectedId:null;
      const selectedRows=selectedKind==="members"?v.byEntity.get("members\u0000"+selectedId):selectedPort?v.byEntity.get("joint_ports\u0000"+selectedPort):null;
      let rows=labelConfig.scope==="selected"?(selectedRows??[]):labelConfig.scope==="critical"?resultOverlay.signedRank:v.rows;
      // Selected samples first; for overview, cap only after actual viewport/slice culling.
      if(labelConfig.scope==="visible"&&selectedRows?.length){const selectedSet=new Set(selectedRows);rows=[...selectedRows,...rows.filter(s=>!selectedSet.has(s))];}
      for(const sample of rows){
        if(candidates.length>=labelConfig.density*3)break;
        if(!finite3(sample.anchor)||!pointMatchesSlice(sample.anchor,sliceFilter))continue;
        const bin=signedColorBin(sample.value,v.scale);if(resultOverlay.statusFilter&&bin!==resultOverlay.statusFilter)continue;
        const xy=projectWorldPoint(sample.anchor,lastCamState);if(xy[0]<0||xy[0]>W||xy[1]<0||xy[1]>H)continue;
        const kind=sample.quantity==="station"?"members":"joint_ports",entity=resultOverlay.signedEntities.get(kind+"\u0000"+sample.id);if(!entity)continue;
        candidates.push({link:signedSourceLink(entity,sample),anchor:xy,overview:true});
      }
    }
    if(enabled&&toolMode==="select"&&labelConfig.groups.includes("results")&&resultOverlay?.componentState){
      const v=resultOverlay.componentState,selectedRows=selectedKind==="joint_ports"?v.rows.filter(r=>r.portId===selectedId):v.byEntity.get(selectedKind+"\u0000"+selectedId)??[];
      let rows=labelConfig.scope==="selected"?selectedRows:labelConfig.scope==="critical"?v.rows.filter(r=>["FAIL","REVIEW"].includes(r.status)||r.unit==="UR"&&r.value>1):v.rows;
      if(labelConfig.scope==="visible"&&selectedRows.length){const set=new Set(selectedRows);rows=[...selectedRows,...rows.filter(r=>!set.has(r))];}
      for(const row of rows){
        if(candidates.length>=labelConfig.density*3)break;
        if(!finite3(row.anchor)||!pointMatchesSlice(row.anchor,sliceFilter)||resultOverlay.statusFilter&&row.paintKey!==resultOverlay.statusFilter)continue;
        const xy=projectWorldPoint(row.anchor,lastCamState);if(xy[0]<0||xy[0]>W||xy[1]<0||xy[1]>H)continue;
        candidates.push({link:componentLink(row),anchor:xy,overview:true});
      }
    }
    const modelGroups=labelConfig.groups.some(g=>g!=="results");
    if(enabled&&picked&&(modelGroups||resultOverlay?.mode==="ur")&&(selectedKind!=="members"||selectedIds.size===1)&&
      (labelConfig.scope!=="critical"||selectedKind==="members"&&validCritical(picked.entity))){
      const xy=anchorFor(selectedKind,picked.entity);
      if(xy){
        if(cachedLabelModel!==currentModel||cachedLabelKind!==selectedKind||cachedLabelId!==selectedId){
          cachedLabelModel=currentModel;cachedLabelKind=selectedKind;cachedLabelId=selectedId;cachedLabelLinks=modelOverlayLabels(currentModel,selectedKind,selectedId);
        }
        candidates.push(...filterLabelLinks([resultLink(selectedKind,picked.entity),...(modelGroups?cachedLabelLinks:[])].filter(Boolean),labelConfig).map(link=>({link,anchor:xy})));
      }
    }
    if(enabled&&toolMode==="select"&&labelConfig.scope!=="selected"&&(modelGroups||resultOverlay?.mode==="ur")){
      const kinds=labelConfig.scope==="critical"?["members"]:["members","joint_ports","supports","interface_loads"];
      for(const kind of kinds){
        if(candidates.length>=labelConfig.density*3)break;
        const rows=currentModel?.[kind]??[];
        if(labelCountModel!==currentModel){labelCountModel=currentModel;labelEntityCounts=new Map();}
        if(!labelEntityCounts.has(kind)){const counts=new Map();for(const row of rows)counts.set(row.id,(counts.get(row.id)??0)+1);labelEntityCounts.set(kind,counts);}
        const counts=labelEntityCounts.get(kind);
        for(const row of rows){
          if(candidates.length>=labelConfig.density*3)break;
          if(counts.get(row.id)!==1||kind===selectedKind&&row.id===selectedId||labelConfig.scope==="critical"&&!validCritical(row))continue;
          const xy=anchorFor(kind,row);if(!xy)continue;
          candidates.push(...filterLabelLinks([resultLink(kind,row),...(modelGroups?overviewOverlayLabels(currentModel,kind,row):[])].filter(Boolean),labelConfig,true).map(link=>({link,anchor:xy,overview:true})));
        }
      }
    }
    const placed=placeOverlayLabels(candidates,W,H,labelConfig.font,labelConfig.density);
    occupiedInputLabels=placed.map(({x,y,w,h})=>({x,y,w,h}));
    const links=placed.map(p=>p.link);
    const signature=JSON.stringify(links.map(link=>[labelIdentity(link.target),link.value,link.field.caption,link.field.readOnly,link.field.unit,link.route,link.resultRow?.status,link.resultRow?.paintKey,link.resultRow?.hardFailure,link.resultRow?.lowerBound,link.signedRow?.value,link.signedRow?.basis,link.componentRow?.status,link.componentRow?.paintKey,link.componentRow?.basis]));
    if(signature!==labelSignature){
      labelSignature=signature;
      labelNodes=links.map(link=>{
        const group=el("g",{"class":"wb-svg-input-label",role:"button",tabindex:"0","data-overlay-field":link.target.field,"data-overlay-entity":link.target.id,"data-overlay-case":link.target.caseId??"","data-overlay-component":link.target.component??"","data-overlay-station":link.target.station??"","data-overlay-sample":link.target.sampleKey??"","aria-label":labelCaption(link)});
        const leader=el("line",{"class":"wb-overlay-leader","pointer-events":"none","stroke":"#71869b","stroke-width":".8","stroke-dasharray":"2 2"});
        const rect=el("rect",{rx:4,ry:4});
        if(link.signedRow){group.classList.add("wb-svg-signed-label");group.setAttribute("data-signed-quantity",link.signedRow.quantity);group.setAttribute("data-signed-index",link.signedRow.sourceIndex??"");group.setAttribute("data-signed-value",link.signedRow.value??"");group.setAttribute("data-signed-direction",link.signedRow.direction??"");}
        if(link.componentRow){const r=link.componentRow;group.classList.add("wb-svg-result-label");group.setAttribute("data-component-end",r.end??"");group.setAttribute("data-component-status",r.status);group.setAttribute("data-component-value",r.value??"");group.setAttribute("data-component-port",r.portId??"");group.style.setProperty("--wb-result-stroke",(r.mode==="joint-face"?SIGNED_STYLES:({...UR_STYLES,...UTILIZATION_KEYS}))[r.paintKey]?.stroke??"#586475");}
        if(link.resultRow){group.classList.add("wb-svg-result-label");group.setAttribute("data-result-status",link.resultRow.status);group.setAttribute("data-result-band",link.resultRow.band??"missing");group.style.setProperty("--wb-result-stroke",UR_STYLES[link.resultRow.paintKey]?.stroke??"#586475");}
        const caption=el("text",{x:7});
        const title=el("title",{});group.append(rect,caption,title);
        group.addEventListener("pointerdown",e=>e.stopPropagation());
        group.addEventListener("pointerup",e=>e.stopPropagation());
        group.addEventListener("click",e=>{e.stopPropagation();onLabelActivate(link.target);});
        group.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();e.stopPropagation();onLabelActivate(link.target);}});
        group.addEventListener("pointerenter",()=>onLabelHover(link.target));
        group.addEventListener("pointerleave",()=>onLabelHover(null));
        group.addEventListener("focus",()=>onLabelHover(link.target));
        group.addEventListener("blur",()=>onLabelHover(null));
        return {link,group,leader,rect,caption,title};
      });
      labelLayer.replaceChildren(...labelNodes.map(n=>n.group));
      labelLeaderLayer.replaceChildren(...labelNodes.map(n=>n.leader));
    }
    labelLayer.setAttribute("visibility",links.length?"visible":"hidden");
    labelLayer.setAttribute("data-label-count",String(links.length));
    labelLayer.setAttribute("data-label-scope",labelConfig.scope);
    labelNodes.forEach((n,i)=>{
      const p=placed[i];n.group.setAttribute("transform",`translate(${p.x.toFixed(1)},${p.y.toFixed(1)})`);
      n.rect.setAttribute("width",p.w);n.rect.setAttribute("height",p.h);
      const dx=p.anchor[0]-p.x,dy=p.anchor[1]-p.y;
      n.leader.setAttribute("visibility",p.overview?"visible":"hidden");
      n.leader.setAttribute("x1",p.anchor[0]);n.leader.setAttribute("y1",p.anchor[1]);
      n.leader.setAttribute("x2",p.x+Math.max(0,Math.min(p.w,dx)));n.leader.setAttribute("y2",p.y+Math.max(0,Math.min(p.h,dy)));
      n.caption.setAttribute("font-size",labelConfig.font);n.caption.setAttribute("y",labelConfig.font+3);
      const key=labelIdentity(n.link.target),preview=labelPreviews.get(key);
      const full=labelCaption(n.link,preview);n.title.textContent=full;n.group.setAttribute("aria-label",full);n.caption.textContent=compactLabelCaption(n.link,preview,Math.max(18,Math.floor(p.w/(labelConfig.font*.60))));
      n.group.classList.toggle("wb-svg-label-active",key===labelHighlight);
      n.group.classList.toggle("wb-svg-label-draft",preview!==undefined);
    });
  }
  const releaseLayer = el("g", { "data-layer": "release-markers", "pointer-events": "none", "aria-label": "Member end bending releases" });
  const flangeOutlineLayer = el("g", { "data-layer": "flange-outline", "pointer-events": "none", visibility: "hidden", "aria-label": "Member flange orientation outline" });
  const flangeOutlinePath = el("path", { fill: "none", stroke: "#475569", "stroke-width": 1, "stroke-opacity": 0.65 });
  flangeOutlineLayer.append(flangeOutlinePath);
  const supportPreviewLayer = el("g", { "data-layer": "support-preview", "pointer-events": "none", visibility: "hidden", "aria-label": "Support placement preview" });
  const supportPreviewPoly = el("polygon", { fill: "#dbeafe", "fill-opacity": 0.65, stroke: "#1d4ed8", "stroke-width": 1.6, "stroke-dasharray": "3 2" });
  const supportPreviewExtra = el("path", { fill: "none", stroke: "#1d4ed8", "stroke-width": 1.3 });
  supportPreviewLayer.append(supportPreviewPoly, supportPreviewExtra);
  const triadLayer = el("g", { "data-layer": "hud-triad", "aria-label": "Global XYZ orientation triad (click axis to snap view)" });
  const triadOrigin = [46, H - 46];
  const snapPose = (poseName) => {
    [yaw, pitch] = POSES[poseName] || POSES.iso;
    zoom = 1;
    pan = [0, 0];
    draw(true);
    onViewChange(poseName);
  };
  const triadAxes = [
    { key: "X", pose: "left", vec: [1, 0, 0], color: "#dc2626", label: "+X" },
    { key: "Y", pose: "top", vec: [0, 1, 0], color: "#15803d", label: "+Y" },
    { key: "Z", pose: "front", vec: [0, 0, 1], color: "#1d4ed8", label: "+Z" },
  ].map((item) => {
    const group = el("g", { "data-triad-axis": item.key, style: "cursor:pointer" });
    const title = el("title");
    title.textContent = `Snap to ${item.pose} view (${item.label})`;
    const hit = el("circle", { cx: triadOrigin[0], cy: triadOrigin[1], r: 10, fill: "transparent" });
    const line = el("line", { x1: triadOrigin[0], y1: triadOrigin[1], x2: triadOrigin[0], y2: triadOrigin[1], stroke: item.color, "stroke-width": 2, "stroke-linecap": "round" });
    const text = el("text", { "font-size": 10, "font-weight": 700, fill: item.color, stroke: "#ffffff", "stroke-width": 2.5, "paint-order": "stroke", "text-anchor": "middle", "dominant-baseline": "central" });
    text.textContent = item.label;
    group.append(title, line, hit, text);
    group.addEventListener("pointerdown", (e) => { e.stopPropagation(); });
    group.addEventListener("click", (e) => { e.stopPropagation(); snapPose(item.pose); });
    triadLayer.append(group);
    return { ...item, group, hit, line, text };
  });
  const triadDot = el("circle", { cx: triadOrigin[0], cy: triadOrigin[1], r: 4, fill: "#334155", style: "cursor:pointer" });
  const triadDotTitle = el("title");
  triadDotTitle.textContent = "Snap to isometric view";
  triadDot.append(triadDotTitle);
  triadDot.addEventListener("pointerdown", (e) => { e.stopPropagation(); });
  triadDot.addEventListener("click", (e) => { e.stopPropagation(); snapPose("iso"); });
  triadLayer.append(triadDot);
  const workplaneNotice = el("g", { "data-layer": "workplane-notice", "pointer-events": "none", visibility: "hidden" });
  const noticeBg = el("rect", { x: 10, y: 10, width: 320, height: 24, rx: 4, fill: "#fef3c7", stroke: "#d97706", "stroke-width": 1 });
  const noticeText = el("text", { x: 18, y: 26, "font-size": 11.5, "font-weight": 600, fill: "#92400e" });
  workplaneNotice.append(noticeBg, noticeText);
  const marqueeRect = el("rect", { "data-layer": "marquee-box", fill: "#2563eb", "fill-opacity": 0.12, stroke: "#2563eb", "stroke-width": 1.2, "stroke-dasharray": "4 2", "pointer-events": "none", visibility: "hidden" });
  const hoverTooltip = el("g", { "data-layer": "hover-tooltip", "pointer-events": "none", visibility: "hidden" });
  const hoverTipBg = el("rect", { x: 0, y: 0, width: 10, height: 22, rx: 4, fill: "#0f172a", "fill-opacity": 0.9, stroke: "#334155", "stroke-width": 1 });
  const hoverTipText = el("text", { x: 7, y: 14.5, "font-size": 11, "font-weight": 600, fill: "#f8fafc" });
  hoverTooltip.append(hoverTipBg, hoverTipText);
  const geometryGhostLayer=el("g",{"data-layer":"geometry-preview","pointer-events":"none",visibility:"hidden","aria-label":"Draft geometry only, never selectable"});
  const ghostLoadLayer = el("g", { "data-layer": "ghost-load", "pointer-events": "none", visibility: "hidden", "aria-label": "Draft load live preview" });
  const ghostLoadStem = el("line", { stroke: "#d97706", "stroke-width": 1.6, "stroke-dasharray": "4 3" });
  const ghostLoadTarget = el("polygon", { fill: "#fef3c7", stroke: "#d97706", "stroke-width": 1.8 });
  const ghostLoadShaft = el("line", { stroke: "#ea580c", "stroke-width": 2.4, "stroke-dasharray": "5 3", "stroke-linecap": "round" });
  const ghostLoadHead = el("polygon", { fill: "#ea580c" });
  const ghostLoadLabel = el("text", { "font-size": 11.5, "font-weight": 700, fill: "#9a3412", stroke: "#ffffff", "stroke-width": 2.8, "paint-order": "stroke" });
  const ghostMomentCue=el("circle",{r:9,fill:"none",stroke:"#6d28d9","stroke-width":1.7,"stroke-dasharray":"3 2","data-draft-moment-cue":"",visibility:"hidden"});
  const ghostMomentText=el("text",{"font-size":10.5,"font-weight":700,fill:"#5b21b6",stroke:"#fff","stroke-width":2.8,"paint-order":"stroke","data-draft-moment-label":"",visibility:"hidden"});
  ghostLoadLayer.append(ghostLoadStem, ghostLoadTarget, ghostLoadShaft, ghostLoadHead,ghostMomentCue,ghostLoadLabel,ghostMomentText);
  const drawPreviewPill = el("g", { "data-layer": "draw-preview-pill", "pointer-events": "none", visibility: "hidden" });
  const drawPillBg = el("rect", { x: 0, y: 0, width: 10, height: 22, rx: 4, fill: "#0f172a", "fill-opacity": 0.9, stroke: "#38bdf8", "stroke-width": 1 });
  const drawPillText = el("text", { x: 7, y: 14.5, "font-size": 11, "font-weight": 600, fill: "#f8fafc" });
  drawPreviewPill.append(drawPillBg, drawPillText);
  svg.append(flangeOutlineLayer, overlay, releaseLayer, supportPreviewLayer, geometryGhostLayer, ghostLoadLayer, marqueeRect, triadLayer, workplaneNotice, drawPreviewPill, hoverTooltip);
  host.replaceChildren(svg);

  let currentModel = null;
  let rawLines = [];
  let packed = packLinesForSlice([], null);
  let sliceFilter = { axis: "all", station: 0, tol: 0.05 };
  let ports = [];
  let slicePorts = ports;
  let yaw = Number(opts.yaw ?? 35);
  let pitch = Number(opts.pitch ?? 25);
  let zoom = 1;
  let pan = [0, 0];
  let selectedId = null;
  let selectedKind = null;
  let selectedIds = new Set();
  let glyphs = [];
  let shownGlyphs = [];
  let shownGlyphSource = null;
  const latestLoadIndex = createLatestLoadIndex();
  let loadCase = "";
  let showForceCues = true;
  let frame = 0;
  let settleTimer = 0;
  let interacting = false;
  let drag = null;
  let boundsCache = null;
  let cachedYaw = NaN;
  let cachedPitch = NaN;
  let cachedSliceRev = -1;
  let sliceRev = 0;
  let workplane = { plane: "XZ", offsetM: 0, snapM: 0.1 };
  let toolMode = "select";
  let pendingStart = null;
  let showGrid = false;
  let showFlangeOutline = false;
  let supportPreviewKind = "fixed";
  let analysisResult = null;
  let ghostLoad = null;
  let geometryPreview=null;
  let axisLock = null;
  let typedLength = "";
  let lastHoverSnap = null;
  let modelBounds3d = null;
  let lastCamState = { axes: cameraAxes(yaw, pitch), s: 1, cx: 0, cy: 0, pan: [0, 0] };
  let baseCam = null; // Cache base projection for O(1) CSS/SVG transform pan & zoom without re-building path strings!
  let lastFrameMs = 0;

  function computeBounds(axes) {
    if (boundsCache && cachedYaw === yaw && cachedPitch === pitch && cachedSliceRev === sliceRev) {
      return boundsCache;
    }
    const n = packed.count;
    const coords = packed.coords;
    if (!n) {
      boundsCache = { lo0: -1, hi0: 1, lo1: -1, hi1: 1 };
    } else {
      const r0 = axes.right[0], r1 = axes.right[1], r2 = axes.right[2];
      const u0 = axes.up[0], u1 = axes.up[1], u2 = axes.up[2];
      let lo0 = Infinity, hi0 = -Infinity, lo1 = Infinity, hi1 = -Infinity;
      for (let i = 0; i < n; i++) {
        const b = i * 6;
        const ax = coords[b] * r0 + coords[b + 1] * r1 + coords[b + 2] * r2;
        const ay = -(coords[b] * u0 + coords[b + 1] * u1 + coords[b + 2] * u2);
        const bx = coords[b + 3] * r0 + coords[b + 4] * r1 + coords[b + 5] * r2;
        const by = -(coords[b + 3] * u0 + coords[b + 4] * u1 + coords[b + 5] * u2);
        if (ax < lo0) lo0 = ax;
        if (bx < lo0) lo0 = bx;
        if (ax > hi0) hi0 = ax;
        if (bx > hi0) hi0 = bx;
        if (ay < lo1) lo1 = ay;
        if (by < lo1) lo1 = by;
        if (ay > hi1) hi1 = ay;
        if (by > hi1) hi1 = by;
      }
      boundsCache = { lo0, hi0, lo1, hi1 };
    }
    if(geometryPreview){
      let hasPoint=n>0;
      for(const l of geometryPreview.lines||[])for(const p of [l.a,l.b])if(finite3(p)){
        const v=projectPoint(p,axes);
        if(!hasPoint){boundsCache={lo0:v[0],hi0:v[0],lo1:v[1],hi1:v[1]};hasPoint=true;}
        else{boundsCache.lo0=Math.min(boundsCache.lo0,v[0]);boundsCache.hi0=Math.max(boundsCache.hi0,v[0]);boundsCache.lo1=Math.min(boundsCache.lo1,v[1]);boundsCache.hi1=Math.max(boundsCache.hi1,v[1]);}
      }
    }
    cachedYaw = yaw;
    cachedPitch = pitch;
    cachedSliceRev = sliceRev;
    return boundsCache;
  }

  function projectWorldPoint(pt, cam) {
    const p = projectPoint(pt, cam.axes);
    return [(p[0] - cam.cx) * cam.s + W * 0.5 + cam.pan[0], (p[1] - cam.cy) * cam.s + H * 0.5 + cam.pan[1]];
  }

  function setGlyphs() {
    const next = glyphs.filter(g => pointMatchesSlice(g.xyz, sliceFilter));
    const loadIndex = latestLoadIndex(currentModel?.interface_loads);
    if (selectedId && GLYPH_COLLECTIONS.includes(selectedKind)
        && !next.some(g => g.id === selectedId && g.kind === selectedKind)) {
      const picked = findSpatialEntity(currentModel, selectedId, selectedKind)?.entity;
      if (finite3(picked?.xyz_m) && pointMatchesSlice(picked.xyz_m, sliceFilter)) {
        if (next.length >= GLYPH_LIMIT) next.pop();
        next.push({ id: selectedId, kind: selectedKind, xyz: picked.xyz_m });
      }
    }
    // Keep explicitly selected member loads visible even when the overview
    // suppresses glyphs on dense scenes.
    if(selectedKind==="members" && selectedId) {
      for(const ld of loadIndex.byMember.get(selectedId) || []) {
        if(!finite3(ld.xyz_m)||!pointMatchesSlice(ld.xyz_m,sliceFilter)||next.some(g=>g.kind==="interface_loads"&&g.id===ld.id))continue;
        if(next.length>=GLYPH_LIMIT)break;
        next.push({id:ld.id,kind:"interface_loads",xyz:ld.xyz_m});
      }
    }
    // Selection commonly changes neither the admitted glyph inventory nor its
    // canonical geometry. Keep those nodes mounted; updateOverlay still
    // recomputes visibility, highlight, force cues, and screen hit points.
    // setModel/setSlice replace glyphs, invalidating even unchanged IDs.
    if (shownGlyphSource === glyphs && next.length === shownGlyphs.length &&
        next.every((g, i) => g.id === shownGlyphs[i].id && g.kind === shownGlyphs[i].kind &&
          g.xyz.every((v, j) => v === shownGlyphs[i].xyz[j]))) return;
    shownGlyphSource = glyphs;
    const frag = document.createDocumentFragment();
    const supportMap = new Map((currentModel?.supports || []).map((s) => [s.id, s]));
    shownGlyphs = next.map(g => {
      const port = g.kind === "joint_ports", support = g.kind === "supports";
      const supKind = support ? supportGlyphKind(supportMap.get(g.id)) : null;
      const supPoints = supKind === "fixed" ? "-5.5,-4.5 5.5,-4.5 5.5,4.5 -5.5,4.5"
        : supKind === "pinned" ? "0,-5 6,4.5 -6,4.5"
        : supKind === "guided" ? "0,-5 6,3.5 -6,3.5"
        : "0,-4 6,4 -6,4";
      const shape = port ? el("circle", { cx: 0, cy: 0, r: 3.5 }) :
        el("polygon", support ? { points: supPoints, "data-support-glyph": supKind } : { points: "0,-6 6,0 0,6 -6,0" });
      const title = el("title");
      title.textContent = (port ? "Joint port" : support ? `Support${supKind !== "unspecified" ? " (" + supKind + ")" : ""}` : "Load target") + ": " + g.id;
      shape.append(title);
      const node = el("g", { "data-entity-kind": g.kind, "data-entity-id": g.id });
      node.append(shape);
      if (supKind === "fixed") {
        node.append(el("path", { d: "M-6.5,6.8L-3.5,4.5M-1.5,6.8L1.5,4.5M3.5,6.8L6.5,4.5", fill: "none", stroke: "#1d4ed8", "stroke-width": 1.2, "pointer-events": "none" }));
      } else if (supKind === "guided") {
        node.append(el("line", { x1: -6.5, y1: 6.5, x2: 6.5, y2: 6.5, stroke: "#1d4ed8", "stroke-width": 1.5, "pointer-events": "none" }));
      }
      let cue=null;
      if(g.kind==="interface_loads"){
        const load=loadIndex.byId.get(g.id);
        const link=el("line",{stroke:"#ad7915","stroke-dasharray":"3 3","stroke-width":"1.2"});
        const shaft=el("line",{stroke:"#a16207","stroke-width":"2.2","stroke-linecap":"round"});
        const head=el("polygon",{fill:"#a16207"});
        const text=el("text",{"font-size":"12","font-weight":"600",fill:"#715014",stroke:"#ffffff","stroke-width":"2.8","paint-order":"stroke","pointer-events":"none"});
        const group=el("g",{"data-force-cue":g.id,"pointer-events":"none",visibility:"hidden"});
        const momentRing=el("circle",{r:8,fill:"none",stroke:"#6d28d9","stroke-width":1.5,"stroke-dasharray":"3 2",visibility:"hidden","data-moment-cue":g.id});
        const momentLabel=el("text",{"font-size":"11",fill:"#5b21b6",stroke:"#fff","stroke-width":"2.8","paint-order":"stroke","data-moment-label":g.id,visibility:"hidden"});
        group.append(link,shaft,head,momentRing,text,momentLabel);node.prepend(group);
        cue={load,group,link,shaft,head,text,momentRing,momentLabel,title};
      }
      frag.append(node);
      return { ...g, node, shape, cue, yOffset: port ? 0 : support ? 9 : -9, screen: null };
    });
    glyphLayer.replaceChildren(frag);
  }

  function updateNativeLineLoads(){
    if(lineLoadLayer.childElementCount)lineLoadLayer.replaceChildren();
    if(!showForceCues||!loadCase)return;
    const activeLoads=(currentModel?.member_line_loads??[]).filter(l=>l.actions_by_case?.[loadCase]);
    if(!activeLoads.length){lineLoadLayer.setAttribute("data-case-count","0");lineLoadLayer.setAttribute("data-shown","0");return;}
    const members=new Map((currentModel?.members??[]).map(m=>[m.id,m]));
    const records=activeLoads.filter(l=>members.has(l.member_id)).sort((a,b)=>Number(b.member_id===selectedId)-Number(a.member_id===selectedId));
    const maxIntensity=Math.max(1e-12,...records.flatMap(l=>[Math.hypot(...l.actions_by_case[loadCase].start_kn_m),Math.hypot(...l.actions_by_case[loadCase].end_kn_m)]));
    const frag=document.createDocumentFragment();let shown=0,labels=[];
    for(const l of records.slice(0,180)){
      const m=members.get(l.member_id),a=[m.xi_m,m.yi_m,m.zi_m],b=[m.xj_m,m.yj_m,m.zj_m],d=sub(b,a);
      const v=l.actions_by_case[loadCase];
      if(!finite3(v.start_kn_m)||!finite3(v.end_kn_m)||!Number.isFinite(l.start_ratio)||!Number.isFinite(l.end_ratio)||l.end_ratio<=l.start_ratio)continue;
      const start=add(a,scaleVec(d,l.start_ratio)),end=add(a,scaleVec(d,l.end_ratio));
      if(!pointMatchesSlice(start,sliceFilter)||!pointMatchesSlice(end,sliceFilter))continue;
      const p=projectWorldPoint(start,lastCamState),q=projectWorldPoint(end,lastCamState);
      if(Math.max(p[0],q[0])<0||Math.min(p[0],q[0])>W||Math.max(p[1],q[1])<0||Math.min(p[1],q[1])>H)continue;
      const local=memberLocalAxes(a,b,m.rotation_deg??0);if(l.axes==="local"&&!local)continue;
      const world=w=>l.axes==="global"?w:add(add(scaleVec(local.x,w[0]),scaleVec(local.y,w[1])),scaleVec(local.z,w[2]));
      const group=el("g",{"data-native-line-load":l.id,"data-member-id":m.id,"data-case":loadCase});
      const color="#0f766e";
      group.append(el("line",{x1:p[0],y1:p[1],x2:q[0],y2:q[1],stroke:color,"stroke-width":5,opacity:0.56}));
      const tails=[],n=Math.min(8,Math.max(2,Math.floor(Math.hypot(q[0]-p[0],q[1]-p[1])/32)+1));
      for(let i=0;i<n;i++){
        const t=i/(n-1),w=v.start_kn_m.map((x,k)=>(1-t)*x+t*v.end_kn_m[k]),g=world(w),tip=[p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t];
        const [px,py]=projectPoint(g,lastCamState.axes),norm=Math.hypot(px,py);
        if(norm<1e-10){tails.push(tip);if(Math.hypot(...g)>1e-10)group.append(el("circle",{cx:tip[0],cy:tip[1],r:3,fill:"#fff",stroke:color}));continue;}
        const u=[px/norm,py/norm],len=Math.max(5,42*norm/maxIntensity),tail=[tip[0]-u[0]*len,tip[1]-u[1]*len];
        tails.push(tail);
        group.append(el("line",{x1:tail[0],y1:tail[1],x2:tip[0],y2:tip[1],stroke:color,"stroke-width":1.6}),
          el("polygon",{points:[[tip[0],tip[1]],[tip[0]-u[0]*6-u[1]*3,tip[1]-u[1]*6+u[0]*3],[tip[0]-u[0]*6+u[1]*3,tip[1]-u[1]*6-u[0]*3]].map(v=>v.join(",")).join(" "),fill:color}));
      }
      group.append(el("polyline",{points:tails.map(v=>v.join(",")).join(" "),fill:"none",stroke:color,"stroke-width":1.2}));
      const fmt=w=>w.map(x=>Number(x.toPrecision(4))).join(",");
      const caption=l.id+" · "+loadCase+" · "+l.axes+" ["+fmt(v.start_kn_m)+"] → ["+fmt(v.end_kn_m)+"] kN/m";
      const title=el("title");title.textContent=caption+" · continuous line force; arrows are visual intensity only, not point actions";group.append(title);
      const t=tails[Math.floor(n/2)],lx=t[0]+5,ly=t[1]-7,tw=caption.length*6;
      if((selectedId===m.id||labels.length<8)&&lx>0&&lx+tw<W&&ly>13&&ly<H&&!labels.some(z=>lx<z.x+z.w&&lx+tw>z.x&&Math.abs(ly-z.y)<15)){
        const label=el("text",{x:lx,y:ly,fill:color,"font-size":10,"font-weight":700,stroke:"#fff","stroke-width":2,"paint-order":"stroke"});label.textContent=caption;group.append(label);labels.push({x:lx,y:ly,w:tw});
      }
      frag.append(group);shown++;
    }
    lineLoadLayer.setAttribute("data-case-count",String(records.length));
    lineLoadLayer.setAttribute("data-shown",String(shown));
    if(records.length){const c=el("text",{x:7,y:39,"font-size":"11","font-weight":700,fill:"#0f766e",stroke:"#fff","stroke-width":2,"paint-order":"stroke"});c.textContent=shown+"/"+records.length+" line-load intervals · kN/m · visual samples only";frag.append(c)}
    lineLoadLayer.append(frag);
  }
  function updatePhysicalStubGeometry(){
    const list=Object.entries(currentModel?.metadata?.physical_stubs??{});
    const frag=document.createDocumentFragment();
    const loadMap=new Map((currentModel?.interface_loads??[]).map(l=>[l.id,l]));
    const memberMap=new Map((currentModel?.members??[]).map(m=>[m.id,m]));
    for(const [id,r] of list.slice(0,180)){
      if(!r||typeof r!=="object")continue;
      const load=loadMap.get(id),m=memberMap.get(r.host_id);
      const same=(a,b)=>finite3(a)&&finite3(b)&&Math.hypot(...a.map((v,i)=>v-b[i]))<1e-6;
      if(!m||!load||load.target_id!==m.id||load.target_type!=="member"||load.action_reference!=="interface"||
         !same(load.xyz_m,r.host_xyz_m)||!same(m&&[m.xi_m,m.yi_m,m.zi_m],r.host_i_m)||!same(m&&[m.xj_m,m.yj_m,m.zj_m],r.host_j_m)||
         m.section!==r.host_section||!finite3(r.base_xyz_m)||!finite3(r.tip_xyz_m)||!finite3(r.force_xyz_m)||
         !same(add(load.xyz_m,load.eccentricity_xyz_m??[0,0,0]),r.force_xyz_m)||!pointMatchesSlice(r.host_xyz_m,sliceFilter))continue;
      const a=projectWorldPoint(r.host_xyz_m,lastCamState),b=projectWorldPoint(r.base_xyz_m,lastCamState),c=projectWorldPoint(r.tip_xyz_m,lastCamState);
      const g=el("g",{"data-physical-stub":id});
      const line=(p,q,dash,width)=>el("line",{x1:p[0],y1:p[1],x2:q[0],y2:q[1],stroke:"#8c4b10","stroke-dasharray":dash,"stroke-width":width});
      g.append(line(a,b,"3 3",2),line(b,c,"7 3",3),el("circle",{cx:b[0],cy:b[1],r:3,fill:"#fff",stroke:"#8c4b10","stroke-width":1.5}));
      const title=el("title");title.textContent=id+" · physical geometry only, equivalent first-order loads; not an FE member";g.append(title);
      if(list.length<20||selectedId===m.id||selectedId===id){
        const t=el("text",{x:c[0]+5,y:c[1]-5,"font-size":11,fill:"#743e0e",stroke:"#fff","stroke-width":3,"paint-order":"stroke"});t.textContent="Stub "+r.height_mm+" mm (equiv.)";g.append(t);
      }
      frag.append(g);
    }
    physicalStubLayer.replaceChildren(frag);
  }
  function updateAuthorDimensions(){
    authorDimensions.replaceChildren();
    if(selectedKind!=="members")return;
    const m=currentModel?.members?.find(x=>x.id===selectedId);
    if(!m)return;
    const a=[m.xi_m,m.yi_m,m.zi_m],b=[m.xj_m,m.yj_m,m.zj_m];if(!finite3(a)||!finite3(b))return;
    if(!pointMatchesSlice(a,sliceFilter)||!pointMatchesSlice(b,sliceFilter))return;
    const p=projectWorldPoint(a,lastCamState),q=projectWorldPoint(b,lastCamState),d=Math.hypot(q[0]-p[0],q[1]-p[1]);
    if(d<20)return;
    const ux=(q[0]-p[0])/d,uy=(q[1]-p[1])/d;
    const nx=-uy,ny=ux;
    for(const [point,tag] of [[p,"i"],[q,"j"]]){
      authorDimensions.append(el("rect",{x:point[0]-4,y:point[1]-4,width:8,height:8,fill:"#fff",stroke:"#17658e","stroke-width":1.5}));
      const lbl=el("text",{x:(point[0]+nx*11).toFixed(1),y:(point[1]+ny*11).toFixed(1),"font-size":10.5,"font-weight":700,"text-anchor":"middle","dominant-baseline":"central",fill:"#0f3d6e",stroke:"#fff","stroke-width":2.6,"paint-order":"stroke","data-member-end-label":tag});
      lbl.textContent=tag;
      authorDimensions.append(lbl);
    }
    const midX=(p[0]+q[0])/2,midY=(p[1]+q[1])/2;
    const len=Math.hypot(...b.map((x,i)=>x-a[i]))*1000,text=el("text",{x:midX,y:midY-8,"font-size":12,"font-weight":600,"text-anchor":"middle",fill:"#17658e",stroke:"#fff","stroke-width":3,"paint-order":"stroke"});
    text.textContent=Number(len.toPrecision(8))+" mm";authorDimensions.append(text);
    const local=memberLocalAxes(a,b,m.rotation_deg??0);
    if(local&&d>=36){
      for(const [vec,color,name] of [[local.y,"#0d9488","y"],[local.z,"#b45309","z"]]){
        const [px,py]=projectPoint(vec,lastCamState.axes);
        const norm=Math.hypot(px,py);
        if(norm<=1e-3)continue;
        const ax=midX+(px/norm)*18,ay=midY+(py/norm)*18;
        authorDimensions.append(el("line",{x1:midX.toFixed(1),y1:midY.toFixed(1),x2:ax.toFixed(1),y2:ay.toFixed(1),stroke:color,"stroke-width":1.7,"stroke-linecap":"round","data-local-axis":name}));
        const al=el("text",{x:(midX+(px/norm)*25).toFixed(1),y:(midY+(py/norm)*25).toFixed(1),"font-size":10,"font-weight":700,"text-anchor":"middle","dominant-baseline":"central",fill:color,stroke:"#fff","stroke-width":2.4,"paint-order":"stroke"});
        al.textContent=name;
        authorDimensions.append(al);
      }
    }
  }
  function updateReleaseMarkers(){
    const frag=document.createDocumentFragment();
    const allowAll=packed.count<=1200;
    const selected=selectedKind==="members"?currentModel?.members?.find(m=>m.id===selectedId):null;
    const members=allowAll?currentModel?.members||[]:selected?[selected]:[];
    let count=0;
    for(const m of members){
      const rel=memberReleaseEnds(m);
      if(!rel.i&&!rel.j)continue;
      const a=[m.xi_m,m.yi_m,m.zi_m],b=[m.xj_m,m.yj_m,m.zj_m];
      if(!finite3(a)||!finite3(b))continue;
      if(!pointMatchesSlice(a,sliceFilter)&&!pointMatchesSlice(b,sliceFilter))continue;
      const p=projectWorldPoint(a,lastCamState),q=projectWorldPoint(b,lastCamState);
      const d=Math.hypot(q[0]-p[0],q[1]-p[1]);
      if(d<28)continue;
      const inset=Math.min(12,d*0.22);
      const ux=(q[0]-p[0])/d,uy=(q[1]-p[1])/d;
      const drawPin=(cx,cy,endTag)=>{
        if(cx<-8||cx>W+8||cy<-8||cy>H+8)return;
        frag.append(el("circle",{cx:cx.toFixed(1),cy:cy.toFixed(1),r:3.5,fill:"#ffffff",stroke:selectedKind==="members"&&selectedId===m.id?"#dc2626":"#193e62","stroke-width":1.6,"data-release-member":m.id,"data-release-end":endTag}));
        count++;
      };
      if(rel.i)drawPin(p[0]+ux*inset,p[1]+uy*inset,"i");
      if(rel.j)drawPin(q[0]-ux*inset,q[1]-uy*inset,"j");
      if(count>=GLYPH_LIMIT*2)break;
    }
    if(count||releaseLayer.childElementCount)releaseLayer.replaceChildren(frag);
  }
  function computeModelBounds3d(model){
    let min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity],found=false;
    const visit=(p)=>{if(!finite3(p))return;found=true;for(let i=0;i<3;i++){if(p[i]<min[i])min[i]=p[i];if(p[i]>max[i])max[i]=p[i];}};
    for(const m of model?.members||[]){visit([m.xi_m,m.yi_m,m.zi_m]);visit([m.xj_m,m.yj_m,m.zj_m]);}
    for(const p of model?.joint_ports||[])visit(p.xyz_m);
    return found?{min,max}:null;
  }
  function updateWorkplaneGrid(){
    if(!showGrid||isWorkplaneEdgeOn(lastCamState.axes,workplane.plane)){
      workplaneGridLayer.setAttribute("visibility","hidden");
      return;
    }
    const grid=workplaneGridSegments(workplane.plane,workplane.offsetM,modelBounds3d,Math.max(0.5,Number(workplane.snapM)||1));
    const segs=[];
    for(const [a,b] of grid.segments){
      const p=projectWorldPoint(a,lastCamState),q=projectWorldPoint(b,lastCamState);
      if(Math.max(p[0],q[0])<-10||Math.min(p[0],q[0])>W+10||Math.max(p[1],q[1])<-10||Math.min(p[1],q[1])>H+10)continue;
      segs.push(`M${p[0].toFixed(1)},${p[1].toFixed(1)}L${q[0].toFixed(1)},${q[1].toFixed(1)}`);
    }
    workplaneGridPath.setAttribute("d",segs.join(""));
    const anchorScreen=projectWorldPoint(grid.anchor,lastCamState);
    const axisName=workplane.plane==="XY"?"Z":workplane.plane==="YZ"?"X":"Y";
    workplaneGridLabel.textContent=`${workplane.plane} · ${axisName}=${Number(workplane.offsetM).toFixed(2)} m · step ${grid.step} m`;
    workplaneGridLabel.setAttribute("x",Math.max(12,Math.min(W-180,anchorScreen[0]+6)).toFixed(1));
    workplaneGridLabel.setAttribute("y",Math.max(22,Math.min(H-12,anchorScreen[1]-6)).toFixed(1));
    workplaneGridLayer.setAttribute("visibility",segs.length?"visible":"hidden");
  }
  function updateFlangeOutline(){
    if(!showFlangeOutline){flangeOutlineLayer.setAttribute("visibility","hidden");return;}
    const members=currentModel?.members||[];
    const allowAll=packed.count<=400;
    const segs=[];
    for(const m of members){
      if(!allowAll&&!(selectedKind==="members"&&selectedId===m.id))continue;
      const a=[m.xi_m,m.yi_m,m.zi_m],b=[m.xj_m,m.yj_m,m.zj_m];
      if(!finite3(a)||!finite3(b))continue;
      if(!pointMatchesSlice(a,sliceFilter)&&!pointMatchesSlice(b,sliceFilter))continue;
      const dims=getSectionDims(m.section);
      for(const [p3,q3] of memberFlangeSegments(m,dims)){
        const p=projectWorldPoint(p3,lastCamState),q=projectWorldPoint(q3,lastCamState);
        if(Math.max(p[0],q[0])<-4||Math.min(p[0],q[0])>W+4||Math.max(p[1],q[1])<-4||Math.min(p[1],q[1])>H+4)continue;
        segs.push(`M${p[0].toFixed(1)},${p[1].toFixed(1)}L${q[0].toFixed(1)},${q[1].toFixed(1)}`);
      }
    }
    flangeOutlinePath.setAttribute("d",segs.join(""));
    flangeOutlineLayer.setAttribute("visibility",segs.length?"visible":"hidden");
  }
  function hideHoverTooltip(){hoverTooltip.setAttribute("visibility","hidden");}
  function showHoverTooltip(sx,sy,text){
    hoverTipText.textContent=text;
    const width=Math.max(96,text.length*6.3+16);
    hoverTipBg.setAttribute("width",width.toFixed(1));
    const tx=Math.max(6,Math.min(W-width-6,sx+12));
    const ty=Math.max(6,Math.min(H-28,sy-28));
    hoverTooltip.setAttribute("transform",`translate(${tx.toFixed(1)},${ty.toFixed(1)})`);
    hoverTooltip.setAttribute("visibility","visible");
  }
  function updateSupportPreview(snap){
    if(toolMode!=="add-support"||snap?.kind!=="port"||!snap.screen){
      supportPreviewLayer.setAttribute("visibility","hidden");
      return;
    }
    const [sx,sy]=snap.screen;
    const py=sy+9;
    const kind=supportPreviewKind==="pin"?"pinned":supportPreviewKind;
    const pts=kind==="fixed"?"-5.5,-4.5 5.5,-4.5 5.5,4.5 -5.5,4.5":kind==="guided"?"0,-5 6,3.5 -6,3.5":"0,-5 6,4.5 -6,4.5";
    supportPreviewPoly.setAttribute("points",pts);
    supportPreviewExtra.setAttribute("d",kind==="fixed"?"M-6.5,6.8L-3.5,4.5M-1.5,6.8L1.5,4.5M3.5,6.8L6.5,4.5":kind==="guided"?"M-6.5,6.5L6.5,6.5":"");
    supportPreviewLayer.setAttribute("transform",`translate(${sx.toFixed(1)},${py.toFixed(1)})`);
    supportPreviewLayer.setAttribute("visibility","visible");
  }
  let triadYaw, triadPitch;
  function updateTriad(){
    // Its fixed origin and direction vectors depend only on camera angles,
    // not selection/pan/zoom. Avoid repeatedly moving the same four mounted
    // nodes (and invalidating SVG ordering) on ordinary member picks.
    if(triadYaw===yaw&&triadPitch===pitch)return;
    triadYaw=yaw;triadPitch=pitch;
    const [ox,oy]=triadOrigin;
    const sorted=triadAxes.map((item)=>{
      const [px,py,pz]=projectPoint(item.vec,lastCamState.axes);
      return {item,px,py,pz};
    }).sort((a,b)=>a.pz-b.pz);
    for(const {item,px,py} of sorted){
      const x2=ox+px*26,y2=oy+py*26;
      item.line.setAttribute("x2",x2.toFixed(1));
      item.line.setAttribute("y2",y2.toFixed(1));
      const len=Math.hypot(px,py);
      const lx=len>0.12?ox+px*35:ox,ly=len>0.12?oy+py*35:oy;
      item.hit.setAttribute("cx",lx.toFixed(1));
      item.hit.setAttribute("cy",ly.toFixed(1));
      item.text.setAttribute("x",lx.toFixed(1));
      item.text.setAttribute("y",ly.toFixed(1));
      item.text.setAttribute("visibility",len>0.12?"visible":"hidden");
      triadLayer.append(item.group);
    }
    triadLayer.append(triadDot);
  }
  function updateWorkplaneNotice(){
    const usesWorkplane=toolMode==="add-member"||toolMode==="move-port";
    const edgeOn=usesWorkplane&&isWorkplaneEdgeOn(lastCamState.axes,workplane.plane);
    workplaneNotice.setAttribute("visibility",edgeOn?"visible":"hidden");
    if(edgeOn){
      noticeText.textContent=`Workplane ${workplane.plane} is edge-on — switch workplane or orbit`;
    }
  }
  function placeLoadLabel(node,x,y,relativeX=0,relativeY=0){
    const label=node.textContent||"",font=Number(node.getAttribute("font-size"))||11;
    const approx=label.length*font*.58;
    const right=x+approx>W-5 && x>W*.45;
    const px=Math.max(5,Math.min(W-5,x)),py=Math.max(font+3,Math.min(H-4,y));
    node.setAttribute("text-anchor",right?"end":"start");
    node.setAttribute("x",(px-relativeX).toFixed(1));node.setAttribute("y",(py-relativeY).toFixed(1));
  }
  function updateGhostLoad() {
    if (!ghostLoad || !finite3(ghostLoad.xyz_m)) {
      ghostLoadLayer.setAttribute("visibility", "hidden");
      return;
    }
    const ecc = finite3(ghostLoad.eccentricity_xyz_m) ? ghostLoad.eccentricity_xyz_m : [0, 0, 0];
    const actionPt = ghostLoad.action_reference === "interface" ? add(ghostLoad.xyz_m, ecc) : ghostLoad.xyz_m;
    const [tx, ty] = projectWorldPoint(ghostLoad.xyz_m, lastCamState);
    const [ax, ay] = projectWorldPoint(actionPt, lastCamState);
    ghostLoadTarget.setAttribute("points", `${tx.toFixed(1)},${(ty - 6).toFixed(1)} ${(tx + 6).toFixed(1)},${ty.toFixed(1)} ${tx.toFixed(1)},${(ty + 6).toFixed(1)} ${(tx - 6).toFixed(1)},${ty.toFixed(1)}`);
    const hasStem = Math.hypot(ax - tx, ay - ty) > 1;
    ghostLoadStem.setAttribute("visibility", hasStem ? "visible" : "hidden");
    if (hasStem) {
      ghostLoadStem.setAttribute("x1", tx.toFixed(1)); ghostLoadStem.setAttribute("y1", ty.toFixed(1));
      ghostLoadStem.setAttribute("x2", ax.toFixed(1)); ghostLoadStem.setAttribute("y2", ay.toFixed(1));
    }
    const f = finite3(ghostLoad.force_kn) ? ghostLoad.force_kn : [0, 0, 0];
    const mag = Math.hypot(f[0], f[1], f[2]);
    if (mag > 0) {
      const dx = dot(f, lastCamState.axes.right), dy = -dot(f, lastCamState.axes.up), n = Math.hypot(dx, dy);
      if (n > 1e-6) {
        const ux = dx / n, uy = dy / n, lx = ax - ux * 44, ly = ay - uy * 44;
        ghostLoadShaft.setAttribute("x1", lx.toFixed(1)); ghostLoadShaft.setAttribute("y1", ly.toFixed(1));
        ghostLoadShaft.setAttribute("x2", ax.toFixed(1)); ghostLoadShaft.setAttribute("y2", ay.toFixed(1));
        ghostLoadShaft.setAttribute("visibility", "visible");
        ghostLoadHead.setAttribute("points", [[ax, ay], [ax - ux * 8 - uy * 4, ay - uy * 8 + ux * 4], [ax - ux * 8 + uy * 4, ay - uy * 8 - ux * 4]].map(p => p.map(v => v.toFixed(1)).join(",")).join(" "));
        ghostLoadHead.setAttribute("visibility", "visible");
        ghostLoadLabel.setAttribute("x", (lx + 6).toFixed(1)); ghostLoadLabel.setAttribute("y", (ly - 6).toFixed(1));
      } else {
        ghostLoadShaft.setAttribute("visibility", "hidden");
        ghostLoadHead.setAttribute("visibility", "hidden");
        ghostLoadLabel.setAttribute("x", (ax + 8).toFixed(1)); ghostLoadLabel.setAttribute("y", (ay - 8).toFixed(1));
      }
      ghostLoadLabel.textContent = `${ghostLoad.label || "Draft"} (${Number(mag.toPrecision(4))} kN)`;
    } else {
      ghostLoadShaft.setAttribute("visibility", "hidden");
      ghostLoadHead.setAttribute("visibility", "hidden");
      ghostLoadLabel.setAttribute("x", (ax + 8).toFixed(1)); ghostLoadLabel.setAttribute("y", (ay - 8).toFixed(1));
      ghostLoadLabel.textContent = ghostLoad.label || "Draft station";
    }
    const moments=finite3(ghostLoad.moment_knm)?ghostLoad.moment_knm:[0,0,0];
    const hasMoment=moments.some(v=>v!==0);
    ghostMomentCue.setAttribute("visibility",hasMoment?"visible":"hidden");ghostMomentText.setAttribute("visibility",hasMoment?"visible":"hidden");
    if(hasMoment){ghostMomentCue.setAttribute("cx",ax.toFixed(1));ghostMomentCue.setAttribute("cy",ay.toFixed(1));
      ghostMomentText.setAttribute("x",(ax+11).toFixed(1));ghostMomentText.setAttribute("y",(ay+15).toFixed(1));
      const supplied=Array.isArray(ghostLoad.moment_supplied_knm)?ghostLoad.moment_supplied_knm:moments;
      ghostMomentText.textContent="Input M ("+supplied.map(v=>v===null?"—":Number(v.toPrecision(4))).join(", ")+") kN·m";
      placeLoadLabel(ghostMomentText,ax+11,ay+15);}
    placeLoadLabel(ghostLoadLabel,Number(ghostLoadLabel.getAttribute("x")),Number(ghostLoadLabel.getAttribute("y")));
    ghostLoadLayer.setAttribute("visibility", "visible");
  }
  function hideDrawPreviewPill() {
    drawPreviewPill.setAttribute("visibility", "hidden");
  }
  function updateDrawPreviewPill(ax, ay, bx, by, endXyz, snapKind = null) {
    if (!pendingStart) { hideDrawPreviewPill(); return; }
    const delta = formatDrawDelta(pendingStart.xyz, endXyz);
    if (!delta) { hideDrawPreviewPill(); return; }
    const parts = [delta.label];
    if (axisLock) parts.push(`[${axisLock}-lock]`);
    if (typedLength) parts.push(`len: ${typedLength} mm ↵`);
    if (snapKind === "midpoint") parts.push("MID");
    else if (snapKind === "perpendicular") parts.push("PERP");
    const text = parts.join(" · ");
    drawPillText.textContent = text;
    const width = Math.max(110, text.length * 6.2 + 16);
    drawPillBg.setAttribute("width", width.toFixed(1));
    const mx = (ax + bx) * 0.5, my = (ay + by) * 0.5;
    const tx = Math.max(6, Math.min(W - width - 6, mx - width * 0.5));
    const ty = Math.max(6, Math.min(H - 28, my - 28));
    drawPreviewPill.setAttribute("transform", `translate(${tx.toFixed(1)},${ty.toFixed(1)})`);
    drawPreviewPill.setAttribute("visibility", "visible");
  }
  function updateGeometryGhost(){
    geometryGhostLayer.replaceChildren();
    if(!geometryPreview){geometryGhostLayer.setAttribute("visibility","hidden");return;}
    geometryGhostLayer.setAttribute("visibility","visible");
    const lines=geometryPreview.lines||[],frag=document.createDocumentFragment(),colors={added:"#047b65",changed:"#1469a5",removed:"#b32635",retained:"#64748b"};
    for(const l of lines.slice(0,1800)){
      if(!finite3(l.a)||!finite3(l.b))continue;
      if(sliceFilter.axis!=="all"&&!pointMatchesSlice(l.a,sliceFilter)&&!pointMatchesSlice(l.b,sliceFilter))continue;
      const a=projectWorldPoint(l.a,lastCamState),b=projectWorldPoint(l.b,lastCamState);
      const n=el("line",{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:colors[l.change]||colors.retained,"stroke-width":3,"stroke-dasharray":l.change==="removed"?"5 3":"7 3","stroke-opacity":.9,"data-ghost-member":l.id,"data-ghost-change":l.change});
      const t=el("title");t.textContent=l.id+" · "+l.section+" · draft "+l.change;n.append(t);frag.append(n);
    }
    for(const m of (geometryPreview.markers||[]).slice(0,500)){
      if(!finite3(m.xyz)||!pointMatchesSlice(m.xyz,sliceFilter))continue;
      const [x,y]=projectWorldPoint(m.xyz,lastCamState);
      const attrs={fill:m.kind==="load"?"#a16207":"#fff",stroke:"#047b65","stroke-width":1.8,"data-ghost-point":m.id};
      const mark=m.kind==="support"?el("rect",{x:x-5,y:y-5,width:10,height:10,...attrs}):m.kind==="load"?el("polygon",{points:`${x},${y-5} ${x+5},${y} ${x},${y+5} ${x-5},${y}`,...attrs}):el("circle",{cx:x,cy:y,r:3.5,...attrs});
      const title=el("title");title.textContent=m.id+" · draft "+(m.kind||"port");mark.append(title);frag.append(mark);
    }
    const text=el("text",{x:12,y:18,fill:"#14614f","font-size":12,"font-weight":700,stroke:"#fff","stroke-width":3,"paint-order":"stroke"});text.textContent="DRAFT PREVIEW · "+lines.length+" changed lines"+(lines.length>1800?" (first 1800 drawn)":"");frag.append(text);
    geometryGhostLayer.append(frag);
  }
  function renderHeatLabels(){
    heatPointLayer.replaceChildren();
    let pointCandidates=[];
    if(resultOverlay?.mode==="utilization_heat"&&resultOverlay.heatScope!=="steel"){
      const frag=document.createDocumentFragment();
      for(const d of resultOverlay.utilization.values()){
        if(!finite3(d.anchor)||!pointMatchesSlice(d.anchor,sliceFilter)||!heatFilterMatches(d,resultOverlay.heatFilter,resultOverlay.heatThreshold))continue;
        const [x,y]=projectWorldPoint(d.anchor,lastCamState);
        if(x<0||x>W||y<0||y>H)continue;
        const v=CLAUSE_UR_STYLES[d.style],attrs={stroke:v.stroke,fill:"#fff","fill-opacity":".72","stroke-width":2.4,"stroke-dasharray":v.dash,"vector-effect":"non-scaling-stroke","data-component-id":d.id,"data-component-status":d.status,"data-component-ur":d.ratio===null?"":String(d.ratio)};
        const badge=d.kind==="supports"?el("rect",{x:x-7,y:y-7,width:14,height:14,rx:2,...attrs}):el("circle",{cx:x,cy:y,r:6,...attrs});
        const title=el("title");title.textContent=heatTitle(d);badge.append(title);frag.append(badge);
        pointCandidates.push({point:d.anchor,datum:d});
      }
      heatPointLayer.replaceChildren(frag);
    }
    if(resultOverlay?.mode!=="utilization_heat"||resultOverlay.labelMode==="off"){
      if(heatLabelsLayer.childElementCount)heatLabelsLayer.replaceChildren();
      heatCountLayer.setAttribute("visibility","hidden");for(const a of ["data-visible","data-labelled","data-failed-omitted"])heatCountLayer.removeAttribute(a);return;
    }
    // Fast pan/zoom transforms the previously rendered paths; labels follow
    // their exact world midpoint, rebuilt independently so text stays readable.
    const font=Math.min(28,Math.max(12,11.5/Math.max(.25,Math.abs(svg.getScreenCTM()?.a||1))));
    const candidates=[...heatCandidates,...pointCandidates].map(c=>{const [x,y]=projectWorldPoint(c.point,lastCamState);return {x,y,datum:c.datum};});
    const obstacles=[];
    const reserve=(node,offsetX=0,offsetY=0)=>{
      if(!node||node.getAttribute("visibility")==="hidden"||!node.textContent)return;
      const x=Number(node.getAttribute("x"))+offsetX,y=Number(node.getAttribute("y"))+offsetY;
      const f=Number(node.getAttribute("font-size"))||12,w=node.textContent.length*f*.68;
      if(Number.isFinite(x)&&Number.isFinite(y))obstacles.push({x,y:y-f,w,h:1.3*f});
    };
    for(const g of shownGlyphs){
      if(g.screen&&g.cue?.group.getAttribute("visibility")!=="hidden"){
        reserve(g.cue?.text,...g.screen);reserve(g.cue?.momentLabel,...g.screen);
      }
    }
    // Dimension annotations can be positioned with transforms; reserve their
    // actual SVG bounding box only when visible, and never rebuild geometry.
    for(const t of authorDimensions.querySelectorAll("text")){
      try{const b=t.getBBox();if(b.width>0&&b.height>0)obstacles.push({x:b.x,y:b.y,w:b.width,h:b.height});}catch{}
    }
    const placed=placeHeatLabels(candidates,{width:W,height:H,font,mode:resultOverlay.labelMode,selectedIds:candidates.filter(c=>(c.datum.kind??"members")==="joint_end"?selectedKind==="members"&&c.datum.selectId===selectedId:((c.datum.kind??"members")===selectedKind&&(c.datum.selectId??c.datum.id)===selectedId)||(selectedKind==="members"&&!c.datum.kind&&selectedIds.has(c.datum.id))).map(c=>c.datum.id),obstacles});
    const focused=heatLabelsLayer.contains(document.activeElement)?document.activeElement.getAttribute("data-ur-label-member"):null;
    const frag=document.createDocumentFragment();
    for(const c of placed.labels){
      const {rect:r,datum:d}=c;
      const group=el("g",{"data-ur-label-member":d.id,"data-ur-value":d.ratio===null?"":String(d.ratio),"data-ur-status":d.status,...(d.receiptId?{"data-ur-receipt":d.receiptId}:{}),
        "aria-label":heatTitle(d),role:"button",tabindex:toolMode==="select"?"0":"-1","pointer-events":toolMode==="select"?"auto":"none"});
      const title=el("title");title.textContent=heatTitle(d);group.append(title);
      const x=Math.min(Math.max(c.x,r.x),r.x+r.w),y=Math.min(Math.max(c.y,r.y),r.y+r.h);
      // Keep the decorative leader outside the semantic button. Its
      // bounding box otherwise extends past the painted label: the centre
      // of the button may be empty SVG and cannot receive a real click.
      frag.append(el("line",{"data-ur-label-leader":d.id,"aria-hidden":"true",x1:c.x.toFixed(2),y1:c.y.toFixed(2),x2:x.toFixed(2),y2:y.toFixed(2),stroke:CLAUSE_UR_STYLES[d.style].stroke,"stroke-width":"1","pointer-events":"none","vector-effect":"non-scaling-stroke"}));
      group.append(el("rect",{x:r.x,y:r.y,width:r.w,height:r.h,rx:3,fill:"#fff","fill-opacity":".94",stroke:c.selected?"#1768a6":d.overallFailure?"#c5222b":CLAUSE_UR_STYLES[d.style].stroke,"stroke-width":c.selected||d.overallFailure?"1.7":"0.7","vector-effect":"non-scaling-stroke"}));
      const t=el("text",{x:r.x+r.w/2,y:r.y+r.h/2,"dominant-baseline":"central","text-anchor":"middle","font-size":font,"font-weight":c.selected||d.fail?"700":"600",fill:"#182c3e","pointer-events":"none"});t.textContent=d.label;group.append(t);
      const choose=()=>{if(toolMode!=="select"||resultOverlay?.mode!=="utilization_heat"||!resultOverlay.utilization.has(d.id))return;
        const kind=d.kind??"members",id=d.selectId??d.id;
        if(kind==="joint_end"){setSelection(id,"members");if(onResultSelect)onResultSelect(d);else onSelect(id,"members");}
        else{setSelection(id,kind);if(d.receiptId&&onResultSelect)onResultSelect(d);else onSelect(id,kind);}
      };
      group.addEventListener("pointerdown",e=>{if(toolMode==="select"&&e.button===0&&!e.shiftKey)e.stopPropagation();});
      group.addEventListener("pointerup",e=>{if(toolMode==="select"&&e.button===0&&!e.shiftKey)e.stopPropagation();});
      group.addEventListener("click",e=>{if(e.button===0&&!e.shiftKey){e.stopPropagation();choose();}});
      group.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();e.stopPropagation();choose();}});
      frag.append(group);
      if(d.overallFailure&&d.otherFailureLabel){
        const badge=el("g",{"data-other-clause-failure-member":d.id,role:"button",tabindex:toolMode==="select"?"0":"-1","aria-label":"Another clause failed: "+d.otherFailureLabel,"pointer-events":toolMode==="select"?"auto":"none"});
        const tx=r.x+r.w-3,ty=r.y+3;
        badge.append(el("circle",{cx:tx,cy:ty,r:7,fill:"#c5222b",stroke:"white","stroke-width":1.5}));
        const mark=el("text",{x:tx,y:ty+3.5,"text-anchor":"middle","font-size":10,"font-weight":700,fill:"#fff","pointer-events":"none"});mark.textContent="!";badge.append(mark);
        const jump=()=>{if(toolMode!=="select")return;const id=d.selectId??d.id;setSelection(id,d.kind==="joint_end"?"members":d.kind??"members");if(d.otherFailureReceiptId&&onResultSelect)onResultSelect({...d,receiptId:d.otherFailureReceiptId});else onSelect(id,d.kind??"members");};
        badge.addEventListener("pointerdown",e=>e.stopPropagation());badge.addEventListener("pointerup",e=>e.stopPropagation());badge.addEventListener("click",e=>{e.stopPropagation();jump();});
        badge.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();e.stopPropagation();jump();}});
        frag.append(badge);
      }
    }
    heatLabelsLayer.replaceChildren(frag);
    if(focused){const active=[...heatLabelsLayer.children].find(n=>n.getAttribute("data-ur-label-member")===focused);active?.focus?.({preventScroll:true});}
    heatCountLayer.setAttribute("font-size",font);
    heatCountLayer.setAttribute("visibility","visible");heatCountLayer.textContent=placed.labels.length+" / "+placed.visible+" visible "+(resultOverlay.heatScope==="steel"?"member midpoints":"component locations")+" labelled"+(placed.failedOmitted?" · "+placed.failedOmitted+" failed labels omitted; inspect register":"");
    heatCountLayer.setAttribute("data-visible",String(placed.visible));heatCountLayer.setAttribute("data-labelled",String(placed.labels.length));heatCountLayer.setAttribute("data-failed-omitted",String(placed.failedOmitted));
  }
  function updateOverlay() {
    updateWorkplaneGrid();
    updateInputLabels();
    updateFlangeOutline();
    updateAuthorDimensions();
    updateReleaseMarkers();
    updateTriad();
    updateWorkplaneNotice();
    updateGhostLoad();
    if(geometryPreview||geometryGhostLayer.childElementCount)updateGeometryGhost();
    if(Object.keys(currentModel?.metadata?.physical_stubs??{}).length||physicalStubLayer.childElementCount)updatePhysicalStubGeometry();
    updateNativeLineLoads();
    const loadCandidates=[];
    for (const g of shownGlyphs) {
      const [x, y] = projectWorldPoint(g.xyz, lastCamState);
      const sy = y + g.yOffset;
      const visible = x >= 0 && x <= W && sy >= 0 && sy <= H;
      g.screen = visible ? [x, sy] : null;
      g.node.setAttribute("visibility", visible ? "visible" : "hidden");
      // Explicit child SVG visibility can override ancestor visibility. Display
      // is non-inherited and suppresses painting of the entire offscreen group.
      if (!visible){g.node.setAttribute("display","none");continue;}
      g.node.removeAttribute("display");
      g.node.setAttribute("transform", `translate(${x.toFixed(1)},${sy.toFixed(1)})`);
      const active = selectedId === g.id && selectedKind === g.kind;
      g.shape.setAttribute("fill", active ? "#fef2f2" : "#fff");
      g.shape.setAttribute("stroke", active ? "#dc2626" : g.kind === "joint_ports" ? "#64748b" : g.kind === "supports" ? "#1d4ed8" : "#a16207");
      g.shape.setAttribute("stroke-width", active ? "2.5" : "1.5");
      if(g.cue){
        const c=g.cue,q=showForceCues?loadActionCue(c.load,loadCase,lastCamState.axes):null;
        c.group.setAttribute("visibility",q?"visible":"hidden");
        if(q)c.group.removeAttribute("display");else c.group.setAttribute("display","none");
        if(q){
          const [px,py]=projectWorldPoint(q.point,lastCamState),tx=px-x,ty=py-sy;
          const setLine=(line,x1,y1,x2,y2)=>{for(const [k,v] of Object.entries({x1,y1,x2,y2}))line.setAttribute(k,v.toFixed(2));};
          setLine(c.link,0,-g.yOffset,tx,ty);
          const [ux,uy]=q.unit??[0,0],lx=tx-ux*43,ly=ty-uy*43;
          setLine(c.shaft,lx,ly,tx,ty);
          c.shaft.setAttribute("visibility",q.unit?"visible":"hidden");
          c.head.setAttribute("visibility",q.unit?"visible":"hidden");
          c.head.setAttribute("points",[[tx,ty],[tx-ux*8-uy*4,ty-uy*8+ux*4],[tx-ux*8+uy*4,ty-uy*8-ux*4]].map(p=>p.map(a=>a.toFixed(1)).join(",")).join(" "));
          const forceText=q.magnitude? `${c.load?.label||g.id} · ${loadCase} ${Number(q.magnitude.toPrecision(4))} kN${q.unit?"":" (normal to view)"}` : `${c.load?.label||g.id} · ${loadCase} moment only`;
          const hasMoment=q.moments.some(v=>v!==null&&v!==0);
          const momentText=hasMoment?"Input M ("+q.moments.map(v=>v===null?"—":Number(v.toPrecision(4))).join(", ")+") kN·m":"";
          c.text.textContent=forceText;c.momentLabel.textContent=momentText;
          c.title.textContent=forceText+(momentText?" · "+momentText:"")+" · select for exact signed action and offsets";
          c.text.setAttribute("visibility","hidden");c.momentLabel.setAttribute("visibility","hidden");
          c.momentRing.setAttribute("visibility",hasMoment?"visible":"hidden");
          if(hasMoment){c.momentRing.setAttribute("cx",tx);c.momentRing.setAttribute("cy",ty);}
          const priority=active?2:selectedKind==="members"&&c.load?.target_id===selectedId?1:0;
          loadCandidates.push({g,c,x,sy,tip:[px,py],tail:[x+lx,sy+ly],forceText,momentText,priority,measureForce:()=>c.text.getComputedTextLength?.(),measureMoment:()=>c.momentLabel.getComputedTextLength?.()});
        }else{
          c.title.textContent="Load target: "+g.id;
        }
      }
    }
    // Screen-space decluttering is deliberately independent of the physical
    // actions. The canonical markers, exact signed loads, and picking stay intact.
    const placed=layoutLoadCues(loadCandidates,W,H,{density:labelConfig.density,occupied:[{x:4,y:4,w:Math.min(420,W-8),h:19},...occupiedInputLabels]});
    const visibleCues=new Set(placed.shown.map(i=>i.g));
    for(const i of loadCandidates)if(!visibleCues.has(i.g)){
      // Do not let explicit child visibility paint a hidden shaft/head/ring.
      i.c.group.setAttribute("visibility","hidden");
      i.c.group.setAttribute("display","none");
    }
    let labelCount=0;
    const showText=(node,label,x,y)=>{
      if(!label)return;
      node.setAttribute("visibility","visible");node.setAttribute("text-anchor",label.textAnchor);
      node.setAttribute("x",(label.textX-x).toFixed(1));node.setAttribute("y",(label.textY-y).toFixed(1));
    };
    for(const i of placed.shown){showText(i.c.text,i.forceLabel,i.x,i.sy);showText(i.c.momentLabel,i.momentLabel,i.x,i.sy);if(i.forceLabel||i.momentLabel)labelCount++;}
    loadCueCount.setAttribute("visibility",placed.visible?"visible":"hidden");
    loadCueCount.setAttribute("data-visible",String(placed.visible));
    loadCueCount.setAttribute("data-shown",String(placed.shown.length));
    loadCueCount.setAttribute("data-labelled",String(labelCount));
    loadCueCount.textContent=placed.visible?placed.shown.length+" / "+placed.visible+" visible case cues · "+labelCount+" labelled · zoom/select or load register":"";
    renderHeatLabels();
    if (pendingStart) {
      const [sx, sy] = projectWorldPoint(pendingStart.xyz, lastCamState);
      startRing.setAttribute("cx", sx.toFixed(1));
      startRing.setAttribute("cy", sy.toFixed(1));
      startRing.setAttribute("visibility", "visible");
    } else {
      startRing.setAttribute("visibility", "hidden");
    }
  }

  function selectedGeometryIndices(){
    const primary=selectedId&&selectedKind?packed.idToIdx.get(entityKey(selectedKind,selectedId))??-1:
      selectedId?packed.idList.indexOf(selectedId):-1;
    const selected=new Set();if(primary>=0)selected.add(primary);
    if(selectedKind==="members"&&selectedIds.size>1)for(const id of selectedIds){
      const index=packed.idToIdx.get(entityKey("members",id));if(index!==undefined)selected.add(index);
    }
    return {primary,selected};
  }
  function setPathData(path,value){if(path.getAttribute("d")!==value)path.setAttribute("d",value);}
  function draw(precise = false) {
    const tDraw0 = performance.now();
    if (precise && frame) cancelAnimationFrame(frame);
    frame = 0;
    const axes = cameraAxes(yaw, pitch);
    const { lo0, hi0, lo1, hi1 } = computeBounds(axes);
    const baseS = (packed.count||geometryPreview?.lines?.length)
      ? Math.min((W - 46) / Math.max(0.01, hi0 - lo0), (H - 46) / Math.max(0.01, hi1 - lo1))
      : 40;
    const s = zoom * baseS;
    const cx = (lo0 + hi0) * 0.5;
    const cy = (lo1 + hi1) * 0.5;
    lastCamState = { axes, s, cx, cy, pan: [pan[0], pan[1]] };
    const selectionKey=[...selectedIds].join(",");

    // A member selection at the identical camera cannot change base steel
    // geometry, clipping or pick buffers. Retain full-precision path strings
    // and update only the selection layer; never reuse a coarse gesture or a
    // projection where changing selection can reveal simplified box edges.
    if(!precise&&!interacting&&!resultOverlay&&baseCam?.projectedSegments&&
       !baseCam.selectionAffectsGeometry&&baseCam.yaw===yaw&&baseCam.pitch===pitch&&
       baseCam.sliceRev===sliceRev&&baseCam.zoom===zoom&&baseCam.pan[0]===pan[0]&&baseCam.pan[1]===pan[1]&&
       (baseCam.selectedId!==selectedId||baseCam.selectedKind!==selectedKind||baseCam.selectedMultiKey!==selectionKey)){
      const {selected}=selectedGeometryIndices();
      const chosen=selectedProjectedPath(baseCam.projectedSegments,packed.entityIdx,selected,packed.count>600);
      if(viewportGroup.hasAttribute("transform"))viewportGroup.removeAttribute("transform");
      if(svg.getAttribute("shape-rendering")!=="auto")svg.setAttribute("shape-rendering","auto");
      if(paths[2].getAttribute("stroke-width")!=="2.4")paths[2].setAttribute("stroke-width","2.4");
      setPathData(paths[4],chosen.path);svg.dataset.coincidentPaintOmitted=String(baseCam.basePaintOmitted+chosen.omitted);
      Object.assign(baseCam,{selectedId,selectedKind,selectedMultiKey:selectionKey});
      updateOverlay();lastFrameMs=performance.now()-tDraw0;svg.setAttribute("data-last-frame-ms",String(lastFrameMs));svg.dataset.renderMs=String(lastFrameMs);
      return;
    }

    // A transform is valid only when the cached paths contain every segment.
    // A clipped or simplified cache cannot reveal newly entering geometry.
    // Result layers also contain viewport-specific samples and must rebuild.
    if (
      !precise &&
      baseCam && baseCam.completeGeometry && !resultOverlay &&
      baseCam.yaw === yaw &&
      baseCam.pitch === pitch &&
      baseCam.sliceRev === sliceRev &&
      baseCam.selectedId === selectedId &&
      baseCam.selectedKind === selectedKind &&
      baseCam.selectedMultiKey === selectionKey &&
      zoom / baseCam.zoom >= 0.6 &&
      zoom / baseCam.zoom <= 1.65
    ) {
      const k = zoom / baseCam.zoom;
      const tx = W * 0.5 + pan[0] - k * (W * 0.5 + baseCam.pan[0]);
      const ty = H * 0.5 + pan[1] - k * (H * 0.5 + baseCam.pan[1]);
      viewportGroup.setAttribute("transform", `translate(${tx.toFixed(2)},${ty.toFixed(2)}) scale(${k.toFixed(4)})`);
      svg.setAttribute("shape-rendering", interacting ? "optimizeSpeed" : "auto");
      updateOverlay();
      lastFrameMs = performance.now() - tDraw0;svg.setAttribute("data-last-frame-ms",String(lastFrameMs));svg.dataset.renderMs=String(lastFrameMs);
      return;
    }

    viewportGroup.removeAttribute("transform");
    svg.setAttribute("shape-rendering", interacting && !precise ? "optimizeSpeed" : "auto");
    paths[2].setAttribute("stroke-width", interacting && !precise && packed.count > 1500 ? "1.3" : "2.4");

    const hw = W * 0.5 + pan[0];
    const hh = H * 0.5 + pan[1];
    const r0 = axes.right[0], r1 = axes.right[1], r2 = axes.right[2];
    const u0 = axes.up[0], u1 = axes.up[1], u2 = axes.up[2];
    const n = packed.count;
    const coords = packed.coords;
    const kinds = packed.kinds;
    const boxRadius = packed.boxRadius;
    const primary = packed.primary;
    const entityIdx = packed.entityIdx;
    const idList = packed.idList;
    const screenBuf = packed.screenBuf;
    const {primary:selectedIdx,selected:selectedIdxSet}=selectedGeometryIndices();

    const d0 = [];
    const d1 = [];
    const d2 = [];
    const d3 = [];
    const d4 = [];
    const rpaths=resultOverlay?Object.fromEntries(Object.keys(resultPaths).map(k=>[k,[]])):null;
    heatCandidates=[];
    const heatComponentsDrawn=new Set();
    const useQuantized = interacting && !precise && n > 600;
    const overviewSimplify = n > 1200;
    const projectedSegments=!resultOverlay&&!useQuantized?new Array(n):null;
    let selectionAffectsGeometry=false;
    // Orthographic rack views can project hundreds of physical members onto
    // exactly the same screen segment. Repainting coincident SVG subpaths
    // with the same style adds no information but can stall Chromium paint.
    // Never change packed entities, selection/picking buffers or source rows;
    // deduplicate only visually identical primitives within a paint layer.
    const painted=n>600?new Map():null;let duplicatePaint=0,duplicateSelectionPaint=0;
    const paint=(bucket,segment)=>{
      if(!painted){bucket.push(segment);return;}
      let seen=painted.get(bucket);if(!seen){seen=new Set();painted.set(bucket,seen);}
      if(seen.has(segment)){duplicatePaint++;if(bucket===d4)duplicateSelectionPaint++;return;}
      seen.add(segment);bucket.push(segment);
    };

    let completeGeometry = true;
    for (let i = 0; i < n; i++) {
      const k = kinds[i];
      const ei = entityIdx[i];
      if(overviewSimplify&&k<=1&&!primary[i]&&boxRadius[i]*s<5.0)selectionAffectsGeometry=true;
      if (selectionAffectsGeometry&&k<=1&&!primary[i]&&ei!==selectedIdx&&boxRadius[i]*s<5.0) {
        completeGeometry = false;
        screenBuf[i * 4] = -99999;
        continue;
      }
      const b = i * 6;
      const sx1 = ((coords[b] * r0 + coords[b + 1] * r1 + coords[b + 2] * r2) - cx) * s + hw;
      const sy1 = (-(coords[b] * u0 + coords[b + 1] * u1 + coords[b + 2] * u2) - cy) * s + hh;
      const sx2 = ((coords[b + 3] * r0 + coords[b + 4] * r1 + coords[b + 5] * r2) - cx) * s + hw;
      const sy2 = (-(coords[b + 3] * u0 + coords[b + 4] * u1 + coords[b + 5] * u2) - cy) * s + hh;

      const sb = i * 4;
      screenBuf[sb] = sx1;
      screenBuf[sb + 1] = sy1;
      screenBuf[sb + 2] = sx2;
      screenBuf[sb + 3] = sy2;

      if (Math.max(sx1, sx2) < -2 || Math.min(sx1, sx2) > W + 2 || Math.max(sy1, sy2) < -2 || Math.min(sy1, sy2) > H + 2) {
        completeGeometry = false;
        continue;
      }
      const seg = useQuantized
        ? `M${Math.round(sx1)},${Math.round(sy1)}L${Math.round(sx2)},${Math.round(sy2)}`
        : `M${sx1.toFixed(1)},${sy1.toFixed(1)}L${sx2.toFixed(1)},${sy2.toFixed(1)}`;
      if(projectedSegments)projectedSegments[i]=seg;
      if (k === 0) paint(d0,seg);
      else if (k === 1) paint(d1,seg);
      else if (k === 2) paint(d2,seg);
      else paint(d3,seg);
      if(resultOverlay?.mode==="utilization_heat"&&resultOverlay.heatScope!=="steel"&&k<=1){
        const id=idList[ei],d=resultOverlay.utilization.get(id);
        if(d&&d.kind===packed.kindList[ei]&&heatFilterMatches(d,resultOverlay.heatFilter,resultOverlay.heatThreshold)){
          paint(rpaths[d.style],seg);heatComponentsDrawn.add(id);
        }
      }
      if(resultOverlay&&k>=2&&packed.kindList[ei]==="members"){
        const id=idList[ei];
        if(resultOverlay.mode==="utilization"){const category=resultOverlay.utilization.get(id)??"missing";if(!resultOverlay.statusFilter||category===resultOverlay.statusFilter)paint(rpaths[category],seg);}
        else if(resultOverlay.mode==="ur"){
          const row=resultOverlay.urRows.get(id),keys=row?urPaintLayers(row,resultOverlay.urRange):["missing"];
          const filter=resultOverlay.statusFilter;
          if(!filter||keys.includes(filter)||row?.band===filter)for(const key of keys)paint(rpaths[key],seg);
        }
        else if(resultOverlay.mode==="utilization_heat"&&resultOverlay.heatScope==="steel"){
          const d=resultOverlay.utilization.get(id);
          if(d&&heatFilterMatches(d,resultOverlay.heatFilter,resultOverlay.heatThreshold)){paint(rpaths[d.style],seg);
          if(primary[i])heatCandidates.push({datum:d,point:[(coords[b]+coords[b+3])/2,(coords[b+1]+coords[b+4])/2,(coords[b+2]+coords[b+5])/2]});}
        }
        else if(resultOverlay.mode==="deflection"&&primary[i]&&!heatComponentsDrawn.has(id)){
          heatComponentsDrawn.add(id);
          const curve=resultOverlay.curves.get(id),move=resultOverlay.deflected.get(id);
          if(curve){
            for(const part of curve){const p=part.points.map(q=>projectWorldPoint(q,lastCamState));if(!p.every(v=>v.every(Number.isFinite)))continue;
              const fmt=v=>v.map(z=>z.toFixed(1)).join(",");
              rpaths.deflection_curve.push(part.kind==="cubic"?"M"+fmt(p[0])+"C"+p.slice(1).map(fmt).join(" "):p.map((v,j)=>(j?"L":"M")+fmt(v)).join(""));
            }
          }else if(move){
            const a=projectWorldPoint(add(Array.from(coords.subarray(b,b+3)),move[0]),lastCamState);
            const z=projectWorldPoint(add(Array.from(coords.subarray(b+3,b+6)),move[1]),lastCamState);
            if(a.every(Number.isFinite)&&z.every(Number.isFinite))rpaths.deflection.push(`M${a[0].toFixed(1)},${a[1].toFixed(1)}L${z[0].toFixed(1)},${z[1].toFixed(1)}`);
          }
        }
      }
      if (selectedIdxSet.has(ei)) paint(d4,seg);
    }

    if(resultOverlay?.mode==="utilization_heat"&&resultOverlay.heatScope!=="steel"){
      const supportMap=new Map((currentModel?.supports??[]).map(s=>[s.id,s]));
      const fMap=new Map((currentModel?.foundations??[]).map(f=>[f.id,f]));
      const sleeperMap=new Map((currentModel?.sleepers??[]).map(s=>[s.id,s]));
      for(const id of heatComponentsDrawn){
        const d=resultOverlay.utilization.get(id);let point=null;
        if(d.kind==="foundations"){const f=fMap.get(id),s=supportMap.get(f?.support_ids?.[0]);
          if(finite3(s?.xyz_m)&&Array.isArray(f?.center_xz_m)&&f.center_xz_m.every(Number.isFinite)&&Number.isFinite(f.h_m)&&Number.isFinite(f.pedestal_h_m))point=[f.center_xz_m[0],s.xyz_m[1]-f.pedestal_h_m-f.h_m/2,f.center_xz_m[1]];
        }else if(d.kind==="sleepers"){const s=sleeperMap.get(id);if(finite3(s?.p1_xyz_m)&&finite3(s?.p2_xyz_m))point=scaleVec(add(s.p1_xyz_m,s.p2_xyz_m),.5);}
        if(finite3(point))heatCandidates.push({datum:d,point});
      }
    }
    if(resultOverlay?.mode==="reactions"){
      const r=resultOverlay;
      for(const [point,force]of r.reactions){
        if(!pointMatchesSlice(point,sliceFilter))continue;
        const [x,y]=projectWorldPoint(point,lastCamState);
        if(x<0||x>W||y<0||y>H)continue;
        const dx=dot(force,axes.right),dy=-dot(force,axes.up),norm=Math.hypot(dx,dy);
        if(norm<=r.max*1e-9)continue; // normal-to-view or zero force; no invented direction
        const length=47*Math.min(1,norm/(r.reactionMax??r.max)), u=dx/norm,v=dy/norm,tx=x+u*length,ty=y+v*length;
        const h=Math.min(6,length*.4);
        const points=[[x,y],[tx,ty],[tx-h*u+h*.55*v,ty-h*v-h*.55*u],[tx-h*u-h*.55*v,ty-h*v+h*.55*u]].map(p=>p.map(z=>z.toFixed(1)).join(","));
        rpaths.reactions.push(`M${points[0]}L${points[1]}L${points[2]}M${points[1]}L${points[3]}`);
      }
    }
    if(resultOverlay?.signedState){
      const v=resultOverlay.signedState;
      for(const sample of v.rows){
        if(!finite3(sample.anchor)||!pointMatchesSlice(sample.anchor,sliceFilter))continue;
        const [x,y]=projectWorldPoint(sample.anchor,lastCamState);if(x<0||x>W||y<0||y>H)continue;
        const bin=signedColorBin(sample.value,v.scale);if(resultOverlay.statusFilter&&bin!==resultOverlay.statusFilter)continue;
        const x0=x.toFixed(1),y0=y.toFixed(1),l=(x-4).toFixed(1),r=(x+4).toFixed(1),t=(y-4).toFixed(1),b=(y+4).toFixed(1);
        // Each marker is at the actual source coordinate, never a fabricated
        // segment interpolation. Equal extrema at one station remain distinct ticks.
        const d=sample.quantity==="reaction"?`M${l},${t}L${r},${t}L${r},${b}L${l},${b}Z`:
          sample.quantity==="displacement"?`M${x0},${t}L${r},${y0}L${x0},${b}L${l},${y0}Z`:
          sample.extremum==="minimum"?`M${l},${y0}L${r},${y0}`:sample.extremum==="maximum"?`M${x0},${t}L${x0},${b}`:
          `M${l},${y0}L${r},${y0}M${x0},${t}L${x0},${b}`;
        rpaths[bin].push(d);
      }
    }
    if(resultOverlay?.componentState){
      for(const row of resultOverlay.componentState.rows){
        if(!finite3(row.anchor)||!pointMatchesSlice(row.anchor,sliceFilter)||resultOverlay.statusFilter&&row.paintKey!==resultOverlay.statusFilter)continue;
        const [x,y]=projectWorldPoint(row.anchor,lastCamState);if(x<0||x>W||y<0||y>H)continue;
        const cx=x.toFixed(1),cy=y.toFixed(1),l=(x-8).toFixed(1),r=(x+8).toFixed(1),t=(y-8).toFixed(1),b=(y+8).toFixed(1);
        // Two member ends may share a port: retain distinct, centered glyphs.
        const d=row.end==="i"?`M${l},${cy}L${cx},${t}L${r},${cy}`:row.end==="j"?`M${l},${cy}L${cx},${b}L${r},${cy}`:row.kind==="supports"?`M${l},${t}L${r},${t}L${r},${b}L${l},${b}Z`:`M${cx},${t}L${r},${cy}L${cx},${b}L${l},${cy}Z`;
        rpaths[row.paintKey]?.push(d);
      }
    }
    if(rpaths)for(const [k,path]of Object.entries(resultPaths))path.setAttribute("d",rpaths[k].join(""));
    svg.dataset.coincidentPaintOmitted=String(duplicatePaint);
    setPathData(paths[0],d0.join(""));setPathData(paths[1],d1.join(""));setPathData(paths[2],d2.join(""));
    setPathData(paths[3],d3.join(""));setPathData(paths[4],d4.join(""));
    baseCam = { yaw, pitch, zoom, pan: [pan[0], pan[1]], completeGeometry, sliceRev, selectedId, selectedKind, selectedMultiKey: selectionKey,
      projectedSegments,selectionAffectsGeometry,basePaintOmitted:duplicatePaint-duplicateSelectionPaint };
    updateOverlay();
    lastFrameMs = performance.now() - tDraw0;svg.setAttribute("data-last-frame-ms",String(lastFrameMs));svg.dataset.renderMs=String(lastFrameMs);
  }

  function queue(isGesture = false) {
    if (isGesture) {
      interacting = true;
      if (settleTimer) clearTimeout(settleTimer);
      settleTimer = setTimeout(() => {
        interacting = false;
        draw(true);
      }, 90);
    }
    if (!frame) frame = requestAnimationFrame(() => draw(false));
  }

  function svgCoords(e) {
    const ctm = svg.getScreenCTM();
    if (!ctm) return null;
    const p = svg.createSVGPoint();
    p.x = e.clientX;
    p.y = e.clientY;
    const q = p.matrixTransform(ctm.inverse());
    return [q.x, q.y];
  }

  function findSnapPoint(sx, sy) {
    const candidates=[];
    for (const pt of slicePorts) {
      if(pendingStart && axisLock && toolMode==="add-member" &&
        pt.xyz_m.some((v,i)=>i!=="XYZ".indexOf(axisLock)&&Math.abs(v-pendingStart.xyz[i])>1e-6)) continue;
      const [px,py]=projectWorldPoint(pt.xyz_m,lastCamState);
      const distance=Math.hypot(px-sx,py-sy);
      if(distance<11)candidates.push({kind:"port",portId:pt.id,xyz:[...pt.xyz_m],screen:[px,py],distance});
    }
    const bestPort=chooseProjectedPort(candidates);
    const wp=screenToWorkplane(sx,sy,lastCamState,W,H,workplane.plane,workplane.offsetM);
    if(bestPort?.kind==="port")return bestPort;
    if(bestPort?.kind==="ambiguous"){
      if(wp){const xyz=snapCanvasPlane(wp,workplane.plane,workplane.offsetM,Number(workplane.snapM));if(pointMatchesSlice(xyz,sliceFilter))bestPort.independent={kind:"workplane",portId:null,xyz,screen:projectWorldPoint(xyz,lastCamState)};}
      return bestPort;
    }
    if(toolMode==="add-member" && !axisLock && (currentModel?.members?.length||0)<=1200){
      const visibleMembers=(currentModel?.members||[]).filter(m=>pointMatchesSlice([m.xi_m,m.yi_m,m.zi_m],sliceFilter)&&pointMatchesSlice([m.xj_m,m.yj_m,m.zj_m],sliceFilter));
      const mpSnap=findMemberMidpointAndPerpSnaps(visibleMembers,pendingStart?.xyz??null,pt=>projectWorldPoint(pt,lastCamState),sx,sy,11);
      if(mpSnap)return mpSnap;
    }
    if(!wp)return null;
    let snapped=snapCanvasPlane(wp,workplane.plane,workplane.offsetM,Number(workplane.snapM));
    if(pendingStart && axisLock && toolMode==="add-member"){
      snapped=applyAxisLock(pendingStart.xyz,snapped,axisLock);
    }
    if (!pointMatchesSlice(snapped, sliceFilter)) return null;
    const [gx, gy] = projectWorldPoint(snapped, lastCamState);
    return { kind: "workplane", portId: null, xyz: snapped.map((v) => Math.round(v * 1e6) / 1e6), screen: [gx, gy] };
  }

  function pickEntityAt(sx, sy) {
    let glyph = null, glyphDist = 7;
    for (const g of shownGlyphs) {
      if (!g.screen) continue;
      const d = Math.hypot(g.screen[0] - sx, g.screen[1] - sy);
      if (d < glyphDist) { glyph = g; glyphDist = d; }
    }
    if (glyph) return { id: glyph.id, kind: glyph.kind };
    if (!baseCam) return null;
    // A recent fast pan/zoom can leave screenBuf in the previous path's
    // coordinates until settle. Invert SVG's transform before hit testing.
    const k = zoom / baseCam.zoom;
    const tx = W * 0.5 + pan[0] - k * (W * 0.5 + baseCam.pan[0]);
    const ty = H * 0.5 + pan[1] - k * (H * 0.5 + baseCam.pan[1]);
    sx = (sx - tx) / k;
    sy = (sy - ty) / k;
    const radius = 8 / k;
    let bestIdx = -1;
    let bestD = radius;
    const n = packed.count;
    const buf = packed.screenBuf;
    const kinds = packed.kinds;
    const entityIdx = packed.entityIdx;
    for (let i = 0; i < n; i++) {
      const sb = i * 4;
      const sx1 = buf[sb];
      if (sx1 < -50000) continue;
      const sy1 = buf[sb + 1];
      const sx2 = buf[sb + 2];
      const sy2 = buf[sb + 3];
      const minX = sx1 < sx2 ? sx1 : sx2;
      const maxX = sx1 > sx2 ? sx1 : sx2;
      const minY = sy1 < sy2 ? sy1 : sy2;
      const maxY = sy1 > sy2 ? sy1 : sy2;
      if (sx < minX - radius || sx > maxX + radius || sy < minY - radius || sy > maxY + radius) continue;
      const d = pointSegDist(sx, sy, sx1, sy1, sx2, sy2);
      // Slight priority to steel/brace over foundation bounding edges
      const bias = kinds[i] >= 2 ? 0 : 1.25 / k;
      if (d + bias < bestD) {
        bestD = d + bias;
        bestIdx = entityIdx[i];
      }
    }
    return bestIdx >= 0 ? {id: packed.idList[bestIdx], kind: packed.kindList[bestIdx]} : null;
  }

  function pickMembersInBox(x1, y1, x2, y2) {
    if (!baseCam) return [];
    const k = zoom / baseCam.zoom;
    const tx = W * 0.5 + pan[0] - k * (W * 0.5 + baseCam.pan[0]);
    const ty = H * 0.5 + pan[1] - k * (H * 0.5 + baseCam.pan[1]);
    const loX = (Math.min(x1, x2) - tx) / k, hiX = (Math.max(x1, x2) - tx) / k;
    const loY = (Math.min(y1, y2) - ty) / k, hiY = (Math.max(y1, y2) - ty) / k;
    const hits = new Set();
    const buf = packed.screenBuf;
    for (let i = 0; i < packed.count; i++) {
      const ei = packed.entityIdx[i];
      if (packed.kindList[ei] !== "members") continue;
      const sb = i * 4;
      const ax = buf[sb], ay = buf[sb + 1], bx = buf[sb + 2], by = buf[sb + 3];
      if (ax < -50000) continue;
      if (ax >= loX && ax <= hiX && ay >= loY && ay <= hiY && bx >= loX && bx <= hiX && by >= loY && by <= hiY) {
        hits.add(packed.idList[ei]);
      }
    }
    return [...hits];
  }

  function memberPointAt(sx,sy){
    const near=[];
    for(const m of currentModel?.members??[]){
      const a=[m.xi_m,m.yi_m,m.zi_m],b=[m.xj_m,m.yj_m,m.zj_m];
      if(!finite3(a)||!finite3(b)||!pointMatchesSlice(a,sliceFilter)||!pointMatchesSlice(b,sliceFilter))continue;
      const p=projectWorldPoint(a,lastCamState),q=projectWorldPoint(b,lastCamState);
      const dx=q[0]-p[0],dy=q[1]-p[1],den=dx*dx+dy*dy;
      if(den<64)continue;
      const ratio=Math.max(0,Math.min(1,((sx-p[0])*dx+(sy-p[1])*dy)/den));
      const d=Math.hypot(sx-p[0]-ratio*dx,sy-p[1]-ratio*dy);
      if(d<9)near.push({memberId:m.id,stationMm:ratio*Math.hypot(...b.map((x,i)=>x-a[i]))*1000,distance:d});
    }
    near.sort((a,b)=>a.distance-b.distance||a.memberId.localeCompare(b.memberId));
    return !near.length?null:near.length>1&&near[1].distance-near[0].distance<2?{ambiguous:true}:near[0];
  }
  const brushMime="application/x-steelsections-brush";
  if(onSectionDrop){
    svg.addEventListener("dragover",e=>{if(Array.from(e.dataTransfer?.types??[]).includes(brushMime)){e.preventDefault();e.dataTransfer.dropEffect="copy";}});
    svg.addEventListener("drop",e=>{
      const name=e.dataTransfer?.getData(brushMime);if(!name)return;
      e.preventDefault();const coord=svgCoords(e);if(!coord||coord[0]<0||coord[0]>W||coord[1]<0||coord[1]>H)return;
      if(frame||!baseCam)draw(true);
      const picked=memberPointAt(...coord),snap=findSnapPoint(...coord);
      onSectionDrop({name,entity:picked?.memberId?{id:picked.memberId,kind:"members"}:null,ambiguous:!!picked?.ambiguous,snap});
    });
  }
  function movedPoint(e,gesture){
    const coord=svgCoords(e);if(!coord||!gesture.port||coord[0]<0||coord[0]>W||coord[1]<0||coord[1]>H)return null;
    const normal={XY:2,YZ:0,XZ:1}[workplane.plane],offset=gesture.port.xyz[normal];
    const wp=screenToWorkplane(...coord,lastCamState,W,H,workplane.plane,offset);
    return wp?snapCanvasPlane(wp,workplane.plane,offset,Number(workplane.snapM)):null;
  }

  function finishDrag(pointerId) {
    if (!drag || drag.pointerId !== pointerId) return null;
    const current = drag;
    drag = null;
    if(current.port){previewLine.setAttribute("visibility","hidden");snapRing.setAttribute("visibility","hidden");}
    if(current.marquee){marqueeRect.setAttribute("visibility","hidden");}
    if (svg.hasPointerCapture?.(pointerId)) {
      try { svg.releasePointerCapture(pointerId); } catch {}
    }
    return current;
  }

  svg.addEventListener("pointerleave", () => {
    lastHoverSnap=null;onHover(null);
    hideHoverTooltip();
    hideDrawPreviewPill();
    supportPreviewLayer.setAttribute("visibility", "hidden");
  });

  svg.addEventListener("pointerdown", (e) => {
    hideHoverTooltip();
    const buttonMask = e.button === PRIMARY_BUTTON ? 1 : e.button === MIDDLE_BUTTON ? 4 : 0;
    if (e.isPrimary === false || !buttonMask || e.buttons !== buttonMask || drag) return;
    // Preserve browser right-click context behavior. Consume middle-button
    // autoscroll and native primary-button text selection; keep CAD focus.
    if (e.button === MIDDLE_BUTTON) e.preventDefault();
    else if(e.button===PRIMARY_BUTTON){e.preventDefault();svg.focus({preventScroll:true});}
    let port=null;
    if(toolMode==="move-port"&&e.button===PRIMARY_BUTTON&&!e.shiftKey){if(frame||!baseCam)draw(true);const c=svgCoords(e),snap=c?findSnapPoint(...c):null;if(snap?.kind==="port")port=snap;}
    const marquee = Boolean(onMultiSelect && toolMode === "select" && e.altKey && e.button === PRIMARY_BUTTON && !e.shiftKey);
    const startSvg = marquee ? svgCoords(e) : null;
    drag = { pointerId: e.pointerId, button: e.button, mask: buttonMask, tool: toolMode, port, marquee, startSvg,
      x: e.clientX, y: e.clientY, moved: 0, pan: !marquee && (e.shiftKey || e.button === MIDDLE_BUTTON) };
    if (svg.setPointerCapture) {
      try { svg.setPointerCapture(e.pointerId); } catch {}
    }
  });

  // The Pointer Events protocol only sends pointerdown on the first button;
  // the companion mouse event catches a chord even without intervening motion.
  svg.addEventListener("mousedown", (e) => {
    if (drag && e.button !== drag.button) finishDrag(drag.pointerId);
  });
  svg.addEventListener("auxclick", (e) => {
    if (e.button === MIDDLE_BUTTON) e.preventDefault();
  });

  svg.addEventListener("pointermove", (e) => {
    if (drag) {
      if (drag.pointerId !== e.pointerId) return;
      if (e.buttons !== drag.mask) {
        finishDrag(e.pointerId);
        return;
      }
      const dx = e.clientX - drag.x;
      const dy = e.clientY - drag.y;
      drag.x = e.clientX;
      drag.y = e.clientY;
      drag.moved += Math.hypot(dx, dy);
      if (drag.moved > NAV_THRESHOLD_CSS_PX) {
        if (drag.marquee && drag.startSvg) {
          const cur = svgCoords(e);
          if (cur) {
            const rx = Math.min(drag.startSvg[0], cur[0]), ry = Math.min(drag.startSvg[1], cur[1]);
            marqueeRect.setAttribute("x", rx.toFixed(1));
            marqueeRect.setAttribute("y", ry.toFixed(1));
            marqueeRect.setAttribute("width", Math.abs(cur[0] - drag.startSvg[0]).toFixed(1));
            marqueeRect.setAttribute("height", Math.abs(cur[1] - drag.startSvg[1]).toFixed(1));
            marqueeRect.setAttribute("visibility", "visible");
          }
          return;
        }
        if(drag.port){const xyz=movedPoint(e,drag);if(xyz){const a=projectWorldPoint(drag.port.xyz,lastCamState),b=projectWorldPoint(xyz,lastCamState);for(const [k,v] of Object.entries({x1:a[0],y1:a[1],x2:b[0],y2:b[1]}))previewLine.setAttribute(k,v);previewLine.setAttribute("visibility","visible");snapRing.setAttribute("cx",b[0]);snapRing.setAttribute("cy",b[1]);snapRing.setAttribute("visibility","visible");onHover({kind:"workplane",xyz});}return;}
        if (drag.pan) {
          const [pdx, pdy] = cssDeltaToSvg(dx, dy, svg.getScreenCTM?.());
          pan[0] += pdx;
          pan[1] += pdy;
        } else {
          yaw += dx * 0.35;
          pitch = Math.max(-90, Math.min(90, pitch + dy * 0.35));
        }
        queue(true);
      }
      return;
    }
    // No preview, hit testing or callbacks during non-primary mouse drags.
    if (e.buttons) return;
    if (toolMode === "select") {
      supportPreviewLayer.setAttribute("visibility", "hidden");
      if (baseCam && packed.count <= 4000) {
        const coord = svgCoords(e);
        const picked = coord && coord[0] >= 0 && coord[0] <= W && coord[1] >= 0 && coord[1] <= H ? pickEntityAt(...coord) : null;
        if (picked?.kind === "members") {
          const m = currentModel?.members?.find((x) => x.id === picked.id);
          if (m) showHoverTooltip(coord[0], coord[1], formatMemberHoverSummary(m, analysisResult));
          else hideHoverTooltip();
        } else {
          hideHoverTooltip();
        }
      } else {
        hideHoverTooltip();
      }
      return;
    }
    hideHoverTooltip();
    if (["add-load", "attach-member", "physical-stub"].includes(toolMode)) {
      supportPreviewLayer.setAttribute("visibility", "hidden");
      hideDrawPreviewPill();
      previewLine.setAttribute("visibility", "hidden");
      const coord = svgCoords(e);
      const hit = coord && coord[0] >= 0 && coord[0] <= W && coord[1] >= 0 && coord[1] <= H ? memberPointAt(...coord) : null;
      if (hit?.memberId) {
        const m = currentModel?.members?.find((x) => x.id === hit.memberId);
        if (m) {
          const a = [m.xi_m, m.yi_m, m.zi_m], b = [m.xj_m, m.yj_m, m.zj_m];
          const lenMm = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) * 1000;
          const ratio = lenMm > 0 ? Math.max(0, Math.min(1, hit.stationMm / lenMm)) : 0;
          const pt3 = a.map((v, i) => v + (b[i] - v) * ratio);
          const scr = projectWorldPoint(pt3, lastCamState);
          snapRing.setAttribute("cx", scr[0].toFixed(1));
          snapRing.setAttribute("cy", scr[1].toFixed(1));
          snapRing.setAttribute("stroke", "#d97706");
          snapRing.setAttribute("visibility", "visible");
          const rounded50 = Math.round(hit.stationMm / 50) * 50;
          showHoverTooltip(scr[0], scr[1], `${m.id} · ${Math.round(hit.stationMm)} mm (≈${rounded50} mm · ${ratio.toFixed(2)} L)`);
          onHover({ kind: "member-station", memberId: m.id, stationMm: hit.stationMm, xyz: pt3, screen: scr });
          return;
        }
      }
      snapRing.setAttribute("visibility", "hidden");
      onHover(null);
      return;
    }
    if (slicePorts.length + packed.count <= 8000) {
      const coord = svgCoords(e);
      const snap = coord ? findSnapPoint(...coord) : null;
      lastHoverSnap = snap;
      updateSupportPreview(snap);
      if (snap) {
        snapRing.setAttribute("cx", snap.screen[0].toFixed(1));
        snapRing.setAttribute("cy", snap.screen[1].toFixed(1));
        snapRing.setAttribute("stroke", snap.kind === "port" ? "#16a34a" : snap.kind === "ambiguous" ? "#be185d" : (snap.kind === "midpoint" || snap.kind === "perpendicular") ? "#7c3aed" : "#d97706");
        snapRing.setAttribute("visibility", "visible");
        if (pendingStart) {
          const [ax, ay] = projectWorldPoint(pendingStart.xyz, lastCamState);
          previewLine.setAttribute("x1", ax.toFixed(1));
          previewLine.setAttribute("y1", ay.toFixed(1));
          previewLine.setAttribute("x2", snap.screen[0].toFixed(1));
          previewLine.setAttribute("y2", snap.screen[1].toFixed(1));
          previewLine.setAttribute("visibility", "visible");
          updateDrawPreviewPill(ax, ay, snap.screen[0], snap.screen[1], snap.xyz, snap.kind);
        } else {
          previewLine.setAttribute("visibility", "hidden");
          hideDrawPreviewPill();
        }
        onHover(snap);
      } else {
        snapRing.setAttribute("visibility", "hidden");
        previewLine.setAttribute("visibility", "hidden");
        hideDrawPreviewPill();
        onHover(null);
      }
    }
  });

  svg.addEventListener("pointerup", (e) => {
    const gesture = finishDrag(e.pointerId);
    if(gesture?.port&&gesture.moved>NAV_THRESHOLD_CSS_PX&&gesture.tool===toolMode&&!e.buttons&&e.button===PRIMARY_BUTTON&&!e.shiftKey){const xyzM=movedPoint(e,gesture);if(xyzM)onPortMove?.({portId:gesture.port.portId,xyzM});else if(isWorkplaneEdgeOn(lastCamState.axes,workplane.plane))onStatus(`Workplane ${workplane.plane} is edge-on in this view; switch workplane or orbit the camera.`);return;}
    if (gesture?.marquee && gesture.startSvg && gesture.moved > NAV_THRESHOLD_CSS_PX && gesture.tool === toolMode && !e.buttons && e.button === PRIMARY_BUTTON) {
      const endSvg = svgCoords(e);
      if (endSvg) {
        if (frame || !baseCam) draw(true);
        const ids = pickMembersInBox(gesture.startSvg[0], gesture.startSvg[1], endSvg[0], endSvg[1]);
        if (ids.length) {
          setSelectedIds(ids, "members");
          onMultiSelect?.(ids);
        }
      }
      return;
    }
    const stationary = gesture && (gesture.moved + Math.hypot(e.clientX - gesture.x, e.clientY - gesture.y) <= NAV_THRESHOLD_CSS_PX);
    const additive = Boolean(onMultiSelect && toolMode === "select" && stationary && (e.shiftKey || e.ctrlKey || e.metaKey));
    if (!gesture || gesture.button !== PRIMARY_BUTTON || e.button !== PRIMARY_BUTTON ||
        e.buttons || (!additive && (gesture.pan || e.shiftKey)) || gesture.tool !== toolMode || !stationary) return;
    const coord = svgCoords(e);
    if (!coord || coord[0] < 0 || coord[0] > W || coord[1] < 0 || coord[1] > H) return;
    // Refresh projection if a navigation/model frame is still queued.
    if (frame || !baseCam) draw(true);
    if(["add-load","attach-member","physical-stub"].includes(toolMode)){onMemberPoint?.({...memberPointAt(...coord),toolMode});return;}
    if (toolMode === "select") {
      const picked = pickEntityAt(...coord);
      if (additive && picked?.kind === "members") {
        const next = new Set(selectedKind === "members" ? selectedIds : []);
        if (next.has(picked.id)) next.delete(picked.id);
        else next.add(picked.id);
        const list = [...next];
        if (!list.length) { setSelection(null, null); onSelect(null, null); }
        else if (list.length === 1) { setSelection(list[0], "members"); onSelect(list[0], "members"); }
        else { setSelectedIds(list, "members"); onMultiSelect?.(list); }
        return;
      }
      setSelection(picked?.id ?? null, picked?.kind ?? null);
      // Emit once for the user action; selectId replays are silent.
      onSelect(picked?.id ?? null, picked?.kind ?? null);
    } else {
      const snap = findSnapPoint(...coord);
      if (snap) onWorkplaneClick(snap, { toolMode, pendingStart, event: e });
      else if (isWorkplaneEdgeOn(lastCamState.axes, workplane.plane)) {
        onStatus(`Workplane ${workplane.plane} is edge-on in this view; switch workplane or orbit the camera.`);
      }
    }
  });

  svg.addEventListener("pointercancel", (e) => finishDrag(e.pointerId));
  svg.addEventListener("lostpointercapture", (e) => finishDrag(e.pointerId));

  if (onContext) {
    svg.addEventListener("contextmenu", (e) => {
      if (e.button !== 2 || e.shiftKey || drag) return;
      const coord = svgCoords(e);
      if (!coord || coord[0] < 0 || coord[0] > W || coord[1] < 0 || coord[1] > H) return;
      if (frame || !baseCam) draw(true);
      // No selection, pending connection, history or store change on opening.
      onContext({ event: e, entity: pickEntityAt(...coord), owner: svg });
    });
    svg.addEventListener("keydown", (e) => {
      if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) {
        onContext({event:e, entity:selectedId && selectedKind ? {id:selectedId, kind:selectedKind} : null, owner:svg});
      }
    });
  }

  function setSelection(id, kind) {
    const nextMulti = id && kind === "members" ? new Set([id]) : new Set();
    const sameMulti = nextMulti.size === selectedIds.size && [...nextMulti].every((x) => selectedIds.has(x));
    if (selectedId === id && selectedKind === kind && sameMulti) return;
    const before = selectedKind;
    selectedId = id;
    selectedKind = kind;
    selectedIds = nextMulti;
    if (GLYPH_COLLECTIONS.includes(before) || GLYPH_COLLECTIONS.includes(kind) || before==="members" || kind==="members") setGlyphs();
    queue(false);
  }
  function setSelectedIds(ids, kind = "members") {
    const list = Array.isArray(ids) ? [...new Set(ids.filter(Boolean))] : [];
    if (!list.length) { setSelection(null, null); return; }
    const before = selectedKind;
    selectedId = list[0];
    selectedKind = kind;
    selectedIds = new Set(list);
    if (GLYPH_COLLECTIONS.includes(before) || GLYPH_COLLECTIONS.includes(kind) || before==="members" || kind==="members") setGlyphs();
    queue(false);
  }

  svg.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      const nextZoom = Math.max(0.1, Math.min(100, zoom * Math.exp(-e.deltaY * 0.001)));
      const coord = svgCoords(e);
      if (coord) pan = zoomAroundPoint(pan, zoom, nextZoom, coord[0], coord[1], W, H);
      zoom = nextZoom;
      queue(true);
    },
    { passive: false }
  );

  return {
    setModel(model, preserveCamera = true) {
      cachedLabelModel=null;
      if (drag) finishDrag(drag.pointerId);
      if(currentModel!==model){dropResultLayer();analysisResult=null;labelPreviews.clear();labelHighlight=null;}
      currentModel = model;
      modelBounds3d = computeModelBounds3d(model);
      rawLines = sceneLines(model);
      ports = model?.joint_ports || [];
      slicePorts = sliceFilter.axis === "all" ? ports : ports.filter(p => pointMatchesSlice(p.xyz_m, sliceFilter));
      packed = packLinesForSlice(rawLines, sliceFilter);
      glyphs = spatialGlyphs(currentModel, sliceFilter);
      setGlyphs();
      sliceRev++;
      if (!preserveCamera) {
        zoom = 1;
        pan = [0, 0];
      }
      queue(false);
    },
    applyMemberChange(model, change) {
      const { before, after, index } = change;
      if (currentModel?.members?.[index] !== before || model?.members?.[index] !== after ||
          ["id","ni_port","nj_port","xi_m","yi_m","zi_m","xj_m","yj_m","zj_m"].some(k => before[k] !== after[k])) return false;
      const oldKind = before.role === "brace" ? "brace" : "steel";
      const newKind = after.role === "brace" ? "brace" : "steel";
      if (oldKind !== newKind) {
        const line = rawLines.find(x => x.id === before.id && x.kind === oldKind);
        if (!line) return false;
        line.kind = newKind;
        const entity = packed.idToIdx.get(entityKey("members", after.id));
        if (entity !== undefined) {
          const oldCode = KIND_CODE[oldKind], newCode = KIND_CODE[newKind];
          for (let i = 0; i < packed.count; i++) {
            if (packed.entityIdx[i] === entity && packed.kinds[i] === oldCode) packed.kinds[i] = newCode;
          }
          sliceRev++;
          queue(false);
        }
      }
      const removed=dropResultLayer();
      currentModel = model;
      labelPreviews.clear();labelHighlight=null;
      if(labelsEnabled)queue(false);
      if(removed){baseCam=null;queue(false);}
      return true;
    },
    setLabelConfig(config) {labelConfig=normalizeLabelConfig(config);updateInputLabels();},
    setInputLabels(enabled) {labelsEnabled=Boolean(enabled);labelPreviews.clear();labelHighlight=null;updateInputLabels();},
    setLabelHighlight(target) {labelHighlight=target?labelIdentity(target):null;for(const n of labelNodes)n.group.classList.toggle("wb-svg-label-active",labelIdentity(n.link.target)===labelHighlight);},
    setLabelPreview(target,value) {if(target){const key=labelIdentity(target);if(value===undefined)labelPreviews.delete(key);else labelPreviews.set(key,value);updateInputLabels();}},
    clearLabelPreview() {labelPreviews.clear();labelHighlight=null;updateInputLabels();},
    setResultOverlay(next) {
      if(!next||next.mode==="off"||next.model!==currentModel||!next.result){
        if(dropResultLayer()){baseCam=null;queue(false);}
        return false;
      }
      const {mode,combo,group,result,scale=1,labelMode="priority",sourceIdentity=null,clauseRegistry=null,heatMetric="governing",heatCombo="",heatFilter="all",heatThreshold=.9,heatScope="steel"}=next;
      const statusFilter=(mode==="utilization"&&Object.hasOwn(UTILIZATION_KEYS,next.statusFilter)||mode==="ur"&&Object.hasOwn(UR_STYLES,next.statusFilter)||SIGNED_MODES.includes(mode)&&Object.hasOwn(SIGNED_STYLES,next.statusFilter)||COMPONENT_MODES.includes(mode)&&Object.hasOwn(mode==="joint-face"?SIGNED_STYLES:{...UR_STYLES,...UTILIZATION_KEYS},next.statusFilter))?next.statusFilter:null;
      const metric=mode==="ur"&&UR_METRICS.some(([key])=>key===next.metric)?next.metric:"Gov. UR";
      let urBands=[...UR_DEFAULT_BANDS],urRange=null;
      if(mode==="ur"){
        try{urBands=validateURBands(next.urBands??UR_DEFAULT_BANDS);urRange=next.urRange?validateURRange("fixed",...next.urRange):null;}catch{return false;}
      }
      const urKey=JSON.stringify([metric,urBands,urRange]);const signedState=SIGNED_MODES.includes(mode)?next.signedState:null;const signedKey=signedState?.key??null;const componentState=COMPONENT_MODES.includes(mode)?next.componentState:null,componentKey=componentState?.key??null;
      const reactionMax=mode==="reactions"&&Number.isFinite(next.reactionMax)&&next.reactionMax>0?next.reactionMax:null;
      if(resultOverlay?.result===result&&resultOverlay.mode===mode&&resultOverlay.combo===combo&&resultOverlay.group===group&&resultOverlay.scale===scale&&resultOverlay.statusFilter===statusFilter&&resultOverlay.reactionMax===reactionMax&&resultOverlay.urKey===urKey&&resultOverlay.signedKey===signedKey&&resultOverlay.componentKey===componentKey&&resultOverlay.labelMode===labelMode&&resultOverlay.sourceIdentity===sourceIdentity&&resultOverlay.clauseRegistry===clauseRegistry&&resultOverlay.heatMetric===heatMetric&&resultOverlay.heatCombo===heatCombo&&resultOverlay.heatFilter===heatFilter&&resultOverlay.heatThreshold===heatThreshold&&resultOverlay.heatScope===heatScope)return true;
      const out={mode,combo,group,result,scale,statusFilter,reactionMax,urKey,metric,urRange,signedKey,componentKey,labelMode,sourceIdentity,clauseRegistry,heatMetric,heatCombo,heatFilter,heatThreshold,heatScope};
      if(mode==="utilization"){
        out.utilization=new Map((currentModel.members||[]).map(m=>[m.id,utilizationFor(result,m.id).category]));
      }else if(mode==="utilization_heat"&&(result.steel_design?.members||result.component_design)){
        out.utilization=heatScope==="steel"?new Map((currentModel.members||[]).map(m=>[m.id,scopedMemberHeatDatum(result,m.id,{combo:heatCombo,metric:heatMetric,registry:clauseRegistry?.input_sha256===sourceIdentity?clauseRegistry:null})])):new Map(componentHeatData(currentModel,result,heatScope,{combo:heatCombo,metric:heatMetric,registry:clauseRegistry?.input_sha256===sourceIdentity?clauseRegistry:null}).map(d=>[d.id,d]));
      }else if(mode==="ur"){
        out.urRows=new Map((currentModel.members||[]).map(m=>[m.id,reportedURMetric(result,m.id,metric,urBands)]));
        out.critical=new Set(criticalURRows(currentModel,result,metric,urBands).map(r=>r.id));
      }else if(SIGNED_MODES.includes(mode)&&signedState){
        out.signedState=signedState;
        out.signedRank=signedState.rows.filter(s=>s.value!==null).slice().sort((a,b)=>Math.abs(b.value)-Math.abs(a.value));
        out.signedEntities=new Map();
        for(const kind of ["members","joint_ports"])for(const row of currentModel[kind]??[])out.signedEntities.set(kind+"\u0000"+row.id,row);
      }else if(COMPONENT_MODES.includes(mode)&&componentState){out.componentState=componentState;
      }else if(mode==="deflection"&&group==="SLS"&&[1,10,25,50,100].includes(scale)){
        out.deflected=new Map();out.curves=new Map();
        for(const m of currentModel.members||[]){
          const a=nodeTranslation(result,m.ni_port,combo),b=nodeTranslation(result,m.nj_port,combo);
          if(a&&b){out.deflected.set(m.id,[scaleVec(a,scale),scaleVec(b,scale)]);const shape=recoveredWorldShape(result,m,combo,scale);if(shape)out.curves.set(m.id,shape);}
        }
      }else if(mode==="reactions"&&(group==="ULS"||group==="SLS")){
        out.max=0;out.reactions=[];
        for(const sup of currentModel.supports||[]){
          const f=solvedReactions(result,sup.port_id,combo,group)?.slice(0,3);
          if(finite3(f)&&finite3(sup.xyz_m)){
            const n=Math.hypot(...f);
            if(n>0){out.max=Math.max(n,out.max);out.reactions.push([sup.xyz_m,f]);}
          }
        }
      }else {
        if(dropResultLayer()){baseCam=null;queue(false);}
        return false;
      }
      resultOverlay=out;initResultLayer(mode);
      if(mode==="deflection"){resultLayer.dataset.recoveredCount=String(out.curves?.size??0);resultLayer.dataset.nodalFallbackCount=String((out.deflected?.size??0)-(out.curves?.size??0));}
      else{delete resultLayer.dataset.recoveredCount;delete resultLayer.dataset.nodalFallbackCount;}
      if(sourceIdentity)resultLayer.setAttribute("data-result-identity",sourceIdentity);else resultLayer.removeAttribute("data-result-identity");
      baseCam=null;queue(false);
      return true;
    },
    getHeatExport(){
      if(resultOverlay?.mode!=="utilization_heat"||!resultOverlay.sourceIdentity)return null;
      draw(true);
      return {svg:svg.cloneNode(true),sourceIdentity:resultOverlay.sourceIdentity,scope:resultOverlay.heatScope,metric:resultOverlay.heatMetric,combo:resultOverlay.heatCombo||"Envelope",
        filter:resultOverlay.heatFilter,threshold:resultOverlay.heatThreshold,labels:resultOverlay.labelMode,view:{yaw,pitch,zoom,pan:[...pan],slice:{...sliceFilter}},count:{labelled:heatCountLayer.getAttribute("data-labelled"),visible:heatCountLayer.getAttribute("data-visible"),failedOmitted:heatCountLayer.getAttribute("data-failed-omitted")}};
    },
    setLoadCase(caseId, show = true) {
      const nextCase = String(caseId ?? "");
      const nextShow = Boolean(show);
      if (nextCase === loadCase && nextShow === showForceCues && baseCam) return;
      loadCase = nextCase;
      showForceCues = nextShow;
      if (baseCam && !frame) updateOverlay();
      else queue(false);
    },
    setSlice(slice) {
      const next = { axis: slice?.axis || "all", station: Number(slice?.station || 0), tol: Number(slice?.tol ?? 0.05) };
      if (next.axis !== sliceFilter.axis || next.station !== sliceFilter.station || next.tol !== sliceFilter.tol) {
        if (drag) finishDrag(drag.pointerId);
        sliceFilter = next;
        slicePorts = next.axis === "all" ? ports : ports.filter(p => pointMatchesSlice(p.xyz_m, next));
        packed = packLinesForSlice(rawLines, next);
        glyphs = spatialGlyphs(currentModel, next);
        setGlyphs();
        sliceRev++;
        queue(false);
      }
      return { visibleSegments: packed.count, totalSegments: rawLines.length };
    },
    view(name) {
      [yaw, pitch] = POSES[name] || POSES.iso;
      zoom = 1;
      pan = [0, 0];
      draw(true);
    },
    getCamera: () => ({ yaw, pitch, zoom, pan: [...pan] }),
    setCamera(cam) {
      if (cam.yaw !== undefined) yaw = Number(cam.yaw);
      if (cam.pitch !== undefined) pitch = Math.max(-90, Math.min(90, Number(cam.pitch)));
      if (cam.zoom !== undefined) zoom = Math.max(0.1, Math.min(100, Number(cam.zoom)));
      if (Array.isArray(cam.pan)) pan = [Number(cam.pan[0]), Number(cam.pan[1])];
      draw(true);
    },
    fit() {
      zoom = 1;
      pan = [0, 0];
      draw(true);
    },
    zoom(f) {
      zoom = Math.max(0.1, Math.min(100, zoom * f));
      draw(true);
    },
    setTool(mode) {
      if (drag) finishDrag(drag.pointerId);
      toolMode = mode || "select";
      lastHoverSnap=null;
      axisLock = null;
      typedLength = "";
      hideHoverTooltip();
      hideDrawPreviewPill();
      supportPreviewLayer.setAttribute("visibility", "hidden");
      if (toolMode === "select") {
        pendingStart = null;
        snapRing.setAttribute("visibility", "hidden");
        previewLine.setAttribute("visibility", "hidden");
      }
      updateOverlay();
    },
    setWorkplane(plane, offsetM, snapM = 0.1) {
      if (drag) finishDrag(drag.pointerId);
      workplane = { plane: String(plane || "XZ").toUpperCase(), offsetM: Number(offsetM || 0), snapM: Number(snapM || 0.1) };
      updateWorkplaneNotice();
    },
    setPendingStart(ptOrNull) {
      if (drag) finishDrag(drag.pointerId);
      pendingStart = ptOrNull;
      axisLock = null;
      typedLength = "";
      lastHoverSnap=null;
      previewLine.setAttribute("visibility", "hidden");
      hideDrawPreviewPill();
      updateOverlay();
    },
    selectId(id, kind = null) { setSelection(id, kind); },
    setSelectedIds(ids, kind = "members") { setSelectedIds(ids, kind); },
    getSelectedId: () => selectedId,
    getSelectedIds: () => [...selectedIds],
    getSelectedKind: () => selectedKind,
    getSlice: () => ({ ...sliceFilter }),
    hasEntity: (id, kind = null) => Boolean(findSpatialEntity(currentModel, id, kind)),
    isEntityInSlice(id, kind = null) {
      if (sliceFilter.axis === "all") return this.hasEntity(id, kind);
      return (kind ? packed.idToIdx.has(entityKey(kind, id)) : packed.idList.includes(id)) ||
        shownGlyphs.some(g => g.id === id && (!kind || g.kind === kind));
    },
    setCanvasTheme(theme){svg.setAttribute("data-wb-canvas-theme",theme==="dark"?"dark":"light");},
    flushSnapshot(){draw(true);return svg;},
    getStats() {
      return { totalSegments: rawLines.length, activeSliceSegments: packed.count, entities: packed.idList.length, lastFrameMs: Math.round(lastFrameMs * 100) / 100 };
    },
    projectSnap(sx, sy) {
      return findSnapPoint(sx, sy);
    },
    setGridVisible(visible) {
      showGrid = Boolean(visible);
      if (baseCam && !frame) updateWorkplaneGrid();
      else queue(false);
    },
    setFlangeOutline(visible) {
      showFlangeOutline = Boolean(visible);
      if (baseCam && !frame) updateFlangeOutline();
      else queue(false);
    },
    setSupportPreviewKind(kind) {
      supportPreviewKind = String(kind || "fixed");
    },
    setAnalysisResult(result) {
      analysisResult = result || null;
      if(labelsEnabled&&labelConfig.scope==="critical")updateInputLabels();
    },
    setGeometryPreview(spec){
      if(!spec&&!geometryPreview)return;
      geometryPreview=spec||null;boundsCache=null;baseCam=null;
      queue(false);
    },
    setGhostLoad(spec) {
      ghostLoad = spec || null;
      if (baseCam && !frame) updateGhostLoad();
      else queue(false);
    },
    setAxisLock(axis) {
      axisLock = ["X", "Y", "Z"].includes(axis) ? axis : null;
      if (pendingStart && lastHoverSnap) {
        const [ax, ay] = projectWorldPoint(pendingStart.xyz, lastCamState);
        const endXyz = axisLock ? applyAxisLock(pendingStart.xyz, lastHoverSnap.xyz, axisLock) : lastHoverSnap.xyz;
        const [bx, by] = projectWorldPoint(endXyz, lastCamState);
        previewLine.setAttribute("x1", ax.toFixed(1)); previewLine.setAttribute("y1", ay.toFixed(1));
        previewLine.setAttribute("x2", bx.toFixed(1)); previewLine.setAttribute("y2", by.toFixed(1));
        updateDrawPreviewPill(ax, ay, bx, by, endXyz, lastHoverSnap.kind);
      }
    },
    getAxisLock: () => axisLock,
    setTypedLength(str) {
      typedLength = String(str ?? "");
      if (pendingStart && lastHoverSnap) {
        const [ax, ay] = projectWorldPoint(pendingStart.xyz, lastCamState);
        const endXyz = axisLock ? applyAxisLock(pendingStart.xyz, lastHoverSnap.xyz, axisLock) : lastHoverSnap.xyz;
        const [bx, by] = projectWorldPoint(endXyz, lastCamState);
        updateDrawPreviewPill(ax, ay, bx, by, endXyz, lastHoverSnap.kind);
      }
    },
    getLastHoverSnap: () => lastHoverSnap,
    drawNow(precise = true) {
      draw(precise);
    },
  };
}
