"""Actual browser mass register and signed equivalent-static inertial solve."""
import argparse,functools,http.server,json,math,os,subprocess,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
fixture=json.loads(subprocess.check_output(["node",str(Path(__file__).parent/"fixtures/seismic_ws03_fixtures.mjs")],text=True))[0]
basepath=a.evidence/"input-cantilever.json";basepath.write_text(json.dumps(fixture["base"]));errors=[]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');ss=lambda k:page.locator(f'[data-seismic="{k}"]')
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  q("file").set_input_files(basepath);expect(q("status")).to_contain_text("Draft model loaded")
  q("entity-id").fill("M0");q("find-entity").click();page.locator('[data-ux-stage="loads"]').click();page.locator('[data-hud="environmental-loads-box"]').click();q("env-seismic-tab").click()
  before=json.loads(q("json").input_value());expect(ss("source")).to_contain_text("0.2 g");assert not before["interface_loads"]
  ss("preview").click();expect(ss("state")).to_contain_text("HOLD")
  ss("canvas-steel").click();expect(ss("selected")).to_contain_text("M0")
  ss("operating-state").fill("Synthetic operation");ss("mass-review").fill("Full synthetic census and exclusions reviewed");ss("exclusions").check()
  ss("point-id").fill("ATT:P-101");ss("point-category").select_option("EQUIPMENT");ss("point-source").fill("Synthetic equipment approved mass")
  ss("point-canvas").click();expect(ss("point-target")).to_have_value("M0")
  ss("point-station").fill(".5");ss("point-mass").fill(".2");ss("point-unit").select_option("t")
  for k,v in [("offset-x","0"),("offset-y","0"),("offset-z",".25")]:ss(k).fill(v)
  for k,v in [("batch","UI_Q"),("axis-source","Explicit signed synthetic +X inertial action"),("panels","4"),("review","Reviewed equivalent-static test")]:ss(k).fill(v)
  ss("direction").select_option("+X");ss("scope-confirm").check();ss("preview").click();expect(ss("state")).to_contain_text("Uncommitted mass row")
  ss("add-point").click();expect(ss("point-register")).to_contain_text("ATT:P-101")
  ss("preview").click();expect(ss("state")).to_contain_text("Preview only")
  preview=json.loads(ss("preview-record").inner_text());steel_mass=25.2*3;sf=steel_mass*.2*9.81/1000;pf=200*.2*9.81/1000;F=sf+pf;Mz=-F*1.5;My=pf*.25
  assert preview["point_actions"]==9 and math.isclose(preview["total_mass_kg"],steel_mass+200,rel_tol=1e-10)
  assert math.isclose(preview["total_force_kN"][0],F,rel_tol=1e-10) and math.isclose(preview["total_moment_origin_kNm"][1],My,rel_tol=1e-10) and math.isclose(preview["total_moment_origin_kNm"][2],Mz,rel_tol=1e-10)
  assert json.loads(q("json").input_value())==before
  page.screenshot(path=str(a.evidence/"01-mass-preview.png"));ss("confirm").check();ss("apply").click()
  expect(q("status")).to_contain_text("Static seismic ENVS_UI_Q applied");applied=json.loads(q("json").input_value())
  assert len(applied["interface_loads"])==9 and applied["load_combinations"]==before["load_combinations"] and applied["analysis"]==before["analysis"] and applied["members"]==before["members"]
  expect(q("load-case")).to_have_value("ENVS_UI_Q");page.screenshot(path=str(a.evidence/"02-seismic-arrows.png"))
  q("solve").click();expect(q("status")).to_contain_text("Environmental seismic HOLD");expect(q("download-result")).to_be_hidden()
  ss("combinations").click();expect(q("settings-box")).to_be_visible();q("combination-staging").locator("summary").click()
  page.get_by_role("checkbox",name="Stage case ENVS_UI_Q",exact=True).check()
  page.get_by_label("Separate ULS factor",exact=True).fill("1");page.get_by_label("Separate SLS factor",exact=True).fill("1")
  page.get_by_role("button",name="Stage selected separate combinations",exact=True).click();page.get_by_role("button",name="Apply project settings",exact=True).click()
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  dl.value.save_as(a.evidence/"actual-seismic-result.json")
  out=json.loads((a.evidence/"actual-seismic-result.json").read_text())["result"];solved=json.loads(q("json").input_value());combo=next(k for k,v in solved["load_combinations"]["SLS"].items() if v.get("ENVS_UI_Q")==1)
  react=out["reactions"]["N0"]["SLS_combos"][combo];tip=out["node_displacements_all"][combo]["N1"]
  for k,want in [("Fx_kn",-F),("My_knm",-My),("Mz_knm",-Mz)]:assert math.isclose(react[k],want,rel_tol=1e-8,abs_tol=1e-9),(k,react,want)
  expected_tip=sf*3**3/(8*205e6*1.05e-5)+pf*1.5**2*(9-1.5)/(6*205e6*1.05e-5)
  assert math.isclose(tip[0],expected_tip,rel_tol=1e-7,abs_tol=1e-10)
  assert all(x["status"]=="PASS" for x in out["equilibrium_by_combo"].values()) and out["environmental_assessment"]["status"]=="PROJECT_INPUT_STATIC_SEISMIC_SCREENING_ONLY" and out["analysis_status"]!="PASS"
  page.screenshot(path=str(a.evidence/"03-seismic-result.png"))
  with page.expect_download() as dl:q("save").click()
  dl.value.save_as(a.evidence/"reviewed-seismic-model.json");saved=json.loads((a.evidence/"reviewed-seismic-model.json").read_text())
  assert saved["metadata"]["environmental_seismic_receipts"]==applied["metadata"]["environmental_seismic_receipts"]
  invalid=json.loads(json.dumps(saved));invalid["interface_loads"][-1]["actions_by_case"]["ENVS_UI_Q"]["MY"]+=1;bad=a.evidence/"edited-seismic.json";bad.write_text(json.dumps(invalid));q("file").set_input_files(bad);q("solve").click();expect(q("status")).to_contain_text("HOLD");expect(q("download-result")).to_be_hidden()
  assert not errors,errors
  (a.evidence/"ws03-seismic-receipt.json").write_text(json.dumps({"project_input_only":True,"total_mass_kg":steel_mass+200,"applied_point_actions":9,"expected_force_kN":F,"reaction":react,"expected_applied_moment_kNm":[0,My,Mz],"expected_tip_m":expected_tip,"actual_tip_m":tip[0],"equilibrium_by_combo":out["equilibrium_by_combo"],"environmental_scope":out["environmental_assessment"],"screening_status":out["analysis_status"],"preview_no_mutation":True,"uncommitted_mass_row_hold":True,"combination_omission_hold":True,"edited_action_hold":True,"save_receipt_exact":True,"page_errors":errors},indent=2))
  browser.close()
finally:s.shutdown()
