"""Actual P1 desktop flow; no load generation or structural calculation change."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[];key="environmental_load_basis"
def physical(model):
    m=json.loads(json.dumps(model));m.pop("revision",None);m.setdefault("metadata",{}).pop(key,None);return m
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');env=lambda k:page.locator(f'[data-env="{k}"]')
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  q("example").select_option("T1_2Tier_Rack_BS5950");expect(q("status")).to_contain_text("Loaded industrial prototype")
  before=json.loads(q("json").input_value());assert key not in before["metadata"]
  def export_result(name):
      q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
      with page.expect_download() as dl:q("download-result").click()
      path=a.evidence/name;dl.value.save_as(path);return json.loads(path.read_text())["result"]
  base_result=export_result("before-analysis.json")
  page.locator('[data-ux-stage="loads"]').click();page.locator('[data-hud="environmental-loads-box"]').click()
  expect(q("environmental-loads-box")).to_be_visible();expect(env("state")).to_contain_text("No environmental basis recorded")
  env("preview").click();expect(env("state")).to_contain_text("HOLD");expect(env("apply")).to_be_disabled()
  assert json.loads(q("json").input_value())==before
  env("profile").select_option("PROJECT_INPUT");env("edition").fill("Synthetic project basis R1");env("jurisdiction").fill("Synthetic Oman screening")
  env("amendments").fill("Not applicable; approved supplied input only");env("authority").fill("Synthetic approved worksheet reference")
  env("classification").select_option("SELF_FOUNDED_RACK")
  env("wind-mode").select_option("APPROVED_INPUT");env("wind-value").fill("1.25");env("wind-unit").select_option("kPa");env("wind-level").select_option("SERVICE");env("wind-source").fill("Synthetic approved pressure")
  env("seismic-mode").select_option("APPROVED_INPUT");env("seismic-value").fill("0.12");env("seismic-unit").select_option("g");env("seismic-level").select_option("PROJECT_DEFINED");env("seismic-source").fill("Synthetic approved equivalent-static acceleration")
  env("review-note").fill("Scope and source reviewed; test only")
  env("preview").click();expect(env("state")).to_contain_text("Preview only");expect(env("apply")).to_be_disabled()
  assert json.loads(q("json").input_value())==before
  page.screenshot(path=str(a.evidence/"01-preview.png"))
  env("confirm").check();expect(env("apply")).to_be_enabled();env("wind-value").fill("1.26");expect(env("apply")).to_be_disabled();env("wind-value").fill("1.25")
  env("preview").click();env("confirm").check();env("apply").click();expect(env("state")).to_contain_text("RECORDED_PROJECT_INPUT_ONLY")
  after=json.loads(q("json").input_value());assert physical(before)==physical(after)
  assert after["metadata"][key]["wind"]["value"]==1.25 and after["metadata"][key]["seismic"]["value"]==0.12
  page.screenshot(path=str(a.evidence/"02-recorded.png"))
  q("undo").click();assert key not in json.loads(q("json").input_value())["metadata"];q("redo").click()
  assert json.loads(q("json").input_value())["metadata"][key]==after["metadata"][key]
  post_result=export_result("after-analysis.json")
  # Same exact engineering outputs: compare named equilibrium, reactions,
  # joint/member results and statuses; exclude only run timing metadata.
  compare_keys=["equilibrium_by_combo","reactions","node_displacements_all","analysis_status","frame_analysis_status","max_defl_mm"]
  for k in compare_keys:assert base_result.get(k)==post_result.get(k),(k,base_result.get(k),post_result.get(k))
  with page.expect_download() as dl:q("save").click()
  saved=a.evidence/"reviewed-model.json";dl.value.save_as(saved)
  saved_model=json.loads(saved.read_text());assert saved_model["metadata"][key]==after["metadata"][key]
  q("file").set_input_files(saved);expect(q("status")).to_contain_text("Draft model loaded")
  page.locator('[data-hud="environmental-loads-box"]').click();expect(env("state")).to_contain_text("RECORDED_PROJECT_INPUT_ONLY")
  assert json.loads(q("json").input_value())["metadata"][key]==after["metadata"][key]
  # Code intent can be recorded but never qualifies this unimplemented profile.
  env("profile").select_option("ASCE_7_22");env("wind-mode").select_option("CODE_REQUESTED");env("wind-source").fill("Synthetic intended ASCE authority")
  env("seismic-mode").select_option("NOT_IN_SCOPE");env("review-note").fill("Code intent only, not qualified")
  env("preview").click();expect(env("state")).to_contain_text("HOLD");env("confirm").check();env("apply").click();expect(env("state")).to_contain_text("HOLD_UNQUALIFIED_PROFILE")
  code=json.loads(q("json").input_value());assert physical(code)==physical(before);assert code["metadata"][key]["wind"]["value"] is None
  page.screenshot(path=str(a.evidence/"03-unqualified-code-hold.png"))
  # Imported raw metadata must not silently coerce strings into engineering inputs.
  invalid=json.loads(saved.read_text());invalid["metadata"][key]["wind"]["value"]="1.25"
  bad=a.evidence/"invalid-raw.json";bad.write_text(json.dumps(invalid))
  q("file").set_input_files(bad);expect(q("status")).to_contain_text("Draft model loaded")
  page.locator('[data-hud="environmental-loads-box"]').click();expect(env("state")).to_contain_text("HOLD_INVALID_OR_STALE")
  assert json.loads(q("json").input_value())["metadata"][key]["wind"]["value"]=="1.25"
  # No stale draft can overwrite a newly loaded project.
  env("review-note").fill("Unsaved correction")
  q("file").set_input_files(saved);expect(q("status")).to_contain_text("Draft model loaded")
  page.locator('[data-hud="environmental-loads-box"]').click();expect(env("state")).to_contain_text("model changed");expect(env("apply")).to_be_disabled()
  env("reload").click();expect(env("state")).to_contain_text("RECORDED_PROJECT_INPUT_ONLY")
  assert not errors,errors
  (a.evidence/"ws01-receipt.json").write_text(json.dumps({"before_after_physical_exact":True,"engineering_comparison_keys":compare_keys,"analysis_status":post_result.get("analysis_status"),"equilibrium_checks":len(post_result["equilibrium_by_combo"]),"strict_negative_raw_hold":True,"unqualified_profile_hold":True,"stale_preview_blocked":True,"save_reopen_exact_basis":True,"undo_redo":True,"loads_generated":False,"solver_default_changes":False,"page_errors":errors},indent=2))
  browser.close()
finally:s.shutdown()
