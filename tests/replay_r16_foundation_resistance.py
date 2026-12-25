"""Actual desktop R16 coupled foundation result transfer and stale source guard."""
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
  page.get_by_role("button",name="Open benchmark library").click();page.get_by_role("button",name="Foundation resistance reference").click()
  expect(q("status")).to_contain_text("R16 synthetic resistance control",timeout=30000)
  def solve(name):
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as dl:q("download-result").click()
   dest=a.evidence/(name+".json");dl.value.save_as(dest);return json.loads(dest.read_text())["result"]
  result=solve("benchmark");study=result["coupled_sleeper_studies"]["SL"];r=study["foundation_resistance"];assert r["status"]=="FAIL_BOUNDED_SCREEN",r
  assert r["cases"]["S"]["bearing"]["ur"]>1 and r["cases"]["S"]["settlement"]["ur"]>1
  assert r["cases"]["S"]["sliding"]["ur"]<1 and r["cases"]["U"]["anchors"]["SC"]["ur"]>1
  assert result["analysis_status"]=="FAIL"
  def select():
   q("entity-kind").select_option("sleepers");q("entity-id").fill("SL");q("find-entity").click();page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="sleeper-box"]').click()
   box=q("sleeper-transfer").locator("[data-foundation-resistance]")
   if not box.evaluate("(x)=>x.open"):box.locator("summary").first.click()
   return box
  box=select();expect(box).to_contain_text("FAIL_BOUNDED_SCREEN");page.screenshot(path=a.evidence/"benchmark.png")
  box.get_by_label("Foundation named case").select_option("S")
  box.get_by_label("Bearing resistance (kPa)").fill("20")
  box.get_by_label("Bearing source and matching load basis").fill("Synthetic revised allowable source 20 kPa")
  box.get_by_label("Confirm current exact case and all project sources").check()
  box.get_by_role("button",name="Apply current foundation resistance case").click();expect(q("status")).to_contain_text("Foundation resistance source recorded")
  updated=solve("updated");v=updated["coupled_sleeper_studies"]["SL"]["foundation_resistance"]["cases"]["S"]["bearing"]
  assert v["ur"]<1 and abs(v["resistance"]-20)<1e-9
  assert updated["coupled_sleeper_studies"]["SL"]["cases"]["S"]["fine"]==study["cases"]["S"]["fine"]
  m=json.loads((a.site/"data/examples/R16_coupled_resistance.json").read_text());m["interface_loads"][1]["actions_by_case"]["D"]["FY"]=6
  path=a.evidence/"stale.json";path.write_text(json.dumps(m));q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
  held=solve("held");assert held["coupled_sleeper_studies"]["SL"]["foundation_resistance"]["status"]=="NOT_EVALUATED"
  box=select();expect(box).to_contain_text("STALE resistance declarations");page.screenshot(path=a.evidence/"held.png")
  page.get_by_role("button",name="Open benchmark library").click();page.get_by_role("button",name="ACI coupled anchor reference").click();expect(q("status")).to_contain_text("R16 synthetic ACI anchor control")
  aci=solve("aci-anchor");ar=aci["coupled_sleeper_studies"]["SL"]["foundation_resistance"]["cases"]["U"]["anchors"]["SC"]
  assert ar["status"]=="REVIEW_INCOMPLETE" and ar["limit_states"]["pullout"]["status"]=="NOT_APPLICABLE_SOURCE_PRODUCT"
  assert abs(ar["geometry"]["edge_mm"]-60)<1e-8 and ar["action_provenance"]["origin"]=="PROJECT_DECLARED_NONSEISMIC_ACTIONS"
  box=select();expect(box).to_contain_text("concrete_breakout");expect(box).to_contain_text("pullout");page.screenshot(path=a.evidence/"aci-anchor.png")
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"actual_native_bearing_fail":True,"actual_anchor_fail":True,"sliding_review":True,"explicit_source_change_improved_ratio":True,"native_solution_unchanged":True,"load_edit_stale_held":True,"actual_aci_anchor_scope":True,"errors":errors},indent=2))
  b.close()
finally:s.shutdown()
