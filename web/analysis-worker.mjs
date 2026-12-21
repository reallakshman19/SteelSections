// Real compute adapter for static hosting; no substitute solver or simulated outputs.
// Supply pinned Pyodide module/index URL and optional steel-bundle.zip from host configuration.
let engine;
const sourcePaths = [
  "core/__init__.py",
  "core/analysis_settings.py",
  "core/anchor_group.py",
  "core/auto_sizer.py",
  "core/batch_designer.py",
  "core/batch_transport.py",
  "core/bs5950_baseplate.py",
  "core/bs5950_check.py",
  "core/bs5950_welds.py",
  "core/bs8110_footing.py",
  "core/bs_sections.py",
  "core/contact_polygon.py",
  "core/design_api.py",
  "core/empirical_reference.py",
  "core/engineering_db.py",
  "core/eta_group.py",
  "core/eta_reference.py",
  "core/eurocode_check.py",
  "core/flexible_plate.py",
  "core/footing_actions.py",
  "core/foundation_detail.py",
  "core/frame_solver.py",
  "core/frame_stability.py",
  "core/frame_topology.py",
  "core/input_rows.py",
  "core/ltb_solver.py",
  "core/member_deflection.py",
  "core/member_orientation.py",
  "core/open_section_warping.py",
  "core/plate2d.py",
  "core/plate_contact.py",
  "core/plate_strip_reference.py",
  "core/rc_section.py",
  "core/report_generator.py",
  "core/signed_actions.py",
  "core/solve_api.py",
  "core/starter_bars.py",
  "core/strip_actions.py",
  "core/svg_schematic.py",
  "core/template_converter.py",
  "core/weld_geometry.py",
  "core/weld_path.py",
  "core/workbench_schema.py",
  "core/workbench_solver.py",
  "core/workbench_validation.py",
  "core/workbench_actions.py",
  "core/workbench_arrays.py",
  "core/workbench_foundation.py",
  "core/workbench_sleeper.py",
  "core/spatial_axes.py",
  "data/anchors_eta_catalog.json",
  "data/bs_sections_catalog.csv",
  "data/materials_catalog.json",
  "data/examples/T1_2Tier_Rack_BS5950.json",
  "data/examples/T2_Mixed_Sleeper_Corridor_EC3.json",
  "data/examples/T3_Equipment_Combined_Footing_Plate2D_EC3.json"
];

async function loadCoreFiles(data) {
  engine.FS.mkdirTree("/steel/core");
  engine.FS.mkdirTree("/steel/data");
  if (data.bundleURL) {
    try {
      const resp = await fetch(data.bundleURL);
      if (resp.ok) {
        engine.unpackArchive(await resp.arrayBuffer(), "zip", { extractDir: "/steel" });
        return "bundle";
      }
    } catch {
      // Fall back to direct core/data file fetches during unbundled local preview.
    }
  }
  const files = await Promise.all(
    sourcePaths.map(async (path) => {
      const response = await fetch(new URL(path, data.sourceBaseURL));
      if (!response.ok) throw Error("Source fetch failed: " + path);
      return [path, new Uint8Array(await response.arrayBuffer())];
    })
  );
  for (const [path, bytes] of files) {
    engine.FS.writeFile("/steel/" + path, bytes);
  }
  return "files";
}

self.onmessage = async ({ data }) => {
  const { id, kind } = data;
  try {
    if (kind === "init") {
      const { loadPyodide } = await import(data.pyodideModule);
      engine = await loadPyodide({ indexURL: data.indexURL });
      await engine.loadPackage(["numpy", "scipy", "micropip"]);
      engine.globals.set(
        "wheel_sources",
        JSON.stringify(data.wheelURLs ?? ["PyniteFEA==3.3.0", "prettytable==3.19.0", "wcwidth==0.2.13"])
      );
      await engine.runPythonAsync("import micropip, json\nawait micropip.install(json.loads(wheel_sources), deps=False)");
      const sourceMode = await loadCoreFiles(data);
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
from core.solve_api import solve_json
from core.design_api import design_json
`);
      self.postMessage({ id, kind: "ready", sourceMode });
    } else if (kind === "solve" || kind === "design") {
      if (!engine) throw Error("Worker has not loaded");
      self.postMessage({ id, kind: "progress", phase: kind === "solve" ? "Compiling FE model & solving..." : "Running engineering solver & checks..." });
      engine.globals.set("request_json",JSON.stringify(data.payload));
      const answer=JSON.parse(engine.runPython(kind==="solve"?"solve_json(request_json)":"design_json(request_json)"));
      self.postMessage({ id, kind: "progress", phase: "Finalizing results..." });
      self.postMessage({id,kind:"result",answer});
    } else throw Error("Unsupported worker request");
  } catch (e) {
    self.postMessage({id,kind:"error",message:String(e)});
  }
};
