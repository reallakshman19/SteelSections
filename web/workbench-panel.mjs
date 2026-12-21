import { createSpatialView } from "./workbench-spatial.mjs";
import { createWorkbenchStore, createEmptyWorkbench } from "./workbench-store.mjs";
import { saveWorkbenchLocal, listWorkbenchesLocal, loadWorkbenchLocal, deleteWorkbenchLocal } from "./local-store.mjs";

const ROLES = ["column", "post", "hanger", "beam", "girder", "brace", "sleeper", "tie"];
const REL_LABELS = ["Rxi", "Ryi", "Rzi", "Rxj", "Ryj", "Rzj"];
const REL_IDX = [3, 4, 5, 3, 4, 5];

export function attachWorkbenchPanel(host, { getTemplate, start, call, cancel = () => {}, getSections = () => [] }) {
  const q = (id) => host.querySelector(`[data-wb="${id}"]`);
  const store = createWorkbenchStore(createEmptyWorkbench());

  host.innerHTML = `<h3>3D structural workbench (XYZ)</h3>
  <p>Canonical XYZ editor &amp; 2D section arrays. Drag to orbit; shift-drag to pan; wheel to zoom. Select, snap-create across workplanes, edit 6-DOF releases, or slice 10k+ stations.</p>
  <div class="wb-tools">
    <button type="button" data-wb="convert">Convert current template</button>
    <label>Examples <select data-wb="example">
      <option value="">— Industrial prototypes —</option>
      <option value="T1_2Tier_Rack_BS5950">T1: 2-Tier Rack + Overrides/Detach (BS 5950)</option>
      <option value="T2_Mixed_Sleeper_Corridor_EC3">T2: Mixed Sleeper Corridor (EC3/EC2)</option>
      <option value="T3_Equipment_Combined_Footing_Plate2D_EC3">T3: Combined Footing + 2D Plate (EC3/EC2)</option>
    </select></label>
    <label>Open model <input data-wb="file" type="file" accept=".json,application/json"></label>
    <button type="button" data-wb="render">Update view</button>
    <label>Method <select data-wb="method"><option value="linear">Linear Elastic</option><option value="p_delta">Second-Order P-Delta</option></select></label>
    <button type="button" data-wb="solve">Solve workbench</button>
    <button type="button" data-wb="cancel" class="secondary">Cancel</button>
    <button type="button" data-wb="save">Export JSON</button>
    <button type="button" data-wb="undo" class="secondary" disabled>Undo</button>
    <button type="button" data-wb="redo" class="secondary" disabled>Redo</button>
  </div>
  <div class="wb-tools">
    <label>View <select data-wb="view"><option>iso</option><option>rear_iso</option><option>front</option><option>back</option><option>left</option><option>right</option><option>top</option><option>bottom</option></select></label>
    <button data-wb="fit" type="button">Fit</button>
    <button data-wb="plus" type="button">Zoom +</button>
    <button data-wb="minus" type="button">Zoom −</button>
    <button data-wb="dual-toggle" type="button" class="secondary">Split Ortho View</button>
    <label>Slice <select data-wb="slice-axis"><option value="all">All</option><option value="Z">Z station</option><option value="Y">Y elev</option><option value="X">X grid</option></select></label>
    <select data-wb="slice-station" disabled><option value="">—</option></select>
  </div>
  <div class="wb-tools">
    <label>Tool <select data-wb="tool"><option value="select">Select / Pick</option><option value="add-member">Add Member (Snap)</option><option value="connect-ports">Connect Ports</option><option value="add-support">Add Fixed Support</option></select></label>
    <label>Workplane <select data-wb="plane"><option value="XZ">XZ Plan (Y=off)</option><option value="XY">XY Elev (Z=off)</option><option value="YZ">YZ Sect (X=off)</option></select></label>
    <label>Offset (m) <input data-wb="plane-offset" type="number" step="0.1" value="0" style="width:70px"></label>
    <label>Snap (m) <input data-wb="snap-step" type="number" step="0.05" min="0.01" value="0.1" style="width:70px"></label>
    <button type="button" data-wb="cancel-tool" class="secondary">Clear Pending</button>
  </div>
  <div class="wb-viewports">
    <div data-wb="canvas" class="wb-canvas-main"></div>
    <div data-wb="canvas2-wrap" class="wb-canvas-side is-tab-hidden">
      <div class="wb-tools" style="margin:.25rem 0">
        <strong>Ortho Reference</strong>
        <select data-wb="view2"><option value="top" selected>top (XZ)</option><option value="front">front (XY)</option><option value="left">left (YZ)</option><option value="iso">iso</option></select>
      </div>
      <div data-wb="canvas2"></div>
    </div>
  </div>
  <div class="wb-status-bar">
    <p data-wb="selection">Select an analytical member or component.</p>
    <span data-wb="hover-coord" class="muted"></span>
  </div>
  <p data-wb="status" role="status">No workbench model loaded.</p>
  <details data-wb="inspector-box">
    <summary>Entity Inspector &amp; 6-DOF Releases</summary>
    <div data-wb="inspector" class="wb-inspector">No entity selected.</div>
  </details>
  <details data-wb="arrays-box">
    <summary>2D Section Array Builder (Irregular Stations, Ties, Overrides &amp; Detach)</summary>
    <div class="wb-array-grid">
      <label>Array ID <input data-wb="arr-id" value="RACK1"></label>
      <label>Template <select data-wb="arr-template"><option>Goalpost</option><option>T-Post</option><option>Cantilever</option><option>Inverted Goalpost</option><option>L-Type</option></select></label>
      <label>Plane <select data-wb="arr-plane"><option value="XY">XY (extrude Z)</option><option value="YZ">YZ (extrude X)</option><option value="XZ">XZ (extrude Y)</option></select></label>
      <label>Height (m) <input data-wb="arr-height" type="number" step="0.1" value="3.0"></label>
      <label>Width (m) <input data-wb="arr-width" type="number" step="0.1" value="2.4"></label>
      <label>Tiers <input data-wb="arr-tiers" type="number" min="1" max="6" value="1"></label>
      <label>Post Section <input data-wb="arr-post" value="UC 152x152x30"></label>
      <label>Beam Section <input data-wb="arr-beam" value="UB 203x133x25"></label>
      <label style="grid-column:span 2">Stations (comma m) <input data-wb="arr-stations" value="0, 4.5, 10, 14"></label>
      <label class="check"><input type="checkbox" data-wb="arr-ties" checked> Longitudinal Ties</label>
      <label class="check"><input type="checkbox" data-wb="arr-brace"> Knee Braces</label>
      <div class="actions"><button type="button" data-wb="arr-build">Build / Update Array</button></div>
    </div>
    <div data-wb="arr-instances" class="saved-list" style="margin-top:.5rem"></div>
  </details>
  <details data-wb="local-box">
    <summary>Saved IndexedDB Workbench Models (v2)</summary>
    <div class="wb-tools">
      <button type="button" data-wb="save-local" class="secondary">Save Workbench Locally</button>
    </div>
    <div data-wb="saved-list" class="saved-list"></div>
  </details>
  <details><summary>Editable canonical model JSON</summary><textarea data-wb="json" rows="14" aria-label="Workbench model JSON"></textarea></details>
  <details open data-wb="results-box"><summary>Analysis results and domain coverage (Equilibrium · Steel · Connections · Foundations · Sleepers)</summary><div data-wb="coverage-summary" class="wb-inspector" style="margin:.4rem 0">No analysis run yet.</div><pre data-wb="result"></pre></details>`;

  let selectedId = null;
  let rev = 0;
  let pendingStart = null;
  let secondaryEnabled = false;

  const state = (msg) => {
    q("status").textContent = msg;
  };

  function handleSelection(id) {
    selectedId = id;
    q("selection").textContent = id ? `Selected entity: ${id}` : "Select an analytical member or component.";
    view2.selectId(id);
    renderInspector();
  }

  function handleWorkplaneAction(snap, { toolMode }) {
    if (toolMode === "add-support") {
      try {
        const sup = store.addSupportAt(snap.portId || snap.xyz);
        state(`Support ${sup.id} attached on port ${sup.port_id}; re-solve required.`);
      } catch (e) {
        state(String(e.message || e));
      }
      return;
    }
    if (toolMode === "connect-ports" && snap.kind !== "port") {
      state("Connect Ports requires clicking an existing port node (green snap ring).");
      return;
    }
    if (!pendingStart) {
      pendingStart = snap;
      view.setPendingStart(snap);
      view2.setPendingStart(snap);
      state(`Start point set (${snap.portId || snap.xyz.join(", ")}); switch views freely and pick end point.`);
      return;
    }
    try {
      const a = pendingStart.portId || pendingStart.xyz;
      const b = snap.portId || snap.xyz;
      const m = store.addMemberFromCoordsOrPorts(a, b, {
        role: toolMode === "connect-ports" ? "tie" : "beam",
        section: "UB 203x133x25",
      });
      pendingStart = null;
      view.setPendingStart(null);
      view2.setPendingStart(null);
      handleSelection(m.id);
      view.selectId(m.id);
      state(`Created member ${m.id} (${m.ni_port} -> ${m.nj_port}); re-solve required.`);
    } catch (e) {
      state(String(e.message || e));
    }
  }

  const view = createSpatialView(q("canvas"), {
    onSelect: handleSelection,
    onHover: (snap) => {
      q("hover-coord").textContent = snap ? `${snap.portId ? `[${snap.portId}] ` : ""}(${snap.xyz.map((v) => v.toFixed(2)).join(", ")})` : "";
    },
    onWorkplaneClick: handleWorkplaneAction,
  });

  const view2 = createSpatialView(q("canvas2"), {
    yaw: 0,
    pitch: 90,
    width: 480,
    height: 360,
    onSelect: handleSelection,
    onHover: (snap) => {
      q("hover-coord").textContent = snap ? `${snap.portId ? `[${snap.portId}] ` : ""}(${snap.xyz.map((v) => v.toFixed(2)).join(", ")})` : "";
    },
    onWorkplaneClick: handleWorkplaneAction,
  });

  function syncWorkplaneToViews() {
    const plane = q("plane").value;
    const offset = Number(q("plane-offset").value || 0);
    const snap = Number(q("snap-step").value || 0.1);
    view.setWorkplane(plane, offset, snap);
    view2.setWorkplane(plane, offset, snap);
  }

  function populateSliceStations(model) {
    const axis = q("slice-axis").value;
    const sel = q("slice-station");
    if (axis === "all") {
      sel.innerHTML = `<option value="">All stations</option>`;
      sel.disabled = true;
      view.setSlice({ axis: "all", station: 0 });
      return;
    }
    const g = model.grid || {};
    const vals = axis === "X" ? (g.x_stations_m || []) : axis === "Y" ? (g.y_elevations_m || []) : (g.z_stations_m || []);
    const old = sel.value;
    // Cap rendered <option> DOM nodes at 160 sampled evenly across 10k+ stations to prevent select-box reflow stall
    const step = vals.length > 160 ? Math.ceil(vals.length / 160) : 1;
    const sampled = step > 1 ? vals.filter((_, idx) => idx % step === 0) : vals;
    const frag = document.createDocumentFragment();
    for (const v of sampled) {
      const opt = document.createElement("option");
      opt.value = String(v);
      opt.textContent = `${axis} = ${Number(v).toFixed(2)} m`;
      frag.append(opt);
    }
    sel.replaceChildren(frag);
    sel.disabled = !sampled.length;
    if (sampled.length) {
      sel.value = sampled.some((v) => String(v) === old) ? old : String(sampled[0]);
      view.setSlice({ axis, station: Number(sel.value), tol: 0.05 });
    }
  }

  function renderArrayInstances(model) {
    const box = q("arr-instances");
    const insts = model.array_instances || [];
    if (!insts.length) {
      box.innerHTML = `<span class="muted">No array instances yet.</span>`;
      return;
    }
    box.replaceChildren(
      ...insts.map((inst) => {
        const row = document.createElement("div");
        row.className = "saved-row";
        const ovKeys = Object.keys(inst.override_ownership || {});
        const lbl = document.createElement("span");
        lbl.textContent = `${inst.id} @ (${inst.station_xyz_m.map((v) => Number(v).toFixed(2)).join(", ")}) · ${inst.detached ? "DETACHED" : "LINKED"}${ovKeys.length ? ` · overrides:${ovKeys.length}` : ""}`;
        row.append(lbl);

        const acts = document.createElement("div");
        acts.className = "actions";
        if (!inst.detached) {
          const ovBtn = document.createElement("button");
          ovBtn.type = "button";
          ovBtn.className = "secondary";
          ovBtn.dataset.wbInstOverride = inst.id;
          ovBtn.textContent = "Override 1st Col -> UC 203";
          ovBtn.onclick = () => {
            const firstM = (store.getModel().members || []).find((m) => m.provenance?.array_instance_id === inst.id && m.role === "column")
              || (store.getModel().members || []).find((m) => m.provenance?.array_instance_id === inst.id);
            if (!firstM) return;
            store.overrideInstanceMember(inst.id, firstM.id, { section: "UC 203x203x46" });
            state(`Applied instance_override on ${firstM.id} (${inst.id}); preserved across ArrayDef edits.`);
          };

          const detBtn = document.createElement("button");
          detBtn.type = "button";
          detBtn.className = "secondary";
          detBtn.dataset.wbInstDetach = inst.id;
          detBtn.textContent = "Detach";
          detBtn.onclick = () => {
            store.detachArrayInstance(inst.id);
            state(`Detached ${inst.id} from parent ArrayDef.`);
          };
          acts.append(ovBtn, detBtn);
        }
        row.append(acts);
        return row;
      })
    );
  }

  function renderInspector() {
    const box = q("inspector");
    const m = (store.getModel().members || []).find((x) => x.id === selectedId);
    if (!m) {
      box.innerHTML = selectedId ? `Selected component: <code>${selectedId}</code> (non-member)` : "No member selected.";
      return;
    }
    const secNames = getSections().map((s) => s.name);
    if (!secNames.includes(m.section)) secNames.unshift(m.section);
    box.innerHTML = `
      <div class="wb-tools" style="margin:.25rem 0">
        <strong>${m.id}</strong> (${m.ni_port} → ${m.nj_port})
        <label>Section <input data-wb="edit-sec" list="wb-sec-list" value="${m.section}"></label>
        <datalist id="wb-sec-list">${secNames.slice(0, 120).map((s) => `<option value="${s}">`).join("")}</datalist>
        <label>Role <select data-wb="edit-role">${ROLES.map((r) => `<option${r === m.role ? " selected" : ""}>${r}</option>`).join("")}</select></label>
        <label>Rot° <input data-wb="edit-rot" type="number" step="5" value="${Number(m.rotation_deg || 0)}" style="width:64px"></label>
      </div>
      <div class="wb-tools" style="margin:.25rem 0">
        <span>End Releases:</span>
        ${REL_LABELS.map((lbl, idx) => {
          const endArr = idx < 3 ? m.releases_i : m.releases_j;
          const checked = endArr?.[REL_IDX[idx]] ? " checked" : "";
          return `<label class="check"><input type="checkbox" data-wb="rel-${lbl}"${checked}> ${lbl}</label>`;
        }).join("")}
        <button type="button" data-wb="apply-edit">Apply Member Edit</button>
        <button type="button" data-wb="delete-selected" class="secondary">Delete Member</button>
      </div>`;

    q("apply-edit").onclick = () => {
      try {
        const ri = [false, false, false, q("rel-Rxi").checked, q("rel-Ryi").checked, q("rel-Rzi").checked];
        const rj = [false, false, false, q("rel-Rxj").checked, q("rel-Ryj").checked, q("rel-Rzj").checked];
        store.updateMember(m.id, {
          section: q("edit-sec").value.trim() || m.section,
          role: q("edit-role").value,
          rotation_deg: Number(q("edit-rot").value || 0),
          releases_i: ri,
          releases_j: rj,
          pinned: ri[4] && ri[5] && rj[4] && rj[5],
        });
        state(`Updated member ${m.id}; re-solve required.`);
      } catch (e) {
        state(String(e.message || e));
      }
    };
    q("delete-selected").onclick = () => {
      store.deleteEntity(m.id);
      handleSelection(null);
      state(`Deleted member ${m.id}; re-solve required.`);
    };
  }

  function renderCoverageSummary(payload) {
    const box = q("coverage-summary");
    if (!box) return;
    if (!payload) {
      box.textContent = "No analysis run yet.";
      return;
    }
    const r = payload.result || payload;
    const rows = [];
    const addRow = (title, text) => {
      const div = document.createElement("div");
      const b = document.createElement("strong");
      b.textContent = title + ": ";
      div.append(b, document.createTextNode(text));
      rows.push(div);
    };
    const eqEntries = Object.entries(r.equilibrium_by_combo || {});
    if (eqEntries.length) {
      const maxF = Math.max(...eqEntries.map(([, v]) => Number(v.force_norm_kn || 0)));
      const allPass = eqEntries.every(([, v]) => v.status === "PASS");
      addRow("Frame Equilibrium", `${allPass ? "PASS" : "CHECK"} (${eqEntries.length} combos, max |dF|=${maxF.toExponential(2)} kN)`);
    }
    if (r.elastic_stability) {
      const ac = r.elastic_stability.alpha_cr;
      addRow("Stability & Method", `${r.p_delta_active ? "Second-Order P-Delta" : "Linear Elastic"}; alpha_cr=${ac == null ? "N/A" : Number(ac).toFixed(3)} (${r.elastic_stability.status || "?"})`);
    }
    if (r.steel_design) {
      const sd = r.steel_design;
      const nMem = Object.keys(sd.members || {}).length;
      addRow("Steel Members", `${sd.code_basis || ""} ${sd.grade || ""} — ${nMem} members, max UR=${Number(sd.max_ur || 0).toFixed(3)} (${sd.status || "?"})`);
    }
    const comp = r.component_design || {};
    const conns = Object.entries(comp.connections || {});
    if (conns.length) {
      const summary = conns.map(([id, c]) => `${id}[${c.screen_tier || c.status} UR=${Number(c.gov_ur ?? 0).toFixed(2)}${c.advisory ? " +advisory" : ""}]`).join("; ");
      addRow("Connections (Baseplates)", summary);
    }
    const founds = Object.entries(comp.foundations || {});
    if (founds.length) {
      const summary = founds.map(([id, f]) => {
        const res = f.structural_design?.strip_force_residual_kn;
        const kind = f.foundation_type || f.code_basis || "pad";
        return `${id}[${kind}:${f.status}${res != null ? ` res=${Number(res).toExponential(1)}kN` : ""}]`;
      }).join("; ");
      addRow("Foundations", summary);
    }
    const sleepers = Object.entries(comp.sleepers || {});
    if (sleepers.length) {
      const summary = sleepers.map(([id, s]) => `${id}[${s.sleeper_type || (s.basis || "").split(" ")[0] || "sleeper"}:${s.status}]`).join("; ");
      addRow("Sleepers", summary);
    }
    if (!rows.length) {
      box.textContent = "Result received (inspect raw JSON below).";
    } else {
      box.replaceChildren(...rows);
    }
  }

  async function refreshSavedWorkbenches() {
    const listBox = q("saved-list");
    const rows = await listWorkbenchesLocal();
    if (!rows.length) {
      listBox.innerHTML = `<span class="muted">No saved workbenches yet.</span>`;
      return;
    }
    listBox.replaceChildren(
      ...rows.map((r) => {
        const row = document.createElement("div");
        row.className = "saved-row";
        const span = document.createElement("span");
        span.textContent = `${r.id} (${r.member_count} members, ${r.array_count} arrays)`;
        const btns = document.createElement("div");
        btns.className = "actions";
        const loadBtn = document.createElement("button");
        loadBtn.type = "button";
        loadBtn.className = "secondary";
        loadBtn.dataset.wbLoadId = r.id;
        loadBtn.textContent = "Reopen";
        loadBtn.onclick = async () => {
          const rec = await loadWorkbenchLocal(r.id);
          if (!rec?.model) return;
          store.replaceModel(rec.model, "load_local");
          q("result").textContent = "";
          state(`Reopened workbench ${r.id} from IndexedDB; solve separately.`);
        };
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "secondary";
        delBtn.textContent = "Delete";
        delBtn.onclick = async () => {
          await deleteWorkbenchLocal(r.id);
          await refreshSavedWorkbenches();
        };
        btns.append(loadBtn, delBtn);
        row.append(span, btns);
        return row;
      })
    );
  }

  const readJsonField = () => {
    const raw = JSON.parse(q("json").value);
    const m = raw.model ?? raw;
    if (m.schema !== "steel-sections/workbench-v2") throw Error("Expected workbench-v2 model JSON");
    return m;
  };

  const jsonDetails = q("json").closest("details");
  let jsonDirty = false;
  const syncJsonBox = (model) => {
    const n = model.members?.length || 0;
    if (n > 2000 && !jsonDetails?.open) {
      jsonDirty = true;
      return;
    }
    q("json").value = n > 1200 ? JSON.stringify(model) : JSON.stringify(model, null, 2);
    jsonDirty = false;
  };
  if (jsonDetails) {
    jsonDetails.addEventListener("toggle", () => {
      if (jsonDetails.open && jsonDirty) syncJsonBox(store.getModel());
    });
  }

  store.subscribe(({ model, reason, canUndo, canRedo }) => {
    rev++;
    q("undo").disabled = !canUndo;
    q("redo").disabled = !canRedo;
    syncJsonBox(model);
    q("result").textContent = "";
    renderCoverageSummary(null);
    view.setModel(model, reason !== "load" && reason !== "convert" && reason !== "load_local");
    if (secondaryEnabled) view2.setModel(model, false);
    populateSliceStations(model);
    renderArrayInstances(model);
    renderInspector();
  });

  const load = (m, msg = "Draft model loaded; solve separately.") => {
    store.replaceModel(m, "load");
    state(msg);
  };
  const run = (fn) => async () => {
    try {
      await fn();
    } catch (e) {
      const msg = String(e.message || e);
      state(msg === "Cancelled by user" ? "Analysis cancelled; ready for edit or fresh solve." : msg);
    }
  };

  q("json").oninput = () => {
    rev++;
    q("result").textContent = "";
    state("Model edited; update view and re-solve.");
  };
  q("render").onclick = run(() => {
    store.replaceModel(readJsonField(), "json_render");
    state("Draft view updated.");
  });
  q("convert").onclick = run(async () => {
    const snapshot = getTemplate();
    const token = ++rev;
    state("Converting template…");
    await start();
    const m = await call("design", { payload: { ...snapshot, command: "convert_to_workbench_v2" } });
    if (token === rev) load(m);
  });
  q("example").onchange = run(async () => {
    const name = q("example").value;
    if (!name) return;
    state(`Loading prototype ${name}…`);
    const resp = await fetch(`../data/examples/${name}.json`);
    if (!resp.ok) throw new Error(`Failed to fetch example ${name} (HTTP ${resp.status})`);
    const raw = await resp.json();
    load(raw.model ?? raw, `Loaded industrial prototype ${name}; solve separately.`);
  });
  q("file").onchange = run(async () => {
    const f = q("file").files[0];
    if (!f) return;
    if (q("example")) q("example").value = "";
    const raw = JSON.parse(await f.text());
    load(raw.model ?? raw);
  });
  q("solve").onclick = run(async () => {
    const m = store.getModel().members?.length || store.getModel().sleepers?.length || store.getModel().foundations?.length
      ? store.getModel()
      : readJsonField();
    const token = ++rev;
    const method = q("method")?.value || "linear";
    q("result").textContent = "";
    state("Analysing…");
    await start();
    const result = await call(
      "design",
      { payload: { command: m.members?.length ? "workbench_solve" : "workbench_component_screen", analysis_method: method, workbench: m } },
      (phase) => { if (token === rev) state(phase); }
    );
    if (token !== rev) return;
    q("result").textContent = JSON.stringify(result, null, 2);
    renderCoverageSummary(result);
    state("Analysis returned. Review equilibrium, stability, and component coverage; not a design approval.");
  });
  q("cancel").onclick = () => {
    rev++;
    cancel("Cancelled by user");
    state("Analysis cancelled; ready for edit or fresh solve.");
  };
  q("save").onclick = run(() => {
    const m = (!jsonDirty && q("json").value.trim()) ? readJsonField() : store.getModel();
    const blob = new Blob([JSON.stringify(m, null, 2)], { type: "application/json" });
    const href = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = href;
    a.download = "workbench-v2.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(href), 2000);
  });
  q("undo").onclick = () => {
    if (store.undo()) state("Undid last workbench edit; re-solve required.");
  };
  q("redo").onclick = () => {
    if (store.redo()) state("Redid workbench edit; re-solve required.");
  };
  q("view").onchange = () => view.view(q("view").value);
  q("view2").onchange = () => view2.view(q("view2").value);
  q("fit").onclick = () => {
    view.fit();
    if (secondaryEnabled) view2.fit();
  };
  q("plus").onclick = () => view.zoom(1.25);
  q("minus").onclick = () => view.zoom(0.8);
  q("dual-toggle").onclick = () => {
    secondaryEnabled = !secondaryEnabled;
    q("canvas2-wrap").classList.toggle("is-tab-hidden", !secondaryEnabled);
    if (secondaryEnabled) {
      view2.setModel(store.getModel(), false);
      view2.view(q("view2").value);
    }
  };
  q("slice-axis").onchange = () => populateSliceStations(store.getModel());
  q("slice-station").onchange = () => {
    view.setSlice({ axis: q("slice-axis").value, station: Number(q("slice-station").value), tol: 0.05 });
  };
  q("tool").onchange = () => {
    pendingStart = null;
    view.setPendingStart(null);
    view2.setPendingStart(null);
    syncWorkplaneToViews();
    view.setTool(q("tool").value);
    view2.setTool(q("tool").value);
  };
  q("plane").onchange = syncWorkplaneToViews;
  q("plane-offset").onchange = syncWorkplaneToViews;
  q("snap-step").onchange = syncWorkplaneToViews;
  q("cancel-tool").onclick = () => {
    pendingStart = null;
    view.setPendingStart(null);
    view2.setPendingStart(null);
    state("Cleared pending connection start point.");
  };
  q("arr-build").onclick = run(() => {
    const stations = q("arr-stations")
      .value.split(",")
      .map((s) => Number(s.trim()))
      .filter(Number.isFinite);
    const id = store.buildSectionArray(
      {
        id: q("arr-id").value.trim() || "RACK1",
        template_id: q("arr-template").value,
        plane: q("arr-plane").value,
        parameters: {
          height_m: Number(q("arr-height").value || 3),
          width_m: Number(q("arr-width").value || 2.4),
          tiers: Number(q("arr-tiers").value || 1),
          post_section: q("arr-post").value.trim() || "UC 152x152x30",
          beam_section: q("arr-beam").value.trim() || "UB 203x133x25",
          use_knee_brace: q("arr-brace").checked,
        },
      },
      stations,
      { connect_ties: q("arr-ties").checked }
    );
    state(`Built Section Array ${id} (${stations.length} stations); solve separately.`);
  });
  q("save-local").onclick = run(async () => {
    const m = store.getModel();
    await saveWorkbenchLocal(m.project_id || "WB-01", m);
    await refreshSavedWorkbenches();
    state(`Saved workbench ${m.project_id || "WB-01"} locally to IndexedDB.`);
  });

  syncWorkplaneToViews();
  refreshSavedWorkbenches().catch(() => {});

  return {
    getStore: () => store,
    getView: () => view,
    getView2: () => view2,
  };
}
