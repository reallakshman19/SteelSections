import { attachWorkbenchPanel } from "./workbench-panel.mjs";
import { plateView } from "./plate-view.mjs";
import { attachDesignFields } from "./design-fields.mjs";
import { buildPreviewSceneFromState, renderStructureSvgModeller } from "./svg-structure.mjs";
import {
  saveProjectLocal,
  listProjectsLocal,
  deleteProjectLocal,
  saveCustomSectionLocal,
  listCustomSectionsLocal,
  deleteCustomSectionLocal,
} from "./local-store.mjs";

const $ = (id) => document.getElementById(id);
const form = $("model");

const initialSettings = {
  elastic_modulus_mpa: 205000,
  poisson_ratio: 0.3,
  gravity_m_s2: 9.81,
  seismic_z_ratio: 0.3,
  hydrotest_basis: "total",
  cantilever_deflection_ratio: 150,
  portal_deflection_ratio: 200,
  combinations_json: "",
  restraint_lengths_json: "",
  ltb_profiles_json: "",
  section_rotation_json: "",
  portal_joint_json: "",
};

const initialDesign = {
  code_basis: "BS5950_BS8110_LEGACY",
  grade: "S275",
  weld_leg_mm: 8,
  baseplate: {
    plate_B_mm: 350,
    plate_L_mm: 350,
    plate_t_mm: 25,
    bolt_dia: "M20",
    bolt_grade: "8.8",
    n_bolts: 4,
    edge_dist_mm: 45,
    fcu_mpa: 35,
    embed_depth_mm: 300,
    pedestal_edge_mm: 95,
    use_shear_lug: false,
    lug_width_mm: 150,
    lug_depth_mm: 100,
    lug_thick_mm: 20,
  },
  footing: {
    mode: "Isolated Pads",
    B_m: 1.8,
    L_m: 1.8,
    h_m: 0.45,
    q_allow_kpa: 150,
    fcu_mpa: 35,
    fy_mpa: 460,
    cover_mm: 50,
    pedestal_m: 0.45,
    pedestal_h_m: 0.5,
    overburden_m: 0.3,
    soil_gamma_kn_m3: 18,
    mu_soil: 0.45,
    gwt_depth_m: null,
  },
};

const pretty = (x) => JSON.stringify(x, null, 2);
$("settings").value = pretty(initialSettings);
$("design").value = pretty(initialDesign);
const syncDesign = attachDesignFields($("design-fields"), $("design"));
$("opt").value = pretty({
  post_families: ["UC", "SHS", "CHS"],
  beam_families: ["UB", "SHS", "RHS", "PFC"],
  target_ur: 0.85,
  use_exact_m_factors: true,
});

let worker;
let ready;
let seq = 0;
let revision = 0;
const pending = new Map();
let last;
let lastModel;
let lastRevision;
let recommendation;
let baseCatalogRows = [];
let customSectionsCache = [];
let activeView = "all";
let workbenchStore;
let engineReady = false;
let svgAutoSolve = true;
let svgSelectedTarget = null;

const numberKeys = [
  "height_m",
  "width_m",
  "brace_offset_m",
  "fy_vertical_kn",
  "fz_friction_kn",
  "fx_lateral_kn",
  "fy_hydrotest_kn",
  "fx_seismic_kn",
  "load_offset_ratio",
];
const boolKeys = ["include_self_weight", "rotate_post_90", "use_knee_brace", "tpost_eccentric"];

function updateCodeBadge() {
  if (activeView === "workbench") {
    $("code-badge").textContent = workbenchStore?.getModel().code_basis || "No workbench code basis declared";
    return;
  }
  try {
    const d = JSON.parse($("design").value);
    $("code-badge").textContent = d.code_basis || "BS5950_BS8110_LEGACY";
  } catch {
    // Ignore while JSON is mid-edit.
  }
}

