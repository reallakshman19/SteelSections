// Real compute adapter, intended for Pages; no substitute solver or simulated outputs.
// Supply pinned Pyodide module/index URL and source base URL from host configuration.
let engine;
const sourcePaths = ["core/__init__.py","core/bs_sections.py","core/frame_topology.py",
  "core/analysis_settings.py","core/member_orientation.py","core/empirical_reference.py","core/frame_solver.py","core/member_deflection.py","core/signed_actions.py","core/solve_api.py",
  "data/bs_sections_catalog.csv","core/design_api.py","core/bs5950_check.py","core/bs5950_welds.py",
  "core/bs5950_baseplate.py","core/anchor_group.py","core/plate_contact.py","core/weld_geometry.py","core/bs8110_footing.py","core/contact_polygon.py","core/footing_actions.py",
  "core/strip_actions.py","core/frame_stability.py","core/open_section_warping.py","core/eta_reference.py","core/foundation_detail.py","core/weld_path.py","core/plate_strip_reference.py","core/starter_bars.py","core/ltb_solver.py","core/flexible_plate.py","core/plate2d.py","core/eta_group.py","core/rc_section.py","core/batch_transport.py","core/auto_sizer.py","core/report_generator.py"];
self.onmessage = async ({data}) => {
  const {id, kind} = data;
  try {
    if (kind === "init") {
      const {loadPyodide}=await import(data.pyodideModule);
      engine=await loadPyodide({indexURL:data.indexURL});
      await engine.loadPackage(["numpy","scipy","matplotlib","micropip"]);
      engine.globals.set("wheel_sources",JSON.stringify(data.wheelURLs ?? ["PyniteFEA==3.3.0","prettytable==3.19.0","wcwidth==0.2.13"]));
      await engine.runPythonAsync("import micropip, json\nawait micropip.install(json.loads(wheel_sources), deps=False)");
      engine.FS.mkdirTree("/steel/core");engine.FS.mkdirTree("/steel/data");
      for (const path of sourcePaths) {
        const response=await fetch(new URL(path,data.sourceBaseURL));
        if (!response.ok) throw Error("Source fetch failed: "+path);
        engine.FS.writeFile("/steel/"+path,new Uint8Array(await response.arrayBuffer()));
      }
      engine.runPython("import sys\nsys.path.insert(0, '/steel')\nfrom core.solve_api import solve_json\nfrom core.design_api import design_json");
      self.postMessage({id,kind:"ready"});
    } else if (kind === "solve" || kind === "design") {
      if (!engine) throw Error("Worker has not loaded");
      engine.globals.set("request_json",JSON.stringify(data.payload));
      const answer=JSON.parse(engine.runPython(kind==="solve"?"solve_json(request_json)":"design_json(request_json)"));
      self.postMessage({id,kind:"result",answer});
    } else throw Error("Unsupported worker request");
  } catch (e) {
    self.postMessage({id,kind:"error",message:String(e)});
  }
};
