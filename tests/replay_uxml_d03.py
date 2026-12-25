"""Actual desktop typical source detail group and gross MTO; no solver changes."""
import argparse,functools,http.server,json,threading,xml.etree.ElementTree as ET
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(a.site.resolve())));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click();page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-panel"]').click()
  page.locator('[data-wb="file"]').set_input_files(Path(__file__).parent/"fixtures/shear-frame-cantilever.json")
  expect(page.locator('[data-wb="status"]')).to_contain_text("Draft model loaded",timeout=60000)
  page.wait_for_function("document.querySelector('[data-wb=json]').value.trim().startsWith('{')",timeout=30000)
  q=lambda k:page.locator('[data-uxml="'+k+'"]');detail=lambda k:page.locator('[data-uxml-detail="'+k+'"]');model=lambda:json.loads(page.locator('[data-wb="json"]').input_value());before=model()
  q("file").set_input_files(a.site/"data/examples/UXML_structural_detail_v21.uxml");expect(q("summary")).to_contain_text("2 steel members")
  page.get_by_text("Typical details and MTO (source)",exact=True).click();expect(detail("template")).to_have_value("SYN-FIN")
  expect(detail("mto-summary")).to_contain_text("70 kg rolled");expect(detail("mto-summary")).to_contain_text("Not supplied kg estimated plates")
  detail("density").fill("7850");expect(detail("mto-summary")).to_contain_text("71.206 kg")
  page.locator('[data-template-field="thicknessMm"]').fill("12");detail("stage").click();expect(detail("status")).to_contain_text("across 1 instances");assert model()==before
  page.screenshot(path=a.evidence/"group-preview.png")
  detail("apply").click();expect(q("summary")).to_contain_text("2 steel members");expect(detail("mto-summary")).to_contain_text("71.809 kg")
  with page.expect_download() as ev:detail("download").click()
  ev.value.save_as(a.evidence/"source-detail.svg")
  with page.expect_download() as ev:detail("mto-json").click()
  ev.value.save_as(a.evidence/"mto.json");r=json.loads((a.evidence/"mto.json").read_text());assert abs(r["summary"]["grossSteelSubtotalEstimate"]-71.80864)<1e-8
  assert r["status"]=="PROVISIONAL_NOT_PROCUREMENT" and r["summary"]["knownBoltCount"]==2
  with page.expect_download() as ev:q("native").click()
  ev.value.save_as(a.evidence/"edited-native.uxml");root=ET.parse(a.evidence/"edited-native.uxml").getroot();c=json.loads(root.find("Connections")[0].get("data"));assert c["status"]=="PROVISIONAL_DEFAULT_HOLD" and c["holdIds"]
  assert model()==before and not errors
  page.screenshot(path=a.evidence/"group-applied-mto.png");(a.evidence/"receipt.json").write_text(json.dumps({"actualBrowser":True,"sourceTemplateEdit":True,"newSourceHold":True,"rolledKg":70,"grossEstimatedTotalKg":71.80864,"hardwareCount":2,"noCanonicalModelChange":True,"analysis":"NOT_RUN","pageErrors":errors},indent=2));b.close()
finally:srv.shutdown()
