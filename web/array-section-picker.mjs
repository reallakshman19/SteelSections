import {isAiscReference} from "./aisc-benchmark-sections.mjs";
/** Bounded, disclosure-only section choices for the Workbench array builder. */
export const ARRAY_SECTION_LIMIT = 120;
import {publishedRevision} from "./published-supplement.mjs";
const STANDARD_FAMILIES = new Set(['EA','CHS','PFC','RHS','SHS','UB','UC']);

export function collectArraySections(catalogRows, modelCustomRows = []) {
  const rows = new Map();
  const put = (raw, scope) => {
    if (!raw || typeof raw.name !== "string" || !raw.name.trim()) return;
    const rawFamily = String(raw.section_type || raw.shape || "").trim().toUpperCase();
    const family = STANDARD_FAMILIES.has(rawFamily) ? rawFamily : "OTHER";
    rows.set(raw.name, { ...raw, family, scope });
  };
  for (const row of catalogRows || []) {
    // Saved-but-unimported custom definitions may be suggested but are not in
    // the workbench solver database merely because the owner selected a name.
    if (row?.custom && rows.has(row.name)) continue;
    put(row, row?.custom ? "LOCAL_CUSTOM" : "CATALOGUE");
  }
  for (const row of modelCustomRows || []) put(row, "MODEL_CUSTOM");
  return [...rows.values()].sort((a,b)=>a.family.localeCompare(b.family)||a.name.localeCompare(b.name,"en",{numeric:true}));
}

export function arraySectionDetails(row) {
  const n = value => typeof value === "number" && Number.isFinite(value) && value > 0;
  const pieces = [row.family];
  if (n(row.mass_kg_m)) pieces.push(row.mass_kg_m + " kg/m");
  if (n(row.D) && n(row.B)) pieces.push(Math.round(row.D*1000) + " × " + Math.round(row.B*1000) + " mm");
  const properties = pieces.join(" · ");
  if(isAiscReference(row.name))return properties+" · AISC v16 · elastic-reference only";
  if (row.scope === "MODEL_CUSTOM") return properties + " · Workbench custom · user-supplied, unverified";
  if (row.scope === "LOCAL_CUSTOM") return properties + " · Local custom · not imported into this Workbench";
  if(row.published_supplement)return properties+" · Published "+publishedRevision(row.name)+" · "+row.source+" · "+row.grade_scope;
  const source = typeof row.source === "string" && row.source.trim() ? row.source.trim().slice(0,150) : "source not supplied";
  return properties + " · Catalogue: " + source;
}