function registerServiceWorker() {
  const swEl = $("sw-status");
  if (!("serviceWorker" in navigator)) {
    if (swEl) swEl.textContent = "Offline cache: unavailable";
    return;
  }
  navigator.serviceWorker
    .register(new URL("sw.js", import.meta.url))
    .then(() => {
      if (swEl) swEl.textContent = "Offline cache: active (sw.js)";
    })
    .catch(() => {
      if (swEl) swEl.textContent = "Offline cache: skipped";
    });
}

function model() {
  const data = Object.fromEntries(new FormData(form));
  const tag = data.tag;
  delete data.tag;
  for (const k of numberKeys) {
    if (data[k] === "" || !Number.isFinite(Number(data[k]))) throw Error("Invalid " + k);
    data[k] = Number(data[k]);
  }
  for (const k of boolKeys) data[k] = form.elements[k].checked;
  data.analysis = JSON.parse($("settings").value);
  data.pipe_loads = $("pipes").value.trim() ? JSON.parse($("pipes").value) : null;
  if (data.pipe_loads !== null && (!Array.isArray(data.pipe_loads) || !data.pipe_loads.length)) {
    throw Error("Explicit multi-pipe schedule is empty or malformed");
  }
  const designObj = JSON.parse($("design").value);
  const payload = { command: "design", tag, input: data, design: designObj, report: true };
  if (customSectionsCache.length) {
    const usedNames = new Set([data.post_section, data.beam_section, data.brace_section]);
    const activeCustom = customSectionsCache.filter((cs) => usedNames.has(cs.name));
    if (activeCustom.length) payload.custom_sections = activeCustom;
  }
  return payload;
}

function tryModelSnapshot() {
  const inp = Object.fromEntries(new FormData(form));
  const tag = inp.tag || "PS-101";
  delete inp.tag;
  for (const k of numberKeys) {
    const num = Number(inp[k]);
    inp[k] = inp[k] !== "" && Number.isFinite(num) ? num : 0;
  }
  for (const k of boolKeys) inp[k] = form.elements[k].checked;
  inp.post_section = inp.post_section || "UC 152x152x30";
  inp.beam_section = inp.beam_section || "UB 203x133x25";
  inp.brace_section = inp.brace_section || "EA 75x75x8";
  try { inp.analysis = JSON.parse($("settings").value); } catch { inp.analysis = { ...initialSettings }; }
  try { inp.pipe_loads = $("pipes").value.trim() ? JSON.parse($("pipes").value) : null; } catch { inp.pipe_loads = null; }
  let designObj = initialDesign;
  try { designObj = JSON.parse($("design").value); } catch {}
  return { tag, input: inp, design: designObj };
}

function getAllSectionRows() {
  return [...baseCatalogRows, ...customSectionsCache.map((c) => ({ ...c, custom: true }))];
}

function refreshSvgModeller() {
  const sectionOptions = getAllSectionRows();
  const sectionMap = new Map(sectionOptions.map((r) => [r.name, r]));
  const snap = tryModelSnapshot();
  const hasSolvedMatch = last && lastRevision === revision && last.analysis?.result?.svg_scene;
  const scene = hasSolvedMatch ? last.analysis.result.svg_scene : buildPreviewSceneFromState(snap, sectionMap);
  const diagrams = hasSolvedMatch ? last.analysis.result.diagrams : last?.analysis?.result?.diagrams ?? null;
  const svgView = renderStructureSvgModeller({
    scene,
    diagrams,
    modelState: snap,
    sectionOptions,
    autoSolve: svgAutoSolve,
    engineReady,
    isStale: Boolean(last && lastRevision !== revision),
    selectedTarget: svgSelectedTarget,
    onAction: handleSvgAction,
  });
  if (svgView) {
    $("svg-stage").replaceChildren(svgView);
    $("diagram").style.display = "none";
  }
}

