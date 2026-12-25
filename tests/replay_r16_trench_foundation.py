"""Actual native WASM R16 source-bound shell soil resistance and ACI P-M review."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q("json").input_value())
  q("file").set_input_files(a.site/"data/examples/T1_2Tier_Rack_BS5950.json");expect(q("status")).to_contain_text("Draft model loaded")
  before=model();page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="foundation-rebar-box"]').click()
  shell=q("trench-shell");shell.locator("summary").first.click()
  def solve(case):
   shell.get_by_role("button",name="Solve current trench shell",exact=True).click()
   expect(shell.get_by_role("status")).to_contain_text("REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL",timeout=240000)
   with page.expect_download() as dl:shell.get_by_role("button",name="Download shell receipt JSON",exact=True).click()
   path=a.evidence/(case+".json");dl.value.save_as(path)
   return json.loads(path.read_text())
  def load(case):
   shell.get_by_label("Trench shell benchmark").select_option(case);shell.get_by_role("button",name="Load shell benchmark",exact=True).click()
  load("foundation_service");service=solve("service")
  r=service["foundation_resistance"];assert r["status"]=="FAIL_BOUNDED_SCREEN",r
  assert math.isclose(r["sliding"]["demand"],60,abs_tol=1e-6)
  assert math.isclose(r["sliding"]["resistance"],.4*119/1.5,abs_tol=1e-6)
  assert math.isclose(r["sliding"]["ur"],60/(.4*119/1.5),abs_tol=1e-6)
  assert model()==before;page.screenshot(path=a.evidence/"service.png")
  load("foundation_combined");combined=solve("combined");r=combined["foundation_resistance"]
  assert r["status"]=="FAIL_BOUNDED_SCREEN" and r["level"]=="ULS",r
  assert math.isclose(r["sliding"]["resistance"],.4*.7*119,abs_tol=1e-6)
  assert all(x.get("combined_rc") for x in combined["response"]["regions"].values())
  assert model()==before;page.screenshot(path=a.evidence/"combined.png")
  old=q("trench-review");old.locator("summary").click();old.get_by_label("Left bottom pressure (kPa)").fill("25")
  held=solve("stale");assert held["foundation_resistance"]["status"]=="NOT_EVALUATED" and "stale" in held["foundation_resistance"]["reason"]
  # The shell result is still available; only old resistance is withheld.
  shell.locator("details").filter(has=shell.get_by_text("Shell inputs & optional design",exact=True)).first
  setup=shell.get_by_text("Shell inputs & optional design",exact=True);setup.click()
  fr=shell.locator("[data-trench-foundation-resistance]");if_open=fr.evaluate("(x)=>x.open")
  if not if_open:fr.locator("summary").first.click()
  fr.get_by_label("Confirm current trench geometry, support and pressure source").check()
  fr.get_by_role("button",name="Bind current trench soil resistance source").click()
  now=solve("rebound");assert now["foundation_resistance"]["status"]=="FAIL_BOUNDED_SCREEN";assert math.isclose(now["foundation_resistance"]["sliding"]["demand"],50,abs_tol=1e-6)
  assert model()==before;assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"service_and_strength":True,"simultaneous_combined_section":True,"stale_shell_binding_held":True,"explicit_rebind_verified":True,"frame_unchanged":True,"errors":errors},indent=2));b.close()
finally:server.shutdown()
