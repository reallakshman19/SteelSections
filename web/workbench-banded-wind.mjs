import {loadCaseName} from "./workbench-load-cases.mjs";
import {windMemberSnapshot} from "./environmental-wind.mjs";

const META = "banded_wind_receipts";
const SCHEMA = "steel-sections/workbench-banded-wind/v1";
export const isBandedWindLine = id => typeof id === "string" && id.startsWith("WBL_");
const ledger = model => model.metadata?.[META] ?? {};

function equal(a, b) {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object" || Array.isArray(a) !== Array.isArray(b)) return false;
  return Object.keys(a).length === Object.keys(b).length && Object.keys(a).every(key => Object.hasOwn(b, key) && equal(a[key], b[key]));
}

export function bandedWindIssues(model, {requireCombinations = false} = {}) {
  const receipts = ledger(model);
  if (!receipts || Array.isArray(receipts) || typeof receipts !== "object") return ["Banded wind needs a case receipt register."];
  const members = new Map((model.members ?? []).map(row => [row.id, row]));
  const found = new Map((model.member_line_loads ?? []).filter(row => isBandedWindLine(row?.id)).map(row => [row.id, row]));
  const issues = [];
  for (const [id, record] of Object.entries(receipts)) {
    const declared = model.load_cases?.[id];
    if (record?.schema !== SCHEMA || record.definition?.case_id !== id || declared?.category !== "wind" || declared.zero
        || !Array.isArray(record.members) || !Array.isArray(record.generated_rows) || !record.generated_rows.length) {
      issues.push(`Wind case ${id} needs its matching profile and named wind case.`);
      continue;
    }
    for (const row of record.members) {
      const member = members.get(row.snapshot?.id);
      if (!member || !equal(windMemberSnapshot(member), row.snapshot)) issues.push(`Review wind case ${id} after the geometry or section change.`);
    }
    for (const row of record.generated_rows) {
      if (!equal(found.get(row.id), row)) issues.push(`Wind line ${row.id} must match its reviewed profile.`);
      found.delete(row.id);
    }
    if (requireCombinations && !Object.values(model.load_combinations ?? {}).some(group =>
      Object.values(group).some(factors => (factors[id] ?? 0) !== 0))) issues.push(`Include wind case ${id} in an explicit combination.`);
  }
  if (found.size) issues.push("Generated wind lines need matching pressure profiles.");
  return issues;
}

export function assertBandedWindEdit(before, after, reason) {
  if (["banded_wind_apply", "banded_wind_remove"].includes(reason)) {
    const issues = bandedWindIssues(after);
    if (issues.length) throw Error(issues[0]);
    return;
  }
  if (!equal(ledger(before), ledger(after))) throw Error("Apply or remove the pressure profile from Wind actions.");
  const issues = bandedWindIssues(after);
  if (issues.length) throw Error(issues[0]);
}

function changeBatch(model, id, receipt) {
  const receipts = {...ledger(model)};
  const oldIds = new Set((receipts[id]?.generated_rows ?? []).map(row => row.id));
  const lines = (model.member_line_loads ?? []).filter(row => !oldIds.has(row.id));
  if (receipt) {
    receipts[id] = receipt;
    lines.push(...receipt.generated_rows);
  } else delete receipts[id];
  const next = {...model, metadata: {...model.metadata}, member_line_loads: lines};
  if (Object.keys(receipts).length) next.metadata[META] = receipts;
  else delete next.metadata[META];
  if (!lines.length) delete next.member_line_loads;
  return next;
}

