"""Actual desktop UXML source preview, dual transport downloads and atomic rejection."""
import argparse,functools,http.server,json,threading,xml.etree.ElementTree as ET
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(a.site.resolve())));threading.Thread(target=srv.serve_forever,daemon=True).start()
errs=[]
def normalized(path):
 r=ET.parse(path).getroot()
 return {**r.attrib,**{e.tag:json.loads(e.get('data')) if e.get('data') is not None else [json.loads(c.get('data')) for c in e] for e in r}}
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errs.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click()
  page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-panel"]').click()
  page.locator('[data-wb="file"]').set_input_files(Path(__file__).parent/"fixtures/shear-frame-cantilever.json")
  expect(page.locator('[data-wb="status"]')).to_contain_text("Draft model loaded",timeout=60000)
  page.wait_for_function("document.querySelector('[data-wb=json]').value.trim().startsWith('{')",timeout=30000)
  q=lambda k:page.locator('[data-uxml="'+k+'"]');model=lambda:json.loads(page.locator('[data-wb="json"]').input_value());before=model()
  q("sample").click();expect(q("summary")).to_contain_text("2 steel members",timeout=30000);expect(q("summary")).to_contain_text("1 reference components");expect(q("summary")).to_contain_text("7 m workpoint length");expect(q("summary")).to_contain_text("1 proposed interior host stations");expect(q("status")).to_contain_text("ANALYSIS NOT RUN")
  assert model()==before
  page.screenshot(path=a.evidence/"source-preview.png")
  with page.expect_download() as ev:q("legacy").click()
  legacy=a.evidence/"compatible-v1.uxml";ev.value.save_as(legacy)
  assert normalized(legacy)["schemaVersion"]=="uxml-topology-v1"
  q("file").set_input_files(legacy);expect(q("summary")).to_contain_text("uxml-topology-v1");expect(q("native")).to_be_enabled()
  with page.expect_download() as ev:q("native").click()
  native=a.evidence/"restored-v21.uxml";ev.value.save_as(native)
  source=a.site/"data/examples/UXML_structural_small_v21.uxml";assert normalized(native)==normalized(source)
  assert model()==before
  q("file").set_input_files({"name":"invalid.uxml","mimeType":"application/xml","buffer":b'<!DOCTYPE UXML SYSTEM "http://example.invalid"><UXML/>'});expect(q("status")).to_contain_text("rejected");expect(q("native")).to_be_disabled();expect(q("legacy")).to_be_disabled();assert model()==before
  page.screenshot(path=a.evidence/"invalid-source-rejected.png")
  assert not errs,errs
  (a.evidence/"receipt.json").write_text(json.dumps({"entryPoint":"3D Workbench > Review & report > UXML exchange","actualSource":"synthetic loadable geometry fixture, not design","physicalMembers":2,"referenceOnly":1,"sourceLengthMm":7000,"proposedInteriorStations":1,"completeNativeSemanticRoundtrip":True,"atomicBadSource":True,"unchangedCanonicalModel":True,"analysis":"NOT_RUN","pageErrors":errs},indent=2));b.close()
finally:srv.shutdown()
