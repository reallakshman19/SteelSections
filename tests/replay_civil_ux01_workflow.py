"""Real desktop workflow routes all 24 panels without mutating the model."""
import argparse, functools, http.server, json, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args): pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
groups={"project":["settings-box","local-box"],"model":["inspector-box","create-member-box","attach-box","generic-shape-box","support-templates-box","assembly-library-box","arrays-box","section-catalogue-box"],"loads":["member-loads-box","bulk-load-box","environmental-loads-box","physical-stub-box"],"connections":["joint-context-box","joint-box","foundation-rebar-box","sleeper-box"],"analyze":["health-box","study-box","shear-panel"],"review":["results-box","schedule-report-box","staad-panel"]}
checks=[];errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900})
  page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
  q=lambda k:page.locator(f'[data-wb="{k}"]')
  nav=lambda k:page.locator(f'[data-hud="{k}"]')
  stage=lambda k:page.locator(f'[data-ux-stage="{k}"]')
  page.locator("#run").scroll_into_view_if_needed()
  assert page.locator("#run").bounding_box()["y"]<900
  page.screenshot(path=str(a.evidence/"single-first-viewport.png"))
  page.get_by_role("button",name="3D Workbench",exact=True).click()
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q("example").select_option("T1_2Tier_Rack_BS5950")
  page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
  before=q("json").input_value()
  for g,keys in groups.items():
   stage(g).click()
   assert stage(g).get_attribute("aria-pressed")=="true"
   for k in keys:
    if not nav(k).is_visible():
     page.get_by_text("All panels ▸",exact=True).click()
    nav(k).click()
    assert nav(k).get_attribute("aria-pressed")=="true" and q(k).is_visible()
    assert json.loads(before)==json.loads(q("json").input_value())
    checks.append(k)
   page.screenshot(path=str(a.evidence/(g+"-workflow.png")))
  # Source example with a long load tag. Select real target and check layout.
  m=json.loads(before);ld=next(v for v in m["interface_loads"] if v["target_type"]=="member")
  stage("loads").click()
  q("entity-kind").select_option("members");q("entity-id").fill(ld["target_id"]);q("find-entity").click()
  nav("member-loads-box").click()
  assert page.locator(".wb-load-row-id").first.inner_text()==ld["id"]
  assert page.locator(".wb-load-row-name").first.is_visible()
  layouts=[]
  for width,height in [(1440,900),(1152,720),(960,600)]:
   page.set_viewport_size({"width":width,"height":height});page.wait_for_timeout(100)
   if width<1153 and q("palette-hide").is_visible():q("palette-hide").click()
   dims=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],canvas:document.querySelector('[data-wb=canvas]').getBoundingClientRect().toJSON(),tools:Array.from(document.querySelectorAll('.wb-stage .wb-tools:not([hidden])')).filter(e=>e.getBoundingClientRect().height).map(e=>[e.clientWidth,e.scrollWidth]),cells:Array.from(document.querySelectorAll('.wb-load-table td')).map(e=>({width:e.clientWidth,scroll:e.scrollWidth}))})""")
   assert dims["document"][0]<=width+1 and dims["document"][1]<=height+1,dims
   assert dims["canvas"]["width"]>240 and dims["canvas"]["height"]>100,dims
   if any(t[1]>t[0]+2 for t in dims["tools"]):
    # IR04 intentionally uses bounded horizontal strips to free vertical
    # drawing space. Their overflow is never silently clipped.
    assert page.get_by_role("button",name="More view controls",exact=True).is_visible()
    assert page.get_by_role("button",name="More model tools",exact=True).is_visible()
    page.get_by_role("button",name="More view controls",exact=True).click()
    page.get_by_role("button",name="Earlier view controls",exact=True).click()
   assert all(t["scroll"]<=t["width"]+2 for t in dims["cells"]),dims
   layouts.append(dims);page.screenshot(path=str(a.evidence/f"load-{width}.png"))
  assert json.loads(before)==json.loads(q("json").input_value())
  assert not errors,errors
  (a.evidence/"workflow-receipt.json").write_text(json.dumps({"panels":checks,"layouts":layouts,"equivalent_css_viewport_sizes_not_actual_browser_zoom":True,"model_unchanged":True,"page_errors":errors},indent=2))
  print(json.dumps({"panels":len(checks),"layouts":[v["screen"] for v in layouts],"errors":errors}))
  b.close()
finally:s.shutdown()
