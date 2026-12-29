import {codeBasisDisplay} from "./design-fields.mjs";
import {deflectionReceipt} from "./engineering-status.mjs";
import { attachWorkbenchPanel } from "./workbench-panel.mjs";
import { copyCaseSections, caseSectionRows, caseSectionPayload } from "./case-catalog.mjs";
import { memoizeCatalogueSources } from "./workbench-selection-cache.mjs";
import { plateView } from "./plate-view.mjs";
import { attachDesignFields } from "./design-fields.mjs";
import { readCataloguePart } from "./db-catalog.mjs";
import {readPublishedSupplement,readPublishedSupplementR02,readUSReference,usReferenceName,reservedPublishedName,publishedBindings,validateSavedBindings} from "./published-supplement.mjs";
import { buildPreviewSceneFromState, renderStructureSvgModeller } from "./svg-structure.mjs";
import {
  saveProjectLocal,
  listProjectsLocal,
  deleteProjectLocal,
  saveCustomSectionLocal,
  saveAuthoredSectionLocal,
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
let publishedSectionRows = [];
let pilotSectionRows = [];
let europeanSectionRows = [];
let usReferenceRows = [];
let casePublishedBindings = null;
let customSectionsCache = [];
let caseCustomSections = [];
let activeView = "svg";
let activeMode = "single";
let workbenchStore;
let workbenchPanel;
let engineReady = false;
let swReady=Promise.resolve(false),engineEpoch=0;
let svgAutoSolve = true;
let svgSelectedTarget = null;
let svgWeldDraft = null;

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
  const badge=$("code-badge");
  try {
    const basis=activeMode==="workbench"?workbenchStore?.getModel().code_basis:JSON.parse($("design").value).code_basis||"BS5950_BS8110_LEGACY";
    badge.dataset.codeBasis=basis??"";
    badge.textContent=codeBasisDisplay(basis,activeMode);
    badge.title=activeMode==="workbench"?"Active workbench profile; scope and validation depend on individual clause receipts.":"Single Support uses legacy BS or scoped Eurocode checks. US preview is in 3D Workbench.";
  } catch { /* Ignore while JSON is mid-edit. */ }
}

async function registerServiceWorker() {
  const swEl=$("sw-status");
  if(!("serviceWorker" in navigator)){if(swEl)swEl.textContent="Offline cache: unavailable";return false;}
  try {
    await navigator.serviceWorker.register(new URL("sw.js",import.meta.url));
    if(!navigator.serviceWorker.controller){
      if(swEl)swEl.textContent="Offline cache: preparing…";
      await new Promise(resolve=>{
        let timer;
        const done=()=>{clearTimeout(timer);navigator.serviceWorker.removeEventListener("controllerchange",done);resolve();};
        timer=setTimeout(done,15000);
        navigator.serviceWorker.addEventListener("controllerchange",done);
        if(navigator.serviceWorker.controller)done();
      });
    }
    const controlled=!!navigator.serviceWorker.controller;
    if(swEl)swEl.textContent=controlled?"Offline cache: active (sw.js)":"Offline cache: still preparing";
    return controlled;
  }catch(_){if(swEl)swEl.textContent="Offline cache: skipped";return false;}
}

function model() {
  if (svgWeldDraft) throw Error("Apply or discard the pending SVG edit before using the model.");
  const data = Object.fromEntries(new FormData(form));
  const tag = data.tag;
  delete data.tag;
  for (const k of numberKeys) {
    if (data[k] === "" || !Number.isFinite(Number(data[k]))) throw Error("Invalid " + k);
    data[k] = Number(data[k]);
  }
  for (const k of boolKeys) data[k] = form.elements[k].checked;
  data.analysis = readObjectJSON($("settings").value, "Analysis settings");
  const rawPipes = $("pipes").value.trim();
  data.pipe_loads = rawPipes ? JSON.parse(rawPipes) : null;
  if (rawPipes && (!Array.isArray(data.pipe_loads) || !data.pipe_loads.length)) {
    throw Error("Explicit multi-pipe schedule is empty or malformed");
  }
  const designObj = readObjectJSON($("design").value, "Design settings");
  const payload = { command: "design", tag, input: data, design: designObj, report: true };
  const usedNames = new Set([data.post_section, data.beam_section, data.brace_section]);
  const published=publishedBindings([...usedNames],publishedSectionRows,casePublishedBindings);
  if(Object.keys(published).length)payload.published_section_bindings=published;
  const selectedCustom = caseSectionPayload([...europeanSectionRows,...customSectionsCache],caseCustomSections,usedNames);
  if (selectedCustom.length) payload.custom_sections = selectedCustom;
  return payload;
}

function readObjectJSON(raw, label) {
  const value = JSON.parse(raw);
  if (!value || typeof value !== "object" || Array.isArray(value)) throw Error(`${label} must be a JSON object.`);
  return value;
}

