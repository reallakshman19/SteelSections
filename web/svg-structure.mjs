import {openContextMenu} from "./context-menu.mjs";

// Interactive CAD-style SVG Structural Modeler (Live Pre-Solve + Solved UR Overlay + Direct In-SVG Editing).
const SVG_NS = "http://www.w3.org/2000/svg";

function el(tag, attrs = {}, textContent = null) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== undefined && v !== null) node.setAttribute(k, String(v));
  }
  if (textContent !== null) node.textContent = String(textContent);
  return node;
}

function htm(tag, attrs = {}, textContent = null) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "className") node.className = v;
    else if (v !== undefined && v !== null) node.setAttribute(k, String(v));
  }
  if (textContent !== null) node.textContent = String(textContent);
  return node;
}

function urColor(ur, role) {
  if (typeof ur === "number" && Number.isFinite(ur)) {
    if (ur > 1.0) return "#dc2626";
    if (ur >= 0.7) return "#d97706";
    return "#1d4ed8";
  }
  return role === "brace" ? "#0d9488" : "#0f3d6e";
}

function buildDefs() {
  const defs = el("defs");
  const pat = el("pattern", { id: "ui-conc-hatch", width: 8, height: 8, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
  pat.append(el("rect", { width: 8, height: 8, fill: "#e2e8f0" }), el("line", { x1: 0, y1: 0, x2: 0, y2: 8, stroke: "#64748b", "stroke-width": 1.2 }));
  defs.append(pat);

  const mkLoad = el("marker", { id: "ui-arrow-load", viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto-start-reverse" });
  mkLoad.append(el("path", { d: "M 0 1 L 10 5 L 0 9 z", fill: "#b91c1c" }));
  const mkDim = el("marker", { id: "ui-arrow-dim", viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 5, markerHeight: 5, orient: "auto-start-reverse" });
  mkDim.append(el("path", { d: "M 0 2 L 10 5 L 0 8 z", fill: "#475569" }));
  defs.append(mkLoad, mkDim);

  const weld = el("g", { id: "ui-sym-weld-corner" });
  weld.append(el("polygon", { points: "0,0 8,0 0,8", fill: "#0f172a" }), el("polygon", { points: "0,0 -8,0 0,-8", fill: "#0f172a" }));

  const boltM = el("g", { id: "ui-sym-bolted-moment" });
  boltM.append(
    el("rect", { x: -3.5, y: -18, width: 7, height: 36, fill: "#334155", rx: 1 }),
    el("circle", { cx: 0, cy: -11, r: 3, fill: "#f8fafc", stroke: "#0f172a", "stroke-width": 1.4 }),
    el("circle", { cx: 0, cy: 11, r: 3, fill: "#f8fafc", stroke: "#0f172a", "stroke-width": 1.4 })
  );

  const boltPin = el("g", { id: "ui-sym-bolted-pin" });
  boltPin.append(
    el("rect", { x: -2, y: -11, width: 10, height: 22, fill: "#cbd5e1", stroke: "#334155", "stroke-width": 1 }),
    el("circle", { cx: 3, cy: -5, r: 2, fill: "#0f172a" }),
    el("circle", { cx: 3, cy: 5, r: 2, fill: "#0f172a" }),
    el("circle", { cx: 0, cy: 0, r: 4.5, fill: "#ffffff", stroke: "#b91c1c", "stroke-width": 1.8 })
  );

  defs.append(weld, boltM, boltPin);
  return defs;
}

function parseJsonSafe(raw, fallback = {}) {
  try {
    return raw && String(raw).trim() ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

const loadKeys = ["fy_vertical_kn", "fz_friction_kn", "fx_lateral_kn", "fy_hydrotest_kn", "fx_seismic_kn"];
const ratioKey = "offset_ratio";
const eccentricityKeys = ["eccentricity_y_m", "eccentricity_z_m"];
const supportTypes = ["T-Post", "Cantilever", "Goalpost", "Inverted Goalpost", "L-Type"];

function finiteNumber(raw, label, {positive = false, ratio = false} = {}) {
  const n = typeof raw === "string" && raw.trim() ? Number(raw) : raw;
  if (!Number.isFinite(n) || (positive && n <= 0) || (ratio && (n < 0 || n > 1))) {
    throw Error(label + (positive ? " must be finite and greater than zero." : ratio ? " must be between 0 and 1." : " must be finite; blank is not zero."));
  }
  return n;
}

const supportSteelGrades = design => design.code_basis === "EUROCODE_EN1993_EN1992" ? ["S235", "S275", "S355"] : ["S275", "S355"];

export function readSvgFrameGeometry(inp) {
  const typ = inp.support_type;
  if (!supportTypes.includes(typ)) throw Error("Unsupported support typology.");
  const H = finiteNumber(inp.height_m, "Height", {positive: true});
  const W = finiteNumber(inp.width_m, "Width / span", {positive: true});
  finiteNumber(inp.load_offset_ratio, "Frame load offset ratio", {ratio: true});
  let brace = 0;
  if (inp.use_knee_brace && typ !== "Cantilever") {
    brace = finiteNumber(inp.brace_offset_m, "Brace leg offset", {positive: true});
    const maxWidth = typ === "L-Type" ? W : W / 2;
    if (brace >= Math.min(H, maxWidth)) throw Error("Brace leg offset must be less than both the post height and " + (typ === "L-Type" ? "arm width." : "half the frame width."));
  }
  return {typ, H, W, brace};
}

// Mirror core/frame_topology.py: explicit rows override scalar loads; implicit
// symmetric T-Post divides all five force components, not just service loads.
export function readSvgPipeSchedule(inp) {
  const supplied = inp.pipe_loads;
  if (supplied != null) {
    if (!Array.isArray(supplied) || supplied.length === 0) throw Error("Explicit pipe schedule is empty or malformed.");
    return supplied.map((p, index) => {
      if (!p || typeof p !== "object" || Array.isArray(p)) throw Error("Invalid pipe schedule row " + (index + 1) + ".");
      const label = p.label;
      if (typeof label !== "string") throw Error("Pipe schedule row " + (index + 1) + " requires a label.");
      const numericKeys = [ratioKey, ...loadKeys, ...eccentricityKeys];
      if (Object.keys(p).some(key => key !== "label" && !numericKeys.includes(key))) {
        throw Error("Pipe schedule row " + (index + 1) + " contains an unknown field.");
      }
      const row = { ...p, index };
      for (const key of numericKeys) {
        const raw = ![ratioKey, "fy_vertical_kn"].includes(key) && p[key] === undefined ? 0 : p[key];
        if (typeof raw !== "number") throw Error("Pipe schedule row " + (index + 1) + " " + key + " must be numeric.");
        row[key] = finiteNumber(raw, label + " " + key, {ratio: key === ratioKey});
      }
      return row;
    });
  }
  const loads = Object.fromEntries(loadKeys.map((k, i) => [
    k, finiteNumber(inp[k] === undefined && i >= 3 ? 0 : inp[k], k),
  ]));
  const T = inp.support_type === "T-Post";
  const split = T && !inp.tpost_eccentric;
  const make = (label, offset_ratio) => ({
    index: -1, label, offset_ratio,
    ...Object.fromEntries(loadKeys.map(k => [k, loads[k] / (split ? 2 : 1)])),
    eccentricity_y_m: 0, eccentricity_z_m: 0,
  });
  const scalarRatio = finiteNumber(inp.load_offset_ratio, "Frame load offset ratio", {ratio: true});
  return split ? [make("Pipe_L", 0), make("Pipe_R", 1)] : [make(T ? "Pipe_R" : "Pipe_1", T ? 1 : scalarRatio)];
}

// Return only changed canonical fields. A marker is a physical row, so editing
// one side of an implicit split materializes both rows without changing the peer.
export function patchSvgPipeLoad(inp, rowIndex, draft) {
  const rows = readSvgPipeSchedule(inp);
  const old = rows[rowIndex];
  if (!old) throw Error("The selected pipe load is no longer in the active schedule.");
  const changes = {};
  for (const key of [ratioKey, ...loadKeys, ...eccentricityKeys]) {
    if (!Object.hasOwn(draft, key)) continue;
    const v = finiteNumber(draft[key], key, {ratio: key === ratioKey});
    if (v !== old[key]) changes[key] = v;
  }
  if (!Object.keys(changes).length) return null;
  if (inp.pipe_loads != null) {
    return { pipe_loads: inp.pipe_loads.map((row, i) => i === rowIndex ? {...row, ...changes} : row) };
  }
  if (rows.length === 1 && !eccentricityKeys.some(k => Object.hasOwn(changes, k)) &&
      !(inp.support_type === "T-Post" && Object.hasOwn(changes, ratioKey))) {
    const patch = {};
    for (const [key, value] of Object.entries(changes)) patch[key === ratioKey ? "load_offset_ratio" : key] = value;
    return patch;
  }
  return { pipe_loads: rows.map(({index, ...row}, i) => i === rowIndex ? {...row, ...changes} : row) };
}

export function buildPreviewSceneFromState(state, sectionMap = new Map()) {
  const inp = state?.input || {};
  const dgn = state?.design || {};
  const bp = dgn.baseplate || {};
  let geometry, pipeSchedule;
  try {
    if (state?.preview_errors?.length) throw Error(state.preview_errors.join(" "));
    geometry = readSvgFrameGeometry(inp);
    if (!inp.beam_section?.trim() || (geometry.typ !== "Cantilever" && !inp.post_section?.trim())
        || (geometry.brace > 0 && !inp.brace_section?.trim())) {
      throw Error("A required section is not selected.");
    }
    pipeSchedule = readSvgPipeSchedule(inp);
  } catch (err) {
    return { members: [], preview_only: true, validation_error: err.message };
  }
  const { typ, H, W, brace: dBr } = geometry;

  const analysis = inp.analysis || {};
  const spins = parseJsonSafe(analysis.section_rotation_json, {});
  const portalJoints = parseJsonSafe(analysis.portal_joint_json, {});
  const jointStyles = dgn.joint_styles || {};
  const weldLeg = Number(dgn.weld_leg_mm) || 8;
  const grade = dgn.grade || "S275";

  const secDim = (name) => {
    const s = sectionMap.get(name);
    return { D_m: s?.D ?? 0.15, B_m: s?.B ?? 0.15 };
  };
  const makeMember = (name, ni, nj, xi, yi, xj, yj, section, role) => ({
    name,
    ni,
    nj,
    xi,
    yi,
    xj,
    yj,
    section,
    role,
    rotated_90: role === "post" && (Boolean(inp.rotate_post_90) || (spins[role] ?? 0) % 180 !== 0),
    ...secDim(section),
  });

  const postSec = inp.post_section;
  const beamSec = inp.beam_section;
  const braceSec = inp.brace_section;
  const members = [];
  const joints = [];
  const supports = [];
  let pipe_loads = [];

  const resolveJoint = (nodeName, sideKey, x, y, canPin = false) => {
    const pinMode = canPin ? portalJoints[sideKey] || "rigid" : "rigid";
    if (canPin && pinMode !== "rigid") {
      return { node: nodeName, side: sideKey, x, y, connection_kind: "bolted_pinned_cleat", restraint: pinMode, spec: `Pin (${pinMode})`, can_pin: true };
    }
    const style = jointStyles[nodeName] || jointStyles[sideKey] || "welded_moment";
    if (style === "bolted_endplate") {
      return { node: nodeName, side: sideKey, x, y, connection_kind: "bolted_endplate", restraint: "rigid", spec: `Bolted M-EP (${grade})`, can_pin: canPin };
    }
    return { node: nodeName, side: sideKey, x, y, connection_kind: "welded_moment", restraint: "rigid", spec: `${Math.round(weldLeg)}mm CFW`, can_pin: canPin };
  };

  if (typ === "T-Post") {
    members.push(makeMember("Post_1", "N_BASE", "N_TOP", 0, 0, 0, H, postSec, "post"));
    members.push(makeMember("Arm_1", "N_L", "N_TOP", -W / 2, H, 0, H, beamSec, "beam"));
    members.push(makeMember("Arm_2", "N_TOP", "N_R", 0, H, W / 2, H, beamSec, "beam"));
    if (dBr > 0) {
      members.push(makeMember("Brace_L", "N_BRL_P", "N_BRL_B", 0, H - dBr, -dBr, H, braceSec, "brace"));
      members.push(makeMember("Brace_R", "N_BRR_P", "N_BRR_B", 0, H - dBr, dBr, H, braceSec, "brace"));
      joints.push({ node: "N_BRL_P", x: 0, y: H - dBr, connection_kind: "pinned_gusset", restraint: "pinned", spec: "Brace_L gusset", can_pin: false });
      joints.push({ node: "N_BRR_B", x: dBr, y: H, connection_kind: "pinned_gusset", restraint: "pinned", spec: "Brace_R gusset", can_pin: false });
    }
    joints.push(resolveJoint("N_TOP", "N_TOP", 0, H, false));
    supports.push({ node: "N_BASE", x: 0, y: 0, orientation: "floor_post" });
    pipe_loads = pipeSchedule.map((p) => ({ ...p, x: (p.offset_ratio - 0.5) * W, y: H }));
  } else if (typ === "Cantilever") {
    members.push(makeMember("Beam", "N_SUP", "N_TIP", 0, 0, W, 0, beamSec, "beam"));
    supports.push({ node: "N_SUP", x: 0, y: 0, orientation: "wall_bracket" });
    pipe_loads = pipeSchedule.map((p) => ({ ...p, x: p.offset_ratio * W, y: 0 }));
  } else if (typ === "Goalpost") {
    members.push(makeMember("Post_1", "N_B1", "N_T1", 0, 0, 0, H, postSec, "post"));
    members.push(makeMember("Post_2", "N_B2", "N_T2", W, 0, W, H, postSec, "post"));
    members.push(makeMember("Beam", "N_T1", "N_T2", 0, H, W, H, beamSec, "beam"));
    if (dBr > 0) {
      members.push(makeMember("Brace_L", "N_BRL_P", "N_BRL_B", 0, H - dBr, dBr, H, braceSec, "brace"));
      members.push(makeMember("Brace_R", "N_BRR_P", "N_BRR_B", W, H - dBr, W - dBr, H, braceSec, "brace"));
      joints.push({ node: "N_BRL_B", x: dBr, y: H, connection_kind: "pinned_gusset", restraint: "pinned", spec: "Brace_L gusset", can_pin: false });
      joints.push({ node: "N_BRR_B", x: W - dBr, y: H, connection_kind: "pinned_gusset", restraint: "pinned", spec: "Brace_R gusset", can_pin: false });
    }
    joints.push(resolveJoint("N_T1", "left", 0, H, true));
    joints.push(resolveJoint("N_T2", "right", W, H, true));
    supports.push({ node: "N_B1", x: 0, y: 0, orientation: "floor_post" });
    supports.push({ node: "N_B2", x: W, y: 0, orientation: "floor_post" });
    pipe_loads = pipeSchedule.map((p) => ({ ...p, x: p.offset_ratio * W, y: H }));
  } else if (typ === "Inverted Goalpost") {
    members.push(makeMember("Hanger_L", "N_T1", "N_B1", 0, H, 0, 0, postSec, "hanger"));
    members.push(makeMember("Hanger_R", "N_T2", "N_B2", W, H, W, 0, postSec, "hanger"));
    members.push(makeMember("Beam", "N_B1", "N_B2", 0, 0, W, 0, beamSec, "beam"));
    if (dBr > 0) {
      members.push(makeMember("Brace_L", "N_BRL_H", "N_BRL_B", 0, dBr, dBr, 0, braceSec, "brace"));
      members.push(makeMember("Brace_R", "N_BRR_H", "N_BRR_B", W, dBr, W - dBr, 0, braceSec, "brace"));
      joints.push({ node: "N_BRL_B", x: dBr, y: 0, connection_kind: "pinned_gusset", restraint: "pinned", spec: "Brace_L gusset", can_pin: false });
      joints.push({ node: "N_BRR_B", x: W - dBr, y: 0, connection_kind: "pinned_gusset", restraint: "pinned", spec: "Brace_R gusset", can_pin: false });
    }
    joints.push(resolveJoint("N_B1", "left", 0, 0, true));
    joints.push(resolveJoint("N_B2", "right", W, 0, true));
    supports.push({ node: "N_T1", x: 0, y: H, orientation: "overhead_hanger" });
    supports.push({ node: "N_T2", x: W, y: H, orientation: "overhead_hanger" });
    pipe_loads = pipeSchedule.map((p) => ({ ...p, x: p.offset_ratio * W, y: 0 }));
  } else {
    members.push(makeMember("Post", "N_BASE", "N_TOP", 0, 0, 0, H, postSec, "post"));
    members.push(makeMember("Arm", "N_TOP", "N_TIP", 0, H, W, H, beamSec, "beam"));
    if (dBr > 0) {
      members.push(makeMember("Brace_1", "N_BR_P", "N_BR_B", 0, H - dBr, dBr, H, braceSec, "brace"));
      joints.push({ node: "N_BR_B", x: dBr, y: H, connection_kind: "pinned_gusset", restraint: "pinned", spec: "Brace_1 gusset", can_pin: false });
    }
    joints.push(resolveJoint("N_TOP", "N_TOP", 0, H, false));
    supports.push({ node: "N_BASE", x: 0, y: 0, orientation: "floor_post" });
    pipe_loads = pipeSchedule.map((p) => ({ ...p, x: p.offset_ratio * W, y: H }));
  }

  for (const sp of supports) {
    Object.assign(sp, {
      plate_B_mm: bp.plate_B_mm ?? 350,
      plate_L_mm: bp.plate_L_mm ?? 350,
      plate_t_mm: bp.plate_t_mm ?? 25,
      bolt_dia: bp.bolt_dia ?? "M20",
      bolt_grade: bp.bolt_grade ?? "8.8",
      n_bolts: bp.n_bolts ?? 4,
      edge_dist_mm: bp.edge_dist_mm ?? 45,
      pedestal_edge_mm: bp.pedestal_edge_mm ?? 95,
      embed_depth_mm: bp.embed_depth_mm ?? 300,
      fcu_mpa: bp.fcu_mpa ?? 35,
      washer_d_mm: bp.washer_d_mm ?? null,
      use_shear_lug: Boolean(bp.use_shear_lug),
      lug_width_mm: bp.lug_width_mm ?? 150,
      lug_depth_mm: bp.lug_depth_mm ?? 100,
      lug_thick_mm: bp.lug_thick_mm ?? 20,
      weld_leg_mm: weldLeg,
      weld_spec: `${Math.round(weldLeg)} mm CFW`,
    });
  }

  return {
    support_type: typ,
    width_m: W,
    height_m: H,
    code_basis: dgn.code_basis || "BS5950_BS8110_LEGACY",
    footing_mode: dgn.footing?.mode || "Isolated Pads",
    grade,
    weld_leg_mm: weldLeg,
    members,
    joints,
    supports,
    pipe_loads,
    preview_only: true,
  };
}

// Only draw dimensions actually present in the current applied document. This
// detail is a dimensional inspection, not an anchor layout or qualified design.
export function svgSupportPlan(state, support, kind) {
  const design = state?.design;
  const input = state?.input;
  if (!design || !input || !support) return { error: "No active support dimensions." };
  try {
    const pos = (v, label) => finiteNumber(v, label, {positive: true});
    if (kind === "footing") {
      if (!["Goalpost", "T-Post", "L-Type"].includes(input.support_type)) {
        return { error: "This support typology does not have a footing in the template." };
      }
      const f = design.footing ?? {};
      if (f.mode !== "Isolated Pads" && !(f.mode === "Combined Strip" && input.support_type === "Goalpost")) {
        return { error: "No supported footing mode is declared for this template." };
      }
      const span = f.mode === "Combined Strip" ? pos(input.width_m, "Leg spacing") : null;
      const overhang = span === null ? null : pos(f.L_m, "End overhang");
      const B = pos(f.B_m, "Footing width B");
      const L = span === null ? pos(f.L_m, "Footing length L") : span + 2 * overhang;
      const t = pos(f.h_m, "Footing depth");
      if (!Number.isFinite(L)) throw Error("Footing length must be finite.");
      return { kind, title: f.mode, unit: "m", B, L, t, span, overhang,
        source: span === null ? "Applied footing fields: B, L and depth." :
          "Applied footing fields: B, depth and L input (end overhang). Total length = leg spacing + 2 × end overhang." };
    }
    const bp = design.baseplate ?? {};
    return { kind: "plate", title: "Baseplate", unit: "mm", B: pos(bp.plate_B_mm, "Plate width B"),
      L: pos(bp.plate_L_mm, "Plate length L"), t: pos(bp.plate_t_mm, "Plate thickness"),
      count: bp.n_bolts, bolt: bp.bolt_dia, grade: bp.bolt_grade, edge: bp.edge_dist_mm,
      source: "Applied baseplate fields. Anchor points and resistance are not inferred." };
  } catch (err) { return { error: err.message }; }
}

function renderSupportPlan(plan) {
  const content = htm("div", {});
  if (plan.error) {
    content.append(htm("p", { className: "popover-note", role: "status" }, plan.error));
    return content;
  }
  const svg = el("svg", { viewBox: "0 0 270 178", role: "img",
    "aria-label": plan.title + " applied plan outline", class: "svg-canvas" });
  const scale = Math.min(206 / plan.L, 100 / plan.B);
  const w = scale * plan.L, h = scale * plan.B;
  const x = (270 - w) / 2, y = (150 - h) / 2;
  svg.append(
    el("rect", { x, y, width:w, height:h, fill:"#e7eff8", stroke:"#1e4063", "stroke-width":1.7 }),
    el("text", { x:135, y:150, "text-anchor":"middle", "font-size":12 }, "L " + plan.L + " " + plan.unit),
    el("text", { x:135, y:168, "text-anchor":"middle", "font-size":12 }, "B " + plan.B + " " + plan.unit)
  );
  content.append(svg, htm("p", { className: "popover-note" },
    (plan.kind === "footing" ? "Depth " : "Thickness ") + plan.t + " " + plan.unit + " · " + plan.source));
  if (plan.kind === "plate") {
    content.append(htm("p", { className: "popover-note" },
      "Anchor inputs: " + (plan.count ?? "not supplied") + " × " + (plan.bolt ?? "not supplied") +
      " · Grade " + (plan.grade ?? "not supplied") + " · Edge " + (plan.edge == null ? "not supplied" : plan.edge + " mm")));
  } else if (plan.span !== null) {
    content.append(htm("p", { className: "popover-note" },
      "Leg spacing " + plan.span + " m · End overhang " + plan.overhang + " m"));
  }
  return content;
}

export function renderStructureSvgModeller(opts) {
  const scene = opts?.scene;
  if (!scene?.members?.length && !scene?.validation_error) return null;
  const diagrams = opts?.diagrams || null;
  const state = opts?.modelState || null;
  const sectionOptions = opts?.sectionOptions || [];
  const onAction = opts?.onAction || null;
  const interactive = Boolean(onAction && state);

  let selectedTarget = opts?.selectedTarget || null;
  let viewMode = opts?.viewMode || "elev";

  const wrap = htm("section", { className: "svg-viewer-wrap" });
  let pendingWeld = opts?.pendingWeld ?? null;
  let pendingNotice = null;
  const holdWeld = () => {
    if (!pendingWeld) return false;
    if (pendingNotice) pendingNotice.textContent = "Apply or discard the pending " + (pendingWeld.editorLabel ?? "weld") + " edit before continuing.";
    return true;
  };
  const setWeldDraft = (draft) => {
    pendingWeld = draft;
    onAction({ kind: "set_weld_draft", draft });
  };

  // Toolbar with inline typology switcher & Auto-solve controls when interactive
  const toolbar = htm("div", { className: "svg-toolbar" });
  const titleWrap = htm("div", { className: "svg-title-group" });
  const heading = htm("strong", {}, interactive ? "Interactive SVG Structural Modeler" : "Interactive Steel Structure & Connection Detail (SVG)");
  const stateBadge = htm("span", { className: `svg-mode-pill ${scene.preview_only ? "preview" : "solved"}` }, scene.preview_only ? "Live Preview" : opts?.isStale ? "Modified — Stale FEA" : "Solved FEA");
  titleWrap.append(heading, stateBadge);
  toolbar.append(titleWrap);

  if (interactive) {
    const typSel = htm("select", { className: "svg-typ-select", "aria-label": "Support Typology" });
    for (const t of ["T-Post", "Cantilever", "Goalpost", "Inverted Goalpost", "L-Type"]) {
      typSel.append(new Option(t, t));
    }
    typSel.value = state.input.support_type;
    typSel.addEventListener("change", () => {
      if (holdWeld()) { typSel.value = state.input.support_type; return; }
      onAction({ kind: "set_typology", support_type: typSel.value, triggerSolve: true });
    });

    const autoLbl = htm("label", { className: "svg-auto-check" });
    const autoChk = htm("input", { type: "checkbox" });
    autoChk.checked = Boolean(opts.autoSolve);
    autoChk.addEventListener("change", () => onAction({ kind: "set_auto_solve", autoSolve: autoChk.checked }));
    autoLbl.append(autoChk, document.createTextNode(" Auto-solve"));

    const solveNowBtn = htm("button", { type: "button", className: "svg-solve-btn" }, opts.engineReady ? "Re-run FEA" : "Run FEA");
    solveNowBtn.disabled = Boolean(scene.validation_error);
    solveNowBtn.addEventListener("click", () => {
      if (!holdWeld()) onAction({ kind: "solve_now" });
    });
    toolbar.append(typSel, autoLbl, solveNowBtn);
  }

  const btnElev = htm("button", { type: "button", className: "secondary" }, "Structure + Connections");
  const btnBmd = htm("button", { type: "button", className: "secondary" }, "Governing BMD / SFD");
  if (diagrams && Object.keys(diagrams).length) {
    toolbar.append(btnElev, btnBmd);
  }
  wrap.append(toolbar);
  if (scene.validation_error) {
    wrap.append(htm("p", { className: "svg-inspector", role: "alert" },
      "Invalid draft — no geometry or current result shown. " + scene.validation_error));
    if (interactive && pendingWeld) {
      const discard = htm("button", { type: "button", className: "secondary" }, "Discard Pending Edit");
      discard.addEventListener("click", () => { setWeldDraft(null); discard.remove(); });
      wrap.append(discard);
    }
    return wrap;
  }

  const stageHost = htm("div", { className: "svg-stage-host" });
  const stage = htm("div", { className: "svg-stage-inner" });
  const popoverHost = htm("div", { className: "svg-popover-host" });
  stageHost.append(stage, popoverHost);
  // The inspector is a dock, not an overlay obscuring selection targets.
  Object.assign(stageHost.style, {display:"flex", flexWrap:"wrap", gap:"12px", alignItems:"start"});
  Object.assign(stage.style, {flex:"1 1 480px", minWidth:"0"});
  Object.assign(popoverHost.style, {flex:"0 1 300px", minWidth:"0"});
  popoverHost.hidden = true;
  const info = htm("p", { className: "svg-inspector" }, "Click any member, joint, support baseplate/bolts, pipe load, or H/W dimension directly in the SVG to inspect or edit it.");

  function renderPopover() {
    popoverHost.replaceChildren();
    popoverHost.hidden = true;
    if (!interactive || !selectedTarget || viewMode !== "elev") return;

    const card = htm("div", { className: "svg-modeler-popover", role: "dialog", "aria-label": "In-SVG Structural Editor" });
    Object.assign(card.style, {position:"relative", top:"auto", right:"auto", width:"100%", boxShadow:"none", zIndex:"auto"});
    const closeBtn = htm("button", { type: "button", className: "popover-close", "aria-label": "Close editor" }, "×");
    closeBtn.addEventListener("click", () => {
      if (holdWeld()) return;
      selectedTarget = null;
      onAction({ kind: "select", target: null });
      drawElevation();
    });

    const head = htm("div", { className: "popover-head" });
    const titleEl = htm("strong");
    head.append(titleEl, closeBtn);
    card.append(head);

    const grid = htm("div", { className: "popover-grid" });
    const inp = state.input;
    const dgn = state.design;
    const bp = dgn.baseplate || {};
    const isPortal = inp.support_type === "Goalpost" || inp.support_type === "Inverted Goalpost";

    const addField = (label, ctrl, full = false) => {
      const f = htm("label", { className: full ? "full" : "" }, label);
      ctrl.setAttribute("aria-label", label);
      f.append(ctrl);
      grid.append(f);
      return ctrl;
    };

    const mkSelect = (options, value, onChange, guardPending = true) => {
      const s = htm("select");
      for (const opt of options) {
        const o = typeof opt === "string" ? new Option(opt, opt) : new Option(opt.label, opt.value);
        if (opt.disabled) o.disabled = true;
        s.append(o);
      }
      s.value = value;
      s.addEventListener("change", () => {
        if (guardPending && holdWeld()) { s.value = value; return; }
        onChange(s.value);
      });
      return s;
    };

    const mkNum = (val, step = "any") => htm("input", { type: "number", step, value: val ?? "" });
    const fieldError = () => htm("p", { className: "popover-note", role: "alert" });
    const bindNumericDraft = (editorLabel, fields, error) => {
      const values = () => Object.fromEntries(Object.entries(fields).map(([key,input]) =>
        [key, input.type === "checkbox" ? input.checked : input.value]));
      const assign = (snapshot) => {
        for (const [key,input] of Object.entries(fields)) {
          if (input.type === "checkbox") input.checked = Boolean(snapshot[key]);
          else input.value = snapshot[key];
        }
      };
      const initial = values();
      const discard = htm("button", {type:"button", className:"secondary"}, "Discard " + editorLabel + " edit");
      const update = () => {
        const next = values();
        const dirty = Object.keys(initial).some(key => initial[key] !== next[key]);
        discard.disabled = !dirty;
        error.textContent = dirty ? "Unapplied " + editorLabel + " edit. Apply or discard before switching tools." : "";
        setWeldDraft(dirty ? {target:selectedTarget, editorLabel, values:next} : null);
        if (dirty) pendingNotice = error;
      };
      const restored = pendingWeld?.editorLabel === editorLabel && pendingWeld.target?.type === selectedTarget.type
        && pendingWeld.target?.key === selectedTarget.key && pendingWeld.target?.plIdx === selectedTarget.plIdx;
      if (restored) { assign(pendingWeld.values); update(); }
      else discard.disabled = true;
      for (const input of Object.values(fields)) input.addEventListener("input", update);
      discard.addEventListener("click", () => { assign(initial); update(); });
      return discard;
    };
    const weldEditor = (label, applyText) => {
      const applied = dgn.weld_leg_mm ?? 8;
      const isDraftFor = pendingWeld?.target?.type === "joint" && pendingWeld.target.key === selectedTarget.key;
      const input = mkNum(isDraftFor ? pendingWeld.value : applied);
      addField(label, input);
      const msg = fieldError();
      pendingNotice = msg;
      const apply = htm("button", { type: "button", className: "svg-apply-btn" }, applyText);
      const discard = htm("button", { type: "button", className: "secondary" }, "Discard Weld Edit");
      const update = () => {
        const dirty = input.value === "" || Number(input.value) !== Number(applied);
        discard.disabled = apply.disabled = !dirty;
        msg.textContent = dirty ? "Weld edit pending. Only Apply changes the model." : "";
        setWeldDraft(dirty ? { target: selectedTarget, value: input.value } : null);
      };
      discard.disabled = apply.disabled = !isDraftFor;
      if (isDraftFor) msg.textContent = "Weld edit pending. Only Apply changes the model.";
      input.addEventListener("input", update);
      discard.addEventListener("click", () => { input.value = applied; update(); });
      apply.addEventListener("click", () => {
        try {
          const value = finiteNumber(input.value, "Weld leg", {positive: true});
          setWeldDraft(null);
          onAction({ kind: "update_model", target: selectedTarget, designPatch: { weld_leg_mm: value }, triggerSolve: true });
        } catch (err) { msg.textContent = err.message; }
      });
      return [msg, apply, discard];
    };

    if (selectedTarget.type === "member") {
      const m = scene.members.find((x) => x.name === selectedTarget.key) || scene.members[0];
      const fieldName = m.role === "beam" ? "beam_section" : m.role === "brace" ? "brace_section" : "post_section";
      titleEl.textContent = `Edit Member: ${m.name} (${m.role})`;

      const secOpts = sectionOptions.length ? sectionOptions.map((r) => ({ value: r.name, label: r.custom ? `${r.name} [Custom]` : r.name })) : [{ value: inp[fieldName], label: inp[fieldName] }];
      addField("Section Profile", mkSelect(secOpts, inp[fieldName], (v) => {
        onAction({ kind: "update_model", target: selectedTarget, inputPatch: { [fieldName]: v }, triggerSolve: true });
      }), true);

      const spins = parseJsonSafe(inp.analysis?.section_rotation_json, {});
      const curSpin = m.role === "post" && inp.rotate_post_90 ? 90 : (spins[m.role] ?? 0);
      addField("Axis Rotation", mkSelect([
        { value: "0", label: "0° (Standard)" },
        { value: "90", label: "90° (Weak/Strong Swap)" },
        { value: "37", label: "37° (Inclined Pipe Shoe)" },
        { value: "-37", label: "-37° (Opposite Roll)" },
      ], String(curSpin), (v) => {
        const ang = Number(v);
        const nextSpins = { ...spins };
        let rot90 = Boolean(inp.rotate_post_90);
        if (m.role === "post" && (ang === 0 || ang === 90)) {
          delete nextSpins.post;
          rot90 = ang === 90;
        } else {
          if (m.role === "post") rot90 = false;
          if (ang === 0) delete nextSpins[m.role];
          else nextSpins[m.role] = ang;
        }
        onAction({
          kind: "update_model",
          target: selectedTarget,
          inputPatch: { rotate_post_90: rot90 },
          analysisPatch: { section_rotation_json: Object.keys(nextSpins).length ? JSON.stringify(nextSpins) : "" },
          triggerSolve: true,
        });
      }));

      addField("Steel Grade", mkSelect(supportSteelGrades(dgn), dgn.grade || "S275", (v) => {
        onAction({ kind: "update_model", target: selectedTarget, designPatch: { grade: v }, triggerSolve: true });
      }));

      if (inp.support_type !== "Cantilever") {
        const kbChk = htm("input", { type: "checkbox" });
        kbChk.checked = Boolean(inp.use_knee_brace);
        const error = fieldError();
        kbChk.addEventListener("change", () => {
          try {
            readSvgFrameGeometry({ ...inp, use_knee_brace: kbChk.checked });
            onAction({ kind: "update_model", target: selectedTarget, inputPatch: { use_knee_brace: kbChk.checked }, triggerSolve: true });
          } catch (err) {
            kbChk.checked = Boolean(inp.use_knee_brace);
            error.textContent = err.message;
          }
        });
        const kbLbl = htm("label", { className: "check-inline full" });
        kbLbl.append(kbChk, document.createTextNode(" Include 45° Knee Bracing"));
        grid.append(kbLbl, error);
      }

      card.append(grid);
    } else if (selectedTarget.type === "joint") {
      const j = (scene.joints || []).find((x) => x.node === selectedTarget.key) || (scene.joints || [])[0];
      const canPin = isPortal && j.connection_kind !== "pinned_gusset";
      const sideKey = isPortal ? (Math.abs(j.x) < 1e-9 ? "left" : "right") : j.node;
      titleEl.textContent = `Edit Joint: ${j.node}`;

      if (j.connection_kind === "pinned_gusset") {
        addField("Brace Section", mkSelect(
          sectionOptions.map((r) => ({ value: r.name, label: r.name })),
          inp.brace_section,
          (v) => onAction({ kind: "update_model", target: selectedTarget, inputPatch: { brace_section: v }, triggerSolve: true })
        ), true);
        card.append(grid, ...weldEditor("Weld Leg (mm)", "Apply Weld"));
      } else {
        const portalJoints = parseJsonSafe(inp.analysis?.portal_joint_json, {});
        const curConn = canPin && portalJoints[sideKey] && portalJoints[sideKey] !== "rigid"
          ? portalJoints[sideKey]
          : (dgn.joint_styles?.[j.node] || dgn.joint_styles?.[sideKey] || "welded_moment");

        const connOpts = [
          { value: "welded_moment", label: "Welded Moment (Rigid CFW)" },
          { value: "bolted_endplate", label: "Bolted End-Plate (Rigid Moment)" },
          { value: "major_pin", label: canPin ? "Bolted Fin Plate (Major Pin)" : "Bolted Pin (Portal Frames Only)", disabled: !canPin },
          { value: "biaxial_pin", label: canPin ? "Bolted Cleat (Biaxial Pin)" : "Biaxial Pin (Portal Frames Only)", disabled: !canPin },
        ];
        addField("Connection Type", mkSelect(connOpts, curConn, (v) => {
          const nextStyles = { ...(dgn.joint_styles || {}) };
          const nextPortal = { ...portalJoints };
          if (v === "major_pin" || v === "biaxial_pin") {
            nextPortal[sideKey] = v;
            delete nextStyles[j.node];
            delete nextStyles[sideKey];
          } else {
            if (isPortal) delete nextPortal[sideKey];
            if (v === "bolted_endplate") nextStyles[sideKey] = "bolted_endplate";
            else {
              delete nextStyles[j.node];
              delete nextStyles[sideKey];
            }
          }
          onAction({
            kind: "update_model",
            target: selectedTarget,
            analysisPatch: { portal_joint_json: Object.keys(nextPortal).length ? JSON.stringify(nextPortal) : "" },
            designPatch: { joint_styles: Object.keys(nextStyles).length ? nextStyles : undefined },
            triggerSolve: true,
          });
        }), true);

        addField("Steel Grade", mkSelect(supportSteelGrades(dgn), dgn.grade || "S275", (v) => {
          onAction({ kind: "update_model", target: selectedTarget, designPatch: { grade: v }, triggerSolve: true });
        }));

        const note = htm("p", { className: "popover-note" },
          !canPin
            ? "T-Post / L-Type crown requires moment continuity (pinning would form a mechanism)."
            : curConn === "bolted_endplate"
              ? "PyNite treats bolted end-plate as moment-rigid; verify end-plate prying separately per SCI P398 / EN 1993-1-8."
              : "Moment release and weld throat update structural stiffness & resistance checks directly."
        );
        card.append(grid, note, ...weldEditor("Fillet Weld Leg (mm)", "Apply Weld & Solve"));
      }
    } else if (selectedTarget.type === "support_detail") {
      const sp = (scene.supports || []).find((x) => x.node === selectedTarget.key);
      if (!sp) return;
      const plan = svgSupportPlan(state, sp, selectedTarget.detail);
      titleEl.textContent = (selectedTarget.detail === "footing" ? "Inspect Footing: " : "Inspect Baseplate: ") + sp.node;
      const back = htm("button", { type:"button", className:"secondary" }, "Back to support");
      back.addEventListener("click", () => {
        selectedTarget = {type:"support", key:sp.node};
        onAction({kind:"select",target:selectedTarget});
        drawElevation();
      });
      card.append(renderSupportPlan(plan), back);
    } else if (selectedTarget.type === "support") {
      const sp = (scene.supports || []).find((x) => x.node === selectedTarget.key);
      if (!sp) return;
      titleEl.textContent = `Edit Baseplate & Bolts: ${sp.node}`;

      const controls = {};
      const numeric = [
        ["plate_B_mm","Plate B (mm)"], ["plate_L_mm","Plate L (mm)"],
        ["plate_t_mm","Plate t (mm)"], ["embed_depth_mm","Embed hef (mm)"],
        ["edge_dist_mm","Edge Dist (mm)"],
      ];
      for (const [key, label] of numeric) controls[key] = addField(label, mkNum(bp[key]));
      const weldIn = addField("Base Weld Leg (mm)", mkNum(dgn.weld_leg_mm));
      const configuredSelect = (options, val) => mkSelect(
        [{label:"Not supplied", value:""}, ...options], val == null ? "" : String(val), () => {}, false);
      controls.bolt_dia = addField("Bolt Dia", configuredSelect(["M16", "M20", "M24", "M30"], bp.bolt_dia));
      controls.bolt_grade = addField("Bolt Grade", configuredSelect(["4.6", "8.8"], bp.bolt_grade));
      controls.n_bolts = addField("Bolt Count", configuredSelect([
        {value:"4",label:"4 Anchors (2×2)"},{value:"6",label:"6 Anchors (3×2)"}], bp.n_bolts));

      let lug;
      if ((sp.orientation ?? "floor_post") === "floor_post") {
        lug = htm("input", { type: "checkbox" });
        lug.checked = Boolean(bp.use_shear_lug);
        const label = htm("label", { className: "check-inline full" }, "Include Welded Shear Lug");
        label.prepend(lug);
        grid.append(label);
      }

      const error = fieldError();
      const discard = bindNumericDraft("support", {...controls, weld: weldIn, ...(lug ? {lug} : {})}, error);
      const apply = htm("button", { type: "button", className: "svg-apply-btn" }, "Apply Plate, Bolts & Weld");
      apply.addEventListener("click", () => {
        try {
          const baseplatePatch = {}, designPatch = {};
          for (const [key,label] of numeric) {
            const raw = controls[key].value;
            if (raw !== String(bp[key] ?? "")) baseplatePatch[key] = finiteNumber(raw,label,{positive:true});
          }
          for (const key of ["bolt_dia","bolt_grade","n_bolts"]) {
            const raw = controls[key].value;
            if (raw !== String(bp[key] ?? "")) {
              if (!raw) throw Error("Select a value for " + key + ".");
              baseplatePatch[key] = key === "n_bolts" ? Number(raw) : raw;
            }
          }
          if (weldIn.value !== String(dgn.weld_leg_mm ?? "")) {
            designPatch.weld_leg_mm = finiteNumber(weldIn.value,"Base weld leg",{positive:true});
          }
          if (lug && lug.checked !== Boolean(bp.use_shear_lug)) baseplatePatch.use_shear_lug = lug.checked;
          if (!Object.keys(baseplatePatch).length && !Object.keys(designPatch).length) {
            error.textContent = "No support changes to apply."; return;
          }
          setWeldDraft(null);
          onAction({kind:"update_model", target:selectedTarget,
            ...(Object.keys(designPatch).length ? {designPatch} : {}),
            ...(Object.keys(baseplatePatch).length ? {baseplatePatch} : {}), triggerSolve:true});
        } catch (err) { error.textContent=err.message; }
      });
      const inspect = (detail, label) => {
        const btn = htm("button", {type:"button", className:"secondary"}, label);
        btn.addEventListener("click", () => {
          if (holdWeld()) return;
          selectedTarget = {type:"support_detail", key:sp.node, detail};
          onAction({kind:"select",target:selectedTarget});
          drawElevation();
        });
        return btn;
      };
      card.append(grid, error, apply, discard, inspect("plate","Inspect Baseplate Plan"), inspect("footing","Inspect Footing Plan"));
    } else if (selectedTarget.type === "load") {
      const i = selectedTarget.plIdx;
      const rows = readSvgPipeSchedule(inp);
      const row = rows[i];
      if (!row) return;
      titleEl.textContent = "Edit Pipe Load: " + row.label;
      const names = ["Vertical Fy (kN)", "Friction Fz (kN)", "Lateral Fx (kN)",
        "Hydrotest Fy (kN)", "Seismic Fx (kN)", "Span Offset Ratio", "Vertical Shoe ey (m)", "Lateral Pipe ez (m)"];
      const keys = [...loadKeys, ratioKey, ...eccentricityKeys];
      const controls = Object.fromEntries(keys.map((key, k) => [key, addField(names[k], mkNum(row[key]))]));
      const error = fieldError();
      const discard = bindNumericDraft("pipe load", controls, error);
      const hint = htm("p", { className: "popover-note" },
        rows.length > 1 && inp.pipe_loads == null
          ? "Values belong to this side. Applying a change creates an explicit schedule and preserves the other side."
          : "Values belong to this pipe load. Positive and negative load components are retained.");
      const applyBtn = htm("button", { type: "button", className: "svg-apply-btn" }, "Apply Load");
      applyBtn.addEventListener("click", () => {
        try {
          const patch = patchSvgPipeLoad(inp, i, Object.fromEntries(keys.map(key => [key, controls[key].value])));
          if (patch) {
            setWeldDraft(null);
            onAction({ kind: "update_model", target: selectedTarget, inputPatch: patch, triggerSolve: true });
          } else {
            setWeldDraft(null);
            discard.disabled = true;
            error.textContent = "No load changes to apply.";
          }
        } catch (err) { error.textContent = err.message; }
      });
      card.append(grid, hint, error, applyBtn, discard);
    } else if (selectedTarget.type === "dim") {
      titleEl.textContent = "Edit Frame Dimensions";
      const hIn = mkNum(inp.height_m);
      const wIn = mkNum(inp.width_m);
      const bIn = mkNum(inp.brace_offset_m);
      if (inp.support_type !== "Cantilever") addField("Height H (m)", hIn);
      addField("Width / Span W (m)", wIn);
      if (inp.use_knee_brace && inp.support_type !== "Cantilever") addField("Brace leg offset (m)", bIn);
      const error = fieldError();
      const fields = {width:wIn};
      if (inp.support_type !== "Cantilever") fields.height = hIn;
      if (inp.use_knee_brace && inp.support_type !== "Cantilever") fields.brace = bIn;
      const discard = bindNumericDraft("geometry", fields, error);
      const applyBtn = htm("button", { type: "button", className: "svg-apply-btn" }, "Apply Geometry");
      applyBtn.addEventListener("click", () => {
        try {
          const raw = { ...inp, height_m: hIn.value, width_m: wIn.value, brace_offset_m: bIn.value };
          const validated = readSvgFrameGeometry(raw);
          const patch = { width_m: validated.W };
          if (inp.support_type !== "Cantilever") patch.height_m = validated.H;
          if (validated.brace > 0) patch.brace_offset_m = validated.brace;
          setWeldDraft(null);
          if (!Object.entries(patch).some(([k,v]) => Number(inp[k]) !== v)) {
            discard.disabled = true;
            error.textContent = "No geometry changes to apply."; return;
          }
          onAction({ kind: "update_model", target: selectedTarget, inputPatch: patch, triggerSolve: true });
        } catch (err) { error.textContent = err.message; }
      });
      card.append(grid, error, applyBtn, discard);
    }

    popoverHost.hidden = false;
    popoverHost.append(card);
  }

  function estBox(x, y, text, fs, anchor) {
    const w = String(text).length * fs * 0.56 + 8;
    const x0 = anchor === "start" ? x - 2 : anchor === "end" ? x - w + 2 : x - 0.5 * w;
    return [x0, y - fs * 0.95, x0 + w, y + fs * 0.3];
  }

  function boxesOverlap(a, b, pad = 2) {
    return !(a[2] + pad <= b[0] || b[2] + pad <= a[0] || a[3] + pad <= b[1] || b[3] + pad <= a[1]);
  }

  function placeClear(x, y, text, fs, anchor, placed, stepY = 15, minYBound = 52, maxYBound = 485) {
    for (let i = 0; i < 10; i++) {
      const cy = y + i * stepY;
      const box = estBox(x, cy, text, fs, anchor);
      if (box[1] >= minYBound && box[3] <= maxYBound && !placed.some((p) => boxesOverlap(box, p))) {
        placed.push(box);
        return cy;
      }
    }
    const altY = Math.min(Math.max(y, minYBound + fs), maxYBound - 4);
    placed.push(estBox(x, altY, text, fs, anchor));
    return altY;
  }

  function drawElevation() {
    viewMode = "elev";
    const W = 940, H = 520;
    const members = scene.members;
    const xs = members.flatMap((m) => [m.xi, m.xj]);
    const ys = members.flatMap((m) => [m.yi, m.yj]);
    const minX = Math.min(...xs), maxX = Math.max(...xs);
    const minY = Math.min(...ys), maxY = Math.max(...ys);
    const spanX = Math.max(maxX - minX, 0.2), spanY = Math.max(maxY - minY, 0.2);
    const padL = 118, padR = 112, padT = 116, padB = 116;
    const scale = Math.min((W - padL - padR) / spanX, (H - padT - padB) / spanY);
    const drawW = spanX * scale;
    const offX = padL + 0.5 * ((W - padL - padR) - drawW);
    const offY = padT + 0.5 * ((H - padT - padB) - spanY * scale);
    const frameMidX = offX + 0.5 * drawW;
    const px = (xm, ym) => [offX + (xm - minX) * scale, offY + (maxY - ym) * scale];

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Interactive Steel Structure SVG", class: "svg-canvas" });
    svg.append(buildDefs());
    svg.append(
      el("text", { x: 16, y: 22, "font-size": 14, "font-weight": 700, fill: "#0f3d6e" }, `${scene.support_type ?? "Frame"} — Elevation & Connections`),
      el("text", { x: 16, y: 39, "font-size": 11, fill: "#475569" }, `Code basis: ${scene.code_basis ?? "BS5950_BS8110_LEGACY"} · Grade ${scene.grade ?? "S275"} · Click any member, joint, support, load or dimension to edit`)
    );
    const placedBoxes = [
      [0, 0, W, 46],
      [0, H - 38, W, H],
    ];

    const selectEntity = (tgt, summaryText) => {
      if (holdWeld()) return;
      info.textContent = summaryText;
      if (interactive) {
        selectedTarget = tgt;
        onAction({ kind: "select", target: tgt });
        drawElevation();
      }
    };

    const bindTarget = (g, tgt, label, summary, entries=[]) => {
      if (!interactive) return;
      g.setAttribute("role","button");
      g.setAttribute("aria-label",label);
      g.setAttribute("aria-haspopup","menu");
      g.setAttribute("data-svg-target",tgt.type);
      const editLabel = {support:"Edit support",member:"Edit member",joint:"Edit joint",load:"Edit pipe load",dim:"Edit geometry"}[tgt.type];
      const select = () => selectEntity(tgt, summary);
      const menu = event => {
        if (holdWeld()) { event.preventDefault(); event.stopPropagation(); return; }
        openContextMenu({event,label,owner:g,items:[{label:editLabel,action:select},...entries]});
      };
      g.addEventListener("click", e => { e.stopPropagation(); select(); });
      g.addEventListener("contextmenu",menu);
      g.addEventListener("keydown", e => {
        if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) { menu(e); return; }
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); select(); }
      });
    };

    const supports = scene.supports ?? [];
    for (const sp of supports) {
      const [sx, sy] = px(sp.x, sp.y);
      const ori = sp.orientation ?? "floor_post";
      const plateW = Math.max(Math.min(((sp.plate_B_mm ?? 350) / 1000) * scale, 72), 34);
      const plateT = Math.max(Math.min((sp.plate_t_mm ?? 25) / 3.5, 10), 5);
      const nBolts = Number(sp.n_bolts ?? 4);
      const boltOffsets = nBolts === 6 ? [-plateW * 0.36, 0, plateW * 0.36] : [-plateW * 0.36, plateW * 0.36];
      const weldLeg = Math.round(Number(sp.weld_leg_mm ?? scene.weld_leg_mm ?? 8));
      const boltLbl = `${nBolts}x ${sp.bolt_dia ?? "M20"} Gr.${sp.bolt_grade ?? "8.8"}`;
      const isSel = ["support","support_detail"].includes(selectedTarget?.type) && selectedTarget.key === sp.node;
      const g = el("g", { class: `svg-hit${isSel ? " svg-hit-selected" : ""}`, tabindex: 0 });

      if (ori === "floor_post") {
        g.append(
          el("rect", { x: sx - plateW * 0.85, y: sy + plateT, width: plateW * 1.7, height: 24, fill: "url(#ui-conc-hatch)", stroke: isSel ? "#2563eb" : "#475569", "stroke-width": isSel ? 2 : 1 }),
          el("rect", { x: sx - plateW / 2, y: sy, width: plateW, height: plateT, fill: "#334155", stroke: isSel ? "#2563eb" : "none", "stroke-width": 1.5 })
        );
        for (const bx of boltOffsets) {
          g.append(
            el("line", { x1: sx + bx, y1: sy - 4, x2: sx + bx, y2: sy + 22, stroke: "#0f172a", "stroke-width": 2 }),
            el("rect", { x: sx + bx - 3, y: sy - 5, width: 6, height: 4, fill: "#0f172a" })
          );
        }
        if (sp.use_shear_lug) {
          const lugW = Math.max(Math.min((sp.lug_thick_mm ?? 20) / 2.5, 14), 7);
          const lugH = Math.max(Math.min((sp.lug_depth_mm ?? 100) / 7.5, 18), 10);
          g.append(el("rect", { x: sx - lugW / 2, y: sy + plateT, width: lugW, height: lugH, fill: "#0f172a" }));
        }
        const spTxt = `${boltLbl} + ${weldLeg}mm CFW`;
        g.append(
          el("polygon", { points: `${sx - 9},${sy} ${sx - 9},${sy - 8} ${sx - 17},${sy}`, fill: "#0f172a" }),
          el("polygon", { points: `${sx + 9},${sy} ${sx + 9},${sy - 8} ${sx + 17},${sy}`, fill: "#0f172a" }),
          el("text", { x: sx, y: sy + 42, "text-anchor": "middle", "font-size": 9.5, fill: "#334155" }, spTxt)
        );
        placedBoxes.push(estBox(sx, sy + 42, spTxt, 9.5, "middle"));
      } else if (ori === "overhead_hanger") {
        g.append(
          el("rect", { x: sx - plateW * 0.85, y: sy - 28, width: plateW * 1.7, height: 22, fill: "url(#ui-conc-hatch)", stroke: isSel ? "#2563eb" : "#475569", "stroke-width": isSel ? 2 : 1 }),
          el("rect", { x: sx - plateW / 2, y: sy - plateT, width: plateW, height: plateT, fill: "#334155" })
        );
        for (const bx of boltOffsets) {
          g.append(
            el("line", { x1: sx + bx, y1: sy - 22, x2: sx + bx, y2: sy + 4, stroke: "#0f172a", "stroke-width": 2 }),
            el("rect", { x: sx + bx - 3, y: sy + 1, width: 6, height: 4, fill: "#0f172a" })
          );
        }
        const spTxt = `Overhead ${boltLbl}`;
        g.append(
          el("polygon", { points: `${sx - 9},${sy} ${sx - 9},${sy + 8} ${sx - 17},${sy}`, fill: "#0f172a" }),
          el("polygon", { points: `${sx + 9},${sy} ${sx + 9},${sy + 8} ${sx + 17},${sy}`, fill: "#0f172a" }),
          el("text", { x: sx, y: sy - 34, "text-anchor": "middle", "font-size": 9.5, fill: "#334155" }, spTxt)
        );
        placedBoxes.push(estBox(sx, sy - 34, spTxt, 9.5, "middle"));
      } else {
        g.append(
          el("rect", { x: sx - 28, y: sy - plateW * 0.8, width: 22, height: plateW * 1.6, fill: "url(#ui-conc-hatch)", stroke: isSel ? "#2563eb" : "#475569", "stroke-width": isSel ? 2 : 1 }),
          el("rect", { x: sx - plateT, y: sy - plateW / 2, width: plateT, height: plateW, fill: "#334155" })
        );
        for (const by of boltOffsets) {
          g.append(
            el("line", { x1: sx - 22, y1: sy + by, x2: sx + 4, y2: sy + by, stroke: "#0f172a", "stroke-width": 2 }),
            el("rect", { x: sx + 1, y: sy + by - 3, width: 4, height: 6, fill: "#0f172a" })
          );
        }
        g.append(
          el("polygon", { points: `${sx},${sy - 9} ${sx + 8},${sy - 9} ${sx},${sy - 17}`, fill: "#0f172a" }),
          el("polygon", { points: `${sx},${sy + 9} ${sx + 8},${sy + 9} ${sx},${sy + 17}`, fill: "#0f172a" }),
          el("text", { x: sx - 32, y: sy + 3, "text-anchor": "end", "font-size": 9.5, fill: "#334155" }, boltLbl)
        );
        placedBoxes.push(estBox(sx - 32, sy + 3, boltLbl, 9.5, "end"));
      }
      const supportLabel = "Support " + sp.node;
      bindTarget(g, {type:"support",key:sp.node}, supportLabel,
        supportLabel + " (" + ori + "): " + boltLbl, [
          {label:"Inspect baseplate plan",action:()=>selectEntity({type:"support_detail",key:sp.node,detail:"plate"},supportLabel)},
          {label:"Inspect footing plan",action:()=>selectEntity({type:"support_detail",key:sp.node,detail:"footing"},supportLabel)},
        ]);
      svg.append(g);
    }

    if (scene.support_type === "Goalpost" && scene.footing_mode === "Combined Strip" && supports.length === 2) {
      const [s0x, s0y] = px(supports[0].x, supports[0].y);
      const [s1x] = px(supports[1].x, supports[1].y);
      svg.append(el("rect", { x: Math.min(s0x, s1x) - 24, y: s0y + 24, width: Math.abs(s1x - s0x) + 48, height: 12, fill: "url(#ui-conc-hatch)", stroke: "#475569", "stroke-width": 1 }));
    }

    const beamCount = members.filter((m) => m.role === "beam").length;
    let hBeamIdx = 0;
    for (const m of members) {
      const [x1, y1] = px(m.xi, m.yi);
      const [x2, y2] = px(m.xj, m.yj);
      const dx = x2 - x1, dy = y2 - y1, segLen = Math.hypot(dx, dy);
      if (segLen < 1e-6) continue;
      const nx = -dy / segLen, ny = dx / segLen;
      const dVis = m.rotated_90 ? (m.B_m ?? 0.15) : (m.D_m ?? 0.15);
      const hw = Math.max(minClamped(0.5 * dVis * scale, 12, 4), 4);
      const color = urColor(m.gov_ur, m.role);
      const isSel = selectedTarget?.type === "member" && selectedTarget.key === m.name;
      const polyPts = `${x1 + nx * hw},${y1 + ny * hw} ${x2 + nx * hw},${y2 + ny * hw} ${x2 - nx * hw},${y2 - ny * hw} ${x1 - nx * hw},${y1 - ny * hw}`;
      const g = el("g", { class: `svg-hit${isSel ? " svg-hit-selected" : ""}`, tabindex: 0 });
      g.append(
        el("polygon", { points: polyPts, fill: isSel ? "#2563eb" : color, "fill-opacity": isSel ? 0.28 : 0.18, stroke: isSel ? "#2563eb" : color, "stroke-width": isSel ? 3 : 2 }),
        el("line", { x1, y1, x2, y2, stroke: isSel ? "#1d4ed8" : color, "stroke-width": 1, "stroke-dasharray": "4 3" })
      );
      const mx = 0.5 * (x1 + x2), my = 0.5 * (y1 + y2);
      const urStr = typeof m.gov_ur === "number" ? ` · UR ${m.gov_ur.toFixed(2)}` : "";
      const lbl = `${m.name} (${m.section}${urStr})`;
      const textHalo = { "paint-order": "stroke", stroke: "#ffffff", "stroke-width": 4, "stroke-linejoin": "round" };

      if (Math.abs(dx) >= absVal(dy)) {
        const isBottomBeam = Math.abs(m.yi - minY) < 1e-6 && Math.abs(m.yj - minY) < 1e-6;
        let lx = mx, lyPref = my + hw + 17, anchor = "middle";
        if (scene.support_type === "T-Post" && beamCount >= 2) {
          lyPref = my + hw + 17;
          if (mx < frameMidX - 2) {
            lx = Math.max(x2 - 14, x1 + 6);
            anchor = "end";
          } else {
            lx = Math.min(x1 + 14, x2 - 6);
            anchor = "start";
          }
        } else if (beamCount >= 2 && segLen < 220) {
          const row = hBeamIdx;
          if (hBeamIdx % 2 === 0) {
            lx = drawW >= 170 ? Math.min(Math.max(offX + 15, x1 + 14), frameMidX - 8) : frameMidX;
            anchor = drawW >= 170 ? "start" : "middle";
          } else {
            lx = drawW >= 170 ? Math.max(Math.min(offX + drawW - 15, x2 - 14), frameMidX + 8) : frameMidX;
            anchor = drawW >= 170 ? "end" : "middle";
          }
          lyPref = my + hw + 17 + row * 15;
          hBeamIdx++;
        } else {
          lyPref = isBottomBeam && scene.support_type === "Cantilever" ? my - hw - 12 : my + hw + 17;
          hBeamIdx++;
        }
        const ly = placeClear(lx, lyPref, lbl, 9.5, anchor, placedBoxes, 15, 52, H - 64);
        g.append(el("text", { x: lx, y: ly, "text-anchor": anchor, "font-size": 9.5, "font-weight": 600, fill: "#1e293b", ...textHalo }, lbl));
      } else if (Math.abs(dx) > 4 && Math.abs(dy) > 4) {
        const side = mx < frameMidX ? -1 : 1;
        const lx = mx + side * (hw + 9);
        const anchor = side < 0 ? "end" : "start";
        const ly = placeClear(lx, my + 4, lbl, 9, anchor, placedBoxes, 14, 52, H - 52);
        g.append(el("text", { x: lx, y: ly, "text-anchor": anchor, "font-size": 9, "font-weight": 600, fill: "#0d9488", ...textHalo }, lbl));
      } else {
        const lx = mx + hw + 9;
        const ly = placeClear(lx, my + 3, lbl, 9.5, "start", placedBoxes, 15, 52, H - 52);
        g.append(el("text", { x: lx, y: ly, "text-anchor": "start", "font-size": 9.5, "font-weight": 600, fill: "#1e293b", ...textHalo }, lbl));
      }
      bindTarget(g,{type:"member",key:m.name},"Member " + m.name,
        "Member " + m.name + " (" + m.role + "): " + m.section);
      svg.append(g);
    }

    for (const j of scene.joints ?? []) {
      const [jx, jy] = px(j.x, j.y);
      const kind = j.connection_kind ?? "welded_moment";
      const atLeftOuter = spanX > 0.2 && Math.abs(j.x - minX) < 1e-6 && kind !== "pinned_gusset";
      const isSel = selectedTarget?.type === "joint" && selectedTarget.key === j.node;
      const g = el("g", { class: `svg-hit${isSel ? " svg-hit-selected" : ""}`, tabindex: 0 });
      const jHalo = { "paint-order": "stroke", stroke: "#ffffff", "stroke-width": 3.5, "stroke-linejoin": "round" };

      if (isSel) {
        g.append(el("circle", { cx: jx, cy: jy, r: 16, fill: "#dbeafe", "fill-opacity": 0.45, stroke: "#2563eb", "stroke-width": 2, "stroke-dasharray": "3 2" }));
      } else {
        g.append(el("circle", { cx: jx, cy: jy, r: 15, fill: "transparent" }));
      }

      if (kind === "welded_moment") {
        const sDir = atLeftOuter ? -1 : 1;
        const tAnchor = atLeftOuter ? "end" : "start";
        const jTxt = j.spec || "CFW";
        const jyLbl = placeClear(jx + 41 * sDir, jy - 22, jTxt, 9, tAnchor, placedBoxes, -14, 52, H - 52);
        g.append(
          el("use", { href: "#ui-sym-weld-corner", x: jx, y: jy }),
          el("line", { x1: jx + 6 * sDir, y1: jy - 6, x2: jx + 22 * sDir, y2: jyLbl + 2, stroke: "#0f172a", "stroke-width": 1 }),
          el("line", { x1: jx + 22 * sDir, y1: jyLbl + 2, x2: jx + 74 * sDir, y2: jyLbl + 2, stroke: "#0f172a", "stroke-width": 1 }),
          el("polygon", { points: `${jx + 30 * sDir},${jyLbl + 2} ${jx + 30 * sDir},${jyLbl - 5} ${jx + 37 * sDir},${jyLbl + 2}`, fill: "none", stroke: "#0f172a", "stroke-width": 1.2 }),
          el("circle", { cx: jx + 22 * sDir, cy: jyLbl + 2, r: 2.6, fill: "none", stroke: "#0f172a", "stroke-width": 1 }),
          el("text", { x: jx + 41 * sDir, y: jyLbl, "text-anchor": tAnchor, "font-size": 9, "font-weight": 600, fill: "#0f172a", ...jHalo }, jTxt)
        );
      } else if (kind === "bolted_endplate") {
        const lxLbl = atLeftOuter ? jx - 12 : jx + 12;
        const tAnchor = atLeftOuter ? "end" : "start";
        const jTxt = j.spec || "Bolted M-EP";
        const jyLbl = placeClear(lxLbl, jy - 16, jTxt, 9, tAnchor, placedBoxes, -14, 52, H - 52);
        g.append(
          el("use", { href: "#ui-sym-bolted-moment", x: jx, y: jy }),
          el("text", { x: lxLbl, y: jyLbl, "text-anchor": tAnchor, "font-size": 9, "font-weight": 600, fill: "#0f172a", ...jHalo }, jTxt)
        );
      } else {
        const lxLbl = atLeftOuter ? jx - 12 : jx + 12;
        const tAnchor = atLeftOuter ? "end" : "start";
        const jTxt = j.spec || "Pinned Bolted";
        const jyLbl = placeClear(lxLbl, jy + 15, jTxt, 9, tAnchor, placedBoxes, 14, 52, H - 52);
        g.append(
          el("use", { href: "#ui-sym-bolted-pin", x: jx, y: jy }),
          el("text", { x: lxLbl, y: jyLbl, "text-anchor": tAnchor, "font-size": 9, "font-weight": 600, fill: "#b91c1c", ...jHalo }, jTxt)
        );
      }
      bindTarget(g,{type:"joint",key:j.node},"Joint " + j.node,
        "Joint " + j.node + ": " + kind.replaceAll("_"," ") + " · " + (j.spec || "standard"));
      svg.append(g);
    }

    (scene.pipe_loads ?? []).forEach((pl, plIdx) => {
      const [lx, ly] = px(pl.x, pl.y);
      const ey = pl.eccentricity_y_m ?? 0, ez = pl.eccentricity_z_m ?? 0;
      const plTxt = `${pl.label}: ${Number(pl.fy_vertical_kn).toFixed(1).replace(/\.0$/, "")}kN${ey || ez ? ` e=(${ey},${ez})m` : ""}`;
      const lblY = placeClear(lx, ly - 44, plTxt, 9.5, "middle", placedBoxes, -14, 52, H - 52);
      const stemTop = lblY + 8;
      const isSel = selectedTarget?.type === "load" && selectedTarget.plIdx === plIdx;
      const g = el("g", { class: `svg-hit${isSel ? " svg-hit-selected" : ""}`, tabindex: 0 });
      g.append(
        el("line", { x1: lx, y1: stemTop, x2: lx, y2: ly - 6, stroke: isSel ? "#2563eb" : "#b91c1c", "stroke-width": isSel ? 2.8 : 2, "marker-end": "url(#ui-arrow-load)" }),
        el("circle", { cx: lx, cy: stemTop - 2, r: 4.5, fill: isSel ? "#dbeafe" : "#fee2e2", stroke: isSel ? "#2563eb" : "#b91c1c", "stroke-width": 1.5 }),
        el("text", { x: lx, y: lblY, "text-anchor": "middle", "font-size": 9.5, "font-weight": 600, fill: isSel ? "#1d4ed8" : "#b91c1c", "paint-order": "stroke", stroke: "#ffffff", "stroke-width": 3.5, "stroke-linejoin": "round" }, plTxt)
      );
      bindTarget(g,{type:"load",key:pl.label,index:pl.index??-1,plIdx},"Pipe load " + pl.label,
        "Pipe load " + pl.label + ": Fy=" + pl.fy_vertical_kn + " kN; eccentricity (" + ey + ", " + ez + ") m");
      svg.append(g);
    });

    const peak = scene.deflection_peak;
    if (peak?.member && peak.station_m != null) {
      const pm = members.find((m) => m.name === peak.member);
      if (pm) {
        const segL = Math.hypot(pm.xj - pm.xi, pm.yj - pm.yi);
        const frac = Math.min(Math.max(peak.station_m / Math.max(segL, 1e-9), 0), 1);
        const [gx, gy] = px(pm.xi + frac * (pm.xj - pm.xi), pm.yi + frac * (pm.yj - pm.yi));
        const isBot = Math.abs(pm.yi - minY) < 1e-6 && Math.abs(pm.yj - minY) < 1e-6;
        const pkTxt = `Peak δ=${peak.max_mm.toFixed(2)}mm (${peak.combo})`;
        const isBotBeam = pm.role === "beam" && isBot;
        const lblY = isBotBeam
          ? placeClear(gx, gy - 54, pkTxt, 9.5, "middle", placedBoxes, -15, 52, H - 64)
          : placeClear(gx, gy + 66, pkTxt, 9.5, "middle", placedBoxes, 15, 52, H - 64);
        const tickY = isBotBeam ? lblY + 10 : lblY - 11;
        svg.append(
          el("line", { x1: gx, y1: gy, x2: gx, y2: tickY, stroke: "#d97706", "stroke-width": 1, "stroke-dasharray": "2 2" }),
          el("polygon", { points: `${gx},${gy - 7} ${gx + 7},${gy} ${gx},${gy + 7} ${gx - 7},${gy}`, fill: "#f59e0b", stroke: "#78350f", "stroke-width": 1.5 }),
          el("text", { x: gx, y: lblY, "text-anchor": "middle", "font-size": 9.5, "font-weight": 700, fill: "#92400e", "paint-order": "stroke", stroke: "#ffffff", "stroke-width": 3.5, "stroke-linejoin": "round" }, pkTxt)
        );
      }
    }

    const dimG = el("g", { class: `svg-hit${selectedTarget?.type === "dim" ? " svg-hit-selected" : ""}`, tabindex: 0 });
    const yDim = offY + spanY * scale + 56;
    const [xLE] = px(minX, minY), [xRE] = px(maxX, minY);
    if (spanX > 0.05) {
      dimG.append(
        el("line", { x1: xLE, y1: yDim, x2: xRE, y2: yDim, stroke: "#475569", "stroke-width": 1, "marker-start": "url(#ui-arrow-dim)", "marker-end": "url(#ui-arrow-dim)" }),
        el("text", { x: 0.5 * (xLE + xRE), y: yDim + 13, "text-anchor": "middle", "font-size": 10, "font-weight": 600, fill: "#334155" }, `W = ${spanX.toFixed(2)} m`)
      );
    }
    if (maxY - minY > 0.05) {
      const xDim = offX - 68;
      const [, yBot] = px(minX, minY), [, yTop] = px(minX, maxY);
      dimG.append(
        el("line", { x1: xDim, y1: yBot, x2: xDim, y2: yTop, stroke: "#475569", "stroke-width": 1, "marker-start": "url(#ui-arrow-dim)", "marker-end": "url(#ui-arrow-dim)" }),
        el("text", { x: xDim - 6, y: 0.5 * (yBot + yTop), "text-anchor": "end", "font-size": 10, "font-weight": 600, fill: "#334155" }, `H = ${spanY.toFixed(2)} m`)
      );
    }
    bindTarget(dimG,{type:"dim",key:"frame"},"Frame dimensions",
      "Frame dimensions: height " + spanY.toFixed(2) + " m, span " + spanX.toFixed(2) + " m.");
    svg.append(dimG);

    const tx = 22, ty = H - 22;
    svg.append(
      el("line", { x1: tx, y1: ty, x2: tx + 24, y2: ty, stroke: "#0f3d6e", "stroke-width": 1.6, "marker-end": "url(#ui-arrow-dim)" }),
      el("line", { x1: tx, y1: ty, x2: tx, y2: ty - 24, stroke: "#0f3d6e", "stroke-width": 1.6, "marker-end": "url(#ui-arrow-dim)" }),
      el("circle", { cx: tx, cy: ty, r: 3, fill: "#fff", stroke: "#0f3d6e", "stroke-width": 1.4 }),
      el("circle", { cx: tx, cy: ty, r: 1, fill: "#0f3d6e" }),
      el("text", { x: tx + 28, y: ty + 4, "font-size": 9, "font-weight": 700, fill: "#0f3d6e" }, "+X"),
      el("text", { x: tx - 5, y: ty - 29, "font-size": 9, "font-weight": 700, fill: "#0f3d6e" }, "+Y"),
      el("text", { x: tx + 7, y: ty - 12, "font-size": 8.5, fill: "#0f3d6e" }, "+Z (out)")
    );

    const lx0 = W - 465, ly0 = H - 22;
    svg.append(
      el("rect", { x: lx0 - 10, y: ly0 - 14, width: 465, height: 22, rx: 4, fill: "#f8fafc", stroke: "#cbd5e1" }),
      el("polygon", { points: `${lx0},${ly0 + 2} ${lx0 + 7},${ly0 + 2} ${lx0},${ly0 - 5}`, fill: "#0f172a" }),
      el("text", { x: lx0 + 11, y: ly0, "font-size": 9.5, fill: "#1e293b" }, "Welded (Rigid)"),
      el("rect", { x: lx0 + 96, y: ly0 - 8, width: 4, height: 11, fill: "#334155" }),
      el("circle", { cx: lx0 + 104, cy: ly0 - 3, r: 2.2, fill: "#fff", stroke: "#0f172a", "stroke-width": 1.2 }),
      el("text", { x: lx0 + 110, y: ly0, "font-size": 9.5, fill: "#1e293b" }, "Bolted End-Plate"),
      el("circle", { cx: lx0 + 205, cy: ly0 - 3, r: 3.5, fill: "#fff", stroke: "#b91c1c", "stroke-width": 1.5 }),
      el("circle", { cx: lx0 + 213, cy: ly0 - 3, r: 1.8, fill: "#0f172a" }),
      el("text", { x: lx0 + 219, y: ly0, "font-size": 9.5, fill: "#1e293b" }, "Pinned Bolted Cleat"),
      el("polygon", { points: `${lx0 + 330},${ly0 - 8} ${lx0 + 335},${ly0 - 3} ${lx0 + 330},${ly0 + 2} ${lx0 + 325},${ly0 - 3}`, fill: "#f59e0b", stroke: "#78350f" }),
      el("text", { x: lx0 + 339, y: ly0, "font-size": 9.5, fill: "#1e293b" }, "Peak Deflection δ")
    );

    stage.replaceChildren(svg);
    renderPopover();
  }

  function drawBmd() {
    viewMode = "bmd";
    popoverHost.hidden = true;
    popoverHost.replaceChildren();
    if (!diagrams) return;
    const govM = Object.keys(diagrams).reduce((a, b) =>
      Math.max(...diagrams[a].Mz_knm.map(Math.abs)) >= Math.max(...diagrams[b].Mz_knm.map(Math.abs)) ? a : b
    );
    const d = diagrams[govM];
    const W = 940, H = 370, padL = 62, padR = 24, padT = 50, padB = 46;
    const maxX = Math.max(...d.x_m, 1e-6);
    const maxV = Math.max(...d.Mz_knm.map(Math.abs), ...d.Vy_kn.map(Math.abs), 1e-3);
    const plotW = W - padL - padR, plotH = H - padT - padB, y0 = padT + plotH / 2;
    const pt = (x, v) => [padL + (x / maxX) * plotW, y0 - (v / maxV) * (plotH * 0.44)];
    const mzPts = d.x_m.map((x, i) => pt(x, d.Mz_knm[i]));
    const vyPts = d.x_m.map((x, i) => pt(x, d.Vy_kn[i]));

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Governing BMD SFD SVG", class: "svg-canvas" });
    svg.append(
      el("text", { x: 16, y: 22, "font-size": 14, "font-weight": 700, fill: "#0f3d6e" }, `Governing Member (${govM}) BMD / SFD`),
      el("text", { x: 16, y: 38, "font-size": 11, fill: "#475569" }, `Combo: ${d.combo} | Max |Mz|=${Math.max(...d.Mz_knm.map(Math.abs)).toFixed(2)} kNm, |Vy|=${Math.max(...d.Vy_kn.map(Math.abs)).toFixed(2)} kN`),
      el("rect", { x: padL, y: padT, width: plotW, height: plotH, fill: "#f8fafc", stroke: "#cbd5e1" }),
      el("line", { x1: padL, y1: y0, x2: padL + plotW, y2: y0, stroke: "#475569", "stroke-width": 1 }),
      el("polygon", { points: `${padL},${y0} ` + mzPts.map((p) => p.join(",")).join(" ") + ` ${padL + plotW},${y0}`, fill: "#fecaca", "fill-opacity": 0.45 }),
      el("polyline", { points: mzPts.map((p) => p.join(",")).join(" "), fill: "none", stroke: "#b91c1c", "stroke-width": 2.4 }),
      el("polyline", { points: vyPts.map((p) => p.join(",")).join(" "), fill: "none", stroke: "#1d4ed8", "stroke-width": 1.8, "stroke-dasharray": "5 3" }),
      el("text", { x: padL - 6, y: padT + 10, "text-anchor": "end", "font-size": 10, fill: "#475569" }, `+${maxV.toFixed(1)}`),
      el("text", { x: padL - 6, y: y0 + 3, "text-anchor": "end", "font-size": 10, fill: "#475569" }, "0"),
      el("text", { x: padL - 6, y: padT + plotH - 2, "text-anchor": "end", "font-size": 10, fill: "#475569" }, `-${maxV.toFixed(1)}`),
      el("text", { x: padL + plotW / 2, y: H - 14, "text-anchor": "middle", "font-size": 10.5, fill: "#334155" }, `Distance along member x (0 to ${maxX.toFixed(2)} m)`),
      el("line", { x1: padL + 10, y1: H - 18, x2: padL + 30, y2: H - 18, stroke: "#b91c1c", "stroke-width": 2.4 }),
      el("text", { x: padL + 35, y: H - 14, "font-size": 10, fill: "#1e293b" }, "Major Moment Mz (kNm)"),
      el("line", { x1: padL + 170, y1: H - 18, x2: padL + 190, y2: H - 18, stroke: "#1d4ed8", "stroke-width": 1.8, "stroke-dasharray": "5 3" }),
      el("text", { x: padL + 195, y: H - 14, "font-size": 10, fill: "#1e293b" }, "Major Shear Vy (kN)")
    );
    stage.replaceChildren(svg);
  }

  btnElev.addEventListener("click", () => { if (!holdWeld()) drawElevation(); });
  btnBmd.addEventListener("click", () => { if (!holdWeld()) drawBmd(); });
  if (viewMode === "bmd" && diagrams) drawBmd();
  else drawElevation();
  wrap.append(stageHost, info);
  return wrap;
}

function absVal(n) {
  return Math.abs(n);
}

function minClamped(v, max, min) {
  return Math.max(Math.min(v, max), min);
}

export function renderStructureSvgView(scene, diagrams = null) {
  return renderStructureSvgModeller({ scene, diagrams });
}
