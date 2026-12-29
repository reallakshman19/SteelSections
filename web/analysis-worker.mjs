// Real compute adapter for static hosting; no substitute solver or simulated outputs.
// Supply pinned Pyodide and the content-addressed solver ZIP; null explicitly selects source preview.
import {loadRustSolver} from "./rust-solver.mjs";

let engine;
let rustConfig;
let rustSolver;
let initialized = false;
const sourcePaths = [
  "core/__init__.py",
  "core/aisc_benchmark_sections.py",
  "core/analysis_settings.py",
  "core/anchor_group.py",
  "core/auto_sizer.py",
  "core/batch_designer.py",
  "core/batch_transport.py",
  "core/bentley_benchmark_register.py",
  "core/bs5950_baseplate.py",
  "core/bs5950_check.py",
  "core/bs5950_welds.py",
  "core/bs8110_footing.py",
  "core/bs_sections.py",
  "core/clause_registry.py",
  "core/contact_polygon.py",
  "core/design_api.py",
  "core/ec3_baseplate.py",
  "core/empirical_reference.py",
  "core/engineering_db.py",
  "core/engineering_status.py",
  "core/environmental_external_contract.py",
  "core/environmental_factor_review.py",
  "core/environmental_seismic_contract.py",
  "core/environmental_wind_contract.py",
  "core/eta_group.py",
  "core/eta_reference.py",
  "core/eurocode_check.py",
  "core/flexible_plate.py",
  "core/footing_actions.py",
  "core/foundation_detail.py",
  "core/foundation_punching.py",
  "core/foundation_resistance.py",
  "core/foundation_stability.py",
  "core/frame_solver.py",
  "core/frame_stability.py",
  "core/frame_topology.py",
  "core/industrial_benchmark_register.py",
  "core/industrial_qualification_register.py",
  "core/input_rows.py",
  "core/ltb_solver.py",
  "core/material_stiffness_basis.py",
  "core/member_deflection.py",
  "core/member_diagram_fields.py",
  "core/member_line_load.py",
  "core/member_orientation.py",
  "core/open_section_warping.py",
  "core/plate2d.py",
  "core/plate_contact.py",
  "core/plate_strip_reference.py",
  "core/published_supplement.py",
  "core/pynite_rust.py",
  "core/rc_section.py",
  "core/report_generator.py",
  "core/rust_backend.py",
  "core/signed_actions.py",
  "core/solve_api.py",
  "core/spatial_axes.py",
  "core/staad_european_sections.py",
  "core/staad_export.py",
  "core/staad_import.py",
  "core/staad_import_actions.py",
  "core/staad_import_design.py",
  "core/staad_import_load_generation.py",
  "core/staad_import_mapping.py",
  "core/staad_import_shear.py",
  "core/staad_import_solver.py",
  "core/staad_import_workbench.py",
  "core/starter_bars.py",
  "core/strip_actions.py",
  "core/svg_schematic.py",
  "core/template_converter.py",
  "core/trench_rc_combined.py",
  "core/trench_rc_detailing.py",
  "core/trench_rc_review_witness.py",
  "core/trench_rc_shear.py",
  "core/trench_shell.py",
  "core/us_aci_base_binding.py",
  "core/us_aci_base_limits.py",
  "core/us_aci_breakout.py",
  "core/us_aci_esr_group.py",
  "core/us_aci_foundation_binding.py",
  "core/us_aci_foundation_limits.py",
  "core/us_aci_group_binding.py",
  "core/us_aci_product_limits.py",
  "core/us_aci_sleeper_binding.py",
  "core/us_aci_support_actions.py",
  "core/us_asce_combinations.py",
  "core/us_asce_directional.py",
  "core/us_asce_seismic.py",
  "core/us_asce_wind.py",
  "core/us_binding_basis.py",
  "core/us_chapter_c.py",
  "core/us_code_basis.py",
  "core/us_flexure.py",
  "core/us_flexure_torsion.py",
  "core/us_g2_binding.py",
  "core/us_h1_bounds.py",
  "core/us_h1b16.py",
  "core/us_h3_combined.py",
  "core/us_h3_round.py",
  "core/us_h_binding.py",
  "core/us_interaction.py",
  "core/us_joint_limits.py",
  "core/us_ltb_segments.py",
  "core/us_member_binding.py",
  "core/us_member_eg.py",
  "core/us_shear_extended.py",
  "core/us_source_intake.py",
  "core/weld_geometry.py",
  "core/weld_path.py",
  "core/workbench_actions.py",
  "core/workbench_arrays.py",
  "core/workbench_banded_wind.py",
  "core/workbench_check_receipt.py",
  "core/workbench_corot_3d.py",
  "core/workbench_corot_joints_3d.py",
  "core/workbench_coupled_sleeper.py",
  "core/workbench_foundation.py",
  "core/workbench_joint_connections.py",
  "core/workbench_modal_3d.py",
  "core/workbench_p_delta.py",
  "core/workbench_physical_stub.py",
  "core/workbench_pipe_custody.py",
  "core/workbench_raw_contract.py",
  "core/workbench_rust.py",
  "core/workbench_rust_soil.py",
  "core/workbench_schema.py",
  "core/workbench_serviceability.py",
  "core/workbench_shear_3d.py",
  "core/workbench_shear_frame.py",
  "core/workbench_shear_staad.py",
  "core/workbench_sleeper.py",
  "core/workbench_sleeper_transfer.py",
  "core/workbench_solver.py",
  "core/workbench_staad_rebuild.py",
  "core/workbench_timoshenko.py",
  "core/workbench_validation.py",
  "data/aisc_benchmark_manifest.json",
  "data/anchors_eta_catalog.json",
  "data/benchmarks/B5-01-public-model.json",
  "data/benchmarks/B5-02-public-model.json",
  "data/benchmarks/B5-03-public-model.json",
  "data/benchmarks/B5-04-public-model.json",
  "data/benchmarks/B5-05-public-model.json",
  "data/benchmarks/IND-EQUIPMENT-T3-frame-only.json",
  "data/benchmarks/IND-RACK-T1-frame-only.json",
  "data/bentley_benchmarks_r01.json",
  "data/bs_sections_catalog.csv",
  "data/examples/AUDIT_A5_native_member_diagrams.json",
  "data/examples/R15D_coupled_portal.json",
  "data/examples/R15D_coupled_spatial_rack.json",
  "data/examples/R16_aci_coupled_anchor.json",
  "data/examples/R16_coupled_resistance.json",
  "data/examples/R18_ACI_combined_anchor.json",
  "data/examples/R19_coupled_stability.json",
  "data/examples/R21_channel_shear.json",
  "data/examples/R21_round_hss_shear.json",
  "data/examples/R22_eccentric_bolt.json",
  "data/examples/R22_eccentric_weld.json",
  "data/examples/R23_ASCE_orthogonal_rack.json",
  "data/examples/T1_2Tier_Rack_BS5950.json",
  "data/examples/T2_Mixed_Sleeper_Corridor_EC3.json",
  "data/examples/T3_Equipment_Combined_Footing_Plate2D_EC3.json",
  "data/examples/US_ACI_RC_sleeper.json",
  "data/examples/US_ACI_anchor_interaction.json",
  "data/examples/US_ACI_square_bearing.json",
  "data/examples/US_ACI_square_pad.json",
  "data/examples/US_C1A_DAM_first_order.json",
  "data/examples/US_C1A_DAM_second_order.json",
  "data/examples/US_E4_WT7x34_E7.json",
  "data/examples/US_F3_W21x48_F3B.json",
  "data/examples/US_F6_W12x58_F5.json",
  "data/examples/US_H1_interior_maximum.json",
  "data/examples/US_H1_paired_demand_integrity.json",
  "data/examples/US_H3_combined_high_torque.json",
  "data/examples/US_H3_combined_low_torque.json",
  "data/examples/US_H3_round_HSS_handcheck.json",
  "data/examples/US_J2_longitudinal_fillet.json",
  "data/examples/US_J3_single_bearing_bolt.json",
  "data/examples/UXML_structural_detail_v21.uxml",
  "data/examples/UXML_structural_draft_nodes_v21.uxml",
  "data/examples/UXML_structural_small_v21.uxml",
  "data/generic_support_shapes_r01.json",
  "data/generic_support_shapes_r02.json",
  "data/industrial_benchmarks_r01.json",
  "data/industrial_qualification_r24.json",
  "data/material_stiffness_reference.json",
  "data/materials_catalog.json",
  "data/materials_ec3_s235.json",
  "data/published_supplement_r01.json",
  "data/published_supplement_r02.json",
  "data/published_us_reference_r01.json",
  "data/sample_batch_supports.csv",
  "data/staad_european_authoring.json",
  "data/us_aci_breakout_benchmarks_r01.json",
  "data/us_aci_esr_group_benchmarks_r01.json",
  "data/us_aci_product_limits_benchmarks_r01.json",
  "data/us_asce_seismic_witness_r01.json",
  "data/us_asce_wind_benchmarks_r01.json",
  "data/us_eg_benchmarks_r01.json",
  "data/us_f3_f6_e4_benchmarks_r01.json",
  "data/us_flexure_benchmarks_r01.json",
  "data/us_h_benchmarks_r01.json",
  "data/us_joint_limits_benchmarks_r01.json",
  "data/us_r21_shear_benchmarks.json",
  "data/us_tension_benchmarks_r01.json"
];

