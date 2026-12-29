import {reservedPublishedName} from "./published-supplement.mjs";
// Local browser persistence (IndexedDB) for template projects, workbench-v2 models, and USER_SUPPLIED_UNVERIFIED custom sections.
const DB_NAME = "steelsections-workbench-v2";
const DB_VERSION = 2;
const STORE_PROJECTS = "projects";
const STORE_CUSTOM_SECTIONS = "custom_sections";
const STORE_WORKBENCH = "workbench_models";

const memProjects = new Map();
const memSections = new Map();
const memWorkbench = new Map();

const IDB = "indexeddb";
const TEMP = "temporary";

function detail(error, fallback) {
  return error?.message || error?.name || fallback;
}

// Scope is a UI receipt, not engineering model data. Non-enumerable metadata
// cannot leak into JSON exports, custom section solver inputs or model hashes.
function receipt(record, scope, reason = "") {
  return Object.defineProperties({ ...record }, {
    storage_scope: { value: scope },
    storage_reason: { value: reason },
  });
}

function openDb() {
  return new Promise((resolve) => {
    let finished = false;
    const unavailable = (reason) => {
      if (!finished) { finished = true; resolve({ db: null, reason }); }
    };
    try {
      // The property getter itself can throw on restricted origins.
      const api = globalThis.indexedDB;
      if (!api) { unavailable("IndexedDB unavailable in this tab"); return; }
      const req = api.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_PROJECTS)) db.createObjectStore(STORE_PROJECTS, { keyPath: "tag" });
        if (!db.objectStoreNames.contains(STORE_CUSTOM_SECTIONS)) db.createObjectStore(STORE_CUSTOM_SECTIONS, { keyPath: "name" });
        if (!db.objectStoreNames.contains(STORE_WORKBENCH)) db.createObjectStore(STORE_WORKBENCH, { keyPath: "id" });
      };
      req.onsuccess = () => {
        const db = req.result;
        // A blocked upgrade may unblock later: don't leak that connection.
        if (finished) { db.close(); return; }
        finished = true;
        db.onversionchange = () => db.close();
        resolve({ db, reason: "" });
      };
      req.onerror = () => unavailable(detail(req.error, "IndexedDB could not be opened"));
      req.onblocked = () => unavailable("IndexedDB upgrade blocked by another tab");
    } catch (error) {
      unavailable(detail(error, "IndexedDB unavailable"));
    }
  });
}

function idbTx(db, storeName, mode, fn) {
  return new Promise((resolve, reject) => {
    let tx, value, requestSucceeded = false;
    try {
      tx = db.transaction(storeName, mode);
      tx.oncomplete = () => requestSucceeded ? resolve(value) : reject(Error("Storage transaction completed without a successful request"));
      tx.onabort = () => reject(Error(detail(tx.error, "Storage transaction aborted; no commit")));
      tx.onerror = (event) => reject(Error(detail(event.target?.error || tx.error, "Storage transaction failed; no commit")));
      const req = fn(tx.objectStore(storeName));
      // A successful put/delete request is NOT a committed transaction.
      req.onsuccess = () => { value = req.result; requestSucceeded = true; };
      req.onerror = () => reject(Error(detail(req.error, "Storage request failed; no commit")));
    } catch (error) {
      reject(error);
      try { tx?.abort(); } catch { /* connection may already be closed */ }
    }
  });
}

async function withDb(storeName, mode, fn, fallback) {
  const { db, reason } = await openDb();
  if (!db) return fallback(reason);
  try { return await idbTx(db, storeName, mode, fn); }
  finally { db.close(); }
}

async function saveRecord(storeName, memory, key, record) {
  const result = await withDb(storeName, "readwrite", s => s.put(record), reason => {
    // Save a snapshot, not a live reference to the editable object.
    const copy = structuredClone(record);
    memory.set(key, { record: copy, reason });
    return receipt(copy, TEMP, reason);
  });
  if (result?.storage_scope === TEMP) return result;
  // The IndexedDB transaction committed. Only now discard a previous draft.
  memory.delete(key);
  return receipt(record, IDB);
}

async function listRecords(storeName, memory, keyOf, compare) {
  const result = await withDb(storeName, "readonly", s => s.getAll(), reason => ({ unavailable: true, reason }));
  const unavailable = result?.unavailable === true;
  const rows = new Map((unavailable ? [] : result || []).map(r => [keyOf(r), receipt(r, IDB)]));
  // If access returns, keep newer temporary drafts visible and separately marked.
  for (const [key, entry] of memory) rows.set(key, receipt(entry.record, TEMP, entry.reason));
  const ordered = [...rows.values()].sort(compare);
  return Object.defineProperties(ordered, {
    storage_scope: { value: unavailable ? TEMP : IDB },
    storage_reason: { value: unavailable ? result.reason : "" },
  });
}

async function loadRecord(storeName, memory, key) {
  const temporary = memory.get(key);
  if (temporary) return receipt(structuredClone(temporary.record), TEMP, temporary.reason);
  const row = await withDb(storeName, "readonly", s => s.get(key), () => null);
  return row ? receipt(row, IDB) : null;
}

async function deleteRecord(storeName, memory, key) {
  // Removing a temporary overlay must never delete an older durable record.
  if (memory.has(key)) { memory.delete(key); return; }
  await withDb(storeName, "readwrite", s => s.delete(key), reason => { throw Error(`Deletion not committed: ${reason}`); });
}

const byUpdated = (a,b) => String(b.updated_at).localeCompare(String(a.updated_at));

