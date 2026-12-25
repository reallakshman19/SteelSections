"""Real desktop UI: exact published Bentley W14x99 separate source action sets."""
import argparse,json,math,os,sys
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright,expect
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_us_h1b16 import check_reference,model,KSI

def main():
 p=argparse.ArgumentParser()
 p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
 a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
 raw=model();src=raw["design_opts"]["us_code_basis"].pop("independent_action_sets_reference")
 input_path=a.evidence/"original-source-model.json";input_path.write_text(json.dumps(raw,indent=2))
 class Handler(SimpleHTTPRequestHandler):
  def log_message(self,*args):pass
 server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=str(a.site.resolve())))
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  errors=[];page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept())
  page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]')
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  q("file").set_input_files(input_path);expect(q("status")).to_contain_text("Draft model loaded")
  assert q("method").input_value()=="linear"
  q("solve").click();expect(q("status")).to_contain_text("US_LOAD_COVERAGE",timeout=120000)
  page.screenshot(path=str(a.evidence/"original-load-coverage-guard.png"))
  q("entity-kind").select_option("members");q("entity-id").fill("M");q("find-entity").click()
  page.locator('[data-hud="settings-box"]').click()
  settings=q("project-settings");settings.get_by_label("Independent source action sets reference (optional; review only)",exact=True).fill(src)
  settings.get_by_role("button",name="Apply project settings",exact=True).click()
  expect(q("status")).to_contain_text("Project settings applied")
  settings.get_by_text("Bind source-declared AISC E3 / E4 / F2 / F3 / F6 / G6 / H3 to a 3D member",exact=True).click()
  sb=settings.locator('[data-us-benchmark="member-binding"]')
  sb.get_by_label("Scoped member ID").fill("M");sb.get_by_label("Scoped member ULS combination").select_option("B505-LRFD");sb.get_by_label("Scoped member check").select_option("H1B16")
  sb.get_by_role("button",name="Copy actual custom geometry and E").click()
  expect(sb.get_by_role("status")).to_contain_text("Actual geometry and E copied")
  for label,value in [
   ("Source yield strength (MPa)",str(50*KSI)),
   ("Actual rolled member product reference","Bentley public W14x99 H1.B output; SULB nominal rolled dimensions"),
   ("Material grade / properties reference","Bentley SGR28 ASTM A992 Fy50 ksi; E29000 ksi; generic deck FY differs"),
   ("Source clear h/tw (required)","23.59"),
   ("Clear web source (required)","Bentley report clear h/tw 23.59"),
   ("Reviewed effective length / bracing reference","Bentley Kx=Ky=1, full 14ft, source assumption only; bottom twist free in model"),
   ("Declared code calculation G (MPa)",str(29000*KSI/2.6)),
   ("Source W warping constant (mm⁶)",str(18220*25.4**6)),
   ("W warping and geometry source","Bentley H1.B source W14x99 report"),
   ("Source doubly symmetric W and end restraint assumptions","Source rolled doubly symmetric W; no physically verified bottom twist"),
   ("E3 major effective length (mm)","4267.2"),("E3 minor effective length (mm)","4267.2"),("E4 torsional effective length (mm)","4267.2"),("Source entire unbraced length (mm)","4267.2"),
   ("Vendor declared Cb = 1.0","1"),("Vendor Cb source (required)","Bentley H1.B custom Cb1.000")
  ]:sb.get_by_label(label,exact=True).fill(value)
  sb.get_by_label("Exact ASD service combination",exact=True).select_option("B505-ASD")
  sb.get_by_label("Scoped member source confirmed").check();page.screenshot(path=str(a.evidence/"H1-source-inputs.png"))
  sb.get_by_role("button",name="Bind selected member clause").click();expect(q("status")).to_contain_text("Stored source-declared H1B16 binding",timeout=120000)
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  f=a.evidence/"H1-actual-UI-result.json";dl.value.save_as(f);data=json.loads(f.read_text())
  assert data["input_sha256"]==data["clause_registry"]["input_sha256"]
  check_reference(data["result"])
  receipts=[r for r in data["clause_registry"]["receipts"] if r["check_id"]=="US.H1B16"]
  assert {r["combo_id"] for r in receipts}=={"B505-LRFD","B505-ASD"}
  receipt=next(r for r in receipts if r["combo_id"]=="B505-LRFD")
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option("B505-LRFD")
  q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.H1B16")
  label=q("canvas").locator('[data-ur-label-member="M"]')
  expect(label).to_have_attribute("data-ur-receipt",receipt["receipt_id"],timeout=30000)
  assert math.isclose(float(label.get_attribute("data-ur-value")),receipt["utilization"],abs_tol=1e-12)
  label.click();row=q("results-explorer").locator('[data-clause-check="US.H1B16"][data-clause-case="B505-LRFD"]')
  expect(row).to_have_attribute("data-clause-linked","true")
  summary=q("results-explorer").locator("[data-h1b16-summary]")
  expect(summary).to_contain_text("LRFD");expect(summary).to_contain_text("ASD");expect(summary).to_contain_text("diagnostic only")
  summary.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"H1-paired-result.png"))
  # Select actual ASD (not the LRFD anchor) and verify its separate heat label.
  asd=next(r for r in receipts if r["combo_id"]=="B505-ASD")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option("B505-ASD")
  expect(label).to_have_attribute("data-ur-receipt",asd["receipt_id"],timeout=30000)
  assert math.isclose(float(label.get_attribute("data-ur-value")),asd["utilization"],abs_tol=1e-12)
  label.click();expect(q("results-explorer").locator('[data-clause-check="US.H1B16"][data-clause-case="B505-ASD"]')).to_have_attribute("data-clause-linked","true")
  page.screenshot(path=str(a.evidence/"H1-ASD-linked-heat.png"))
  assert not errors,errors
  (a.evidence/"H1-browser-receipt.json").write_text(json.dumps({"input_sha256":data["input_sha256"],"receipts":receipts,"equilibrium":data["result"]["equilibrium_by_combo"],"ui_journey":"import source; reproduce original coverage refusal; enable explicit independent reference; bind exact H1.B cases; solve and download; click true LRFD heat label to both method receipts","browser_errors":errors},indent=2))
  browser.close()
 server.shutdown()
if __name__=="__main__":main()
