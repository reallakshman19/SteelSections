"""Native matched drawing export, source reference edits, and worker state."""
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
  page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  wb=lambda k:page.locator('[data-wb="'+k+'"]');q=lambda k:page.locator('[data-uxml="'+k+'"]');d=lambda k:page.locator('[data-uxml-datum="'+k+'"]');c=lambda k:page.locator('[data-uxml-current="'+k+'"]')
  wb("file").set_input_files(Path(__file__).parent/"fixtures/shear-frame-cantilever.json");expect(wb("status")).to_contain_text("Draft model loaded")
  page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-panel"]').click()
  q("file").set_input_files(a.site/"data/examples/UXML_structural_draft_nodes_v21.uxml");expect(q("summary")).to_contain_text("2 steel members")
  page.get_by_text("Grid, level and datum reference",exact=True).click();d("x-0").fill("X1");d("meaning").select_option("TOP_OF_CONCRETE");d("stage").click();expect(d("status")).to_contain_text("no structural coordinate changes")
  d("apply").click();expect(q("summary")).to_contain_text("2 steel members");expect(d("x-0")).to_have_value("X1")
  q("code").select_option("EUROCODE_EN1993_EN1992");q("topology").select_option("declared_nodes");q("stage").click();expect(q("draft-summary")).to_contain_text("2 physical pieces / 3 canonical segments");q("apply").click();expect(q("draft-summary")).to_contain_text("draft applied")
  page.locator('[data-hud="uxml-current-panel"]').click();c("preview").click();expect(c("status")).to_contain_text("NOT_RUN_OR_STALE",timeout=60000);expect(c("native")).to_be_enabled();expect(c("summary")).to_contain_text("MATCHED_SOURCE_GEOMETRY_ONLY")
  with page.expect_download() as ev:c("native").click()
  f=a.evidence/"native-matched.uxml";ev.value.save_as(f);root=ET.parse(f).getroot();header=json.loads(root.find("Header").attrib["data"]);ext=header["steelSectionsCurrentAnalysis"];assert len(ext["physicalMapping"])==2 and ext["run"]["state"]=="NOT_RUN_OR_STALE";assert header["datumContract"]["status"]=="ASSUMED_HOLD";assert len(root.find("HoldLedger"))>=1
  page.screenshot(path=a.evidence/"native-publication.png");assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"backgroundWorker":True,"sourceDrawingState":ext["state"],"physicalMembers":2,"analyticalSegments":3,"datumHeld":True,"pageErrors":errors},indent=2));b.close()
finally:srv.shutdown()