async function sha256(bytes) {
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
    x => x.toString(16).padStart(2, "0")).join("");
}

async function discardBadCachedBundle(url, expected) {
  // An older cache-first service worker can store a 200 response before the
  // analysis worker verifies it. Remove only this exact, proven-wrong key
  // from SteelSections caches; never clear a cache or discard other assets.
  if (!globalThis.caches) return;
  try {
    for (const name of await caches.keys()) {
      if (!name.startsWith("steelsections-static-")) continue;
      const cache = await caches.open(name);
      const hit = await cache.match(url);
      if (hit && await sha256(await hit.arrayBuffer()) !== expected) await cache.delete(url);
    }
  } catch {
    // Cache access is best effort. Bytes still must match before any solve.
  }
}

async function verifiedBundle(url) {
  const selected = new URL(url, self.location.href);
  const expected = selected.pathname.match(/-([a-f0-9]{64})\.zip$/)?.[1];
  if (selected.origin !== self.location.origin || !expected || selected.search || selected.hash) {
    throw Error("Static solver bundle must use a same-origin, versioned ZIP URL.");
  }
  if (!globalThis.crypto?.subtle) throw Error("Solver bundle verification requires HTTPS or localhost.");
  for (let attempt = 0; attempt < 2; attempt++) {
    // The first request honors already-verified offline cache use. On actual
    // mismatch, evict only the bad entry and request the same version once.
    const response = await fetch(selected, { cache: attempt ? "reload" : "default" });
    if (!response.ok) throw Error(`Versioned solver bundle unavailable (HTTP ${response.status}).`);
    const bytes = await response.arrayBuffer();
    if (await sha256(bytes) === expected) return bytes;
    await discardBadCachedBundle(selected, expected);
  }
  throw Error("Solver bundle checksum mismatch. No calculation was run.");
}