function handleSvgAction(action) {
  if (!action) return;
  if (action.kind === "select") {
    svgSelectedTarget = action.target;
    return;
  }
  if (action.kind === "set_auto_solve") {
    svgAutoSolve = Boolean(action.autoSolve);
    return;
  }
  if (action.kind === "solve_now") {
    $("run").click();
    return;
  }

  let settingsObj;
  let designObj;
  try { settingsObj = JSON.parse($("settings").value); } catch { settingsObj = { ...initialSettings }; }
  try { designObj = JSON.parse($("design").value); } catch { designObj = structuredClone(initialDesign); }

  if (action.kind === "set_typology") {
    form.elements.support_type.value = action.support_type;
    svgSelectedTarget = null;
    if (action.support_type !== "Goalpost" && action.support_type !== "Inverted Goalpost") {
      settingsObj.portal_joint_json = "";
      $("settings").value = pretty(settingsObj);
    }
    if (designObj.joint_styles) {
      delete designObj.joint_styles;
      $("design").value = pretty(designObj);
      syncDesign();
    }
    invalidate();
    if (action.triggerSolve && svgAutoSolve && engineReady) $("run").click();
    return;
  }

  if (action.kind === "update_model") {
    svgSelectedTarget = action.target ?? svgSelectedTarget;
    if (action.inputPatch) {
      for (const [k, v] of Object.entries(action.inputPatch)) {
        if (k === "pipe_loads") {
          $("pipes").value = v ? pretty(v) : "";
        } else {
          const el = form.elements[k];
          if (el) {
            if (el.type === "checkbox") el.checked = Boolean(v);
            else el.value = v;
          }
        }
      }
    }
    if (action.analysisPatch) {
      Object.assign(settingsObj, action.analysisPatch);
      $("settings").value = pretty(settingsObj);
    }
    if (action.designPatch) {
      for (const [k, v] of Object.entries(action.designPatch)) {
        if (v === undefined) delete designObj[k];
        else designObj[k] = v;
      }
      $("design").value = pretty(designObj);
      syncDesign();
    }
    if (action.baseplatePatch) {
      designObj.baseplate = { ...(designObj.baseplate || {}), ...action.baseplatePatch };
      $("design").value = pretty(designObj);
      syncDesign();
    }
    invalidate();
    if (action.triggerSolve && svgAutoSolve && engineReady) $("run").click();
  }
}

function invalidate() {
  revision++;
  recommendation = undefined;
  $("apply").disabled = true;
  updateCodeBadge();
  $("status").textContent = "Model changed — rerun (exports are previous run)";
  if (last) {
    $("notice").textContent =
      "Previous calculation shown — not for current edited model. Saved design SHA256: " +
      (last.design_sha256 ?? "unavailable");
  }
  refreshSvgModeller();
}

document.querySelectorAll("form input,form select,textarea").forEach((x) => x.addEventListener("input", invalidate));

function call(kind, payload, onProgress) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    pending.set(id, { resolve, reject, onProgress });
    worker.postMessage({ id, kind, ...payload });
  });
}

function cancelActive(reason = "Cancelled by user") {
  revision++;
  engineReady = false;
  worker?.terminate();
  worker = undefined;
  for (const p of pending.values()) p.reject(Error(reason));
  pending.clear();
  ready = undefined;
  $("engine").textContent = "Engine stopped";
  $("status").textContent = "Cancelled";
}

async function start() {
  if (ready) return ready;
  const response = await fetch(new URL("runtime-config.json", import.meta.url), { cache: "no-cache" });
  if (!response.ok) throw Error(`Solver configuration unavailable (HTTP ${response.status}).`);
  const config = await response.json();
  if (config.bundleURL !== null && (typeof config.bundleURL !== "string" || !config.bundleURL)) {
    throw Error("Solver configuration lacks an explicit bundle selection.");
  }
  worker = new Worker(new URL("analysis-worker.mjs", import.meta.url), { type: "module" });
  worker.onmessage = ({ data }) => {
    const p = pending.get(data.id);
    if (!p) return;
    if (data.kind === "progress") {
      p.onProgress?.(data.phase);
      return;
    }
    pending.delete(data.id);
    data.kind === "error" ? p.reject(Error(data.message)) : p.resolve(data.answer ?? data);
  };
  worker.onerror = (e) => {
    for (const p of pending.values()) p.reject(Error(e.message));
    pending.clear();
    ready = undefined;
  };
  $("engine").textContent = "Loading real PyNite…";
  const url = (x) => new URL(x, import.meta.url).href;
  ready = call("init", {
    pyodideModule: url(config.pyodideModule),
    indexURL: url(config.indexURL),
    sourceBaseURL: url(config.sourceBaseURL),
    bundleURL: config.bundleURL ? url(config.bundleURL) : null,
    wheelURLs: config.wheelURLs.map(url),
  })
    .then(() => {
      engineReady = true;
      $("engine").textContent = "PyNite ready";
      refreshSvgModeller();
    })
    .catch((e) => {
      engineReady = false;
      ready = undefined;
      throw e;
    });
  return ready;
}

