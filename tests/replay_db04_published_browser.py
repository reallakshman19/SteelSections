"""Real packaged static Chromium replay; run with locally prepared runtime."""
import argparse,json,math,os,re
from pathlib import Path
from threading import Thread
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument("build",type=Path);p.add_argument("--chromium",required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--resume",action="store_true",help="Recheck saved six completed browser results and replay Workbench in a fresh browser")
 a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 d=json.loads((a.build/"data/published_supplement_r01.json").read_text())
 server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=a.build));Thread(target=server.serve_forever,daemon=True).start()
 url=f"http://127.0.0.1:{server.server_port}/web/index.html"
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=["--no-sandbox"])
  c=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
  page=c.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)));checks=[];pairs=[]
  page.goto(url);expect(page.locator("#engine")).to_contain_text("PyNite ready",timeout=120000)
  expect(page.locator("#catalogue-status")).to_contain_text("89 from locked CSV")
  expect(page.locator("#catalogue-status")).to_contain_text("6 separately selectable")
  assert page.locator('select[name="post_section"]').input_value()=="UC 152x152x30"
  assert page.locator('select[name="beam_section"]').input_value()=="UB 203x133x25"
  assert page.locator('select[name="beam_section"] option').count()==96
  def download(loc,path):
   with page.expect_download() as dl:loc.click()
   dl.value.save_as(path)
   return json.loads(path.read_text())
  old=download(page.locator("#save"),a.out/"old-default.json");assert "published_section_bindings" not in old
  checks.append("95 section choices including six supplementary; historical default unchanged")
  page.locator('select[name="support_type"]').select_option("Cantilever")
  for key,value in {"height_m":".5","width_m":".5","fy_vertical_kn":"1","fz_friction_kn":"0","fx_lateral_kn":"0","fy_hydrotest_kn":"0","fx_seismic_kn":"0","load_offset_ratio":"1"}.items():page.locator(f'input[name="{key}"]').fill(value)
  page.locator('input[name="include_self_weight"]').uncheck()
  for i,r in enumerate(d["records"],1):
   if a.resume:
    m=json.loads((a.out/f"case-{i}.json").read_text());out=json.loads((a.out/f"result-{i}.json").read_text())
   else:
    page.locator('select[name="beam_section"]').select_option(r["name"])
    expect(page.locator("#case-catalogue-status")).to_contain_text(r["nominal_designation"])
    m=download(page.locator("#save"),a.out/f"case-{i}.json")
    assert m["published_section_bindings"]=={r["name"]:"7a3a97fac2078080d7d0fd007b7827c469b7e30b8cc78fa34b48b0911ff79605"}
    page.locator("#run").click()
    expect(page.locator("#export")).to_have_text("Export results JSON",timeout=120000)
    expect(page.locator("#export")).to_be_enabled(timeout=120000)
    out=download(page.locator("#export"),a.out/f"result-{i}.json")
   # Export wraps input model and results in some app versions.
   design=out.get("result",out)
   if "analysis" not in design: design=out.get("results",{});
   if "analysis" not in design: raise AssertionError("Missing actual analysis in exported result: "+str(list(out)))
   ar=design["analysis"]["result"];expected=1*.5**3/(3*205e3*1000*r["Ixx"])*1e3
   assert math.isclose(ar["max_defl_mm"],expected,rel_tol=.01),(r["name"],ar["max_defl_mm"],expected)
   rr=ar["reactions"]["N_WALL"]["SLS_combos"][ar["sls_combo"]]
   assert math.isclose(rr["Fy_kn"],1,abs_tol=1e-7)
   assert design["published_section_bindings"]==m["published_section_bindings"]
   pairs.append({"name":r["name"],"actual_mm":ar["max_defl_mm"],"independent_mm":expected,"reaction_Fy_kN":rr["Fy_kn"],"design_screen_status":design["status"]})
  checks.append("six actual browser solver hand-checks with explicit source bindings")
  page.locator("#open").set_input_files(str(a.out/"case-1.json"))
  expect(page.locator('select[name="beam_section"]')).to_have_value(d["records"][0]["name"])
  expect(page.locator("#case-catalogue-status")).to_contain_text(d["records"][0]["nominal_designation"])
  restored=download(page.locator("#save"),a.out/"reopened-case.json");assert restored==json.loads((a.out/"case-1.json").read_text())
  checks.append("saved Single Support case restores exact source binding and all values")
  page.screenshot(path=str(a.out/"single-desktop.png"))
  page.get_by_role("button",name="3D Workbench").click()
  page.locator('[data-wb="convert"]').click()
  expect(page.locator('[data-wb="json"]')).to_have_value(re.compile(re.escape(d["records"][0]["name"])),timeout=120000)
  wb=download(page.locator('[data-wb="save"]'),a.out/"workbench.json")
  wb=wb.get("model",wb);assert wb["metadata"]["published_section_bindings"]==restored["published_section_bindings"]
  page.locator('[data-wb="solve"]').click()
  expect(page.locator('[data-wb="download-result"]')).to_be_visible(timeout=120000)
  wb_out=download(page.locator('[data-wb="download-result"]'),a.out/"workbench-result.json")
  assert wb_out["published_section_bindings"]==restored["published_section_bindings"]
  checks.append("template to Workbench preserves source; real Workbench solver executed")
  page.screenshot(path=str(a.out/"workbench-desktop.png"))
  assert not errors,errors
  (a.out/"receipt.json").write_text(json.dumps({"desktop":"1440x900","checks":checks,"six_solver_pairs":pairs,"page_errors":errors},indent=2))
  print(json.dumps({"checks":checks,"six_solver_pairs":pairs},indent=2),flush=True)
  browser.close()
 server.shutdown()
if __name__=="__main__":main()
