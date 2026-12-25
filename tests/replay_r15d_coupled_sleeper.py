"""Actual desktop benchmark-icon load, solve, coupled receipt and stale input hold."""
import argparse, functools, http.server, json, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  errors=[];page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept())
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda x:page.locator('[data-wb="'+x+'"]');expect(q("solve")).to_be_visible(timeout=120000)
  page.get_by_role("button",name="Open benchmark library").click()
  page.get_by_role("button",name="Coupled sleeper FEA reference").click()
  expect(q("status")).to_contain_text("R15D synthetic coupled portal",timeout=30000)
  def solve(name):
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as dl:q("download-result").click()
   dest=a.evidence/(name+".json");dl.value.save_as(dest);return json.loads(dest.read_text())["result"]
  result=solve("benchmark");receipt=result["coupled_sleeper_studies"]["SL"];assert receipt["status"]=="REVIEW_ONLY",receipt
  case=receipt["cases"]["S"];assert abs(sum(case["fine"]["seat_force_down_kn"])-10)<1e-6;assert max(abs(a-b) for a,b in zip(case["rigid_frame_seat_force_down_kn"],case["fine"]["seat_force_down_kn"]))>.1
  def select():
   q("entity-kind").select_option("sleepers");q("entity-id").fill("SL");q("find-entity").click();page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="sleeper-box"]').click()
   box=q("sleeper-transfer").locator("[data-coupled-sleeper]")
   if not box.evaluate("(x)=>x.open"):box.locator("summary").click()
   return box
  box=select();expect(box).to_contain_text("REVIEW_ONLY");page.screenshot(path=a.evidence/"coupled.png")
  with page.expect_download() as dl:box.get_by_role("button",name="Download coupled FEA receipt JSON").click()
  path=a.evidence/"receipt.json";dl.value.save_as(path);assert json.loads(path.read_text())==receipt
  m=json.loads((a.site/"data/examples/R15D_coupled_portal.json").read_text());m["sleepers"][0]["soil_k_kn_m3"]*=2
  path=a.evidence/"stale.json";path.write_text(json.dumps(m));q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
  held=solve("held");assert held["coupled_sleeper_studies"]["SL"]["status"]=="HOLD";box=select();expect(box).to_contain_text("STALE coupled review")
  box.get_by_label("Coupled soil and seat source").fill("Synthetic changed modulus; explicit re-review")
  box.get_by_label("I confirm bilateral vertical seats including tension capacity review").check()
  box.get_by_label("I confirm independent paths for remaining restraints").check()
  box.get_by_label("I confirm distinct direct sleeper loads").check()
  box.get_by_role("button",name="Apply coupled study").click();expect(q("status")).to_contain_text("Coupled study reviewed")
  new=solve("re-reviewed");assert new["coupled_sleeper_studies"]["SL"]["status"]=="REVIEW_ONLY";assert new["reactions"]==result["reactions"];assert not errors,errors
  page.get_by_role("button",name="Open benchmark library").click()
  page.get_by_role("button",name="Coupled spatial rack reference").click();expect(q("status")).to_contain_text("R15D synthetic coupled spatial rack",timeout=30000)
  rack=solve("spatial-rack");rs=rack["coupled_sleeper_studies"];assert set(rs)=={"SL","SL2"} and all(v["status"]=="REVIEW_ONLY" for v in rs.values()),rs
  assert abs(sum(sum(v["cases"]["S"]["fine"]["seat_force_down_kn"]) for v in rs.values())-18)<1e-6
  box=select();expect(box).to_contain_text("REVIEW_ONLY");expect(box.get_by_role("img",name="Native soil pressure and settlement plots")).to_be_visible()
  page.screenshot(path=a.evidence/"spatial-rack.png")

  (a.evidence/"journeys.json").write_text(json.dumps({"named_cases":len(receipt["cases"]),"redistribution":True,"exact_receipt":True,"stale_hold":True,"reviewed_again":True,"rigid_reference_unchanged":True,"simultaneous_spatial_rack":True,"errors":errors},indent=2));b.close()
finally:s.shutdown()
