export const LEGACY_LOAD_CASES = Object.freeze(["D", "L", "T", "W", "H", "E"]);
const categories = {
  gravity: "Gravity",
  pipe: "Pipe",
  operating: "Operating",
  thermal: "Thermal",
  wind: "Wind",
  seismic: "Seismic",
  other: "Other",
};

export function actionCaseIds(model) {
  const temperatures = model.design_opts?.timoshenko_temperature_loads;
  const memberCases = Array.isArray(temperatures) ? temperatures.map(load => load.case_id) : [];
  const mechanicalCases = [...(model.interface_loads ?? []), ...(model.member_line_loads ?? [])]
    .flatMap(load => Object.keys(load.actions_by_case ?? {}));
  return new Set([...mechanicalCases, ...memberCases]);
}

export function knownLoadCaseIds(model) {
  return new Set([...LEGACY_LOAD_CASES, ...actionCaseIds(model), ...Object.keys(model.load_cases ?? {})]);
}

export function loadCaseName(model, id) {
  const name = model.load_cases?.[id]?.name;
  return name ? `${id} · ${name}` : id;
}

export function validateLoadCases(model) {
  const cases = Object.hasOwn(model, "load_cases") ? model.load_cases : {};
  if (!cases || typeof cases !== "object" || Array.isArray(cases)) throw Error("Load cases must be a case-ID register.");
  for (const [id, row] of Object.entries(cases)) {
    if (!/^[A-Za-z0-9][A-Za-z0-9_+.-]{0,31}$/.test(id) || /^(PCD[_-]|ENV[WSR]_)/.test(id)
        || ["constructor", "prototype"].includes(id)) {
      throw Error("Use an unreserved case ID of up to 32 letters, digits, +, -, . or _.");
    }
    if (!row || Object.keys(row).sort().join(",") !== "category,name,zero" || typeof row.name !== "string"
        || !row.name || row.name !== row.name.trim() || typeof row.category !== "string" || !Object.hasOwn(categories, row.category)
        || typeof row.zero !== "boolean") throw Error(`Case ${id} needs a name, category and zero-load setting.`);
  }
  return cases;
}

function suppliedCases(model) {
  const supplied = actionCaseIds(model);
  if (model.members?.length && model.metadata?.include_self_weight !== false) supplied.add("D");
  return supplied;
}

export function saveLoadCase(model, id, row) {
  const next = {...model, load_cases: {...model.load_cases, [id]: {...row}}};
  validateLoadCases(next);
  if (row.zero && suppliedCases(model).has(id)) throw Error(`Remove the loads assigned to ${id} before declaring it zero.`);
  return next;
}

export function removeLoadCase(model, id) {
  if (actionCaseIds(model).has(id) || Object.values(model.load_combinations ?? {}).some(group =>
    Object.values(group).some(factors => Object.hasOwn(factors, id)))) {
    throw Error(`Reassign the loads and combination factors that use ${id} before removing its declaration.`);
  }
  const next = {...model, load_cases: {...model.load_cases}};
  delete next.load_cases[id];
  if (!Object.keys(next.load_cases).length) delete next.load_cases;
  return next;
}

let listCount = 0;
export function mountLoadCaseSuggestions(host, model, {includeZero = false} = {}) {
  const list = host.ownerDocument.createElement("datalist");
  list.id = `wb-load-case-options-${++listCount}`;
  for (const id of [...knownLoadCaseIds(model)].sort()) {
    if (!includeZero && model.load_cases?.[id]?.zero) continue;
    const option = host.ownerDocument.createElement("option");
    option.value = id;
    option.label = loadCaseName(model, id);
    list.append(option);
  }
  host.append(list);
  return list.id;
}

export function renderLoadCaseRegister(host, {model, getModel, onCommit, onStatus}) {
  const doc = host.ownerDocument;
  function element(tag, text) {
    const node = doc.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  }
  const panel = element("details");
  panel.dataset.wb = "load-case-register";
  panel.open = Boolean(Object.keys(model.load_cases ?? {}).length);
  panel.append(element("summary", "Named load cases"));
  const fields = element("div");
  fields.className = "wb-entity-fields";
  function label(text, control) {
    const wrapper = element("label", text);
    control.setAttribute("aria-label", text);
    wrapper.append(control);
    fields.append(wrapper);
    return control;
  }
  const id = label("Load case ID", element("input"));
  id.maxLength = 32;
  id.setAttribute("list", mountLoadCaseSuggestions(fields, model, {includeZero: true}));
  const name = label("Load case name", element("input"));
  const category = label("Load case type", element("select"));
  for (const [value, text] of Object.entries(categories)) {
    const option = element("option", text);
    option.value = value;
    category.append(option);
  }
  category.value = "other";
  const zero = label("Explicit zero load", element("input"));
  zero.type = "checkbox";
  const status = element("p");
  status.setAttribute("role", "status");
  function button(text, action) {
    const control = element("button", text);
    control.type = "button";
    control.onclick = () => {
      try {
        if (getModel() !== model) throw Error("The model changed. Reopen the load case register.");
        action();
      } catch (error) {
        status.textContent = error.message;
        onStatus(error.message);
      }
    };
    return control;
  }
  fields.append(button("Save load case", () => {
    const key = id.value.trim();
    const next = saveLoadCase(model, key, {name: name.value.trim(), category: category.value, zero: zero.checked});
    onCommit(next, "load_case_register");
    onStatus(`Saved load case ${key}.`);
  }));
  panel.append(fields, status);
  const supplied = suppliedCases(model);
  for (const [key, row] of Object.entries(model.load_cases ?? {}).sort(([a], [b]) => a.localeCompare(b))) {
    const state = row.zero ? "Explicit zero" : supplied.has(key) ? "Loads assigned" : "Waiting for loads";
    const item = element("div", `${loadCaseName(model, key)} · ${categories[row.category]} · ${state} `);
    item.className = "actions";
    item.append(button(`Edit ${key}`, () => {
      id.value = key;
      id.readOnly = true;
      name.value = row.name;
      category.value = row.category;
      zero.checked = row.zero;
      name.focus();
    }), button(`Remove ${key}`, () => {
      onCommit(removeLoadCase(model, key), "load_case_register");
      onStatus(`Removed load case ${key}.`);
    }));
    panel.append(item);
  }
  fields.append(button("New load case", () => {
    id.readOnly = false;
    id.value = name.value = "";
    category.value = "other";
    zero.checked = false;
    id.focus();
  }));
  host.append(panel);
}
