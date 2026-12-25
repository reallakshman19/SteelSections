"""Actual desktop source GA, reviewed node geometry, atomic import/undo and native solve hold."""
import argparse,functools,http.server,json,threading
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
  page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-panel"]').click()
  page.locator('[data-wb="file"]').set_input_files(Path(__file__).parent/"fixtures/shear-frame-cantilever.json")
  expect(page.locator('[data-wb="status"]')).to_contain_text("Draft model loaded",timeout=60000)
  page.wait_for_function("document.querySelector('[data-wb=json]').value.trim().startsWith('{')",timeout=30000)
  q=lambda k:page.locator('[data-uxml="'+k+'"]');wb=lambda k:page.locator('[data-wb="'+k+'"]');model=lambda:json.loads(wb("json").input_value());before=model()
  q("file").set_input_files(a.site/"data/examples/UXML_structural_draft_nodes_v21.uxml");expect(q("summary")).to_contain_text("2 steel members");expect(q("ga-preview")).to_be_visible();assert model()==before
  with page.expect_download() as ev:q("ga-download").click()
  ev.value.save_as(a.evidence/"source-ga.svg")
  with page.expect_download() as ev:q("ga-receipt").click()
  ev.value.save_as(a.evidence/"ga-receipt.json");rr=json.loads((a.evidence/"ga-receipt.json").read_text());assert rr["views"][0]["derivedMaxTosMm"]==50 and rr["analysis"]=="NOT_RUN"
  q("code").select_option("EUROCODE_EN1993_EN1992");q("topology").select_option("declared_nodes");q("stage").click();expect(q("draft-summary")).to_contain_text("2 physical pieces / 3 canonical segments / 4 ports")
  assert model()==before
  q("apply").click();expect(q("draft-summary")).to_contain_text("draft applied")
  m=model();assert len(m["members"])==3 and len(m["joint_ports"])==4 and not m["supports"] and not m["interface_loads"] and m["metadata"]["uxml_geometry_draft"]["status"]=="UNRESOLVED_STRUCTURAL_INTENT"
  (a.evidence/"workbench-draft.json").write_text(json.dumps(m,indent=2));page.screenshot(path=a.evidence/"applied-geometry.png")
  wb("solve").click();expect(wb("status")).to_contain_text("UXML geometry draft",timeout=60000);assert model()==m;assert wb("download-result").is_hidden()
  wb("undo").click();assert model()==before
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"unit":"mm source to m Y-up","physicalPieces":2,"canonicalSegments":3,"ports":4,"referenceExcluded":1,"sourceGA_TOS_mm":50,"noSupports":True,"solveHeld":True,"exactUndo":True,"pageErrors":errors},indent=2));b.close()
finally:srv.shutdown()
