import { snapCanvasPlane, chooseProjectedPort } from "./workbench-canvas-authoring.mjs";
// Orthographic XYZ projection, batched 5-layer SVG paths, stable picking, workplane raycast & 5k+ optimization.
import { nodeTranslation, solvedReactions, utilizationFor, UTILIZATION_KEYS } from "./workbench-results-explorer.mjs";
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

export function spatialGlyphs(model) {
  if (GLYPH_COLLECTIONS.reduce((n, kind) => n + (model?.[kind]?.length || 0), 0) > GLYPH_LIMIT) return [];
  return GLYPH_COLLECTIONS.flatMap(kind => (model?.[kind] || [])
    .filter(entity => finite3(entity.xyz_m)).map(entity => ({ id: entity.id, kind, xyz: entity.xyz_m })));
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
  const onContext = opts.onContext;
  const onHover = opts.onHover || (() => {});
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
  function initResultLayer(mode){
    resultLayer.replaceChildren();
    resultPaths={};
    paths[4].setAttribute("stroke",mode==="utilization"?"#81bce8":colors.selected);
    paths[4].setAttribute("stroke-width",mode==="utilization"?"7":"4");
    if(mode==="off"){resultLayer.remove();return;}
    resultLayer.setAttribute("aria-label", mode==="deflection"?"Exaggerated displaced nodal chords; not interior bending shape":
      mode==="reactions"?"Signed global support force arrows":"Member utilization and review status");
    const styles=mode==="utilization"?UTILIZATION_KEYS:mode==="deflection"?
      {deflection:{stroke:"#6e41a5",dash:"5 4"}}:{reactions:{stroke:"#2058a5",dash:"none"}};
    for(const [k,v]of Object.entries(styles)){
      const path=el("path",{fill:"none",stroke:v.stroke,"stroke-dasharray":v.dash,"stroke-width":"2.8","data-result-kind":k});
      resultPaths[k]=path;resultLayer.append(path);
    }
    if(mode==="utilization")viewportGroup.append(resultLayer);else viewportGroup.insertBefore(resultLayer,paths[4]);
  }
  function dropResultLayer(){
    if(resultOverlay){resultOverlay=null;initResultLayer("off");return true;}
    return false;
  }
  svg.append(viewportGroup);

  // Single <g> overlay preserves exact count of 5 top-level <path> elements.
  const overlay = el("g", { "data-layer": "overlay" });
  const snapRing = el("circle", { r: 6, fill: "none", stroke: "#d97706", "stroke-width": 2, visibility: "hidden" });
  const startRing = el("circle", { r: 6, fill: "#2563eb", "fill-opacity": 0.25, stroke: "#2563eb", "stroke-width": 2, visibility: "hidden" });
  const previewLine = el("line", { stroke: "#2563eb", "stroke-width": 2, "stroke-dasharray": "6 4", visibility: "hidden" });
  const glyphLayer = el("g", { "data-layer": "entity-glyphs", "aria-label": "Canonical support, joint port and load location markers" });
  const physicalStubLayer=el("g",{"data-layer":"physical-stubs","aria-label":"Physical stub geometry condensed to equivalent analytical loads; not frame members","pointer-events":"none"});
  const authorDimensions=el("g",{"data-layer":"author-dimensions","pointer-events":"none","aria-label":"Selected member actual centreline length and endpoint grips"});
  overlay.append(physicalStubLayer,glyphLayer,authorDimensions, previewLine, startRing, snapRing);
  svg.append(overlay);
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
  let glyphs = [];
  let shownGlyphs = [];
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
      for(const ld of currentModel?.interface_loads||[]) {
        if(ld.target_type!=="member"||ld.target_id!==selectedId||!finite3(ld.xyz_m)||!pointMatchesSlice(ld.xyz_m,sliceFilter)||next.some(g=>g.kind==="interface_loads"&&g.id===ld.id))continue;
        if(next.length>=GLYPH_LIMIT)break;
        next.push({id:ld.id,kind:"interface_loads",xyz:ld.xyz_m});
      }
    }
    const frag = document.createDocumentFragment();
    shownGlyphs = next.map(g => {
      const port = g.kind === "joint_ports", support = g.kind === "supports";
      const shape = port ? el("circle", { cx: 0, cy: 0, r: 3.5 }) :
        el("polygon", { points: support ? "0,-4 6,4 -6,4" : "0,-6 6,0 0,6 -6,0" });
      const title = el("title");
      title.textContent = (port ? "Joint port" : support ? "Support" : "Load target") + ": " + g.id;
      shape.append(title);
      const node = el("g", { "data-entity-kind": g.kind, "data-entity-id": g.id });
      node.append(shape);
      let cue=null;
      if(g.kind==="interface_loads"){
        const load=currentModel?.interface_loads?.find(ld=>ld.id===g.id);
        const link=el("line",{stroke:"#ad7915","stroke-dasharray":"3 3","stroke-width":"1.2"});
        const shaft=el("line",{stroke:"#a16207","stroke-width":"2.2","stroke-linecap":"round"});
        const head=el("polygon",{fill:"#a16207"});
        const text=el("text",{"font-size":"12","font-weight":"600",fill:"#715014",stroke:"#ffffff","stroke-width":"2.8","paint-order":"stroke","pointer-events":"none"});
        const group=el("g",{"data-force-cue":g.id,"pointer-events":"none",visibility:"hidden"});
        group.append(link,shaft,head,text);node.prepend(group);
        cue={load,group,link,shaft,head,text};
      }
      frag.append(node);
      return { ...g, node, shape, cue, yOffset: port ? 0 : support ? 9 : -9, screen: null };
    });
    glyphLayer.replaceChildren(frag);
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
    for(const point of [p,q])authorDimensions.append(el("rect",{x:point[0]-4,y:point[1]-4,width:8,height:8,fill:"#fff",stroke:"#17658e","stroke-width":1.5}));
    const len=Math.hypot(...b.map((x,i)=>x-a[i]))*1000,text=el("text",{x:(p[0]+q[0])/2,y:(p[1]+q[1])/2-8,"font-size":12,"font-weight":600,"text-anchor":"middle",fill:"#17658e",stroke:"#fff","stroke-width":3,"paint-order":"stroke"});
    text.textContent=Number(len.toPrecision(8))+" mm";authorDimensions.append(text);
  }
  function updateOverlay() {
    updateAuthorDimensions();
    if(Object.keys(currentModel?.metadata?.physical_stubs??{}).length||physicalStubLayer.childElementCount)updatePhysicalStubGeometry();
    for (const g of shownGlyphs) {
      const [x, y] = projectWorldPoint(g.xyz, lastCamState);
      const sy = y + g.yOffset;
      const visible = x >= 0 && x <= W && sy >= 0 && sy <= H;
      g.screen = visible ? [x, sy] : null;
      g.node.setAttribute("visibility", visible ? "visible" : "hidden");
      if (!visible) continue;
      g.node.setAttribute("transform", `translate(${x.toFixed(1)},${sy.toFixed(1)})`);
      const active = selectedId === g.id && selectedKind === g.kind;
      g.shape.setAttribute("fill", active ? "#fef2f2" : "#fff");
      g.shape.setAttribute("stroke", active ? "#dc2626" : g.kind === "joint_ports" ? "#64748b" : g.kind === "supports" ? "#1d4ed8" : "#a16207");
      g.shape.setAttribute("stroke-width", active ? "2.5" : "1.5");
      if(g.cue){
        const c=g.cue,q=showForceCues?loadForceCue(c.load,loadCase,lastCamState.axes):null;
        c.group.setAttribute("visibility",q?"visible":"hidden");
        if(q){
          const [px,py]=projectWorldPoint(q.point,lastCamState),tx=px-x,ty=py-sy;
          const setLine=(line,x1,y1,x2,y2)=>{for(const [k,v] of Object.entries({x1,y1,x2,y2}))line.setAttribute(k,v.toFixed(2));};
          setLine(c.link,0,-g.yOffset,tx,ty);
          const [ux,uy]=q.unit??[0,0],lx=tx-ux*43,ly=ty-uy*43;
          setLine(c.shaft,lx,ly,tx,ty);
          c.shaft.setAttribute("visibility",q.unit?"visible":"hidden");
          c.head.setAttribute("visibility",q.unit?"visible":"hidden");
          c.head.setAttribute("points",[[tx,ty],[tx-ux*8-uy*4,ty-uy*8+ux*4],[tx-ux*8+uy*4,ty-uy*8-ux*4]].map(p=>p.map(a=>a.toFixed(1)).join(",")).join(" "));
          // Label selected/nearby small model loads, with legible direction and exact case.
          const showLabel=active||selectedKind==="members"&&c.load?.target_id===selectedId||shownGlyphs.length<40;
          c.text.setAttribute("visibility",showLabel?"visible":"hidden");
          c.text.setAttribute("x",lx+6);c.text.setAttribute("y",ly-6);
          c.text.textContent=`${c.load?.label||g.id} · ${loadCase} ${Number(q.magnitude.toPrecision(4))} kN${q.unit?"":" (normal to view)"}`;
        }
      }
    }
    if (pendingStart) {
      const [sx, sy] = projectWorldPoint(pendingStart.xyz, lastCamState);
      startRing.setAttribute("cx", sx.toFixed(1));
      startRing.setAttribute("cy", sy.toFixed(1));
      startRing.setAttribute("visibility", "visible");
    } else {
      startRing.setAttribute("visibility", "hidden");
    }
  }

  function draw(precise = false) {
    const tDraw0 = performance.now();
    if (precise && frame) cancelAnimationFrame(frame);
    frame = 0;
    const axes = cameraAxes(yaw, pitch);
    const { lo0, hi0, lo1, hi1 } = computeBounds(axes);
    const baseS = packed.count
      ? Math.min((W - 46) / Math.max(0.01, hi0 - lo0), (H - 46) / Math.max(0.01, hi1 - lo1))
      : 40;
    const s = zoom * baseS;
    const cx = (lo0 + hi0) * 0.5;
    const cy = (lo1 + hi1) * 0.5;
    lastCamState = { axes, s, cx, cy, pan: [pan[0], pan[1]] };

    // Fast O(1) GPU/SVG transform path for pure pan/zoom when orientation/slice unchanged and stroke width scale stays close!
    if (
      !precise &&
      baseCam &&
      baseCam.yaw === yaw &&
      baseCam.pitch === pitch &&
      baseCam.sliceRev === sliceRev &&
      baseCam.selectedId === selectedId &&
      baseCam.selectedKind === selectedKind &&
      zoom / baseCam.zoom >= 0.6 &&
      zoom / baseCam.zoom <= 1.65
    ) {
      const k = zoom / baseCam.zoom;
      const tx = W * 0.5 + pan[0] - k * (W * 0.5 + baseCam.pan[0]);
      const ty = H * 0.5 + pan[1] - k * (H * 0.5 + baseCam.pan[1]);
      viewportGroup.setAttribute("transform", `translate(${tx.toFixed(2)},${ty.toFixed(2)}) scale(${k.toFixed(4)})`);
      svg.setAttribute("shape-rendering", interacting ? "optimizeSpeed" : "auto");
      updateOverlay();
      lastFrameMs = performance.now() - tDraw0;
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
    const selectedIdx = selectedId && selectedKind ? packed.idToIdx.get(entityKey(selectedKind, selectedId)) ?? -1 :
      selectedId ? idList.indexOf(selectedId) : -1;

    const d0 = [];
    const d1 = [];
    const d2 = [];
    const d3 = [];
    const d4 = [];
    const rpaths=resultOverlay?Object.fromEntries(Object.keys(resultPaths).map(k=>[k,[]])):null;
    const useQuantized = interacting && !precise && n > 600;
    const overviewSimplify = n > 1200;

    for (let i = 0; i < n; i++) {
      const k = kinds[i];
      const ei = entityIdx[i];
      if (overviewSimplify && k <= 1 && !primary[i] && ei !== selectedIdx && boxRadius[i] * s < 5.0) {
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
        continue;
      }
      const seg = useQuantized
        ? `M${Math.round(sx1)},${Math.round(sx2 === sx1 ? sy1 : sy1)}L${Math.round(sx2)},${Math.round(sy2)}`
        : `M${sx1.toFixed(1)},${sy1.toFixed(1)}L${sx2.toFixed(1)},${sy2.toFixed(1)}`;
      if (k === 0) d0.push(seg);
      else if (k === 1) d1.push(seg);
      else if (k === 2) d2.push(seg);
      else d3.push(seg);
      if(resultOverlay&&k>=2&&packed.kindList[ei]==="members"){
        const id=idList[ei];
        if(resultOverlay.mode==="utilization") rpaths[resultOverlay.utilization.get(id)??"missing"].push(seg);
        else if(resultOverlay.mode==="deflection"){
          const move=resultOverlay.deflected.get(id);
          if(move){
            const a=projectWorldPoint(add(Array.from(coords.subarray(b,b+3)),move[0]),lastCamState);
            const z=projectWorldPoint(add(Array.from(coords.subarray(b+3,b+6)),move[1]),lastCamState);
            if(a.every(Number.isFinite)&&z.every(Number.isFinite))rpaths.deflection.push(`M${a[0].toFixed(1)},${a[1].toFixed(1)}L${z[0].toFixed(1)},${z[1].toFixed(1)}`);
          }
        }
      }
      if (ei === selectedIdx) d4.push(seg);
    }

    if(resultOverlay?.mode==="reactions"){
      const r=resultOverlay;
      for(const [point,force]of r.reactions){
        if(!pointMatchesSlice(point,sliceFilter))continue;
        const [x,y]=projectWorldPoint(point,lastCamState);
        if(x<0||x>W||y<0||y>H)continue;
        const dx=dot(force,axes.right),dy=-dot(force,axes.up),norm=Math.hypot(dx,dy);
        if(norm<=r.max*1e-9)continue; // normal-to-view or zero force; no invented direction
        const length=47*norm/r.max, u=dx/norm,v=dy/norm,tx=x+u*length,ty=y+v*length;
        const h=Math.min(6,length*.4);
        const points=[[x,y],[tx,ty],[tx-h*u+h*.55*v,ty-h*v-h*.55*u],[tx-h*u-h*.55*v,ty-h*v+h*.55*u]].map(p=>p.map(z=>z.toFixed(1)).join(","));
        rpaths.reactions.push(`M${points[0]}L${points[1]}L${points[2]}M${points[1]}L${points[3]}`);
      }
    }
    if(rpaths)for(const [k,path]of Object.entries(resultPaths))path.setAttribute("d",rpaths[k].join(""));
    paths[0].setAttribute("d", d0.join(""));
    paths[1].setAttribute("d", d1.join(""));
    paths[2].setAttribute("d", d2.join(""));
    paths[3].setAttribute("d", d3.join(""));
    paths[4].setAttribute("d", d4.join(""));
    baseCam = { yaw, pitch, zoom, pan: [pan[0], pan[1]], sliceRev, selectedId, selectedKind };
    updateOverlay();
    lastFrameMs = performance.now() - tDraw0;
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
    if(!wp)return null;
    const snapped=snapCanvasPlane(wp,workplane.plane,workplane.offsetM,Number(workplane.snapM));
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
    if (svg.hasPointerCapture?.(pointerId)) {
      try { svg.releasePointerCapture(pointerId); } catch {}
    }
    return current;
  }

  svg.addEventListener("pointerdown", (e) => {
    const buttonMask = e.button === PRIMARY_BUTTON ? 1 : e.button === MIDDLE_BUTTON ? 4 : 0;
    if (e.isPrimary === false || !buttonMask || e.buttons !== buttonMask || drag) return;
    // Preserve browser right-click context behavior; only middle is consumed
    // to prevent the browser's own autoscroll over the drawing.
    if (e.button === MIDDLE_BUTTON) e.preventDefault();
    let port=null;
    if(toolMode==="move-port"&&e.button===PRIMARY_BUTTON&&!e.shiftKey){if(frame||!baseCam)draw(true);const c=svgCoords(e),snap=c?findSnapPoint(...c):null;if(snap?.kind==="port")port=snap;}
    drag = { pointerId: e.pointerId, button: e.button, mask: buttonMask, tool: toolMode, port,
      x: e.clientX, y: e.clientY, moved: 0, pan: e.shiftKey || e.button === MIDDLE_BUTTON };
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
        if(drag.port){const xyz=movedPoint(e,drag);if(xyz){const a=projectWorldPoint(drag.port.xyz,lastCamState),b=projectWorldPoint(xyz,lastCamState);for(const [k,v] of Object.entries({x1:a[0],y1:a[1],x2:b[0],y2:b[1]}))previewLine.setAttribute(k,v);previewLine.setAttribute("visibility","visible");snapRing.setAttribute("cx",b[0]);snapRing.setAttribute("cy",b[1]);snapRing.setAttribute("visibility","visible");onHover({kind:"workplane",xyz});}return;}
        if (drag.pan) {
          pan[0] += dx;
          pan[1] += dy;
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
    if (toolMode !== "select" && slicePorts.length + packed.count <= 8000) {
      const coord = svgCoords(e);
      const snap = coord ? findSnapPoint(...coord) : null;
      if (snap) {
        snapRing.setAttribute("cx", snap.screen[0].toFixed(1));
        snapRing.setAttribute("cy", snap.screen[1].toFixed(1));
        snapRing.setAttribute("stroke", snap.kind === "port" ? "#16a34a" : snap.kind === "ambiguous" ? "#be185d" : "#d97706");
        snapRing.setAttribute("visibility", "visible");
        if (pendingStart) {
          const [ax, ay] = projectWorldPoint(pendingStart.xyz, lastCamState);
          previewLine.setAttribute("x1", ax.toFixed(1));
          previewLine.setAttribute("y1", ay.toFixed(1));
          previewLine.setAttribute("x2", snap.screen[0].toFixed(1));
          previewLine.setAttribute("y2", snap.screen[1].toFixed(1));
          previewLine.setAttribute("visibility", "visible");
        } else {
          previewLine.setAttribute("visibility", "hidden");
        }
        onHover(snap);
      } else {
        snapRing.setAttribute("visibility", "hidden");
        previewLine.setAttribute("visibility", "hidden");
      }
    }
  });

  svg.addEventListener("pointerup", (e) => {
    const gesture = finishDrag(e.pointerId);
    if(gesture?.port&&gesture.moved>NAV_THRESHOLD_CSS_PX&&gesture.tool===toolMode&&!e.buttons&&e.button===PRIMARY_BUTTON&&!e.shiftKey){const xyzM=movedPoint(e,gesture);if(xyzM)onPortMove?.({portId:gesture.port.portId,xyzM});return;}
    if (!gesture || gesture.button !== PRIMARY_BUTTON || e.button !== PRIMARY_BUTTON ||
        e.buttons || gesture.pan || e.shiftKey || gesture.tool !== toolMode ||
        gesture.moved + Math.hypot(e.clientX - gesture.x, e.clientY - gesture.y) > NAV_THRESHOLD_CSS_PX) return;
    const coord = svgCoords(e);
    if (!coord || coord[0] < 0 || coord[0] > W || coord[1] < 0 || coord[1] > H) return;
    // Refresh projection if a navigation/model frame is still queued.
    if (frame || !baseCam) draw(true);
    if(["add-load","attach-member","physical-stub"].includes(toolMode)){onMemberPoint?.({...memberPointAt(...coord),toolMode});return;}
    if (toolMode === "select") {
      const picked = pickEntityAt(...coord);
      setSelection(picked?.id ?? null, picked?.kind ?? null);
      // Emit once for the user action; selectId replays are silent.
      onSelect(picked?.id ?? null, picked?.kind ?? null);
    } else {
      const snap = findSnapPoint(...coord);
      if (snap) onWorkplaneClick(snap, { toolMode, pendingStart });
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
    if (selectedId === id && selectedKind === kind) return;
    const before = selectedKind;
    selectedId = id;
    selectedKind = kind;
    if (GLYPH_COLLECTIONS.includes(before) || GLYPH_COLLECTIONS.includes(kind) || before==="members" || kind==="members") setGlyphs();
    queue(false);
  }

  svg.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      zoom = Math.max(0.1, Math.min(100, zoom * Math.exp(-e.deltaY * 0.001)));
      queue(true);
    },
    { passive: false }
  );

  return {
    setModel(model, preserveCamera = true) {
      if (drag) finishDrag(drag.pointerId);
      if(currentModel!==model)dropResultLayer();
      currentModel = model;
      rawLines = sceneLines(model);
      ports = model?.joint_ports || [];
      slicePorts = sliceFilter.axis === "all" ? ports : ports.filter(p => pointMatchesSlice(p.xyz_m, sliceFilter));
      packed = packLinesForSlice(rawLines, sliceFilter);
      glyphs = spatialGlyphs(currentModel);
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
      if(removed){baseCam=null;queue(false);}
      return true;
    },
    setResultOverlay(next) {
      if(!next||next.mode==="off"||next.model!==currentModel||!next.result){
        if(dropResultLayer()){baseCam=null;queue(false);}
        return false;
      }
      const {mode,combo,group,result,scale=1}=next;
      if(resultOverlay?.result===result&&resultOverlay.mode===mode&&resultOverlay.combo===combo&&resultOverlay.group===group&&resultOverlay.scale===scale)return true;
      const out={mode,combo,group,result,scale};
      if(mode==="utilization"){
        out.utilization=new Map((currentModel.members||[]).map(m=>[m.id,utilizationFor(result,m.id).category]));
      }else if(mode==="deflection"&&group==="SLS"&&[1,10,50,100].includes(scale)){
        out.deflected=new Map();
        for(const m of currentModel.members||[]){
          const a=nodeTranslation(result,m.ni_port,combo),b=nodeTranslation(result,m.nj_port,combo);
          if(a&&b)out.deflected.set(m.id,[scaleVec(a,scale),scaleVec(b,scale)]);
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
      resultOverlay=out;initResultLayer(mode);baseCam=null;queue(false);
      return true;
    },
    setLoadCase(caseId,show=true) { loadCase=String(caseId??"");showForceCues=Boolean(show);draw(true); },
    setSlice(slice) {
      const next = { axis: slice?.axis || "all", station: Number(slice?.station || 0), tol: Number(slice?.tol ?? 0.05) };
      if (next.axis !== sliceFilter.axis || next.station !== sliceFilter.station || next.tol !== sliceFilter.tol) {
        if (drag) finishDrag(drag.pointerId);
        sliceFilter = next;
        slicePorts = next.axis === "all" ? ports : ports.filter(p => pointMatchesSlice(p.xyz_m, next));
        packed = packLinesForSlice(rawLines, next);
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
    },
    setPendingStart(ptOrNull) {
      if (drag) finishDrag(drag.pointerId);
      pendingStart = ptOrNull;
      if (!ptOrNull) previewLine.setAttribute("visibility", "hidden");
      updateOverlay();
    },
    selectId(id, kind = null) { setSelection(id, kind); },
    getSelectedId: () => selectedId,
    getSelectedKind: () => selectedKind,
    getSlice: () => ({ ...sliceFilter }),
    hasEntity: (id, kind = null) => Boolean(findSpatialEntity(currentModel, id, kind)),
    isEntityInSlice(id, kind = null) {
      if (sliceFilter.axis === "all") return this.hasEntity(id, kind);
      return (kind ? packed.idToIdx.has(entityKey(kind, id)) : packed.idList.includes(id)) ||
        shownGlyphs.some(g => g.id === id && (!kind || g.kind === kind));
    },
    getStats() {
      return { totalSegments: rawLines.length, activeSliceSegments: packed.count, entities: packed.idList.length, lastFrameMs: Math.round(lastFrameMs * 100) / 100 };
    },
    projectSnap(sx, sy) {
      return findSnapPoint(sx, sy);
    },
    drawNow(precise = true) {
      draw(precise);
    },
  };
}