function populateSectionSelects() {
  const defaults = {
    post_section: "UC 152x152x30",
    beam_section: "UB 203x133x25",
    brace_section: "EA 75x75x8",
  };
  const allRows = [...baseCatalogRows, ...customSectionsCache.map((c) => ({ name: c.name, custom: true }))];
  for (const [key, preferred] of Object.entries(defaults)) {
    const select = form.elements[key];
    const old = select.value || preferred;
    const rows = allRows.length ? allRows : [{ name: preferred }];
    select.replaceChildren(
      ...rows.map((r) => new Option(r.custom ? `${r.name} [UNVERIFIED]` : r.name, r.name))
    );
    select.value = old;
  }
}

async function catalog() {
  populateSectionSelects();
  refreshSvgModeller();
  await start();
  baseCatalogRows = await call("design", { payload: { command: "catalog" } });
  customSectionsCache = await listCustomSectionsLocal();
  populateSectionSelects();
  renderCustomSectionsList();
  renderSavedProjectsList();
  refreshSvgModeller();
}

function text(tag, value) {
  const el = document.createElement(tag);
  el.textContent = String(value);
  return el;
}

function table(title, rows, columns) {
  const root = document.createElement("section");
  root.append(text("h3", title));
  const wrap = document.createElement("div");
  wrap.className = "tablewrap";
  const t = document.createElement("table");
  const header = document.createElement("tr");
  for (const k of columns) header.append(text("th", k));
  t.append(header);
  for (const row of rows) {
    const tr = document.createElement("tr");
    for (const k of columns) {
      const v = row[k];
      tr.append(text("td", typeof v === "number" ? Number(v.toPrecision(7)) : v ?? "—"));
    }
    t.append(tr);
  }
  wrap.append(t);
  root.append(wrap);
  return root;
}

function drawFallbackCanvas(members) {
  const c = $("diagram");
  if (!c) return;
  const ctx = c.getContext("2d");
  ctx.clearRect(0, 0, c.width, c.height);
  if (!members?.length) return;
  const xs = members.flatMap((m) => [m.xi, m.xj]);
  const ys = members.flatMap((m) => [m.yi, m.yj]);
  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const scale = Math.min((c.width - 90) / Math.max(0.01, Math.max(...xs) - minX), (c.height - 80) / Math.max(0.01, Math.max(...ys) - minY));
  const pt = (x, y) => [45 + (x - minX) * scale, c.height - 40 - (y - minY) * scale];
  ctx.font = "12px system-ui";
  for (const m of members) {
    const a = pt(m.xi, m.yi);
    const b = pt(m.xj, m.yj);
    ctx.strokeStyle = m.role === "brace" ? "#15938b" : "#153e62";
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(...a);
    ctx.lineTo(...b);
    ctx.stroke();
    ctx.fillStyle = "#243d51";
    ctx.fillText(m.name, (a[0] + b[0]) / 2 + 5, (a[1] + b[1]) / 2 - 6);
  }
}

function applyResultTab(view) {
  activeView = view;
  updateCodeBadge();
  document.querySelectorAll("#view-tabs button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  document.querySelectorAll(".results [data-group]").forEach((el) => {
    const visible = (view === "all" && el.dataset.group !== "workbench") || el.dataset.group === view;
    el.classList.toggle("is-tab-hidden", !visible);
  });
}

document.querySelectorAll("#view-tabs button").forEach((btn) => {
  btn.addEventListener("click", () => applyResultTab(btn.dataset.view));
});

