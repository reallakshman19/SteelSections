"""Actual browser opt-in one-way frame reaction to independent sleeper screen."""
import argparse,functools,http.server,json,math,os,threading,copy
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start();errors=[]
try:
 raw=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
 raw["code_basis"]="EUROCODE_EN1993_EN1992";raw["joint_ports"][1]["xyz_m"]=[0,2,0];raw["members"][0].update(xj_m=0,yj_m=2,zj_m=0,role="column",is_cantilever=True);raw["grid"]={"x_stations_m":[0],"y_elevations_m":[0,2],"z_stations_m":[0]};raw["metadata"]["include_self_weight"]=False
 raw["interface_loads"]=[{"id":"L","label":"Synthetic 10 kN gravity and 2 kN horizontal","target_type":"port","target_id":"B","xyz_m":[0,2,0],"eccentricity_xyz_m":[0,0,0],"interface_kind":"anchor","action_reference":"target","actions_by_case":{"D":{"FY":-10,"FX":2}}}]
 raw["load_combinations"]={"ULS":{"U":{"D":1.35}},"SLS":{"S":{"D":1}}};raw["supports"][0]["sleeper_id"]="SL";raw["sleepers"]=[{"id":"SL","sleeper_type":"ground_winkler_rc","p1_xyz_m":[-1.2,-.1,0],"p2_xyz_m":[1.2,-.1,0],"width_m":.4,"depth_m":.35,"concrete_E_mpa":30000,"unit_weight_kn_m3":25,"soil_k_kn_m3":30000,"q_allow_kpa":150,"mu_soil":.35,"fcu_mpa":35,"fy_mpa":500,"cover_mm":40}]
 path=a.evidence/"linked-frame-and-sleeper.json";path.write_text(json.dumps(raw))
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q("json").input_value());page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
  def solve(name):
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as dl:q("download-result").click()
   dest=a.evidence/(name+".json");dl.value.save_as(dest);return json.loads(dest.read_text())["result"]
  initial=solve("uncoupled");assert initial["component_design"]["sleepers"]["SL"]["status"]=="NOT_EVALUATED"
  def select():
   q("entity-kind").select_option("sleepers");q("entity-id").fill("SL");q("find-entity").click();page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="sleeper-box"]').click();box=q("sleeper-transfer").locator("[data-sleeper-transfer]");box.locator("summary").click();return box
  box=select();expect(box).to_contain_text("0.1000");prior=model();box.get_by_label("Transfer datum/source review").fill("Reviewed synthetic support seat centreline and direct loads distinct");box.get_by_role("button",name="Apply reviewed one-way transfer").click();expect(box).to_contain_text("Explicitly review");assert model()==prior
  box.get_by_label("Confirm linked support seats and distinct direct sleeper loads").check();box.get_by_role("button",name="Apply reviewed one-way transfer").click();expect(q("status")).to_contain_text("Reviewed one-way sleeper reaction transfer");reviewed=model();assert reviewed["members"]==prior["members"] and reviewed["supports"]==prior["supports"] and reviewed["interface_loads"]==prior["interface_loads"]
  result=solve("exact-reviewed-transfer");assert result["reactions"]==initial["reactions"]
  slab=result["component_design"]["sleepers"]["SL"];transfer=slab["reaction_transfer"];assert transfer["status"]=="REPORTED_ONE_WAY_REVIEW_ONLY" and transfer["scope"]=="ONE_WAY_NO_FRAME_FEEDBACK"
  for c in transfer["cases"]:
   factor=1.35 if c["group"]=="ULS" else 1.;assert math.isclose(c["sleeper_action_at_target"]["FY"],-10*factor,abs_tol=1e-7);assert math.isclose(c["sleeper_action_at_target"]["FX"],2*factor,abs_tol=1e-7);assert math.isclose(c["sleeper_action_at_target"]["MZ"],-4.2*factor,abs_tol=1e-7);assert c["moment_transport_residual_knm"]<1e-9;screen=slab["cases"][c["combo_id"]];assert screen["force_residual_kn"]<1e-6 and screen["moment_residual_knm"]<1e-6
  box=select();expect(box).to_contain_text("REPORTED_ONE_WAY_REVIEW_ONLY");page.screenshot(path=a.evidence/"01-reviewed-transfer.png")
  with page.expect_download() as dl:box.get_by_role("button",name="Download current transfer receipt JSON").click()
  dest=a.evidence/"transfer.json";dl.value.save_as(dest);assert json.loads(dest.read_text())==transfer
  # Add a duplicate-looking current row after prior explicit no-direct-load review.
  changed=copy.deepcopy(reviewed);changed["interface_loads"].append({"id":"DIRECT","label":"Unreviewed duplicate-looking row","target_type":"sleeper","target_id":"SL","xyz_m":[0,-.1,0],"station_ratio":.5,"interface_kind":"anchor","action_reference":"target","eccentricity_xyz_m":[0,0,0],"actions_by_case":{"D":{"FY":-10}}});path=a.evidence/"stale-direct-load.json";path.write_text(json.dumps(changed));q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded");held=solve("stale-direct-held");z=held["component_design"]["sleepers"]["SL"];assert z["reaction_transfer"]["status"]=="HOLD" and not z["cases"] and held["reactions"]==initial["reactions"]
  box=select();expect(box).to_contain_text("STALE review");expect(box).to_contain_text("Unreviewed duplicate-looking row");page.screenshot(path=a.evidence/"02-direct-load-hold.png")
  changed["interface_loads"][-1]["label"]="Independent direct installation load";changed["interface_loads"][-1]["actions_by_case"]["D"]["FY"]=-5;path=a.evidence/"distinct-direct-load.json";path.write_text(json.dumps(changed));q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded");box=select();expect(box).to_contain_text("Independent direct installation load");box.get_by_label("Transfer datum/source review").fill("Reviewed separately declared 5 kN installation load, distinct from frame reactions");box.get_by_label("Confirm linked support seats and distinct direct sleeper loads").check();box.get_by_role("button",name="Apply reviewed one-way transfer").click();expect(q("status")).to_contain_text("Reviewed one-way sleeper reaction transfer");separate=solve("distinct-direct-reviewed");z=separate["component_design"]["sleepers"]["SL"];assert separate["reactions"]==initial["reactions"] and z["reaction_transfer"]["status"]=="REPORTED_ONE_WAY_REVIEW_ONLY" and z["reaction_transfer"]["direct_load_count"]==1 and z["cases"]["U"]["max_pressure_kpa"]>slab["cases"]["U"]["max_pressure_kpa"]
  assert not errors,errors;receipt={"case_count":len(transfer["cases"]),"frame_reactions_unchanged":True,"moment_transport_and_Winkler_equilibrium":True,"review_confirmation_required":True,"direct_load_change_holds_only_transfer":True,"distinct_source_reconfirmed":True,"receipt_download_exact":True,"scope":transfer["scope"],"page_errors":errors};(a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));b.close()
finally:s.shutdown()
