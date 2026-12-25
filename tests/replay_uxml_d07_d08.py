"""Native gzip and ZIP source/current UI; optional attachments verified lazily."""
import argparse,functools,http.server,json,threading,gzip,zipfile,hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--browser",type=Path);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(a.site.resolve())));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[];receipts={}
def manifest(f):
 with zipfile.ZipFile(f) as z:
  m=json.loads(z.read("manifest.json"))
  assert m["format"]=="steel-sections/uxmlz-v1"
  assert set(z.namelist())=={"manifest.json",*(r["path"] for r in m["entries"])}
  for r in m["entries"]:
   data=z.read(r["path"]);assert len(data)==r["bytes"] and hashlib.sha256(data).hexdigest()==r["sha256"]
  assert z.testzip() is None
 return m
try:
 with sync_playwright() as pw:
  kw={"args":["--no-sandbox","--disable-dev-shm-usage"]}
  if a.browser:kw["executable_path"]=str(a.browser)
  b=pw.chromium.launch(**kw);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click()
  wb=lambda k:page.locator('[data-wb="'+k+'"]');q=lambda k:page.locator('[data-uxml="'+k+'"]');d=lambda k:page.locator('[data-uxml-detail="'+k+'"]');c=lambda k:page.locator('[data-uxml-current="'+k+'"]')
  wb("file").set_input_files(Path(__file__).parent/"fixtures/shear-frame-cantilever.json");expect(wb("status")).to_contain_text("Draft model loaded")
  page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-panel"]').click()
  q("file").set_input_files(a.site/"data/examples/UXML_structural_detail_v21.uxml");expect(q("summary")).to_contain_text("2 steel members")
  def download(locator,name):
   with page.expect_download(timeout=60000) as ev:locator.click()
   f=a.evidence/name;ev.value.save_as(f);return f
  plain=download(q("native"),"source.uxml");gz=download(q("gzip"),"source.uxml.gz");assert gzip.decompress(gz.read_bytes())==plain.read_bytes()
  q("file").set_input_files(gz);expect(q("summary")).to_contain_text("2 steel members");page.get_by_text("Typical details and MTO (source)",exact=True).click();d("density").fill("7850")
  pkg=download(q("package"),"source.uxmlz");sm=manifest(pkg);assert sm["metadata"]["drawingCoverage"]["details"]=="INCLUDED"
  q("file").set_input_files(pkg);expect(q("summary")).to_contain_text("2 steel members");sa=lambda k:page.locator('[data-uxml-source-attachment="'+k+'"]');expect(sa("summary")).to_contain_text("Model verified")
  sa("select").select_option("mto/source-receipt.json");att=download(sa("download"),"source-mto-verified.json");expect(sa("status")).to_contain_text("SHA-256 verified");assert abs(json.loads(att.read_bytes())["summary"]["grossSteelSubtotalEstimate"]-71.20576)<1e-8
  page.screenshot(path=a.evidence/"source-package-ui.png")
  page.locator('[data-hud="uxml-current-panel"]').click();c("preview").click();expect(c("status")).to_contain_text("NOT_RUN_OR_STALE",timeout=60000);p0=download(c("export"),"current.uxml");g0=download(c("gzip"),"current.uxml.gz");assert gzip.decompress(g0.read_bytes())==p0.read_bytes()
  c0=download(c("package"),"current.uxmlz");cm=manifest(c0);assert any(x["path"]=="mto/analytical-quantity-schedule.json" for x in cm["entries"])
  c("file").set_input_files(g0);expect(c("status")).to_contain_text("EXACT_INPUT_RESTORED");c("file").set_input_files(c0);expect(c("status")).to_contain_text("EXACT_INPUT_RESTORED");aa=lambda k:page.locator('[data-uxml-current-attachment="'+k+'"]');expect(aa("summary")).to_contain_text("Model verified")
  aa("select").select_option("mto/analytical-quantity-schedule.json");download(aa("download"),"current-mto-verified.json");expect(aa("status")).to_contain_text("SHA-256 verified");c("restore").click();expect(c("status")).to_contain_text("Local solve required");page.screenshot(path=a.evidence/"current-package-ui.png")
  assert not errors,errors
  receipts={"actualChrome":True,"sourceGzipExact":True,"currentGzipExact":True,"sourcePackageEntries":len(sm["entries"]),"currentPackageEntries":len(cm["entries"]),"independentPythonZipAndSHA":True,"sourceMtoActual":71.20576,"historicalOnly":True,"pageErrors":errors}
  (a.evidence/"receipt.json").write_text(json.dumps(receipts,indent=2));b.close()
finally:srv.shutdown()
