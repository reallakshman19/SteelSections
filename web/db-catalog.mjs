// Read-only catalogue view. Solver inputs remain explicit in the model.
const FAMILIES = new Set(["UC", "UB", "PFC", "SHS", "RHS", "CHS", "EA"]);
const NUMERIC = ["mass_kg_m","D","B","t","T","A","Ixx","Iyy","Zxx","Zyy","Sxx","Syy","rxx","ryy","J","u","x"];
const NONAPPLICABLE = {CHS:["u","x"],SHS:["u","x"],RHS:["u","x"],EA:["u","x","Sxx","Syy"]};
const NAMES = ["name","section_type",...NUMERIC,"source","source_line","root_radius_m","root_radius_source"];

function csvRows(text) {
  const rows = [];
  let row = [], value = "", state = "field";
  for (const ch of text.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n") + "\n") {
    if (state === "quoted") {
      if (ch === '"') state = "closed";
      else value += ch;
      continue;
    }
    if (state === "closed" && ch === '"') { value += ch; state = "quoted"; continue; }
    if (ch === "," || ch === "\n") {
      row.push(value); value = ""; state = "field";
      if (ch === "\n") { if (row.length !== 1 || row[0] !== "") rows.push(row); row = []; }
      continue;
    }
    if (ch === '"' && state === "field" && !value) { state = "quoted"; continue; }
    if (ch === '"' || state === "closed") throw Error("Malformed catalogue CSV");
    value += ch;
  }
  if (state === "quoted") throw Error("Unclosed catalogue CSV quote");
  return rows;
}

const positive = x => typeof x === "number" && Number.isFinite(x) && x > 0;
const object = x => x != null && typeof x === "object" && !Array.isArray(x);
const nonempty = x => typeof x === "string" && Boolean(x.trim());
const close = (x, y) => Math.abs(x-y) <= .02*Math.max(Math.abs(x), Math.abs(y));

export function parseSectionCatalogue(text) {
  const [header, ...records] = csvRows(text);
  if (!header || !records.length || new Set(header).size !== header.length ||
      NAMES.some(k => !header.includes(k))) throw Error("Incomplete section catalogue");
  const seen = new Set();
  return records.map(values => {
    if (values.length !== header.length) throw Error("Malformed section catalogue row");
    const row = Object.fromEntries(header.map((k, i) => [k, values[i]]));
    const sec = Object.fromEntries(NAMES.map(k => [k, row[k]]));
    sec.name = sec.name.trim();
    sec.section_type = sec.section_type.trim().toUpperCase();
    if (!sec.name || seen.has(sec.name) || !FAMILIES.has(sec.section_type)) throw Error("Duplicate or invalid section: " + sec.name);
    seen.add(sec.name);
    if (/cold/i.test(row.forming_process || "")) throw Error("Cold-formed section process is reference-only");
    for (const k of NUMERIC) {
      if (!sec[k].trim() && (NONAPPLICABLE[sec.section_type] || []).includes(k)) { sec[k] = null; continue; }
      if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(sec[k].trim()) || !positive(Number(sec[k]))) throw Error("Invalid " + k + " in " + sec.name);
      sec[k] = Number(sec[k]);
    }
    sec.root_radius_m = sec.root_radius_m ? Number(sec.root_radius_m) : null;
    sec.root_radius_source = sec.root_radius_source.trim();
    if ((sec.root_radius_m === null) !== (!sec.root_radius_source) ||
        (sec.root_radius_m !== null && (!positive(sec.root_radius_m) || !["UB","UC"].includes(sec.section_type) ||
        2 * sec.root_radius_m >= Math.min(sec.B-sec.t, sec.D-2*sec.T)))) throw Error("Invalid rolled root radius: " + sec.name);
    if (!nonempty(sec.source) || (sec.source.startsWith("SCI") && !nonempty(sec.source_line))) throw Error("Missing section provenance: " + sec.name);
    if (!close(sec.rxx,Math.sqrt(sec.Ixx/sec.A)) || !close(sec.ryy,Math.sqrt(sec.Iyy/sec.A)) ||
        !close(sec.mass_kg_m,7850*sec.A)) throw Error("Section geometry inconsistency: " + sec.name);
    return sec;
  });
}