function render(r) {
  last = r;
  lastRevision = revision;
  updateCodeBadge();
  $("status").textContent = r.status + (r.checks_complete === false ? " — incomplete checks" : "");
  $("notice").textContent = [...r.warnings, "Preliminary calculation — review all unqualified checks before design use."].join(" | ");
  const res = r.analysis.result;
  const st = res.elastic_stability;
  const factor = st.alpha_cr == null
    ? st.stiffness_status === "NEGATIVE" ? "FAIL: negative stiffness"
      : st.stiffness_status === "NOT_VERIFIED" ? "Stiffness not verified"
      : st.modal_status === "COMPLETE" ? "No positive mode"
      : st.modal_status === "NOT_VERIFIED" ? "Modes not verified" : "Modes not complete"
    : st.coverage_complete === false ? `${st.alpha_cr.toFixed(3)} (evaluated combinations only)` : st.alpha_cr;
  const metrics = [
    ["Steel UR", Math.max(...r.steel.map((x) => x["Gov. UR"]))],
    ["Weld UR", r.weld["Weld UR"]],
    r.code_basis === "EUROCODE_EN1993_EN1992"
      ? ["EC plate compression UR (only)", r.baseplate.compression_screen?.ur ?? "Not assessed"]
      : ["Anchor UR", r.baseplate["Gov. UR"] ?? "N/A"],
    ["Deflection mm", res.max_defl_mm],
    ["Max SLS rotation (rad)", res.max_sls_rotation_rad],
    ["Elastic critical factor", factor],
    ["Weight kg", r.weight_kg],
    ["Soil kPa", r.footing?.["Worst SLS bearing (kPa)"] ?? r.footing?.["q_max (kPa)"] ?? "N/A"],
  ];
  $("metrics").replaceChildren(
    ...metrics.map(([k, v]) => {
      const d = document.createElement("div");
      d.className = "metric";
      d.append(text("small", k), text("strong", typeof v === "number" ? v.toFixed(3) : v));
      return d;
    })
  );

  const sectionOptions = getAllSectionRows();
  const svgView = renderStructureSvgModeller({
    scene: res.svg_scene,
    diagrams: res.diagrams,
    modelState: lastModel || tryModelSnapshot(),
    sectionOptions,
    autoSolve: svgAutoSolve,
    engineReady,
    isStale: false,
    selectedTarget: svgSelectedTarget,
    onAction: handleSvgAction,
  });
  if (svgView) {
    $("svg-stage").replaceChildren(svgView);
    $("diagram").style.display = "none";
  } else {
    $("svg-stage").replaceChildren();
    $("diagram").style.display = "";
    drawFallbackCanvas(res.geom_members);
  }

  const peak = res.deflection_peak;
  if (peak) {
    $("notice").textContent += ` | Peak: ${peak.member ?? peak.node ?? "node"} ${peak.station_m == null ? "" : peak.station_m.toFixed(3) + " m"}, ${peak.combo}; limit ${res.defl_limit_mm.toFixed(3)} mm`;
  }
  const reactions = Object.entries(res.reactions).flatMap(([Node, p]) =>
    Object.entries(p.ULS_combos).map(([Combo, v]) => ({ Node, Combo, ...v }))
  );
  $("tables").replaceChildren(
    table("Member resistance", r.steel, ["Member", "Section", "Gov. Combo", "Gov. UR", "Status", "Review warnings"]),
    table("Signed ULS support reactions", reactions, ["Node", "Combo", "Fx_kn", "Fy_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm"])
  );
  const plate = plateView(r.baseplate["2D flexible plate contact screen"]);
  if (plate) $("tables").append(plate);
  if (r.legacy_reference?.checks) {
    $("tables").append(table("Historical workbook reference (not BS design)", r.legacy_reference.checks, ["quantity", "cell", "value", "limit", "status"]));
  }
  $("detail").textContent = pretty({
    code_basis: r.code_basis,
    weld: r.weld,
    baseplate: r.baseplate,
    footing: r.footing,
    settings: res.analysis_settings,
    deflection_peak: res.deflection_peak,
    design_sha256: r.design_sha256,
    catalogue_sha256: r.catalogue_sha256,
    materials_sha256: r.materials_sha256,
    anchors_sha256: r.anchors_sha256,
    incomplete_checks: r.incomplete_checks,
    elastic_stability: res.elastic_stability,
    coupled_member_ltb: res.coupled_member_ltb,
    legacy_reference: r.legacy_reference,
  });
  $("export").disabled = false;
  $("report").disabled = !r.report_html;
  applyResultTab(activeView);
}

