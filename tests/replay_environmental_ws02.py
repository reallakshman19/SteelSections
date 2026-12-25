"""Real browser authoring and solve of generated direct steel project wind."""
import argparse,functools,http.server,json,math,os,subprocess,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
fixture=json.loads(subprocess.check_output(["node",str(Path(__file__).parent/"fixtures/wind_ws02_fixtures.mjs")],text=True))[0]
basepath=a.evidence/"input-cantilever.json";basepath.write_text(json.dumps(fixture["base"]))
errors=[]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');wind=lambda k:page.locator(f'[data-wind="{k}"]')
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  q("file").set_input_files(basepath);expect(q("status")).to_contain_text("Draft model loaded")
  q("entity-id").fill("M0");q("find-entity").click();page.locator('[data-ux-stage="loads"]').click();page.locator('[data-hud="environmental-loads-box"]').click();q("env-wind-tab").click()
  before=json.loads(q("json").input_value());assert not before["interface_loads"]
  expect(wind("source")).to_contain_text("1.25 kPa")
  wind("preview").click();expect(wind("state")).to_contain_text("HOLD")
  wind("use-canvas").click();expect(wind("chosen")).to_contain_text("M0")
  for key,val in [("batch","UI_TEST"),("azimuth","0"),("coefficient","1.2"),("exposure","1"),("shielding","1"),("panels","4"),("review","Synthetic analytical wind witness; side-only")]:wind(key).fill(val)
  wind("zone-overrides").fill("M0\t1.1\tSynthetic approved height band");wind("side").check();wind("preview").click();expect(wind("state")).to_contain_text("Preview only")
  preview=json.loads(wind("preview-record").inner_text());assert preview["point_actions"]==8 and preview["projected_members"][0]["exposure_multiplier"]==1.1
  F=1.25*1.2*1.1*.1683*3;M=-F*1.5
  assert math.isclose(preview["total_force_kN"][0],F,rel_tol=1e-10)
  assert math.isclose(preview["total_moment_origin_kNm"][2],M,rel_tol=1e-10)
  assert json.loads(q("json").input_value())==before
  page.screenshot(path=str(a.evidence/"01-wind-preview.png"));wind("confirm").check();wind("apply").click()
  expect(q("status")).to_contain_text("Direct wind batch ENVW_UI_TEST applied")
  applied=json.loads(q("json").input_value());assert len(applied["interface_loads"])==8
  assert applied["load_combinations"]==before["load_combinations"] and applied["analysis"]==before["analysis"] and applied["members"]==before["members"]
  expect(q("load-case")).to_have_value("ENVW_UI_TEST")
  page.screenshot(path=str(a.evidence/"02-wind-arrows.png"));q("solve").click();expect(q("status")).to_contain_text("Environmental wind HOLD");expect(q("download-result")).to_be_hidden();print("omitted combination held",q("status").inner_text(),flush=True)
  wind("combinations").click();expect(q("settings-box")).to_be_visible();print("combination register opened",flush=True)
  q("combination-staging").locator("summary").click()
  page.get_by_role("checkbox",name="Stage case ENVW_UI_TEST",exact=True).check()
  page.get_by_label("Separate ULS factor",exact=True).fill("1");page.get_by_label("Separate SLS factor",exact=True).fill("1")
  page.get_by_role("button",name="Stage selected separate combinations",exact=True).click();print("staged reviewed cases",flush=True)
  page.get_by_role("button",name="Apply project settings",exact=True).click();print("settings",q("status").inner_text(),flush=True)
  q("solve").click();print("solve started",q("status").inner_text(),flush=True);expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  dl.value.save_as(a.evidence/"actual-wind-result.json")
  out=json.loads((a.evidence/"actual-wind-result.json").read_text())["result"]
  solved=json.loads(q("json").input_value())
  combo=next(k for k,v in solved["load_combinations"]["SLS"].items() if v.get("ENVW_UI_TEST")==1)
  react=out["reactions"]["N0"]["SLS_combos"][combo]
  assert math.isclose(react["Fx_kn"],-F,rel_tol=1e-8,abs_tol=1e-9)
  assert math.isclose(react["Mz_knm"],-M,rel_tol=1e-8,abs_tol=1e-9)
  expected=(F/3)*3**4/(8*205e6*1.05e-5)
  actual=out["node_displacements_all"][combo]["N1"][0];assert math.isclose(actual,expected,rel_tol=1e-7,abs_tol=1e-10)
  assert all(v["status"]=="PASS" for v in out["equilibrium_by_combo"].values())
  assert out["environmental_assessment"]["status"]=="PROJECT_INPUT_WIND_SCREENING_ONLY"
  assert out["analysis_status"]!="PASS"
  page.screenshot(path=str(a.evidence/"03-wind-result.png"))
  with page.expect_download() as dl:q("save").click()
  dl.value.save_as(a.evidence/"reviewed-wind-model.json")
  assert json.loads((a.evidence/"reviewed-wind-model.json").read_text())["metadata"]["environmental_wind_receipts"]==applied["metadata"]["environmental_wind_receipts"]
  # Actual raw import of changed force must refuse analysis.
  invalid=json.loads((a.evidence/"reviewed-wind-model.json").read_text());invalid["interface_loads"][0]["actions_by_case"]["ENVW_UI_TEST"]["FX"]+=1
  bad=a.evidence/"edited-wind.json";bad.write_text(json.dumps(invalid))
  q("file").set_input_files(bad);q("solve").click();expect(q("status")).to_contain_text("HOLD");expect(q("download-result")).to_be_hidden()
  assert not errors,errors
  (a.evidence/"ws02-wind-receipt.json").write_text(json.dumps({"project_input_only":True,"applied_point_actions":8,"expected_force_kN":F,"actual_reaction_Fx_kN":react["Fx_kn"],"expected_applied_moment_kNm":M,"actual_reaction_Mz_kNm":react["Mz_knm"],"expected_tip_m":expected,"actual_tip_m":actual,"equilibrium_by_combo":out["equilibrium_by_combo"],"screening_status":out["analysis_status"],"environmental_scope":out["environmental_assessment"],"preview_no_mutation":True,"combination_omission_hold":True,"edited_action_hold":True,"save_receipt_exact":True,"page_errors":errors},indent=2))
  browser.close()
finally:s.shutdown()