function readMaterials(raw) {
  if (raw?.schema !== "steel-sections/materials-catalog-v1" || !object(raw.bases) ||
      !Object.keys(raw.bases).length) throw Error("Invalid materials catalogue schema");
  for (const basis of Object.values(raw.bases)) {
    if (!object(basis) || !nonempty(basis.label) || !nonempty(basis.status) ||
        !positive(basis.default_E_mpa) || !positive(basis.poisson_ratio) ||
        !object(basis.steel_grades) || !Object.keys(basis.steel_grades).length ||
        Object.values(basis.steel_grades).some(v => !object(v)) ||
        (basis.partial_factors !== undefined && (!object(basis.partial_factors) ||
          Object.values(basis.partial_factors).some(v => !positive(v))))) throw Error("Invalid materials catalogue basis");
  }
  return raw;
}

function readAnchors(raw) {
  const b = raw?.generic_metric_bolts;
  if (raw?.schema !== "steel-sections/anchors-eta-catalog-v1" || !nonempty(b?.source) ||
      !object(b.diameters_mm) || !object(b.grades) || !object(raw.product_eta_tables) ||
      !Object.keys(b.diameters_mm).length || !Object.keys(b.grades).length ||
      Object.values(b.diameters_mm).some(d => !positive(d?.d_mm) || !positive(d?.At_mm2) || !positive(d?.washer_d_default_mm)) ||
      Object.values(b.grades).some(g => !positive(g?.ps_mpa) || !positive(g?.pt_mpa))) throw Error("Invalid anchors catalogue schema");
  for (const p of Object.values(raw.product_eta_tables)) {
    if (!nonempty(p?.reference) || !object(p.sizes) || !positive(p.concrete_cube_fcu_mpa) ||
        Object.values(p.sizes).some(v => !positive(v?.hef_min_mm) || !positive(v?.hef_max_mm) ||
          v.hef_min_mm > v.hef_max_mm || ["N_Rk_s_kn","V_Rk_s_kn","N_Rk_p_cracked_kn","N_Rk_p_uncracked_kn","gamma_Ms_N","gamma_Ms_V"].some(k => !positive(v[k])))) {
      throw Error("Invalid ETA reference table");
    }
  }
  return raw;
}

const sources = {
  sections: ["bs_sections_catalog.csv",parseSectionCatalogue],
  materials: ["materials_catalog.json",s => readMaterials(JSON.parse(s))],
  anchors: ["anchors_eta_catalog.json",s => readAnchors(JSON.parse(s))],
};

export async function readCataloguePart(part, fetcher = fetch) {
  const [filename, parse] = sources[part];
  const response = await fetcher(new URL("../data/"+filename,import.meta.url));
  if (!response.ok) throw Error(filename + " unavailable (HTTP " + response.status + ")");
  const parsed = parse(await response.text());
  if (part !== "materials") return parsed;

  const extensionUrl = new URL("../data/materials_ec3_s235.json", import.meta.url);
  const extensionResponse = await fetcher(extensionUrl);
  if (!extensionResponse.ok) throw Error("materials_ec3_s235.json unavailable (HTTP " + extensionResponse.status + ")");
  const extension = JSON.parse(await extensionResponse.text());
  const properties = extension?.properties;
  if (extension?.schema !== "steel-sections/material-grade-extension/v1" ||
      extension.code_basis !== "EUROCODE_EN1993_EN1992" || extension.grade !== "S235" ||
      !nonempty(properties?.source) || !positive(properties?.beta_w) ||
      !Array.isArray(properties.thickness_steps_mm) || !properties.thickness_steps_mm.length ||
      properties.thickness_steps_mm.some(row => !positive(row?.max_t_mm) || !positive(row?.fy_mpa) || !positive(row?.fu_mpa))) {
    throw Error("Invalid Eurocode S235 material extension");
  }
  parsed.bases[extension.code_basis].steel_grades[extension.grade] = properties;
  return parsed;
}
