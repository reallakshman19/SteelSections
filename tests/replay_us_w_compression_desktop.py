"""Actual browser user controls: public B5-02 benchmark, or private local file."""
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
 p.add_argument("--model",type=Path,default=Path(__file__).parent/"fixtures/us-member-wcomp-control.json")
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
  sb.get_by_label("Scoped member ID").fill(mid);sb.get_by_label("Scoped member ULS combination").select_option(case);sb.get_by_label("Scoped member check").select_option("WCOMP")
  sb.get_by_role("button",name="Copy actual custom geometry and E").click()
  expect(sb.get_by_role("status")).to_contain_text("Actual geometry and E copied")
  for label,value in [
   ("Source yield strength (MPa)",str(70*KSI)),
   ("Actual rolled member product reference","Public Bentley W6x15 source geometry"),
   ("Material grade / properties reference","Public source Fy70 ksi; reported Fu65 inconsistent. Fy only."),
   ("Source clear h/tw (required)",str((5.99-2*.51)/.23)),
   ("Clear web source (required)","Public reference h=d-2kdes"),
   ("Reviewed effective length / bracing reference","Public source pinned/guide, Lx=Ly=Lz=36 in declared comparison; Lz assumed explicitly"),
   ("Declared code calculation G (MPa)",str(11200*KSI)),
   ("Source W warping constant (mm⁶)",str(76.45*25.4**6)),
   ("W warping and geometry source","Public Bentley Cw=76.45 in6"),
   ("Reviewed doubly symmetric rolled W and centered restraint scope","Doubly symmetric rolled W; centered restraints only, no offset bracing"),
   ("E3 major effective length (mm)","914.4"),("E3 minor effective length (mm)","914.4"),("E4 torsional effective length (mm)","914.4")]:
    sb.get_by_label(label,exact=True).fill(value)
  sb.get_by_label("Scoped member source confirmed").check();page.screenshot(path=str(a.evidence/"W-source-inputs.png"))
  sb.get_by_role("button",name="Bind selected member clause").click()
  expect(q("status")).to_contain_text("Stored source-declared WCOMP binding",timeout=120000)
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  f=a.evidence/"W-actual-UI-result.json";dl.value.save_as(f);data=json.loads(f.read_text())
  assert data["input_sha256"]==data["clause_registry"]["input_sha256"]
  assert all(x["status"]=="PASS" for x in data["result"]["equilibrium_by_combo"].values())
  acheck=data["result"]["steel_design"]["members"][mid]["additional_member_case_checks"][case]["WCOMP"]["check"]
  assert acheck["status"]=="REVIEW" and acheck["governing_mode"]=="FLEXURAL_Y"
  assert [x["class"] for x in acheck["classification"].values()]==["SLENDER","NONSLENDER","NONCOMPACT","COMPACT"]
  assert abs(acheck["available_kn"]/(262.03*KIP)-1)<.005
  assert abs(acheck["ur"]-.057)<.0005 and abs(acheck["pure_axial_h1_ratio"]-.029)<.0005
  assert abs(acheck["demand_kn"]-15*KIP)<.01
  assert acheck["material_status"]=="FY_ONLY_GRADE_UNVERIFIED" and data["result"]["steel_design"]["status"]=="NOT_EVALUATED"
  receipt=next(x for x in data["clause_registry"]["receipts"] if x["check_id"]=="US.WCOMP" and x["combo_id"]==case)
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option(case)
  q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.WCOMP")
  label=q("canvas").locator(f'[data-ur-label-member="{mid}"]')
  expect(label).to_have_attribute("data-ur-receipt",receipt["receipt_id"],timeout=30000)
  assert math.isclose(float(label.get_attribute("data-ur-value")),acheck["ur"],abs_tol=1e-12)
  label.click();row=q("results-explorer").locator(f'[data-clause-check="US.WCOMP"][data-clause-case="{case}"]')
  expect(row).to_have_attribute("data-clause-linked","true")
  step=q("results-explorer").locator('[data-clause-step="compression_flange_ratio"]')
  expect(step).to_contain_text("SLENDER")
  expect(q("results-explorer").locator('[data-clause-step="flexure_flange_ratio"]')).to_contain_text("NONCOMPACT")
  expect(q("results-explorer").locator('[data-clause-step="flexure_web_ratio"]')).to_contain_text("COMPACT")
  expect(q("results-explorer").locator('[data-clause-step="compression_web_ratio"]')).to_contain_text("NONSLENDER")
  summary=q("results-explorer").locator("[data-w-compression-summary]");expect(summary).to_contain_text("FLEXURAL_Y · governing");expect(summary).to_contain_text("FY_ONLY_GRADE_UNVERIFIED");summary.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"W-summary.png"))
  row.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"W-actual-heat-receipt.png"))
  step.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"W-classification-trace.png"))
  report={"model":raw["project_id"],"input_sha256":data["input_sha256"],"analysis_equilibrium":{k:v["status"] for k,v in data["result"]["equilibrium_by_combo"].items()},
          "classification":acheck["classification"],"modes":acheck["modes"],"available_kn":acheck["available_kn"],"ur":acheck["ur"],"h1":acheck["pure_axial_h1_ratio"],"material_status":acheck["material_status"],"status":acheck["status"],"user_journey":"import via file input; copy actual properties; manually enter source fields; confirm; solve; download; heat label linked to trace","browser_errors":errors}
  assert not errors,errors
  (a.evidence/"W-browser-receipt.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
  browser.close()
 server.shutdown()
if __name__=="__main__":main()