export async function saveProjectLocal(tag, modelObj, summary = {}) {
  const key = String(tag || "PS-101").trim() || "PS-101";
  const record = {
    tag: key,
    support_type: modelObj?.input?.support_type ?? "T-Post",
    code_basis: modelObj?.design?.code_basis ?? "BS5950_BS8110_LEGACY",
    updated_at: new Date().toISOString(),
    summary,
    model: modelObj,
  };
  return saveRecord(STORE_PROJECTS, memProjects, key, record);
}

export async function listProjectsLocal() {
  return listRecords(STORE_PROJECTS, memProjects, r => r.tag, byUpdated);
}

export async function deleteProjectLocal(tag) {
  return deleteRecord(STORE_PROJECTS, memProjects, tag);
}

export async function saveWorkbenchLocal(id, modelObj, meta = {}) {
  const key = String(id || modelObj?.project_id || "WB-1").trim() || "WB-1";
  const record = {
    id: key,
    project_id: modelObj?.project_id || key,
    member_count: (modelObj?.members || []).length,
    array_count: (modelObj?.array_defs || []).length,
    updated_at: new Date().toISOString(),
    meta,
    model: modelObj,
  };
  return saveRecord(STORE_WORKBENCH, memWorkbench, key, record);
}

export async function listWorkbenchesLocal() {
  return listRecords(STORE_WORKBENCH, memWorkbench, r => r.id, byUpdated);
}

export async function loadWorkbenchLocal(id) {
  return loadRecord(STORE_WORKBENCH, memWorkbench, id);
}

export async function deleteWorkbenchLocal(id) {
  return deleteRecord(STORE_WORKBENCH, memWorkbench, id);
}

export async function saveCustomSectionLocal(sec) {
  const area_m2 = Number(sec.area_cm2) * 1e-4;
  const ixx_m4 = Number(sec.Ixx_cm4) * 1e-8;
  const iyy_m4 = Number(sec.Iyy_cm4) * 1e-8;
  const rxx_m = sec.rx_cm != null && sec.rx_cm !== "" ? Number(sec.rx_cm) * 1e-2 : Math.sqrt(ixx_m4 / Math.max(area_m2, 1e-12));
  const ryy_m = sec.ry_cm != null && sec.ry_cm !== "" ? Number(sec.ry_cm) * 1e-2 : Math.sqrt(iyy_m4 / Math.max(area_m2, 1e-12));
  const clean = {
    name: String(sec.name || "").trim(),
    section_type: String(sec.shape || sec.section_type || "UC").trim().toUpperCase(),
    A: area_m2,
    Ixx: ixx_m4,
    Iyy: iyy_m4,
    Zxx: Number(sec.Zxx_cm3) * 1e-6,
    Zyy: Number(sec.Zyy_cm3) * 1e-6,
    Sxx: Number(sec.Sxx_cm3) * 1e-6,
    Syy: Number(sec.Syy_cm3) * 1e-6,
    rxx: rxx_m,
    ryy: ryy_m,
    J: Number(sec.J_cm4) * 1e-8,
    D: Number(sec.D_mm) * 1e-3,
    B: Number(sec.B_mm) * 1e-3,
    t: Number(sec.t_mm) * 1e-3,
    T: Number(sec.T_mm) * 1e-3,
    mass_kg_m: Number(sec.mass_kg_m ?? 0),
    source: "USER_SUPPLIED_UNVERIFIED",
  };
  if (!clean.name || !Number.isFinite(clean.A) || clean.A <= 0 || !Number.isFinite(clean.Ixx) || clean.Ixx <= 0) {
    throw Error("Custom section requires valid positive name, area, and second moments of area.");
  }
  if (sec.root_radius_mm || sec.root_radius_source?.trim()) {
    const root = clean.root_radius_m = Number(sec.root_radius_mm) * 1e-3;
    clean.root_radius_source = String(sec.root_radius_source ?? "").trim();
    if (!["UC","UB"].includes(clean.section_type) || !Number.isFinite(root) || root <= 0 ||
        !clean.root_radius_source || 2*root >= Math.min(clean.B-clean.t, clean.D-2*clean.T)) {
      throw Error("Enter a valid rolled I/H root radius and its source together.");
    }
  }
  if (sec.shear_area_y_cm2 || sec.shear_area_z_cm2) {
    clean.shear_area_y_m2 = Number(sec.shear_area_y_cm2) * 1e-4;
    clean.shear_area_z_m2 = Number(sec.shear_area_z_cm2) * 1e-4;
    if (![clean.shear_area_y_m2, clean.shear_area_z_m2].every(v => Number.isFinite(v) && v > 0 && v <= clean.A)) {
      throw Error("Enter both positive shear areas, each no greater than the section area.");
    }
  }
  return saveAuthoredSectionLocal(clean);
}

export async function saveAuthoredSectionLocal(section) {
  if (reservedPublishedName(section.name) || /^STAAD European\s/i.test(section.name)) {
    throw Error("Catalogue section keys are reserved.");
  }
  const record = {...section, updated_at: new Date().toISOString()};
  return saveRecord(STORE_CUSTOM_SECTIONS, memSections, record.name, record);
}

export async function listCustomSectionsLocal() {
  return listRecords(STORE_CUSTOM_SECTIONS, memSections, r => r.name, (a,b) => String(a.name).localeCompare(String(b.name)));
}

export async function deleteCustomSectionLocal(name) {
  return deleteRecord(STORE_CUSTOM_SECTIONS, memSections, name);
}
