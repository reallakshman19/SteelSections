"""Real browser source-neutral standalone support actions and ownership pairing."""
import argparse,functools,hashlib,http.server,json,math,os,subprocess,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
src=Path(__file__).parent/"fixtures/external-environmental-ws04.json";source=a.evidence/"original-synthetic-external.json";source.write_bytes(src.read_bytes());sha=hashlib.sha256(source.read_bytes()).hexdigest()
fixture=json.loads(subprocess.check_output(["node",str(Path(__file__).parent/"fixtures/external-environmental-ws04.mjs")],text=True))
base=fixture["direct"];base["load_combinations"]={"ULS":{"U_W":{"ENVW_DW":1},"U_Q":{"ENVS_DQ":1}},"SLS":{"S_W":{"ENVW_DW":1},"S_Q":{"ENVS_DQ":1}}};inp=a.evidence/"direct-steel-model.json";inp.write_text(json.dumps(base))
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');ext=lambda k:page.locator(f'[data-external="{k}"]');model=lambda:json.loads(q("json").input_value())
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000);q("file").set_input_files(inp);expect(q("status")).to_contain_text("Draft model loaded")
  original=model();q("entity-id").fill("M0");q("find-entity").click();page.locator('[data-ux-stage="loads"]').click();page.locator('[data-hud="environmental-loads-box"]').click();q("env-external-tab").click()
  ext("file").set_input_files(source);expect(ext("state")).to_contain_text("Verified original input file SHA-256");expect(ext("source-summary")).to_contain_text(sha)
  ext("preview").click();expect(ext("state")).to_contain_text("HOLD")
  ext("canvas-target").click();expect(ext("target")).to_have_value("M0");ext("station").fill("0.5")
  for k,v in [("offset-X","0.1"),("offset-Y","0.2"),("offset-Z","0.3"),("datum-ref","Synthetic independently reviewed source-to-target offset"),("batch","UI"),("review","Reviewed complete synthetic source and datum")]:ext(k).fill(v)
  ext("complete").check();ext("datum").check();ext("preview").click();expect(ext("state")).to_contain_text("Preview only");assert model()==original
  preview=json.loads(ext("preview-record").inner_text());assert len(preview["cases"])==2 and len(preview["mappings"])==1 and preview["original_sha256"]==sha
  page.screenshot(path=str(a.evidence/"01-external-preview.png"));ext("confirm").check();ext("apply").click();expect(q("status")).to_contain_text("Reviewed external absolute source applied")
  applied=model();assert len(applied["interface_loads"])==len(original["interface_loads"])+1 and applied["load_combinations"]==original["load_combinations"]
  r=applied["metadata"]["environmental_external_receipts"][0];assert r["original_source"]["sha256"]==sha
  W,Q="ENVR_UI_W_TEST","ENVR_UI_Q_TEST"
  q("solve").click();expect(q("status")).to_contain_text("HOLD");expect(q("download-result")).to_be_hidden()
  page.locator('[data-hud="settings-box"]').click();settings=q("project-settings")
  for group,comb,case in [("ULS","U_W",W),("ULS","U_Q",Q),("SLS","S_W",W),("SLS","S_Q",Q)]:
   settings.get_by_role("button",name="Add combination factor").click()
   settings.get_by_label("Combination group",exact=True).last.select_option(group);settings.get_by_label("Combination name",exact=True).last.fill(comb);settings.get_by_label("Combination case",exact=True).last.fill(case);settings.get_by_label("Combination factor",exact=True).last.fill("1")
  settings.get_by_role("button",name="Apply project settings").click();expect(q("status")).to_contain_text("Project settings applied")
  q("solve").click();expect(q("status")).to_contain_text("HOLD");expect(q("download-result")).to_be_hidden()
  page.locator('[data-hud="environmental-loads-box"]').click();q("env-external-tab").click()
  for external,direct in [(W,"ENVW_DW"),(Q,"ENVS_DQ")]:
   ext("pair-external").select_option(external);ext("pair-direct").select_option(direct);ext("pair-note").fill("Same synthetic event with supported-system and direct-steel ownership disjoint");ext("pair-owner").check();ext("pair-event").check();ext("pair-preview").click();expect(ext("pair-state")).to_contain_text("Preview only")
   before=model();ext("pair-apply").click();expect(q("status")).to_contain_text("Reviewed external pairing recorded");after=model();assert before["interface_loads"]==after["interface_loads"] and before["load_combinations"]==after["load_combinations"]
  assert len(model()["metadata"]["environmental_external_pairings"])==2
  page.screenshot(path=str(a.evidence/"02-external-pairs.png"));q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  dl.value.save_as(a.evidence/"actual-external-result.json");out=json.loads((a.evidence/"actual-external-result.json").read_text())["result"]
  expected={"S_W":[.1,3,2.75735,3.640025,-.176,.135],"S_Q":[0,3,1.1512,1.0268,-.104,.305]};keys=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
  for c,w in expected.items():
   actual=out["reactions"]["N0"]["SLS_combos"][c];assert all(math.isclose(actual[k],v,rel_tol=1e-8,abs_tol=1e-9) for k,v in zip(keys,w)),(actual,w)
  assert out["environmental_assessment"]["status"]=="PROJECT_INPUT_DIRECT_AND_EXTERNAL_ENVIRONMENTAL_SCREENING_ONLY" and out["analysis_status"]!="PASS" and all(v["status"]=="PASS" for v in out["equilibrium_by_combo"].values())
  page.screenshot(path=str(a.evidence/"03-external-result.png"))
  with page.expect_download() as dl:q("save").click()
  dl.value.save_as(a.evidence/"reviewed-external-model.json");saved=json.loads((a.evidence/"reviewed-external-model.json").read_text());assert saved["metadata"]["environmental_external_receipts"][0]==r
  q("file").set_input_files(a.evidence/"reviewed-external-model.json");expect(q("status")).to_contain_text("Draft model loaded");assert model()==saved
  bad=json.loads(json.dumps(saved));bad["metadata"]["environmental_external_receipts"][0]["original_source"]["source_text"]+=" ";badpath=a.evidence/"changed-source-bytes.json";badpath.write_text(json.dumps(bad));q("file").set_input_files(badpath);q("solve").click();expect(q("status")).to_contain_text("HOLD",timeout=180000);expect(q("download-result")).to_be_hidden()
  assert not errors,errors
  (a.evidence/"ws04-external-receipt.json").write_text(json.dumps({"synthetic_project_input_only":True,"source_sha256":sha,"expected_base_reactions":expected,"actual_base_reactions":out["reactions"]["N0"]["SLS_combos"],"equilibrium":out["equilibrium_by_combo"],"scope":out["environmental_assessment"],"omitted_combination_and_unpaired_hold":True,"changed_source_hash_hold":True,"save_reopen_exact":True,"page_errors":errors},indent=2))
  b.close()
finally:s.shutdown()