function tryModelSnapshot() {
  const inp = Object.fromEntries(new FormData(form));
  const tag = inp.tag || "PS-101";
  delete inp.tag;
  for (const k of numberKeys) {
    const num = Number(inp[k]);
    inp[k] = inp[k] !== "" && Number.isFinite(num) ? num : null;
  }
  for (const k of boolKeys) inp[k] = form.elements[k].checked;
  const preview_errors = [];
  for (const key of ["post_section", "beam_section", "brace_section"]) {
    if (!inp[key] && (key === "beam_section" || (key === "post_section" && inp.support_type !== "Cantilever") || (key === "brace_section" && inp.use_knee_brace))) {
      preview_errors.push(`Select a valid ${key.replace("_section", " section")}.`);
    }
  }
  try { inp.analysis = readObjectJSON($("settings").value, "Analysis settings"); }
  catch { inp.analysis = null; preview_errors.push("Analysis settings JSON is invalid."); }
  try {
    const rawPipes = $("pipes").value.trim();
    inp.pipe_loads = rawPipes ? JSON.parse(rawPipes) : null;
    if (rawPipes && (!Array.isArray(inp.pipe_loads) || !inp.pipe_loads.length)) throw Error("Explicit pipe schedule must be a nonempty array.");
  }
  catch { inp.pipe_loads = { invalidJSON: true }; preview_errors.push("Pipe schedule JSON is invalid."); }
  let designObj = null;
  try { designObj = readObjectJSON($("design").value, "Design settings"); }
  catch { preview_errors.push("Design settings JSON is invalid."); }
  return { tag, input: inp, design: designObj, preview_errors };
}

const EMPTY_US_REFERENCE_ROWS=[];
let usEligibilityModel=null,usEligible=false;
function selectedUSReferenceRows(){
  const current=workbenchPanel?.getStore()?.getModel();
  if(current!==usEligibilityModel){
    usEligibilityModel=current;
    usEligible=!!(current?.code_basis==="AISC360_ASCE7_ACI318"||current?.members?.some(x=>usReferenceName(x.section))||current?.sleepers?.some(x=>usReferenceName(x.section)));
  }
  return usEligible?usReferenceRows:EMPTY_US_REFERENCE_ROWS;
}
const globalCatalogueRows=memoizeCatalogueSources((base,published,pilot,us,european,custom)=>
  caseSectionRows([...base,...published,...pilot,...us],[...european,...custom.filter(c=>!reservedPublishedName(c.name))],[]));
function getGlobalSectionRows() {
  return globalCatalogueRows(baseCatalogRows,publishedSectionRows,pilotSectionRows,selectedUSReferenceRows(),europeanSectionRows,customSectionsCache);
}
function getAllSectionRows() {
  return caseSectionRows([...baseCatalogRows,...publishedSectionRows],
    [...europeanSectionRows,...customSectionsCache.filter(c=>!reservedPublishedName(c.name))],caseCustomSections);
}

function refreshSvgModeller() {
  const sectionOptions = getAllSectionRows();
  const sectionMap = new Map(sectionOptions.map((r) => [r.name, r]));
  const snap = tryModelSnapshot();
  const hasSolvedMatch = last && lastRevision === revision && last.analysis?.result?.svg_scene;
  const scene = hasSolvedMatch ? last.analysis.result.svg_scene : buildPreviewSceneFromState(snap, sectionMap);
  const diagrams = hasSolvedMatch ? last.analysis.result.diagrams : null;
  const svgView = renderStructureSvgModeller({
    scene,
    diagrams,
    modelState: snap,
    sectionOptions,
    autoSolve: svgAutoSolve,
    engineReady,
    isStale: Boolean(last && lastRevision !== revision),
    selectedTarget: svgSelectedTarget,
    pendingWeld: svgWeldDraft,
    onAction: handleSvgAction,
  });
  if (svgView) {
    $("svg-stage").replaceChildren(svgView);
    $("diagram").style.display = "none";
  }
}

function handleSvgAction(action) {
  if (!action) return;
  if (action.kind === "set_weld_draft") {
    svgWeldDraft = action.draft ? structuredClone(action.draft) : null;
    return;
  }
  if (svgWeldDraft) {
    $("status").textContent = "Apply or discard the pending SVG edit first.";
    return;
  }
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
  try {
    settingsObj = readObjectJSON($("settings").value, "Analysis settings");
    designObj = readObjectJSON($("design").value, "Design settings");
    // A graphical edit must not replace a malformed schedule with synthesized loads.
    if ($("pipes").value.trim()) {
      const schedule = JSON.parse($("pipes").value);
      if (!Array.isArray(schedule) || !schedule.length) throw Error("Explicit pipe schedule is empty or malformed.");
    }
  } catch (e) {
    err(Error(`Correct invalid model JSON before graphical editing: ${e.message}`));
    return;
  }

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
    $("single-review-summary").textContent = "STALE — previous calculation only; rerun to review the edited model.";
    $("single-review-summary").dataset.reviewStatus = "STALE";
    $("notice").textContent =
      "Previous calculation shown — not for current edited model. Saved design SHA256: " +
      (last.design_sha256 ?? "unavailable");
    $("export").textContent = "Export previous results JSON";
    $("report").textContent = "Download previous HTML report";
  }
  renderCaseCatalogue();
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
  revision++;engineEpoch++;
  engineReady = false;
  worker?.terminate();
  worker = undefined;
  for (const p of pending.values()) p.reject(Error(reason));
  pending.clear();
  ready = undefined;
  $("engine").textContent = "Engine stopped";
  $("status").textContent = "Cancelled";
}

