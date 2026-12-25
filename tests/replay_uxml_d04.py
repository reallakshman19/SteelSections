"""Actual desktop solved civil actions, sign and stale withdrawal."""
import argparse,functools,http.server,json,threading,math,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(a.site.resolve())));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  wb=lambda k:page.locator('[data-wb="'+k+'"]');q=lambda k:page.locator('[data-uxml-civil="'+k+'"]')
  wb("file").set_input_files(Path(__file__).parent/"fixtures/shear-frame-cantilever.json");expect(wb("status")).to_contain_text("Draft model loaded")
  wb("solve").click();expect(wb("status")).to_contain_text("Analysis returned",timeout=180000)
  page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-civil-panel"]').click();q("preview").click();expect(q("summary")).to_contain_text("2 concurrent named vectors");expect(q("status")).to_contain_text("SOURCE_BOUND")
  with page.expect_download() as ev:q("json").click()
  f=a.evidence/"civil-current.json";ev.value.save_as(f);r=json.loads(f.read_text());assert len(r["cases"])==2
  for c in r["cases"]:
   assert math.isclose(c["supportOnStructure"]["Fy_kn"],10,abs_tol=1e-8) and math.isclose(c["supportOnStructure"]["Mz_knm"],20,abs_tol=1e-8)
   assert math.isclose(c["structureOnSupport"]["Fy_kn"],-10,abs_tol=1e-8) and math.isclose(c["structureOnSupport"]["Mz_knm"],-20,abs_tol=1e-8)
   assert c["equilibriumStatus"]=="PASS" and c["frameAnalysisStatus"]=="FAIL" and c["status"]=="REVIEW_DIAGNOSTIC"
   assert c["loadBasisStatus"]=="REVIEW_EXPLICIT_PROJECT_FACTORS" and c["reuseDisposition"]=="DIAGNOSTIC_ONLY_FRAME_OR_EQUILIBRIUM_NOT_PASS"
  with page.expect_download() as ev:q("csv").click()
  ev.value.save_as(a.evidence/"civil-current.csv")
  assert "DIAGNOSTIC_ONLY_FRAME_OR_EQUILIBRIUM_NOT_PASS" in (a.evidence/"civil-current.csv").read_text()
  with page.expect_download() as ev:q("svg").click()
  ev.value.save_as(a.evidence/"civil-plan.svg")
  page.screenshot(path=a.evidence/"civil-preview.png")
  # Change source in the canonical field even without committing; no stale current publication.
  page.locator('[data-ux-stage="project"]').click();page.locator('[data-hud="local-box"]').click();wb("json-box").locator("summary").click() if not wb("json-box").evaluate("(e) => e.open") else None
  m=json.loads(wb("json").input_value());m["grade"]="S355";wb("json").fill(json.dumps(m))
  page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-civil-panel"]').click();q("csv").click();expect(q("status")).to_contain_text("stale");expect(q("csv")).to_be_disabled()
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"currentCaseCount":2,"independentHandStatics":{"Fy_kn":10,"Mz_knm":20},"civilActionSignReversed":True,"failedFrameVectorsDiagnosticOnly":True,"drawingOrigin":"support port","staleExportWithheld":True,"pageErrors":errors},indent=2));b.close()
finally:srv.shutdown()
