"""OV05 real solved reported UR values, bands/status patterns, source custody and stale removal."""
import argparse, functools, http.server, json, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q=lambda k:page.locator(f'[data-wb="{k}"]');raw=lambda:json.loads(q("json").input_value());layer=lambda:q("canvas").locator('[data-layer="interactive-input-labels"]')
  q("example").select_option("T1_2Tier_Rack_BS5950");page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
  page.context.set_offline(True);initial=raw();q("overlay-toggle").click()
  q("overlay-preset").select_option("strength-ur");expect(q("overlay-mode")).to_have_value("off");expect(layer().locator('[data-overlay-field="result_ur"]')).to_have_count(0)
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as d:q("download-result").click()
  d.value.save_as(a.evidence/"actual-result.json")
  result=json.loads((a.evidence/"actual-result.json").read_text())["result"];checks=result["steel_design"]["members"]
  assert checks and raw()==initial
  q("overlay-preset").select_option("strength-ur");expect(q("overlay-mode")).to_have_value("ur")
  expect(q("results-explorer").get_by_label("Result overlay",exact=True)).to_have_value("ur")
  expect(q("canvas").locator('[data-layer="result-overlay"]')).to_have_count(1)
  assert q("canvas").locator('[data-result-kind="review"]').count()==1
  page.wait_for_function("""[...document.querySelectorAll('[data-wb=canvas] [data-result-kind]')].some(p=>['blue','teal','yellow','orange','red'].includes(p.dataset.resultKind)&&p.getAttribute('d'))""")
  q("ur-next").click();source=q("ur-source");expect(source).to_be_visible()
  crit=source.get_attribute("data-ur-member");assert crit in checks
  assert checks[crit]["Status"] in ("FAIL","REVIEW") or checks[crit].get("Gov. UR",0)>.95
  assert raw()==initial
  page.screenshot(path=str(a.evidence/"critical-ur.png"))
  # Select an actual numeric member through existing ID finder, select only its label.
  selected=next((i for i,r in checks.items() if isinstance(r.get("Gov. UR"),(int,float)) and isinstance(r.get("Shear UR"),(int,float))),None);assert selected
  q("overlay-settings").locator("summary").click();q("overlay-scope").select_option("selected");q("overlay-settings").locator("summary").click()
  q("entity-kind").select_option("members");q("entity-id").fill(selected);q("find-entity").click()
  label=layer().locator('[data-overlay-field="result_ur"]')
  expect(label).to_have_attribute("data-overlay-entity",selected);expect(label).to_have_attribute("data-overlay-component","Gov. UR")
  label.click();expect(source).to_have_attribute("data-ur-member",selected);expect(source).to_have_attribute("data-ur-case",checks[selected]["Gov. Combo"])
  assert float(source.get_attribute("data-ur-value"))==checks[selected]["Gov. UR"]
  assert source.evaluate("(e)=>e===document.activeElement && e.classList.contains('wb-linked-input')"),source.evaluate("(e)=>({active:document.activeElement?.outerHTML.slice(0,300),cls:e.className})")
  assert "wb-svg-label-active" in label.get_attribute("class")
  verified_metrics={}
  for metric in ["Shear UR","Torsion UR","Local UR","Buckling UR","Amplified interaction UR"]:
   if metric not in [o.get_attribute("value") for o in q("ur-metric").locator("option").all()]:continue
   q("ur-metric").select_option(metric);expect(label).to_have_attribute("data-overlay-component",metric);label.click()
   v=checks[selected].get(metric)
   assert (source.get_attribute("data-ur-value")=="" if v is None else float(source.get_attribute("data-ur-value"))==v)
   expect(source).to_contain_text("not independent maximum");expect(source).to_have_attribute("data-ur-case",checks[selected]["Gov. Combo"])
   verified_metrics[metric]=v
  assert set(verified_metrics)=={"Shear UR","Torsion UR","Local UR","Buckling UR","Amplified interaction UR"}
  q("ur-metric").select_option("Shear UR");expect(label).to_have_attribute("data-overlay-component","Shear UR");label.click()
  assert float(source.get_attribute("data-ur-value"))==checks[selected]["Shear UR"]
  # Source term stays unchanged after visual thresholds and fixed ranges.
  q("overlay-settings").locator("summary").click();q("ur-band-0").fill(".4");q("ur-band-0").press("Tab");expect(q("overlay-legend")).to_contain_text("≤ 0.4")
  q("ur-band-0").fill(".99");q("ur-band-0").press("Tab");expect(q("overlay-notice")).to_contain_text("must increase")
  q("ur-band-0").fill(".5");q("ur-band-0").press("Tab")
  q("ur-range").select_option("fixed");q("ur-max").fill("2000");q("ur-max").press("Tab");q("ur-min").fill("1000");q("ur-min").press("Tab")
  expect(q("overlay-legend")).to_contain_text("Fixed display 1000–2000")
  q("overlay-settings").locator("summary").click();assert float(source.get_attribute("data-ur-value"))==checks[selected]["Shear UR"]
  page.wait_for_function("""document.querySelector('[data-wb=canvas] [data-result-kind=outside]')?.getAttribute('d')""")
  page.screenshot(path=str(a.evidence/"fixed-window.png"))
  q("overlay-legend").locator('[data-overlay-legend="outside"]').click();expect(q("overlay-legend").locator('[data-overlay-legend="outside"]')).to_have_attribute("aria-pressed","true")
  assert raw()==initial
  # Navigate to real member input; editing invalidates the exact source and layer.
  source.get_by_role("button",name="Open member inputs").click();expect(q("edit-rot")).to_be_visible()
  old=float(q("edit-rot").input_value());q("edit-rot").fill(str(old+15));q("apply-edit").click()
  expect(q("overlay-mode")).to_have_value("off");expect(q("canvas").locator('[data-layer="result-overlay"]')).to_have_count(0)
  expect(layer().locator('[data-overlay-field="result_ur"]')).to_have_count(0);expect(source).to_be_hidden()
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"selected_member":selected,"critical_member":crit,"governing_combo":checks[selected]["Gov. Combo"],"reported_gov_ur":checks[selected]["Gov. UR"],"reported_shear_ur":checks[selected]["Shear UR"],"verified_subterms":verified_metrics,"source_exact":True,"review_status_pattern":True,"visual_band_thresholds":True,"fixed_visual_window":True,"critical_navigation":True,"reverse_highlight":True,"no_model_mutation_until_edit":True,"stale_removed":True,"offline":True,"page_errors":errors},indent=2))
  print("OV05 reported UR heatmap browser PASS");b.close()
finally:s.shutdown()