function start() {
  if (ready) return ready;
  const epoch=++engineEpoch;
  const attempt=(async()=>{
    // Register/claim once before immutable worker requests. The bounded SW
    // wait still permits ordinary online use in browsers without control.
    await swReady;
    if(epoch!==engineEpoch)throw Error("Cancelled by user");
    const response=await fetch(new URL("runtime-config.json",import.meta.url),{cache:"no-cache"});
    if(!response.ok)throw Error(`Solver configuration unavailable (HTTP ${response.status}).`);
    const config=await response.json();
    if(epoch!==engineEpoch)throw Error("Cancelled by user");
    if(config.bundleURL!==null&&(typeof config.bundleURL!=="string"||!config.bundleURL))throw Error("Solver configuration lacks an explicit bundle selection.");
    worker=new Worker(new URL("analysis-worker.mjs",import.meta.url),{type:"module"});
    worker.onmessage=({data})=>{
      if(epoch!==engineEpoch)return;
      const p=pending.get(data.id);if(!p)return;
      if(data.kind==="progress"){p.onProgress?.(data.phase);return;}
      pending.delete(data.id);data.kind==="error"?p.reject(Error(data.message)):p.resolve(data.answer??data);
    };
    worker.onerror=e=>{
      if(epoch!==engineEpoch)return;
      for(const p of pending.values())p.reject(Error(e.message));pending.clear();ready=undefined;
    };
    $("engine").textContent="Loading real PyNite…";
    const url=x=>new URL(x,import.meta.url).href;
    await call("init",{pyodideModule:url(config.pyodideModule),indexURL:url(config.indexURL),sourceBaseURL:url(config.sourceBaseURL),bundleURL:config.bundleURL?url(config.bundleURL):null,wheelURLs:config.wheelURLs.map(url),rustSolver:config.rustSolver??null});
    if(epoch!==engineEpoch)throw Error("Cancelled by user");
    engineReady=true;$("engine").textContent="PyNite ready";refreshSvgModeller();
  })();
  ready=attempt.catch(e=>{if(epoch===engineEpoch){engineReady=false;ready=undefined;}throw e;});
  return ready;
}

const initialSectionNames = {
  post_section: "UC 152x152x30",
  beam_section: "UB 203x133x25",
  brace_section: "EA 75x75x8",
};
const catalogueStatus = { sections: "loading", published: "loading", european: "loading", pilot: "loading", usReference: "loading", materials: "loading", anchors: "loading" };
const catalogueNote = text("p", "Loading same-origin catalogues…");
catalogueNote.className = "hint";
catalogueNote.id = "catalogue-status";
catalogueNote.setAttribute("role", "status");
form.before(catalogueNote);
const caseCatalogueNote = text("div", "");
caseCatalogueNote.id="case-catalogue-status";caseCatalogueNote.className="hint";form.before(caseCatalogueNote);

function setSectionValue(select, value) {
  if (value != null && value !== "" && !Array.from(select.options).some(o => o.value === String(value))) {
    const option = new Option(`${value} — retained model value (not resolved in catalogue)`, value);
    option.dataset.retained = "true";
    select.add(option);
  }
  select.value = value ?? "";
}

