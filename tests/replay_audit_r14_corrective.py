"""Audit R14: actual browser source integrity, physical member edits and D/L controls."""
import argparse, functools, http.server, json, math, os, threading, subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
ROOT=Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[];receipt={}
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");expect(page.locator("#catalogue-status")).to_contain_text("usReference: 8 US manufacturer W-shape elastic references",timeout=60000)
  receipt["catalogue_status"]=page.locator("#catalogue-status").inner_text();page.screenshot(path=a.evidence/"01-catalogue-ready.png")
  page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q("json").input_value())
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  def nav(stage,key):page.locator(f'[data-ux-stage="{stage}"]').click();page.locator(f'[data-hud="{key}"]').click()
  def load(raw,name):
   path=a.evidence/(name+".json");path.write_text(json.dumps(raw));q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
  def select(id):q("entity-kind").select_option("members");q("entity-id").fill(id);q("find-entity").click();q("tool").select_option("select")
  def solve(name):
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download(timeout=180000) as dl:q("download-result").click()
   path=a.evidence/(name+"-result.json");dl.value.save_as(path);return json.loads(path.read_text())["result"]
  # Actual New member authoring on a generated array port, independent new tip.
  src=json.loads((a.site/"data/examples/T1_2Tier_Rack_BS5950.json").read_text());load(src,"source-T1");nav("model","create-member-box");f=q("create-member-editor")
  f.get_by_label("i existing port ID (blank = new XYZ)").fill("RACK1_S1__L1")
  f.get_by_label("Coordinate input units").select_option("m")
  for axis,v in zip("XYZ",[-2,2.75,0]):f.get_by_label(f"j {axis} (m)",exact=True).fill(str(v))
  f.get_by_label("Coordinate input units").select_option("mm");expect(f.get_by_label("j X (mm)",exact=True)).to_have_value("-2000")
  f.get_by_label("Section designation").select_option("UB 127x76x13");f.get_by_role("button",name="Create exact member",exact=True).click();expect(q("status")).to_contain_text("Created")
  created=model();branch=created["members"][-1];id=branch["id"];assert branch["ni_port"]=="RACK1_S1__L1" and branch["provenance"]["source"]=="exact_canvas_authoring"
  select(id);nav("loads","member-loads-box");box=q("member-loads").locator("[data-line-load-editor]");box.locator("summary").click();box.get_by_role("button",name="Add native line load").click();box.get_by_label("Line start (mm)",exact=True).fill("0");box.get_by_label("Station input units").select_option("m");box.get_by_label("Line end (m)",exact=True).fill("2");box.get_by_label("Station input units").select_option("mm");expect(box.get_by_label("Line end (mm)",exact=True)).to_have_value("2000");box.get_by_label("Line case",exact=True).fill("L");box.get_by_label("Line start Y (kN/m)",exact=True).fill("-3");box.get_by_label("Line end Y (kN/m)",exact=True).fill("-3");box.get_by_role("button",name="Apply line load",exact=True).click();expect(q("status")).to_contain_text("Saved line")
  loaded=model();select(id);nav("model","inspector-box");q("insp-size-up").click();expect(q("status")).to_contain_text("Assigned")
  assert next(x for x in model()["members"] if x["id"]==id)["section"]!="UB 127x76x13"
  q("mini-toolbar").get_by_label("Quick assign section").select_option("UB 254x146x31");expect(q("status")).to_contain_text("Assigned UB 254x146x31")
  q("draw-family").select_option("UB");q("draw-section").select_option("UB 203x133x25");assert q("tool").input_value()=="select"
  q("brush-apply-selected").click();expect(q("status")).to_contain_text("Assigned UB 203x133x25")
  q("edit-sec").fill("UB 305x165x40");q("apply-edit").click();expect(q("status")).to_contain_text("Updated member")
  q("mini-toolbar").get_by_role("button",name="Pin both",exact=True).click();expect(q("status")).to_contain_text("Applied pin-both")
  pinned=model();m=next(x for x in pinned["members"] if x["id"]==id);assert m["section"]=="UB 305x165x40" and m["releases_i"][4:]==[True,True] and m["releases_j"][4:]==[True,True] and not m["pinned"]
  for key in ("array_instances","array_defs","joint_ports","supports","interface_loads","member_line_loads"):assert pinned[key]==loaded[key],key
  page.screenshot(path=a.evidence/"02-independent-branch-resized.png")
  # Reset cancellation and exact undo after explicit whole-project confirmation.
  page.once("dialog",lambda dlg:dlg.dismiss());q("new-model").click();assert model()==pinned
  page.once("dialog",lambda dlg:dlg.accept());q("new-model").click();expect(q("status")).to_contain_text("Blank workbench");assert model()["members"]==[] and not model().get("member_line_loads") and not model()["array_instances"]
  q("undo").click();assert model()==pinned
  receipt["member_edit"]={"member":id,"four_section_routes":True,"releases":m["releases_i"],"line_loads_unchanged":True,"array_ownership_unchanged":True,"cancel_reset_unchanged":True,"confirmed_reset_undo_exact":True,"brush_browse_preserves_tool":True}
  # Native WASM D+L example, independent statics: 2 m uniform load, support force and moment both 2*(factorD+3*factorL).
  raw=json.loads((ROOT/"tests/fixtures/shear-frame-cantilever.json").read_text())["model"];raw["interface_loads"]=[];raw["metadata"]["include_self_weight"]=False;raw["load_combinations"]=None
  raw["member_line_loads"]=[{"id":"AUDIT-GRAVITY","member_id":"M","axes":"global","start_ratio":0,"end_ratio":1,"actions_by_case":{"D":{"start_kn_m":[0,-1,0],"end_kn_m":[0,-1,0]}}}]
  raw["members"][0]["is_cantilever"]=True
  results=[]
  for code,ident,want in [("BS5950_BS8110_LEGACY","BS5950_GRAVITY_DL",12.4),("EUROCODE_EN1993_EN1992","EN1990_EQ610_GRAVITY_DL",11.7)]:
   raw["code_basis"]=code;load(raw,ident);select("M");nav("loads","member-loads-box");area=q("member-loads").locator("[data-area-load-editor]");area.locator("summary").click();area.get_by_label("Area pressure (kN/m2), downward").fill("4");area.get_by_label("Tributary width per selected member (m)").fill(".75");area.get_by_label("Area load case").fill("L");area.get_by_label("Tributary area review/source").fill("Synthetic reviewed .75 m access deck tributary");area.get_by_role("button",name="Preview area to native line loads").click();expect(area).to_contain_text("signed FY -6.000 kN");area.get_by_role("button",name="Apply reviewed area loads").click();expect(q("status")).to_contain_text("Applied reviewed tributary area loads");assert model()["member_line_loads"][-1]["actions_by_case"]["L"]["start_kn_m"]==[0,-3,0];old=solve(ident+"-legacy");assert old["load_case_coverage"]["omitted_from_all"]==["L"] and old["load_case_coverage"]["design_basis_status"]=="HOLD_INCOMPLETE_ACTION_COVERAGE"
   expect(q("result-headline")).to_contain_text("DIAGNOSTIC ONLY: excluded actual load cases L");nav("project","settings-box");untouched=model();page.once("dialog",lambda dlg:dlg.accept());q("gravity-pair-stage").click();expect(q("gravity-pair-status")).to_contain_text("Staged adverse gravity pair only");assert model()==untouched
   q("project-settings").get_by_role("button",name="Apply project settings",exact=True).click();expect(q("status")).to_contain_text("Project settings applied");assert model()["metadata"]["reviewed_gravity_pair"]["code_basis"]==code
   r=solve(ident+"-reviewed");actual=r["reactions"]["A"]["ULS_combos"][ident+"_ULS"];serv=r["reactions"]["A"]["SLS_combos"][ident+"_SLS"]
   for key in ("Fy_kn","Mz_knm"):assert math.isclose(actual[key],want,abs_tol=1e-7),(code,key,actual);assert math.isclose(serv[key],8.,abs_tol=1e-7),(code,key,serv)
   assert r["load_case_coverage"]["gravity_pair"]["status"]=="MATCHED_DECLARED_GRAVITY_PAIR" and not r["load_case_coverage"]["omitted_from_all"]
   assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values());results.append({"code":code,"legacy_omitted":["L"],"expected_uls_F_M":want,"actual_uls":actual,"actual_sls":serv,"basis":r["load_case_coverage"]});page.screenshot(path=a.evidence/(ident+"-results.png"))
  receipt["gravity_pairs"]=results
  q("canvas-result-overlay").select_option("utilization_heat");expect(q("heat-disclosure")).to_be_visible();before_height=q("canvas").bounding_box()["height"];q("heat-disclosure").locator("summary").click();expect(q("heat-legend")).to_be_hidden();after_height=q("canvas").bounding_box()["height"];assert after_height>=before_height;receipt["legend"]={"expanded_height":before_height,"collapsed_height":after_height};q("heat-disclosure").locator("summary").click()
  nav("review","uxml-current-panel");u=lambda k:page.locator(f'[data-uxml-current="{k}"]');u("preview").click();expect(u("ga")).to_be_enabled(timeout=120000);expect(u("ga-preview")).to_be_visible();page.wait_for_function("document.querySelector('[data-uxml-current=ga-preview] img').naturalWidth>0");page.screenshot(path=a.evidence/"03-inline-ga.png")
  with page.expect_download() as dl:u("ga").click()
  dl.value.save_as(a.evidence/"workpoint-ga.svg");assert (a.evidence/"workpoint-ga.svg") .read_text(encoding="utf8").lstrip().startswith(("<svg","<?xml"))
  q("undo").click();expect(u("ga-preview")).to_be_hidden();receipt["inline_ga"]={"loaded_image":True,"download":True,"stale_hidden":True}
  # Same reviewed pressure in three load-level contracts: source-custodied wind only.
  fixtures=json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/r14_us_wind_levels.mjs")],cwd=ROOT,text=True));wind=[]
  for f in fixtures:
   raw=f["model"];level=f["level"];load(raw,"US-wind-"+level);r=solve("US-wind-"+level);F=1.25*1.2*.1683*3
   for g,combs in raw["load_combinations"].items():
    for c,fs in combs.items():
     actual=r["reactions"]["N0"][g+"_combos"][c];assert math.isclose(actual["Fx_kn"],-F*fs.get("ENVW_TEST",0),abs_tol=1e-7);assert math.isclose(actual["Mz_knm"],F*1.5*fs.get("ENVW_TEST",0),abs_tol=1e-7);assert r["equilibrium_by_combo"][c]["status"]=="PASS"
   wind.append({"level":level,"case_register":raw["load_combinations"],"base_force_kn":F,"base_moment_knm":1.5*F,"equilibrium_checks":len(r["equilibrium_by_combo"])})
  receipt["us_reviewed_wind_levels"]=wind
  # Actual symmetric SHS frame through visible modal comparison UI (two alternative bases separately in native tests).
  raw=json.loads((ROOT/"tests/fixtures/shear-frame-cantilever.json").read_text())["model"];raw["interface_loads"]=[];raw["metadata"]["include_self_weight"]=False;raw["load_combinations"]={"ULS":{"C":{"D":1}},"SLS":{"S":{"D":1}}};raw["grid"]={"x_stations_m":[0],"y_elevations_m":[0,2],"z_stations_m":[0]}
  raw["joint_ports"][1]["xyz_m"]=[0,2,0];mm=raw["members"][0];mm.update(xj_m=0,yj_m=2,zj_m=0,section="SHS 100x100x8",role="column",is_cantilever=True);raw["supports"].append({"id":"SB","port_id":"B","xyz_m":[0,2,0],"orientation":"floor_post","restraint_6dof":[False,True,False,False,True,False]})
  load(raw,"symmetric-modal");before=model();legacy=q("method").input_value();nav("analyze","shear-panel");q("shear-method").select_option("modal_spectrum_3d");q("modal-formulation").select_option("euler_bernoulli");q("shear-combination").select_option("C");q("shear-subdivisions").select_option("1");q("modal-steel").uncheck();q("modal-masses").fill('{"B":1000}');q("modal-source").fill("Synthetic symmetric tip mass, flat X spectrum; not project hazard");q("modal-damping").fill("0.05");q("modal-spectra").fill('{"X":[[0,1],[100,1]]}');q("modal-direction").select_option("SRSS");modal=[]
  for count,method,expected in [(1,"CQC","HOLD_INCOMPLETE_REPEATED_MODE_CLUSTER"),(2,"SRSS","HOLD_BASIS_DEPENDENT_SRSS"),(2,"CQC","REVIEW_ONLY")]:
   q("modal-count").fill(str(count));q("modal-combine").select_option(method);q("shear-run").click();expect(q("shear-status")).to_contain_text(expected,timeout=180000)
   with page.expect_download() as dl:q("shear-download").click()
   path=a.evidence/(f"modal-{count}-{method}.json");dl.value.save_as(path);r=json.loads(path.read_text());assert r["spectrum_qualification"]==expected and r["mode_selection"]["requested_count"]==count
   if count==1:assert not r["spectrum_directions"] and not r["mode_selection"]["cutoff_complete"]
   elif method=="SRSS":assert r["spectrum_directions"]["X"]["peak_qualification"]=="DIAGNOSTIC_ONLY_BASIS_DEPENDENT_SRSS"
   else:
    x=r["spectrum_directions"]["X"];assert math.isclose(x["base_shear_peak_kn"],1,abs_tol=1e-10) and math.isclose(x["node_peak_m_rad"]["B"][0],8/(3*205e6*4e-6),abs_tol=1e-9) and abs(x["node_peak_m_rad"]["B"][2])<1e-8
   assert model()==before and q("method").input_value()==legacy;modal.append({"count":count,"combination":method,"status":expected});page.screenshot(path=a.evidence/(f"modal-{count}-{method}.png"))
  receipt["symmetric_modal"]=modal;assert not errors,errors;receipt["page_errors"]=errors
  (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt),flush=True);b.close()
finally:s.shutdown()
