// Local browser persistence (IndexedDB) for template projects, workbench-v2 models, and USER_SUPPLIED_UNVERIFIED custom sections.
const DB_NAME = "steelsections-workbench-v2";
const DB_VERSION = 2;
const STORE_PROJECTS = "projects";
const STORE_CUSTOM_SECTIONS = "custom_sections";
const STORE_WORKBENCH = "workbench_models";

const memProjects = new Map();
const memSections = new Map();
const memWorkbench = new Map();

function openDb() {
  return new Promise((resolve) => {
    if (typeof indexedDB === "undefined") {
      resolve(null);
      return;
    }
    try {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_PROJECTS)) {
          db.createObjectStore(STORE_PROJECTS, { keyPath: "tag" });
        }
        if (!db.objectStoreNames.contains(STORE_CUSTOM_SECTIONS)) {
          db.createObjectStore(STORE_CUSTOM_SECTIONS, { keyPath: "name" });
        }
        if (!db.objectStoreNames.contains(STORE_WORKBENCH)) {
          db.createObjectStore(STORE_WORKBENCH, { keyPath: "id" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

function idbTx(db, storeName, mode, fn) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, mode);
    const store = tx.objectStore(storeName);
    const req = fn(store);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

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
  const db = await openDb();
  if (!db) {
    memProjects.set(key, record);
    return record;
  }
  await idbTx(db, STORE_PROJECTS, "readwrite", (s) => s.put(record));
  return record;
}

export async function listProjectsLocal() {
  const db = await openDb();
  if (!db) return [...memProjects.values()].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  const rows = await idbTx(db, STORE_PROJECTS, "readonly", (s) => s.getAll());
  return (rows || []).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)));
}

export async function deleteProjectLocal(tag) {
  const db = await openDb();
  if (!db) {
    memProjects.delete(tag);
    return;
  }
  await idbTx(db, STORE_PROJECTS, "readwrite", (s) => s.delete(tag));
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
  const db = await openDb();
  if (!db) {
    memWorkbench.set(key, record);
    return record;
  }
  await idbTx(db, STORE_WORKBENCH, "readwrite", (s) => s.put(record));
  return record;
}

export async function listWorkbenchesLocal() {
  const db = await openDb();
  if (!db) return [...memWorkbench.values()].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  const rows = await idbTx(db, STORE_WORKBENCH, "readonly", (s) => s.getAll());
  return (rows || []).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)));
}

export async function loadWorkbenchLocal(id) {
  const db = await openDb();
  if (!db) return memWorkbench.get(id) || null;
  const row = await idbTx(db, STORE_WORKBENCH, "readonly", (s) => s.get(id));
  return row || null;
}

export async function deleteWorkbenchLocal(id) {
  const db = await openDb();
  if (!db) {
    memWorkbench.delete(id);
    return;
  }
  await idbTx(db, STORE_WORKBENCH, "readwrite", (s) => s.delete(id));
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
    updated_at: new Date().toISOString(),
  };
  if (!clean.name || !Number.isFinite(clean.A) || clean.A <= 0 || !Number.isFinite(clean.Ixx) || clean.Ixx <= 0) {
    throw Error("Custom section requires valid positive name, area, and second moments of area.");
  }
  const db = await openDb();
  if (!db) {
    memSections.set(clean.name, clean);
    return clean;
  }
  await idbTx(db, STORE_CUSTOM_SECTIONS, "readwrite", (s) => s.put(clean));
  return clean;
}

export async function listCustomSectionsLocal() {
  const db = await openDb();
  if (!db) return [...memSections.values()].sort((a, b) => a.name.localeCompare(b.name));
  const rows = await idbTx(db, STORE_CUSTOM_SECTIONS, "readonly", (s) => s.getAll());
  return (rows || []).sort((a, b) => String(a.name).localeCompare(String(b.name)));
}

export async function deleteCustomSectionLocal(name) {
  const db = await openDb();
  if (!db) {
    memSections.delete(name);
    return;
  }
  await idbTx(db, STORE_CUSTOM_SECTIONS, "readwrite", (s) => s.delete(name));
}