function populateSectionSelects() {
  const allRows = new Map(getAllSectionRows().map(r => [r.name, r]));
  for (const [key, preferred] of Object.entries(initialSectionNames)) {
    const select = form.elements[key];
    if (!select) continue;
    const old = select.dataset.initialized ? select.value : preferred;
    select.replaceChildren(new Option("Select section", ""), ...Array.from(allRows.values(),
      r => new Option(r.name.startsWith("STAAD European ") ? `${r.name} [EC3 reference]` : r.published_supplement ? `${r.nominal_designation} · ${r.source} [Published R01]` : r.case_custom ? `${r.name} [CASE CUSTOM · UNVERIFIED]` : r.custom ? `${r.name} [UNVERIFIED]` : r.name, r.name)));
    select.dataset.initialized = "true";
    setSectionValue(select, old);
  }
  renderCaseCatalogue();
  workbenchPanel?.refreshSectionCatalogue();
}
function renderCaseCatalogue() {
  caseCatalogueNote.replaceChildren();
  const current = new Set(getGlobalSectionRows().map(c=>c.name));
  const selected=new Set(Object.keys(initialSectionNames).map(k=>form.elements[k]?.value));
  for(const r of publishedSectionRows.filter(r=>selected.has(r.name))){caseCatalogueNote.append(text("div",`${r.nominal_designation} · ${r.source_line} · ${r.grade_scope}. Published section properties, not project design approval.`));}
  for(const record of caseCustomSections){
    const row=text("div",`${record.name} · case-embedded section (USER_SUPPLIED_UNVERIFIED). Current local/catalogue properties do not replace it.`);
    if(current.has(record.name)){
      const use=text("button","Use current catalogue record instead");use.type="button";use.className="secondary";
      use.onclick=()=>{if(svgWeldDraft){err(Error("Apply or discard the pending SVG edit first."));return;}caseCustomSections=caseCustomSections.filter(c=>c.name!==record.name);populateSectionSelects();invalidate();};row.append(" ",use);
    }
    caseCatalogueNote.append(row);
  }
}

async function readEuropeanSections() {
  const resp = await fetch(new URL("../data/staad_european_authoring.json",import.meta.url));
  if (!resp.ok) throw Error(`European section catalogue HTTP ${resp.status}`);
  const {sections} = await resp.json();
  if (!Array.isArray(sections) || sections.some(r => !r.name?.startsWith("STAAD European ") || !r.source_line)) {
    throw Error("Malformed European section references");
  }
  return sections;
}

function loadCatalogueAndStorage() {
  populateSectionSelects();
  refreshSvgModeller();
  const load = async (part, apply, describe) => {
    try {
      const data = part==="published" ? await readPublishedSupplement(baseCatalogRows) : part==="pilot" ? await readPublishedSupplementR02([...baseCatalogRows,...publishedSectionRows]) : part==="usReference" ? await readUSReference([...baseCatalogRows,...publishedSectionRows,...pilotSectionRows]) : part==="european" ? await readEuropeanSections() : await readCataloguePart(part);
      apply(data);
      catalogueStatus[part] = describe(data);
    } catch (e) {
      catalogueStatus[part] = `unavailable (${e.message || e}); existing inputs retained`;
      if(part==="sections") catalogueStatus.published="unavailable until locked catalogue is validated";
    }
    catalogueNote.textContent = Object.entries(catalogueStatus).map(([k,v]) => `${k}: ${v}`).join(" · ");
    if(part==="sections"||part==="published"||part==="pilot"||part==="usReference")workbenchPanel?.refreshSectionCatalogue();
  };
  void load("sections", data => {
    baseCatalogRows = data;
    populateSectionSelects();
    refreshSvgModeller();
    void load("published", rows=>{publishedSectionRows=rows;populateSectionSelects();refreshSvgModeller();}, rows=>`${rows.length} separately selectable published sections, opt-in by selection; grade unchanged`).then(()=>load("pilot",rows=>{pilotSectionRows=rows;},rows=>`${rows.length} Workbench R02 sections, including two elastic references; grade unchanged`)).then(()=>load("usReference",rows=>{usReferenceRows=rows;},rows=>`${rows.length} US manufacturer W-shape elastic references; not AISC catalogue or capacity`));
  }, data => `${data.length} from locked CSV`);
  void load("european", rows => {europeanSectionRows=rows;populateSectionSelects();refreshSvgModeller();},
    rows => `${rows.length} EC3 geometry references`);
  void load("materials", materials => syncDesign.setCatalogue({materials}), () => "reference loaded");
  void load("anchors", anchors => syncDesign.setCatalogue({anchors}), () => "reference loaded");
  void listCustomSectionsLocal().then(rows => {
    customSectionsCache = rows;
    populateSectionSelects();
    renderCustomSectionsList();
    refreshSvgModeller();
  }).catch(e => sectionStorageState(`Section-list read failed: ${e.message || e}`,true));
  void renderSavedProjectsList().catch(e=>projectStorageState(`Saved-list read failed: ${e.message || e}`,true));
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
  if (!['svg','all','tables','json'].includes(view)) return;
  activeView = view;
  updateCodeBadge();
  document.querySelectorAll("#view-tabs button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  document.querySelectorAll(".results [data-group]").forEach((el) => {
    const visible = view === "all" || el.dataset.group === view;
    el.classList.toggle("is-tab-hidden", !visible);
  });
}

