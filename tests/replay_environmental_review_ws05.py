"""Actual desktop reviewed environmental combination and concurrent results workflow."""
import argparse,functools,http.server,json,math,os,subprocess,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
fixture=json.loads(subprocess.check_output(["node",str(Path(__file__).parent/"fixtures/environmental-review-ws05.mjs")],text=True))
original=fixture["original"];original["load_combinations"]={"ULS":{"U0":{"D":1}},"SLS":{"S0":{"D":1}}};inp=a.evidence/"reviewed-source-pairs.json";inp.write_text(json.dumps(original))
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');er=lambda k:page.locator(f'[data-envreview="{k}"]');model=lambda:json.loads(q("json").input_value())
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  q("file").set_input_files(inp);expect(q("status")).to_contain_text("Draft model loaded");before=model()
  page.locator('[data-ux-stage="loads"]').click();page.locator('[data-hud="settings-box"]').click()
  q("environmental-factor-staging").locator("summary").click();er("select-pairs").click()
  er("stage").click();expect(er("stage-status")).to_contain_text("HOLD");assert model()==before
  for k in ["ULS-direct","ULS-external","SLS-direct","SLS-external"]:er(k).fill("1")
  er("factor-ref").fill("Synthetic approved explicit unity factors, no code prescription");er("confirm").check();er("stage").click();expect(er("stage-status")).to_contain_text("8 factor rows staged")
  assert model()==before
  page.screenshot(path=str(a.evidence/"01-factor-review.png"))
  q("project-settings").get_by_role("button",name="Apply project settings").click();expect(q("status")).to_contain_text("Project settings applied")
  m=model();assert len(m["metadata"]["environmental_combination_reviews"])==1 and len(m["metadata"]["environmental_combination_reviews"][0]["expected_rows"])==8
  assert len(m["load_combinations"]["ULS"])==3 and len(m["load_combinations"]["SLS"])==3 and m["interface_loads"]==before["interface_loads"] and m["analysis"]==before["analysis"]
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  dl.value.save_as(a.evidence/"actual-reviewed-result.json");out=json.loads((a.evidence/"actual-reviewed-result.json").read_text())["result"]
  assert len(out["environmental_factor_reviews"])==4 and all(x["status"]=="REVIEWED_PROJECT_FACTORS" for x in out["environmental_factor_reviews"].values())
  assert all(v["status"]=="PASS" for v in out["equilibrium_by_combo"].values()) and out["analysis_status"]!="PASS"
  page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="results-box"]').click();q("environmental-result-details").locator("summary").click()
  er("ref-x").fill("1");er("ref-label").fill("Synthetic explicit reference X=1m");er("base").select_option("N0");er("top").select_option("N1");er("member").select_option("M0");er("end").select_option("i");er("result-review").click()
  expect(er("result-body")).to_contain_text("PROJECT_INPUT_CONCURRENT_RESULT_REVIEW_ONLY");expect(er("result-body")).to_contain_text("REVIEWED_PROJECT_FACTORS")
  page.screenshot(path=str(a.evidence/"02-concurrent-results.png"))
  with page.expect_download() as dl:er("result-export").click()
  dl.value.save_as(a.evidence/"actual-environmental-review.json");review=json.loads((a.evidence/"actual-environmental-review.json").read_text())
  assert len(review["results"])==4 and review["seismic_detailing_status"]=="NOT_EVALUATED"
  q_w=next(x for x in review["results"] if x["group"]=="SLS" and "W_TEST" in x["name"])
  want=[3.640025,2.58135,-2.865]
  assert all(math.isclose(v,w,rel_tol=1e-8,abs_tol=1e-9) for v,w in zip(q_w["moment_about_reference_kNm"],want))
  assert math.isclose(q_w["horizontal_base_shear_kN"],math.hypot(.1,2.75735),rel_tol=1e-8)
  u=out["node_displacements_all"][q_w["name"]];delta=[u["N1"][i]-u["N0"][i] for i in range(3)]
  assert math.isclose(q_w["relative_horizontal_drift"]["horizontal_ratio"],math.hypot(delta[0],delta[2])/3,rel_tol=1e-8,abs_tol=1e-10)
  assert q_w["connection_demand"]["local_member_on_joint"]==[-x for x in out["member_local_end_actions"][q_w["name"]]["M0"][:6]]
  er("result-body").get_by_role("button",name="Open governing connection context").first.click();expect(q("joint-box")).to_be_visible();expect(q("joint-member")).to_have_value("M0");expect(q("joint-end")).to_have_value("i")
  assert not errors,errors
  (a.evidence/"ws05-review-receipt.json").write_text(json.dumps({"reviewed_factor_rows":8,"project_input_only":True,"case_count":len(review["results"]),"exact_source_factor_reviews":out["environmental_factor_reviews"],"signed_moment_reference":q_w["moment_about_reference_kNm"],"relative_port_drift":q_w["relative_horizontal_drift"],"connection_demand":q_w["connection_demand"],"equilibrium_by_combo":out["equilibrium_by_combo"],"no_implicit_code_factors":True,"preview_no_mutation":True,"page_errors":errors},indent=2))
  b.close()
finally:s.shutdown()