export function mountBandedWind(host, {getModel, getSelectedMemberIds, onPreviewProfile, onCommit, onStatus, onOpenCases, onShowCase}) {
  const doc = host.ownerDocument;
  function el(tag, text) {
    const node = doc.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function field(parent, label, key, type = "text", value = "") {
    const wrap = el("label", label), input = el(type === "select" ? "select" : "input");
    if (type !== "select") input.type = type;
    if (type === "number") input.step = "any";
    input.value = value;
    input.dataset.bandWind = key;
    input.setAttribute("aria-label", label);
    wrap.append(input);
    parent.append(wrap);
    return input;
  }
  function button(key, label, action) {
    const control = el("button", label);
    control.type = "button";
    control.dataset.bandWind = key;
    control.onclick = action;
    return control;
  }
  const panel = el("details");
  panel.open = true;
  panel.append(el("summary", "Banded wind · native member loads"));
  panel.append(el("p", "Enter project pressure bands above a global Y datum. Loads act along the chosen direction and are applied continuously over the projected member spans."));
  const fields = el("div");
  fields.className = "wb-entity-fields";
  const casePicker = field(fields, "Named wind case", "case", "select");
  fields.append(button("named-cases", "Manage named load cases", () => onOpenCases?.()));
  const direction = field(fields, "Wind direction", "direction", "select");
  direction.append(...["+X", "-X", "+Z", "-Z"].map(axis => new Option(axis, axis)));
  const datum = field(fields, "Wind height datum Y (m)", "datum", "number", "0");
  const exposure = field(fields, "Wind exposure multiplier", "exposure", "number", "1");
  const source = field(fields, "Wind pressure source", "source");
  const envelope = field(fields, "Reviewed I/H and channel bounding envelope", "envelope", "checkbox");
  panel.append(fields);

  const targets = el("div");
  targets.className = "actions";
  const memberPicker = field(targets, "Exposed wind member", "member", "select");
  const selectedText = el("p");
  const selected = new Set();
  const status = el("p");
  status.dataset.bandWind = "status";
  status.setAttribute("role", "status");
  const output = el("pre");
  output.className = "wb-env-preview";
  output.dataset.bandWind = "preview-record";
  output.hidden = true;
  const bands = el("div");
  let base = getModel(), renderedModel = null, preview = null, generation = 0;
  const apply = button("apply", "Apply banded wind", () => {
    try {
      if (!preview || getModel() !== base) throw Error("Preview the current model and wind profile first.");
      const result = preview, id = result.definition.case_id;
      onCommit(changeBatch(base, id, result), "banded_wind_apply");
      onStatus(`Applied ${result.generated_rows.length} wind line loads to ${id}.`);
      onShowCase?.(id);
    } catch (error) {
      status.textContent = error.message;
    }
  });
  function invalidate() {
    generation++;
    preview = null;
    output.hidden = true;
    apply.disabled = true;
    status.textContent = "Preview the wind profile before applying it.";
  }
  function showMembers() {
    selectedText.textContent = selected.size ? `Exposed members · ${[...selected].join(", ")}` : "Select the exposed frame members.";
  }
  targets.append(
    button("select-canvas", "Use selected canvas members", () => {
      selected.clear();
      for (const id of getSelectedMemberIds()) selected.add(id);
      showMembers();
      invalidate();
    }),
    button("add-member", "Add exposed member", () => {
      if (memberPicker.value) selected.add(memberPicker.value);
      showMembers();
      invalidate();
    }),
    button("clear-members", "Clear exposed members", () => { selected.clear(); showMembers(); invalidate(); }),
  );
  panel.append(targets, selectedText);

  function addBand(row = {}) {
    const line = el("div");
    line.className = "wb-entity-fields";
    field(line, "Band top above datum (m)", "top", "number", row.top_m ?? "");
    field(line, "Band pressure (kN/m²)", "pressure", "number", row.pressure_kn_m2 ?? "");
    line.append(button("remove-band", "Remove band", () => { line.remove(); invalidate(); }));
    bands.append(line);
  }
  function number(input) {
    if (!input.value.trim() || !Number.isFinite(Number(input.value))) throw Error(`Enter ${input.getAttribute("aria-label")}.`);
    return Number(input.value);
  }
  const previewButton = button("preview", "Preview banded wind", async () => {
    const current = getModel(), revision = ++generation;
    preview = null;
    apply.disabled = true;
    output.hidden = true;
    status.textContent = "Calculating projected spans and signed resultants…";
    try {
      const request = {
        case_id: casePicker.value, direction: direction.value, datum_y_m: number(datum), exposure_multiplier: number(exposure),
        open_envelope_reviewed: envelope.checked, source_ref: source.value.trim(), member_ids: [...selected],
        bands: [...bands.children].map(row => ({
          top_m: number(row.querySelector('[data-band-wind="top"]')),
          pressure_kn_m2: number(row.querySelector('[data-band-wind="pressure"]')),
        })),
      };
      const result = await onPreviewProfile(current, request);
      if (revision !== generation || current !== getModel()) return;
      base = current;
      preview = result;
      const vector = values => values.map(value => Number(value.toPrecision(7))).join(", ");
      output.textContent = [
        `${result.definition.case_id} · ${result.generated_rows.length} uniform line loads`,
        `Global force (kN)  ${vector(result.total_force_kn)}`,
        `Global moment about origin (kNm)  ${vector(result.total_moment_origin_knm)}`,
        ...result.members.map(row => `${row.snapshot.id} · ${row.projected_area_m2.toFixed(4)} m² · ${row.line_ids.length} span(s)`),
      ].join("\n");
      output.hidden = false;
      apply.disabled = false;
      status.textContent = "Review the signed forces and moments, then apply the profile.";
    } catch (error) {
      if (revision === generation) status.textContent = error.message || String(error);
    }
  });
  const batches = el("div");
  panel.append(bands, button("add-band", "Add pressure band", () => { addBand(); invalidate(); }), previewButton, apply, status, output, batches);
  host.append(panel);
  panel.addEventListener("input", invalidate);
  panel.addEventListener("change", invalidate);

  function refresh() {
    const model = getModel();
    if (renderedModel === model) return;
    renderedModel = model;
    const currentCase = casePicker.value, currentMember = memberPicker.value;
    casePicker.replaceChildren(new Option("Choose a named wind case", ""), ...Object.entries(model.load_cases ?? {})
      .filter(([, row]) => row.category === "wind" && !row.zero).map(([id]) => new Option(loadCaseName(model, id), id)));
    if ([...casePicker.options].some(option => option.value === currentCase)) casePicker.value = currentCase;
    const members = (model.members ?? []).filter(row => row.role !== "sleeper");
    memberPicker.replaceChildren(new Option("Choose an exposed member", ""), ...members.map(row => new Option(row.id, row.id)));
    if (members.some(row => row.id === currentMember)) memberPicker.value = currentMember;
    for (const id of selected) if (!members.some(row => row.id === id)) selected.delete(id);
    showMembers();
    invalidate();
    batches.replaceChildren();
    for (const [id, record] of Object.entries(ledger(model))) {
      const line = el("div", `${loadCaseName(model, id)} · ${record.generated_rows.length} wind lines `);
      line.className = "actions";
      line.append(button("edit-batch", `Edit wind profile ${id}`, () => {
        const profile = record.definition;
        casePicker.value = id;
        direction.value = profile.direction;
        datum.value = profile.datum_y_m;
        exposure.value = profile.exposure_multiplier;
        source.value = profile.source_ref;
        envelope.checked = profile.open_envelope_reviewed;
        selected.clear();
        for (const key of profile.member_ids) selected.add(key);
        bands.replaceChildren();
        for (const row of profile.bands) addBand(row);
        showMembers();
        invalidate();
      }), button("remove-batch", `Remove wind profile ${id}`, () => {
        try {
          onCommit(changeBatch(getModel(), id, null), "banded_wind_remove");
          onStatus(`Removed generated wind lines from ${id}.`);
        } catch (error) { status.textContent = error.message; }
      }));
      batches.append(line);
    }
  }
  addBand();
  refresh();
  return {refresh};
}