function selectWorkspace(mode) {
  if (!['single','workbench'].includes(mode)) return;
  activeMode = mode;
  const workbench = mode === "workbench";
  $("workspace").classList.toggle("mode-single", !workbench);
  $("workspace").classList.toggle("mode-workbench", workbench);
  $("single-inspector").classList.toggle("is-tab-hidden", workbench);
  $("single-results").classList.toggle("is-tab-hidden", workbench);
  $("workbench-panel").classList.toggle("is-tab-hidden", !workbench);
  document.querySelectorAll("[data-mode]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
  $("workspace-note").textContent = workbench ? "3D Frame / 2D Arrays · independent model" : "Single Support · independent model";
  updateCodeBadge();
  if (!workbench) refreshSvgModeller();
}

document.querySelectorAll("#view-tabs button").forEach((btn) => {
  btn.addEventListener("click", () => applyResultTab(btn.dataset.view));
});
document.querySelectorAll("[data-mode]").forEach(btn => btn.addEventListener("click", () => selectWorkspace(btn.dataset.mode)));

// Display the actual returned quantities and status, never a synthetic UR or
// inferred design approval. Large mesh/nodal arrays remain in the raw receipt.
function domainChecks(title, value, absent = "Not reported / not evaluated") {
  const section = document.createElement("details");
  section.className = "domain-checks";
  const status = value?.Status ?? value?.status ?? value?.["Overall Status"] ?? value?.["Design Status"];
  const summary = text("summary", `${title}: ${status ?? (value == null ? absent : "reported quantities; inspect checks")}`);
  section.append(summary);
  if (value == null) { section.append(text("p", absent)); return section; }
  const rows=[]; let omitted=false;
  const visit=(v,path,depth)=>{
    if (rows.length >= 180 || depth>7) { omitted=true; return; }
    if (v === null || typeof v !== "object") {
      rows.push({Quantity:path || "Value",Value:v === null ? "Not reported" : String(v)}); return;
    }
    if (Array.isArray(v)) {
      if (v.length <= 12 && v.every(x=>x===null||typeof x!=="object")) rows.push({Quantity:path,Value:v.map(x=>x===null?"Not reported":String(x)).join(" · ")||"None"});
      else { rows.push({Quantity:path,Value:`${v.length} entries — see full audit JSON`}); omitted=true; }
      return;
    }
    for(const [k,x] of Object.entries(v)) {
      if (["fields","nodes_xy_m","gauss_xy_m","elements","diagrams"].includes(k)) { omitted=true; continue; }
      visit(x,path?`${path} / ${k}`:k,depth+1);
      if(rows.length>=180) {omitted=true;break;}
    }
  };
  visit(value,"",0);
  if(rows.length) section.append(table("Returned check values",rows,["Quantity","Value"]));
  if(omitted) section.append(text("p","Some detailed result records or mesh fields are retained in the audit JSON / full result download. No omitted check is counted as passing."));
  return section;
}

function render(r) {
  last = r;
  lastRevision = revision;
  updateCodeBadge();
  $("status").textContent = r.status + (r.checks_complete === false ? " — incomplete checks" : "");
  $("notice").textContent = [...r.warnings, "Preliminary calculation — review all unqualified checks before design use."].join(" | ");
  const res = r.analysis.result;
  const review=$("single-review-summary");
  const ds=deflectionReceipt(res).status;
  const fmt=v=>Number.isFinite(v)?v.toFixed(3):"Not reported";
  review.dataset.reviewStatus=ds;
  review.textContent="Current calculation"+(r.analysis.solver?.backend==="rust"?" · SteelSections Rust":"")+" · overall "+r.status+" · deflection "+ds+" — "+fmt(res.max_defl_mm)+" mm / "+fmt(res.defl_limit_mm)+" mm limit"+(res.deflection_peak?.combo?" · "+res.deflection_peak.combo:"")+". Review component coverage separately.";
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
    ["Deflection mm", fmt(res.max_defl_mm)+" / "+fmt(res.defl_limit_mm)+" · "+ds],
    ["Max SLS rotation (rad)", res.max_sls_rotation_rad],
    ["Elastic critical factor", factor],
    ["Weight kg", r.weight_kg],
    ["Soil kPa", r.footing?.["Worst SLS bearing (kPa)"] ?? r.footing?.["q_max (kPa)"] ?? "N/A"],
  ];
  $("metrics").replaceChildren(
    ...metrics.map(([k, v]) => {
      const d = document.createElement("div");
      d.className = "metric";
      if(k==="Deflection mm"){d.dataset.reviewStatus=ds;d.title="Reported maximum / allowable deflection · "+ds;}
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
    pendingWeld: svgWeldDraft,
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
    ["ULS","SLS"].flatMap(Group=>Object.entries(p[Group+"_combos"]||{}).map(([Combo,v])=>({
      Node,Group,Combo,"Origin XYZ (m)":(res.node_coords?.[Node]||[]).length===3?res.node_coords[Node].map(n=>Number(n.toPrecision(8))).join(", "):"Not reported",...v
    })))
  );
  $("tables").replaceChildren(
    table("Member resistance", r.steel, ["Member", "Section", "Gov. Combo", "Gov. UR", "Status", "Review warnings"]),
    table("Signed named support-on-structure reactions (global; moments at node origin)", reactions, ["Node", "Group", "Combo", "Origin XYZ (m)", "Fx_kn", "Fy_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm"]),
    domainChecks("Weld resistance",r.weld),
    domainChecks(r.code_basis === "EUROCODE_EN1993_EN1992" ? "EC baseplate compression component only" : "Baseplate and anchors",r.baseplate),
    domainChecks("Foundation",r.footing,"Not applicable or not evaluated — inspect scope"),
    domainChecks("Elastic stability",res.elastic_stability)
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
  $("export").textContent = "Export results JSON";
  $("report").textContent = "Download HTML report";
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
  if (svgWeldDraft) {
    err(Error("Apply or discard the pending SVG edit before opening another model."));
    return false;
  }
  let embedded;
  try {
    if (!m || typeof m.input!=="object" || !m.input || !m.design || typeof m.design!=="object") throw Error("Expected a Single Support model with input and design.");
    embedded=copyCaseSections(m.custom_sections);
    validateSavedBindings([m.input.post_section,m.input.beam_section,m.input.brace_section],m.published_section_bindings);
  } catch(e) { err(e); return false; }
  caseCustomSections=embedded;
  casePublishedBindings=m.published_section_bindings??null;
  populateSectionSelects();
  for (const [k, v] of Object.entries({ ...m.input, tag: m.tag })) {
    const el = form.elements[k];
    if (el) {
      if (el.type === "checkbox") el.checked = v;
      else if (Object.hasOwn(initialSectionNames,k)) setSectionValue(el,v);
      else el.value = v;
    }
  }
  $("settings").value = pretty(m.input.analysis);
  $("pipes").value = m.input.pipe_loads ? pretty(m.input.pipe_loads) : "";
  $("design").value = pretty(m.design);
  syncDesign();
  invalidate();
  return true;
}

function projectStorageState(message, offerExport=false) {
  $("project-storage-status").textContent=message;
  $("export-local-recovery").hidden=!offerExport;
}
function sectionStorageState(message, offerExport=false) {
  $("section-storage-status").textContent=message;
  $("export-custom-sec").hidden=!offerExport;
}
function storageNotice(rows) {
  return rows.storage_scope === "temporary"
    ? "IndexedDB unavailable. Temporary entries disappear when this tab is closed; previously saved entries may be inaccessible."
    : "";
}

async function renderSavedProjectsList() {
  const listEl = $("saved-list");
  if (!listEl) return;
  const items = await listProjectsLocal();
  const notice=storageNotice(items);
  if (!items.length) {
    listEl.replaceChildren(text("p", notice||"No locally saved models yet."));
    return;
  }
  listEl.replaceChildren();
  if(notice) listEl.append(text("p",notice));
  listEl.append(...items.map((item) => {
      const row = document.createElement("div");
      row.className = "saved-row";
      const temporary=item.storage_scope==="temporary";
      row.append(text("span", `${item.tag} · ${item.support_type} · ${item.code_basis}${temporary?" · TEMPORARY / NOT SAVED":" · IndexedDB"}`));
      const btns = document.createElement("div");
      const loadBtn = document.createElement("button");
      loadBtn.type = "button";
      loadBtn.className = "secondary";
      loadBtn.textContent = "Load";
      loadBtn.onclick = () => { if (applyLoadedModel(item.model)) projectStorageState(temporary?`Loaded temporary model ${item.tag}; NOT saved to IndexedDB. Export JSON to keep it.`:`Loaded committed snapshot ${item.tag} from IndexedDB.`,temporary); };
      const exportBtn=document.createElement("button");
      exportBtn.type="button";exportBtn.className="secondary";exportBtn.textContent="Export JSON";
      exportBtn.onclick=()=>download("steel-model.json",pretty(item.model));
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "danger";
      delBtn.textContent = temporary?"Discard temporary":"Delete";
      delBtn.onclick = async () => {
        try { await deleteProjectLocal(item.tag); await renderSavedProjectsList(); }
        catch(e) { projectStorageState(`Delete failed: ${e.message || e}`,true); }
      };
      btns.append(loadBtn, exportBtn, delBtn);
      row.append(btns);
      return row;
    })
  );
}

function renderCustomSectionsList() {
  const listEl = $("custom-sec-list");
  if (!listEl) return;
  const notice=storageNotice(customSectionsCache);
  if (!customSectionsCache.length) {
    listEl.replaceChildren(text("p", notice||"No custom unverified sections stored."));
    return;
  }
  listEl.replaceChildren();
  if(notice) listEl.append(text("p",notice));
  listEl.append(...customSectionsCache.map((cs) => {
      const row = document.createElement("div");
      row.className = "saved-row";
      const temporary=cs.storage_scope==="temporary";
      row.append(text("span", `${cs.name} (${cs.section_type}) · A=${(cs.A * 1e4).toFixed(1)} cm² [UNVERIFIED]${temporary?" · TEMPORARY / NOT SAVED":" · IndexedDB"}`));
      const exportBtn=document.createElement("button");
      exportBtn.type="button";exportBtn.className="secondary";exportBtn.textContent="Export JSON";
      exportBtn.onclick=()=>download("custom-section.json",pretty(cs));
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "danger";
      delBtn.textContent = temporary?"Discard temporary":"Remove";
      delBtn.onclick = async () => {
        try {
          await deleteCustomSectionLocal(cs.name);
          customSectionsCache = await listCustomSectionsLocal();
          populateSectionSelects();
          renderCustomSectionsList();
          invalidate();
        } catch(e) { sectionStorageState(`Remove failed: ${e.message || e}`,true); }
      };
      row.append(exportBtn,delBtn);
      return row;
    })
  );
}

$("single-solver-backend").addEventListener("change", invalidate);
$("run").onclick = async () => {
  try {
    const m = model();
    const rev = revision;
    const solverBackend = $("single-solver-backend").value;
    $("status").textContent = "Calculating…";
    await start();
    const payload = solverBackend === "rust" ? {...m, solver_backend: "rust"} : m;
    const r = await call("design", { payload });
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

$("export-local-recovery").onclick = () => $("save").click();
$("save-local").onclick = async () => {
  const button=$("save-local");button.disabled=true;
  try {
    const m = model(); const token=revision;
    projectStorageState("Saving model; waiting for browser storage commit…");
    const record=await saveProjectLocal(m.tag, m, { status: $("status").textContent });
    const temporary=record.storage_scope!=="indexeddb";
    const changed=token!==revision?" Saved snapshot only; current edits are newer.":"";
    projectStorageState(temporary?`NOT saved to IndexedDB (${record.storage_reason}). Temporary model ${record.tag} for this tab only; export JSON to keep it.${changed}`:`Saved model ${record.tag} locally to IndexedDB (transaction committed).${changed}`,temporary);
    try { await renderSavedProjectsList(); }
    catch(e) { $("project-storage-status").textContent+=` Saved-list refresh failed: ${e.message || e}`; }
  } catch (e) {
    projectStorageState(`Local save failed; NOT saved to IndexedDB. Current editable model retained. Export JSON to keep it. ${e.message || e}`,true);
  } finally { button.disabled=false; }
};

function enteredCustomSection() {
  if ($("cs-input-mode").value==="pipe") {
    return {name:$("cs-name").value, input_mode:"pipe",
      outside_diameter_mm:$("cs-od").value, inside_diameter_mm:$("cs-id").value};
  }
  return {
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
      root_radius_mm: $("cs-root").value,
      root_radius_source: $("cs-root-source").value,
      shear_area_y_cm2: $("cs-ay").value,
      shear_area_z_cm2: $("cs-az").value,
    };
}

const sectionDialog = $("section-authoring-dialog");
function openSectionAuthoring() {
  $("section-authoring-workbench").append($("shared-section-authoring"));
  sectionDialog.showModal();
}
sectionDialog.onclose=()=>$("section-authoring-home").append($("shared-section-authoring"));
$("section-authoring-close").onclick=()=>sectionDialog.close();
function setSectionInputMode(mode) {
  $("cs-input-mode").value=mode;
  $("cs-pipe-fields").hidden=mode!=="pipe";
  $("cs-manual-fields").hidden=mode==="pipe";
}
$("cs-input-mode").onchange=()=>setSectionInputMode($("cs-input-mode").value);
$("export-custom-sec").onclick=()=>download("entered-custom-section.json",pretty(enteredCustomSection()));
$("open-custom-sec").onchange=async()=>{
  const file=$("open-custom-sec").files[0];if(!file)return;
  try {
    const raw=JSON.parse(await file.text());
    // Accept the exact entered-section JSON or canonical exported section.
    // Import populates the editable form only; Add is the explicit save.
    const val=(key,canonical,factor=1)=>raw[key]??(raw[canonical]==null?null:Number(raw[canonical])*factor);
    if (raw.input_mode==="pipe" || raw.outside_diameter_m!=null) {
      const od=val("outside_diameter_mm","outside_diameter_m",1e3);
      const id=val("inside_diameter_mm","inside_diameter_m",1e3);
      if (typeof raw.name!=="string" || od==null || id==null || ![od,id].every(v=>v!==""&&Number.isFinite(Number(v)))) {
        throw Error("Expected exported pipe OD and ID");
      }
      setSectionInputMode("pipe");
      $("cs-name").value=raw.name;
      $("cs-od").value=od;
      $("cs-id").value=id;
      sectionStorageState("Pipe dimensions loaded. Select Add custom section to save.",true);
      return;
    }
    const fields={"cs-name":raw.name,"cs-shape":raw.shape??raw.section_type,"cs-D":val("D_mm","D",1e3),"cs-B":val("B_mm","B",1e3),"cs-t":val("t_mm","t",1e3),"cs-T":val("T_mm","T",1e3),"cs-A":val("area_cm2","A",1e4),"cs-Ixx":val("Ixx_cm4","Ixx",1e8),"cs-Iyy":val("Iyy_cm4","Iyy",1e8),"cs-Zxx":val("Zxx_cm3","Zxx",1e6),"cs-Zyy":val("Zyy_cm3","Zyy",1e6),"cs-Sxx":val("Sxx_cm3","Sxx",1e6),"cs-Syy":val("Syy_cm3","Syy",1e6),"cs-rx":val("rx_cm","rxx",1e2),"cs-ry":val("ry_cm","ryy",1e2),"cs-J":val("J_cm4","J",1e8),"cs-mass":raw.mass_kg_m};
    if(typeof fields["cs-name"]!=="string"||![...$("cs-shape").options].some(o=>o.value===fields["cs-shape"])||Object.entries(fields).some(([k,v])=>!['cs-name','cs-shape'].includes(k)&&(v==null||!['string','number'].includes(typeof v)||!Number.isFinite(Number(v)))))throw Error("Expected complete exported custom section JSON");
    setSectionInputMode("manual");
    for(const [id,value] of Object.entries(fields)) $(id).value=value;
    $("cs-root").value=val("root_radius_mm","root_radius_m",1e3)??"";
    $("cs-root-source").value=raw.root_radius_source??"";
    $("cs-ay").value=val("shear_area_y_cm2","shear_area_y_m2",1e4)??"";
    $("cs-az").value=val("shear_area_z_cm2","shear_area_z_m2",1e4)??"";
    sectionStorageState("Section JSON loaded into editable form. Select Add custom section to save.",true);
  } catch(e) { sectionStorageState(`Section import failed: ${e.message || e}; existing inputs retained.`,true); }
  finally { $("open-custom-sec").value=""; }
};

$("add-custom-sec").onclick = async () => {
  const button=$("add-custom-sec");button.disabled=true;
  try {
    sectionStorageState("Saving section; waiting for browser storage commit…");
    const input=enteredCustomSection();
    let record;
    if (input.input_mode==="pipe") {
      if (input.outside_diameter_mm==="" || input.inside_diameter_mm==="") throw Error("Enter both pipe diameters.");
      await start();
      const section=await call("design",{payload:{command:"author_pipe_section",name:input.name,
        outside_diameter_m:Number(input.outside_diameter_mm)/1000,inside_diameter_m:Number(input.inside_diameter_mm)/1000}});
      record=await saveAuthoredSectionLocal(section);
    } else {
      record=await saveCustomSectionLocal(input);
    }
    const temporary=record.storage_scope!=="indexeddb";
    sectionStorageState(temporary?`NOT saved to IndexedDB (${record.storage_reason}). Temporary section ${record.name} for this tab only. Export section JSON to keep it.`:`Saved section ${record.name} locally to IndexedDB (transaction committed).`,temporary);
    try {
      customSectionsCache = await listCustomSectionsLocal();
      populateSectionSelects();
      renderCustomSectionsList();
      invalidate();
    } catch(e) { $("section-storage-status").textContent+=` Section-list refresh failed: ${e.message || e}`; }
  } catch(e) {
    sectionStorageState(`Local save failed; NOT saved to IndexedDB. Entered section values retained. Export section JSON to keep them. ${e.message || e}`,true);
  } finally {button.disabled=false;}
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
  const input = $("open");
  const file = input.files[0];
  if (!file) return;
  try {
    const m = JSON.parse(await file.text());
    applyLoadedModel(m);
  } catch (e) {
    err(e);
  } finally {
    // Selecting the same saved file again must reopen it, not silently retain edits.
    input.value = "";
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

swReady=registerServiceWorker();
loadCatalogueAndStorage();
start().catch(e => { $("engine").textContent = `Solver unavailable: ${e.message || e}`; });

workbenchPanel = attachWorkbenchPanel($("workbench-panel"),{getTemplate:model,start,call,cancel:cancelActive,getSections:getGlobalSectionRows,openSectionAuthoring,getReportSections:()=>[...baseCatalogRows,...publishedSectionRows,...pilotSectionRows,...europeanSectionRows,...selectedUSReferenceRows()],getSectionStatus:()=>`Existing: ${catalogueStatus.sections} · Published: ${catalogueStatus.published} · European: ${catalogueStatus.european} · Workbench R02: ${catalogueStatus.pilot}${selectedUSReferenceRows().length?" · US source geometry: "+catalogueStatus.usReference:""}`});
workbenchStore = workbenchPanel.getStore();
workbenchPanel.refreshSectionCatalogue();
workbenchStore.subscribe(updateCodeBadge);
selectWorkspace("single");
applyResultTab(activeView);
