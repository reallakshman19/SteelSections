"""Actual browser user controls: public B5-03 W18x50 exact uniform F2 benchmark."""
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
 p.add_argument("--model",type=Path,default=Path(__file__).parent/"fixtures/us-member-f2ltb16-control.json")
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
  q("entity-kind").select_option("members");q("entity-id").fill(mid);q("find-entity").click();page.locator('[data-hud="member-loads-box"]').click()
  loads=q("member-loads")
  # Edit source rows through the actual form, not an API. Original source rows
  # imported from published data preserve exact values. Re-enter both loads.
  for name,lc,w in (("UDL-D","D",-.45*KIP/.3048),("UDL-L","L",-.75*KIP/.3048)):
   loads.get_by_role("button",name="Edit "+name,exact=True).click()
   loads.get_by_label("Uniform load ID",exact=True).fill(name)
   loads.get_by_label("Uniform load case",exact=True).fill(lc)
   loads.get_by_label("Uniform global Y (kN/m)",exact=True).fill(str(w))
   loads.get_by_label("Uniform load source",exact=True).fill("Bentley public F.1-2B full-span uniform gravity")
   loads.get_by_role("button",name="Save uniform load",exact=True).click()
   expect(q("status")).to_contain_text("Saved exact full-span uniform load "+name)
  page.screenshot(path=str(a.evidence/"UDL-user-inputs.png"))
  page.locator('[data-hud="settings-box"]').click()
  settings=q("project-settings");settings.get_by_text("Bind source-declared AISC E3 / E4 / F2 / F3 / F6 / G6 / H3 to a 3D member",exact=True).click()
  sb=settings.locator('[data-us-benchmark="member-binding"]')
  sb.get_by_label("Scoped member ID").fill(mid);sb.get_by_label("Scoped member ULS combination").select_option(case);sb.get_by_label("Scoped member check").select_option("F2LTB16")
  sb.get_by_role("button",name="Copy actual custom geometry and E").click()
  expect(sb.get_by_role("status")).to_contain_text("Actual geometry and E copied")
  L=35*.3048;stations=[0,L/3,2*L/3,L]; station_strings=[str(x) for x in stations]
  for label,value in [
   ("Source yield strength (MPa)",str(50*KSI)),
   ("Actual rolled member product reference","Public Bentley W18x50 source geometry, Nucor dimensions"),
   ("Material grade / properties reference","Public source ASTM A992 Fy50 ksi, Fu65 ksi; no product certificate."),
   ("Source clear h/tw (required)","45.23"),
   ("Clear web source (required)","Public Bentley output clear web ratio 45.23"),
   ("Reviewed effective length / bracing reference","Bentley design thirds. No interior physical brace modeled."),
   ("Reviewed brace stations (m, comma-separated)",",".join(station_strings)),
   ("F2 source rts (mm)",str(1.98*25.4)),("F2 source ho (mm)",str(17.4*25.4)),
   ("Vendor declared Cb (optional comparison only)","1.01"),("Vendor Cb source (if entered)","Bentley declared CB1.01 ALL")
  ]:sb.get_by_label(label,exact=True).fill(value)
  for x,v in zip(station_strings,("TWIST_RESTRAINT","BOTH_FLANGES","BOTH_FLANGES","TWIST_RESTRAINT")):sb.get_by_label("Brace coverage at "+x+" m",exact=True).select_option(v)
  sb.get_by_label("Scoped member source confirmed").check();page.screenshot(path=str(a.evidence/"F2-source-inputs.png"))
  sb.get_by_role("button",name="Bind selected member clause").click()
  expect(q("status")).to_contain_text("Stored source-declared F2LTB16 binding",timeout=120000)
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  f=a.evidence/"F2-actual-UI-result.json";dl.value.save_as(f);data=json.loads(f.read_text())
  exp=json.loads(Path(__file__).with_name("fixtures").joinpath("us-member-f2ltb16-expected.json").read_text());M=KIP*.3048
  assert data["input_sha256"]==data["clause_registry"]["input_sha256"]
  result=data["result"]
  assert all(x["status"]=="PASS" for x in result["equilibrium_by_combo"].values())
  assert math.isclose(result["max_defl_mm"],exp["sls_deflection_mm"],rel_tol=1e-8)
  assert len(result["uniform_member_loads"])==2
  acheck=result["steel_design"]["members"][mid]["additional_member_case_checks"][case]["F2LTB16"]
  assert acheck["Status"]=="REVIEW",acheck
  check=acheck["check"];assert check["resistance_edition"]=="360-16" and not check["engineering_qualified"]
  for row,expected in zip(acheck["interval_checks"],exp["segments"],strict=True):
   c=row["check"];s=row["segment"]
   assert math.isclose(c["cb"],expected["cb"],rel_tol=1e-8)
   assert math.isclose(c["available_knm"]/M,expected["lrfd_kip_ft"],rel_tol=1e-8)
   assert math.isclose(c["ur"],expected["ur"],rel_tol=1e-8)
   assert math.isclose(s["peak"]["moment_knm"]/M,-expected["peak_kip_ft"],rel_tol=1e-8)
   assert all(math.isclose(q["moment_knm"]/M,-v,rel_tol=1e-8) for q,v in zip(s["quarters"],expected["quarters_kip_ft"],strict=True))
  assert math.isclose(acheck["governing_interval"]["start_m"],L/3,rel_tol=1e-9)
  d=check["declared_cb_comparison"]
  assert abs(d["lrfd"]["available_knm"]/M/exp["vendor_lrfd_kip_ft"]-1)<.005
  assert abs(d["asd_available_knm"]/M/exp["vendor_asd_kip_ft"]-1)<.005
  receipt=next(x for x in data["clause_registry"]["receipts"] if x["check_id"]=="US.F2LTB16" and x["combo_id"]==case)
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option(case)
  q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.F2LTB16")
  label=q("canvas").locator(f'[data-ur-label-member="{mid}"]')
  expect(label).to_have_attribute("data-ur-receipt",receipt["receipt_id"],timeout=30000)
  assert math.isclose(float(label.get_attribute("data-ur-value")),check["ur"],abs_tol=1e-12)
  label.click();row=q("results-explorer").locator(f'[data-clause-check="US.F2LTB16"][data-clause-case="{case}"]')
  expect(row).to_have_attribute("data-clause-linked","true")
  summary=q("results-explorer").locator("[data-f2-comparison]");expect(summary).to_contain_text("AISC 360-16");expect(summary).to_contain_text("comparison only")
  details=q("results-explorer").locator("[data-ltb-intervals]");expect(details.locator("[data-ltb-governing=true]")).to_have_count(1)
  summary.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"F2-summary.png"));details.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"F2-intervals.png"))
  assert not errors,errors
  report={"input_sha256":data["input_sha256"],"actual":acheck,"deflection_mm":result["max_defl_mm"],"equilibrium":result["equilibrium_by_combo"],"user_journey":"file import; re-enter both uniform load rows through UI; source binding; solve; download actual result; select heat label and trace","browser_errors":errors}
  (a.evidence/"F2-browser-receipt.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
  browser.close()
 server.shutdown()
if __name__=="__main__":main()