async function loadCoreFiles(data, bundleBytes) {
  engine.FS.mkdirTree("/steel/core");
  engine.FS.mkdirTree("/steel/data");
  if (bundleBytes !== null) {
    engine.unpackArchive(bundleBytes, "zip", { extractDir: "/steel" });
    return "bundle";
  }
  // Unbundled source checkout only. Never fall back after a built ZIP fails.
  const files = await Promise.all(
    sourcePaths.map(async (path) => {
      const response = await fetch(new URL(path, data.sourceBaseURL));
      if (!response.ok) throw Error("Source fetch failed: " + path);
      return [path, new Uint8Array(await response.arrayBuffer())];
    })
  );
  for (const [path, bytes] of files) {
    const target = "/steel/" + path;
    engine.FS.mkdirTree(target.slice(0, target.lastIndexOf("/")));
    engine.FS.writeFile(target, bytes);
  }
  return "files";
}

let requests = Promise.resolve();
self.onmessage = (event) => { requests = requests.then(() => handleRequest(event)); };

async function handleRequest({ data }) {
  const { id, kind } = data;
  try {
    if (kind === "init") {
      initialized = false;
      rustConfig = data.rustSolver ?? null;
      rustSolver = undefined;
      if (data.bundleURL !== null && (typeof data.bundleURL !== "string" || !data.bundleURL)) {
        throw Error("Solver configuration lacks an explicit bundle selection.");
      }
      const bundleBytes = data.bundleURL === null ? null : await verifiedBundle(data.bundleURL);
      const { loadPyodide } = await import(data.pyodideModule);
      engine = await loadPyodide({ indexURL: data.indexURL });
      await engine.loadPackage(["numpy", "scipy", "micropip"]);
      engine.globals.set(
        "wheel_sources",
        JSON.stringify(data.wheelURLs ?? ["PyniteFEA==3.3.0", "prettytable==3.19.0", "wcwidth==0.2.13"])
      );
      await engine.runPythonAsync("import micropip, json\nawait micropip.install(json.loads(wheel_sources), deps=False)");
      const sourceMode = await loadCoreFiles(data, bundleBytes);
      engine.runPython(`
import importlib.util, sys, types
sys.path.insert(0, '/steel')
if importlib.util.find_spec("matplotlib") is None:
    # PyniteFEA 3.3.0 ShearWall imports matplotlib at module import time despite SteelSections never calling ShearWall plots.
    class _TrimmedMatplotlib(types.ModuleType):
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            if name == "Rectangle":
                return lambda *a, **kw: None
            raise RuntimeError(f"matplotlib.{name} is unavailable in trimmed static SVG browser build")
    _mpl = _TrimmedMatplotlib("matplotlib")
    _mpl.__path__ = []
    _mpl.pyplot = _TrimmedMatplotlib("matplotlib.pyplot")
    _mpl.patches = _TrimmedMatplotlib("matplotlib.patches")
    sys.modules.setdefault("matplotlib", _mpl)
    sys.modules.setdefault("matplotlib.pyplot", _mpl.pyplot)
    sys.modules.setdefault("matplotlib.patches", _mpl.patches)
from core.solve_api import solve_json, write_workbench_result
from core.design_api import design_json
rust_solver_callback = None
rust_soil_callback = None
`);
      initialized = true;
      self.postMessage({ id, kind: "ready", sourceMode });
    } else if (kind === "solve" || kind === "design") {
      if (!initialized) throw Error("Worker has not loaded a verified solver.");
      self.postMessage({ id, kind: "progress", phase: kind === "solve" ? "Compiling FE model & solving..." : "Running engineering solver & checks..." });
      if ((data.payload.solver_backend === "rust" || data.payload.soil_backend === "rust") && !rustSolver) {
        self.postMessage({id, kind: "progress", phase: "Loading verified Rust solver..."});
        rustSolver = await loadRustSolver(rustConfig);
        engine.globals.set("rust_solver_callback", rustSolver.solveFrame);
        engine.globals.set("rust_soil_callback", rustSolver.solveSoil);
      }
      engine.globals.set("request_json",JSON.stringify(data.payload));
      const model = data.payload.workbench;
      const members = model?.members?.length || 0;
      const combinations = Object.keys(model?.load_combinations?.ULS || {}).length
        + Object.keys(model?.load_combinations?.SLS || {}).length;
      let answer;
      if (kind === "design" && data.payload.command === "workbench_solve" &&
          (members >= 1000 || members * combinations > 4000)) {
        const path = "/tmp/steel-complete-result.json";
        try {
          const info = JSON.parse(engine.runPython("write_workbench_result(request_json, '/tmp/steel-complete-result.json', rust_solve=rust_solver_callback, soil_solve=rust_soil_callback)"));
          const actualSize = engine.FS.stat(path).size;
          if (info.block_size !== 4*1024*1024 || !Number.isSafeInteger(info.size) ||
              info.size < 1 || actualSize !== info.size ||
              info.digests.length !== Math.ceil(info.size / info.block_size)) {
            throw Error("Incomplete full analysis export.");
          }
          self.postMessage({ id, kind:"progress", phase:"Verifying full result export..." });
          const parts = [];
          const stream = engine.FS.open(path,"r");
          try {
            for (let i=0, offset=0; offset<info.size; i++, offset+=info.block_size) {
              const bytes = new Uint8Array(Math.min(info.block_size,info.size-offset));
              if (engine.FS.read(stream,bytes,0,bytes.length,offset) !== bytes.length ||
                  await sha256(bytes) !== info.digests[i]) throw Error(`Full result block ${i+1} failed verification.`);
              parts.push(bytes);
            }
          } finally {
            engine.FS.close(stream);
          }
          const exportBlob = new Blob(parts,{type:"application/json"});
          if (exportBlob.size !== info.size) throw Error("Full result export size mismatch.");
          answer = {...info.summary, resultExport:{blob:exportBlob, sha256:info.sha256, bytes:info.size, blocks:parts.length}};
        } finally {
          if (engine.FS.analyzePath(path).exists) engine.FS.unlink(path);
        }
      } else {
        answer=JSON.parse(engine.runPython(kind==="solve"?"solve_json(request_json, rust_solve=rust_solver_callback, soil_solve=rust_soil_callback)":"design_json(request_json, rust_solve=rust_solver_callback, soil_solve=rust_soil_callback)"));
      }
      self.postMessage({ id, kind: "progress", phase: "Finalizing results..." });
      self.postMessage({id,kind:"result",answer});
    } else throw Error("Unsupported worker request");
  } catch (e) {
    self.postMessage({id,kind:"error",message:String(e)});
  }
}