function download(name, content, type = "application/json") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function err(e) {
  $("status").textContent = "ERROR";
  $("notice").textContent = String(e.message ?? e);
}

function applyLoadedModel(m) {
  for (const [k, v] of Object.entries({ ...m.input, tag: m.tag })) {
    const el = form.elements[k];
    if (el) {
      if (el.type === "checkbox") el.checked = v;
      else el.value = v;
    }
  }
  $("settings").value = pretty(m.input.analysis);
  $("pipes").value = m.input.pipe_loads ? pretty(m.input.pipe_loads) : "";
  $("design").value = pretty(m.design);
  syncDesign();
  invalidate();
}

async function renderSavedProjectsList() {
  const listEl = $("saved-list");
  if (!listEl) return;
  const items = await listProjectsLocal();
  if (!items.length) {
    listEl.replaceChildren(text("p", "No locally saved models yet."));
    return;
  }
  listEl.replaceChildren(
    ...items.map((item) => {
      const row = document.createElement("div");
      row.className = "saved-row";
      row.append(text("span", `${item.tag} · ${item.support_type} · ${item.code_basis}`));
      const btns = document.createElement("div");
      const loadBtn = document.createElement("button");
      loadBtn.type = "button";
      loadBtn.className = "secondary";
      loadBtn.textContent = "Load";
      loadBtn.onclick = () => applyLoadedModel(item.model);
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "danger";
      delBtn.textContent = "Delete";
      delBtn.onclick = async () => {
        await deleteProjectLocal(item.tag);
        renderSavedProjectsList();
      };
      btns.append(loadBtn, delBtn);
      row.append(btns);
      return row;
    })
  );
}

function renderCustomSectionsList() {
  const listEl = $("custom-sec-list");
  if (!listEl) return;
  if (!customSectionsCache.length) {
    listEl.replaceChildren(text("p", "No custom unverified sections stored."));
    return;
  }
  listEl.replaceChildren(
    ...customSectionsCache.map((cs) => {
      const row = document.createElement("div");
      row.className = "saved-row";
      row.append(text("span", `${cs.name} (${cs.section_type}) · A=${(cs.A * 1e4).toFixed(1)} cm² [UNVERIFIED]`));
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "danger";
      delBtn.textContent = "Remove";
      delBtn.onclick = async () => {
        await deleteCustomSectionLocal(cs.name);
        customSectionsCache = await listCustomSectionsLocal();
        populateSectionSelects();
        renderCustomSectionsList();
        invalidate();
      };
      row.append(delBtn);
      return row;
    })
  );
}

$("run").onclick = async () => {
  try {
    const m = model();
    const rev = revision;
    $("status").textContent = "Calculating…";
    await start();
    const r = await call("design", { payload: m });
    if (rev !== revision) return;
    lastModel = m;
    render(r);
  } catch (e) {
    if (e.message !== "Cancelled by user") err(e);
  }
};

$("cancel").onclick = () => cancelActive("Cancelled by user");

$("save").onclick = () => {
  try {
    download("steel-model.json", pretty(model()));
  } catch (e) {
    err(e);
  }
};

$("save-local").onclick = async () => {
  try {
    const m = model();
    await saveProjectLocal(m.tag, m, { status: $("status").textContent });
    await renderSavedProjectsList();
  } catch (e) {
    err(e);
  }
};

