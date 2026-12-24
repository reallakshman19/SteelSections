"""OV04 actual offline desktop presets, independent groups, current-result sync and bounded labels."""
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
  page=b.new_page(viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q=lambda k:page.locator(f'[data-wb="{k}"]');raw=lambda:json.loads(q("json").input_value());layer=lambda:q("canvas").locator('[data-layer="interactive-input-labels"]');labels=lambda:layer().locator('[data-overlay-entity]')
  q("example").select_option("T1_2Tier_Rack_BS5950");page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
  page.context.set_offline(True);initial=raw();m=initial["members"][0];load=initial["interface_loads"][0]
  def pick(kind,id):
   q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
  pick("members",m["id"]);expect(q("overlay-preset")).to_be_hidden();normal=q("canvas").locator("svg").bounding_box();assert normal["height"]>=520,normal
  q("overlay-toggle").click();expect(q("overlay-preset")).to_be_visible();expect(q("overlay-toggle")).to_have_attribute("aria-expanded","true");q("overlay-preset").select_option("model");expect(q("input-labels")).to_be_checked()
  expect(layer().locator('[data-overlay-field="section"]')).to_have_count(1)
  q("overlay-settings").locator("summary").click();q("overlay-group-model").uncheck()
  expect(layer().locator('[data-overlay-field="section"]')).to_have_count(0)
  assert layer().locator('[data-overlay-field^="release_"]').count()>0
  q("overlay-group-model").check();q("overlay-scope").select_option("visible");q("overlay-density").select_option("24");q("overlay-font").select_option("13")
  q("overlay-settings").locator("summary").click()
  page.wait_for_function("document.querySelector('[data-wb=canvas] [data-layer=interactive-input-labels]').dataset.labelScope==='visible'")
  assert labels().count()<=24 and labels().count()>1
  assert layer().locator('text[font-size="13"]').count()==labels().count()
  boxes=labels().locator("rect").evaluate_all("""els=>els.map(e=>{const b=e.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom]})""")
  for i,a1 in enumerate(boxes):
   for a2 in boxes[i+1:]:
    assert a1[2]<=a2[0]+.1 or a2[2]<=a1[0]+.1 or a1[3]<=a2[1]+.1 or a2[3]<=a1[1]+.1
  page.screenshot(path=str(a.evidence/"visible-labels.png"))
  q("overlay-preset").select_option("loads");pick("interface_loads",load["id"]);expect(layer().locator('[data-overlay-field="signed_action"]')).not_to_have_count(0)
  assert layer().locator('[data-overlay-field="section"]').count()==0;assert raw()==initial
  q("overlay-preset").select_option("strength");assert q("overlay-mode").input_value()=="off";expect(layer().locator('[data-overlay-entity]')).to_have_count(0)
  assert raw()==initial
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  solved=raw();assert solved==initial
  q("overlay-preset").select_option("strength");assert q("overlay-mode").input_value()=="utilization"
  explorer=q("results-explorer");expect(explorer.get_by_label("Result overlay",exact=True)).to_have_value("utilization")
  paths=q("canvas").locator('[data-layer="result-overlay"]');expect(paths).to_have_count(1)
  button=q("overlay-legend").locator('[data-overlay-legend="fail"]');button.click();expect(button).to_have_attribute("aria-pressed","true")
  page.wait_for_function("""[...document.querySelectorAll('[data-wb=canvas] [data-result-kind]')].filter(p=>p.dataset.resultKind!=='fail').every(p=>!p.getAttribute('d'))""")
  page.screenshot(path=str(a.evidence/"strength-filter.png"))
  q("overlay-preset").select_option("service");expect(q("overlay-mode")).to_have_value("deflection");expect(explorer.get_by_label("Result overlay",exact=True)).to_have_value("deflection")
  assert all(json.loads(o.get_attribute("value"))[0]=="SLS" for o in q("overlay-combo").locator("option").all())
  q("overlay-scale").select_option("10");expect(explorer.get_by_label("Displacement display scale",exact=True)).to_have_value("10")
  expect(paths).to_have_count(1);assert q("canvas").locator('[data-result-kind="deflection"]').count()==1
  page.screenshot(path=str(a.evidence/"service-overlay.png"))
  explorer.get_by_label("Result overlay",exact=True).select_option("reactions");expect(q("overlay-mode")).to_have_value("reactions")
  assert q("canvas").locator('[data-result-kind="reactions"]').count()==1
  q("overlay-settings").locator("summary").click();q("overlay-range").select_option("fixed");q("overlay-range-max").fill("5");q("overlay-range-max").press("Tab");expect(q("overlay-legend")).to_contain_text("fixed 0–5 kN")
  q("overlay-settings").locator("summary").click()
  assert raw()==initial
  q("overlay-toggle").click();expect(q("overlay-mode")).to_be_hidden();expect(q("overlay-toggle")).to_have_attribute("aria-expanded","false");assert q("canvas").locator('[data-result-kind="reactions"]').count()==1
  q("overlay-toggle").click();expect(q("overlay-mode")).to_have_value("reactions")
  q("overlay-preset").select_option("model");pick("members",m["id"]);layer().locator('[data-overlay-field="rotation_deg"]').click();q("edit-rot").fill("15");q("apply-edit").click()
  expect(q("overlay-mode")).to_have_value("off");expect(q("canvas").locator('[data-layer="result-overlay"]')).to_have_count(0)
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"presets":True,"collapsed_normal_canvas_px":normal["height"],"collapse_preserves_overlay":True,"independent_groups":True,"visible_limit":len(boxes),"nonoverlapping":True,"font":13,"critical_requires_current_result":True,"one_result_layer":True,"legend_filter":True,"exact_sls_combo_and_scale":True,"reverse_result_mode_sync":True,"fixed_arrow_range":True,"view_only_nonmutation":True,"stale_result_removed":True,"offline":True,"page_errors":errors},indent=2))
  print("OV04 overlay config browser PASS");b.close()
finally:s.shutdown()
