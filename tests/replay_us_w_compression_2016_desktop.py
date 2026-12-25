"""Actual browser user controls: public B5-03 W14x90 benchmark."""
import argparse,json,math,os
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright,expect

KSI=6.894757293168361;KIP=4.4482216152605
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
 p.add_argument("--model",type=Path,default=Path(__file__).parent/"fixtures/us-member-wcomp16-control.json")
 a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
 raw=json.loads(a.model.read_text());mid=raw["members"][0]["id"];case=next(iter(raw["load_combinations"]["ULS"]))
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
  q("file").set_input_files(a.model);expect(q("status")).to_contain_text("Draft model loaded")
  assert q("method").input_value()=="linear"
  page.locator('[data-hud="settings-box"]').click()
  settings=q("project-settings");settings.get_by_text("Bind source-declared AISC E3 / E4 / F2 / F3 / F6 / G6 / H3 to a 3D member",exact=True).click()
  sb=settings.locator('[data-us-benchmark="member-binding"]')
  sb.get_by_label("Scoped member ID").fill(mid);sb.get_by_label("Scoped member ULS combination").select_option(case);sb.get_by_label("Scoped member check").select_option("WCOMP16")
  sb.get_by_role("button",name="Copy actual custom geometry and E").click()
  expect(sb.get_by_role("status")).to_contain_text("Actual geometry and E copied")
  for label,value in [
   ("Source yield strength (MPa)",str(50*KSI)),
   ("Actual rolled member product reference","Public Bentley W14x90 source geometry, Nucor dimensions"),
   ("Material grade / properties reference","Public source ASTM A992 Fy50 ksi, Fu65 ksi; no product certificate."),
   ("Source clear h/tw (required)",str((14-2*1.31)/.44)),
   ("Clear web source (required)","Public reference h=d-2kdes"),
   ("Reviewed effective length / bracing reference","Bentley design Lx=30ft, Ly=15ft, Lz=30ft. No interior physical brace modeled."),
   ("Declared code calculation G (MPa)",str(29000*KSI/2.6)),
   ("Source W warping constant (mm⁶)",str(15930*25.4**6)),
   ("W warping and geometry source","Public Bentley Cw=15930 in6"),
   ("Reviewed doubly symmetric rolled W and centered restraint scope","Doubly symmetric rolled W; centered restraints only, no offset bracing"),
   ("E3 major effective length (mm)","9144"),("E3 minor effective length (mm)","4572"),("E4 torsional effective length (mm)","9144")]:
    sb.get_by_label(label,exact=True).fill(value)
  sb.get_by_label("Scoped member source confirmed").check();page.screenshot(path=str(a.evidence/"W-source-inputs.png"))
  sb.get_by_role("button",name="Bind selected member clause").click()
  expect(q("status")).to_contain_text("Stored source-declared WCOMP16 binding",timeout=120000)
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  f=a.evidence/"W-actual-UI-result.json";dl.value.save_as(f);data=json.loads(f.read_text())
  assert data["input_sha256"]==data["clause_registry"]["input_sha256"]
  assert all(x["status"]=="PASS" for x in data["result"]["equilibrium_by_combo"].values())
  acheck=data["result"]["steel_design"]["members"][mid]["additional_member_case_checks"][case]["WCOMP16"]["check"]
  assert acheck["status"]=="FAIL" and acheck["governing_mode"]=="TORSIONAL_Z"
  assert acheck["edition"]=="360-16"
  assert [x["class"] for x in acheck["classification"].values()]==["NONSLENDER","NONSLENDER","NONCOMPACT","COMPACT"]
  for k,cap in (("FLEXURAL_X",927.5),("FLEXURAL_Y",1003.),("TORSIONAL_Z",837.0)):
   assert abs(acheck["modes"][k]["lrfd_kn"]/(cap*KIP)-1)<.005
  assert abs(acheck["ur"]-1.004)<.005
  assert abs(acheck["demand_kn"]-840*KIP)<.01
  assert not acheck["engineering_qualified"] and data["result"]["steel_design"]["status"]=="FAIL"
  assert data["result"]["elastic_stability"]["status"]=="FAIL" and abs(data["result"]["elastic_stability"]["alpha_cr"]/.9517481169407341-1)<.005
  assert data["result"]["frame_analysis_status"]=="FAIL"
  assert abs(data["result"]["max_defl_mm"]-6.663162003903708)<.01
  receipt=next(x for x in data["clause_registry"]["receipts"] if x["check_id"]=="US.WCOMP16" and x["combo_id"]==case)
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option(case)
  q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.WCOMP16")
  label=q("canvas").locator(f'[data-ur-label-member="{mid}"]')
  expect(label).to_have_attribute("data-ur-receipt",receipt["receipt_id"],timeout=30000)
  assert math.isclose(float(label.get_attribute("data-ur-value")),acheck["ur"],abs_tol=1e-12)
  label.click();row=q("results-explorer").locator(f'[data-clause-check="US.WCOMP16"][data-clause-case="{case}"]')
  expect(row).to_have_attribute("data-clause-linked","true")
  step=q("results-explorer").locator('[data-clause-step="compression_flange_ratio"]')
  expect(step).to_contain_text("NONSLENDER")
  expect(q("results-explorer").locator('[data-clause-step="flexure_flange_ratio"]')).to_contain_text("NONCOMPACT")
  expect(q("results-explorer").locator('[data-clause-step="flexure_web_ratio"]')).to_contain_text("COMPACT")
  expect(q("results-explorer").locator('[data-clause-step="compression_web_ratio"]')).to_contain_text("NONSLENDER")
  summary=q("results-explorer").locator("[data-w-compression-summary]");expect(summary).to_contain_text("TORSIONAL_Z · governing");expect(summary).to_contain_text("PROJECT_DECLARED_NOT_INDEPENDENTLY_VERIFIED");expect(summary).to_contain_text("AISC 360-16");expect(summary).to_contain_text("· FAIL");summary.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"W-summary.png"))
  row.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"W-actual-heat-receipt.png"))
  step.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"W-classification-trace.png"))
  report={"model":raw["project_id"],"input_sha256":data["input_sha256"],"analysis_equilibrium":{k:v["status"] for k,v in data["result"]["equilibrium_by_combo"].items()},
          "classification":acheck["classification"],"modes":acheck["modes"],"available_kn":acheck["available_kn"],"ur":acheck["ur"],"physical_stability":data["result"]["elastic_stability"],"resistance_edition":acheck["edition"],"physical_length_mm":acheck["physical_length_mm"],"declared_effective_lengths_mm":acheck["declared_effective_lengths_mm"],"material_status":acheck["material_status"],"status":acheck["status"],"user_journey":"import via file input; copy actual properties; manually enter source fields; confirm; solve; download; heat label linked to trace","browser_errors":errors}
  assert not errors,errors
  (a.evidence/"W-browser-receipt.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
  browser.close()
 server.shutdown()
if __name__=="__main__":main()