$("add-custom-sec").onclick = async () => {
  try {
    await saveCustomSectionLocal({
      name: $("cs-name").value,
      shape: $("cs-shape").value,
      D_mm: $("cs-D").value,
      B_mm: $("cs-B").value,
      t_mm: $("cs-t").value,
      T_mm: $("cs-T").value,
      area_cm2: $("cs-A").value,
      Ixx_cm4: $("cs-Ixx").value,
      Iyy_cm4: $("cs-Iyy").value,
      Zxx_cm3: $("cs-Zxx").value,
      Zyy_cm3: $("cs-Zyy").value,
      Sxx_cm3: $("cs-Sxx").value,
      Syy_cm3: $("cs-Syy").value,
      rx_cm: $("cs-rx").value,
      ry_cm: $("cs-ry").value,
      J_cm4: $("cs-J").value,
      mass_kg_m: $("cs-mass").value,
    });
    customSectionsCache = await listCustomSectionsLocal();
    populateSectionSelects();
    renderCustomSectionsList();
    invalidate();
  } catch (e) {
    err(e);
  }
};

$("add-ecc-sample").onclick = () => {
  $("pipes").value = pretty([
    {
      label: "P1",
      offset_ratio: 0.25,
      fy_vertical_kn: 18,
      fz_friction_kn: 5.4,
      fx_lateral_kn: 3.0,
      fy_hydrotest_kn: 24,
      fx_seismic_kn: 2.0,
      eccentricity_y_m: 0.15,
      eccentricity_z_m: 0.08,
    },
    {
      label: "P2",
      offset_ratio: 0.75,
      fy_vertical_kn: 14,
      fz_friction_kn: 4.2,
      fx_lateral_kn: -2.0,
      fy_hydrotest_kn: 19,
      fx_seismic_kn: 1.5,
      eccentricity_y_m: 0.15,
      eccentricity_z_m: 0.0,
    },
  ]);
  invalidate();
};

$("open").onchange = async () => {
  try {
    const m = JSON.parse(await $("open").files[0].text());
    applyLoadedModel(m);
  } catch (e) {
    err(e);
  }
};

$("export").onclick = () =>
  download(
    lastRevision === revision ? "steel-results.json" : "steel-results-previous.json",
    pretty({ model: lastModel, result: last, is_previous: lastRevision !== revision })
  );

$("report").onclick = () =>
  download(
    lastRevision === revision ? "steel-calculation.html" : "steel-calculation-previous.html",
    last.report_html,
    "text/html"
  );

$("optimize").onclick = async () => {
  try {
    const m = model();
    const rev = revision;
    $("status").textContent = "Searching actual model combinations…";
    await start();
    const r = await call("design", { payload: { ...m, command: "optimize", optimize: JSON.parse($("opt").value) } });
    if (rev !== revision) return;
    recommendation = r;
    $("detail").textContent = pretty(r);
    $("apply").disabled = !r.found;
    $("status").textContent = r.found ? "Recommendation — REVIEW" : r.status === "NOT_EVALUATED" ? r.message : "No feasible screening result";
  } catch (e) {
    err(e);
  }
};

$("apply").onclick = () => {
  if (!recommendation?.found) return;
  form.elements.post_section.value = recommendation.post_section;
  form.elements.beam_section.value = recommendation.beam_section;
  invalidate();
};

$("batch").onclick = async () => {
  try {
    const f = $("batchfile").files[0];
    const raw = await f.text();
    const payload = f.name.toLowerCase().endsWith(".csv")
      ? { command: "batch", csv: raw, template: model() }
      : { command: "batch", projects: JSON.parse(raw) };
    await start();
    $("status").textContent = "Batch running…";
    const rows = await call("design", { payload });
    $("tables").replaceChildren(
      table("Batch", rows, ["tag", "status", "steel_ur", "weld_ur", "baseplate_ur", "deflection_mm", "stability_status", "message"])
    );
    $("status").textContent = "Batch complete";
    $("detail").textContent = pretty(rows);
  } catch (e) {
    err(e);
  }
};

registerServiceWorker();
catalog().catch(err);

workbenchStore = attachWorkbenchPanel($("workbench-panel"),{getTemplate:model,start,call,cancel:cancelActive,getSections:getAllSectionRows}).getStore();
workbenchStore.subscribe(updateCodeBadge);
