"""Current model UXML export, actual solve, restore and fresh solve gate."""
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
  b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  wb=lambda k:page.locator('[data-wb="'+k+'"]');q=lambda k:page.locator('[data-uxml-current="'+k+'"]')
  wb("file").set_input_files(Path(__file__).parent/"fixtures/shear-frame-cantilever.json");expect(wb("status")).to_contain_text("Draft model loaded")
  wb("solve").click();expect(wb("status")).to_contain_text("Analysis returned",timeout=180000)
  page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-current-panel"]').click();q("preview").click();expect(q("status")).to_contain_text("CURRENT_SOURCE_BOUND",timeout=60000)
  with page.expect_download() as ev:q("export").click()
  f=a.evidence/"current.uxml";ev.value.save_as(f);root=ET.parse(f).getroot();h=json.loads(root.find("Header").attrib["data"])["steelSectionsAnalysisExchange"];assert h["run"]["state"]=="CURRENT_SOURCE_BOUND";assert h["coverage"]["includedMemberDetails"]==1
  page.screenshot(path=a.evidence/"current-export.png");q("file").set_input_files(f);expect(q("status")).to_contain_text("EXACT_INPUT_RESTORED");q("restore").click();expect(q("status")).to_contain_text("Local solve required")
  q("preview").click();expect(q("status")).to_contain_text("NOT_RUN_OR_STALE",timeout=60000);assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"actualNativeSolve":True,"sourceBoundExport":h["inputModelDigest"],"memberDetails":h["coverage"]["includedMemberDetails"],"localResolveRequired":True,"errors":errors},indent=2));b.close()
finally:srv.shutdown()
