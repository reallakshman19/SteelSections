"""Actual Chrome extension tab zoom (not viewport emulation) + exact overlay renumber/undo."""
import argparse,functools,http.server,json,os,threading,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--renumber-only",action="store_true",help="Run only actual normal-view renumber test; not native zoom evidence.");p.add_argument("--css-viewport-only",action="store_true",help="Resize real CSS viewport for local diagnostic; never native tab zoom evidence.");a=p.parse_args();a.evidence=a.evidence.resolve();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{s.server_port}/web/index.html"
try:
 with tempfile.TemporaryDirectory(prefix="steel-overlay-native-zoom-") as tmp:
  ext=Path(tmp)/"extension";ext.mkdir();(ext/"manifest.json").write_text(json.dumps({"manifest_version":3,"name":"Local overlay zoom test","version":"1.0","permissions":["tabs"],"host_permissions":["http://127.0.0.1/*"],"background":{"service_worker":"zoom.js"}}));(ext/"zoom.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});")
  with sync_playwright() as pw:
   if a.renumber_only or a.css_viewport_only:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH",pw.chromium.executable_path),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"]);c=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=c.new_page();worker=None
   else:
    c=pw.chromium.launch_persistent_context(str(Path(tmp)/"profile"),executable_path=os.environ.get("CHROMIUM_PATH",pw.chromium.executable_path),headless=True,no_viewport=True,ignore_default_args=["--disable-extensions"],args=["--no-sandbox","--disable-dev-shm-usage","--window-size=1440,987",f"--disable-extensions-except={ext}",f"--load-extension={ext}"])
    ws=[w for w in c.service_workers if w.url.startswith("chrome-extension://")];worker=ws[0] if ws else c.wait_for_event("serviceworker",predicate=lambda w:w.url.startswith("chrome-extension://"),timeout=20000);page=c.pages[0]
   errors=[];page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url);page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
   q=lambda k:page.locator(f'[data-wb="{k}"]');svg=q("canvas").locator("svg");raw=lambda:json.loads(q("json").input_value())
   def pick(kind,id):q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
   def zoom(z):
    got=worker.evaluate("""async ([url,z])=>{const t=(await chrome.tabs.query({})).find(x=>x.url===url);await chrome.tabs.setZoom(t.id,z);return await chrome.tabs.getZoom(t.id);}""",[url,z]);assert abs(got-z)<1e-8;return got
   q("file").set_input_files(Path(__file__).resolve().parent/"fixtures"/"joint-s04-controlled.json");expect(q("status")).to_contain_text("Draft model loaded");original=raw();c.set_offline(True)
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as d:q("download-result").click()
   d.value.save_as(a.evidence/"actual-result.json");r=json.loads((a.evidence/"actual-result.json").read_text())["result"]
   expected=next(x for x in r["component_design"]["joint_connections"]["checks"] if x["member_id"]=="M1" and x["end"]=="j")["cases"]["U"]["face_actions"][1]
   q("overlay-toggle").click();q("overlay-preset").select_option("connection-results");q("overlay-mode").select_option("joint-face");q("component-metric").select_option("Fu");q("overlay-combo").select_option(json.dumps(["ULS","U"],separators=(",",":")))
   q("overlay-settings").locator("summary").click();q("overlay-scope").select_option("selected");q("overlay-settings").locator("summary").click()
   # Actual pointer orbit on blank canvas, not only preset rotation.
   pick("members","M1");page.wait_for_timeout(150)
   shapes=svg.locator('[data-layer="viewport"] > path');before=shapes.evaluate_all("e=>e.map(x=>x.getAttribute('d')).join('|')");box=svg.bounding_box()
   page.mouse.move(box["x"]+30,box["y"]+30);page.mouse.down();page.mouse.move(box["x"]+110,box["y"]+65,steps=8);page.mouse.up();page.wait_for_timeout(180)
   assert shapes.evaluate_all("e=>e.map(x=>x.getAttribute('d')).join('|')")!=before
   assert svg.locator('[data-overlay-field="result_component"][data-overlay-entity="M1"][data-component-end="j"]').count()==1
   q("view").select_option("iso")
   records=[];base=page.evaluate("devicePixelRatio")
   for z in ([] if a.renumber_only else [1,1.25,1.5]):
    if a.css_viewport_only:page.set_viewport_size({"width":round(1440/z),"height":round(900/z)});got=None
    else:got=zoom(z);page.wait_for_function("(v)=>Math.abs(devicePixelRatio-v)<.025",arg=base*z)
    if z>1 and q("palette-hide").is_visible():q("palette-hide").click()
    pick("members","M1");l=svg.locator('[data-overlay-field="result_component"][data-overlay-entity="M1"][data-component-end="j"]');l.focus();l.press("Enter");expect(q("component-source")).to_have_attribute("data-component-end","j");assert float(q("component-source").get_attribute("data-component-value"))==expected
    dims=page.evaluate("""()=>({inner:[innerWidth,innerHeight],dpr:devicePixelRatio,canvas:document.querySelector('[data-wb=canvas] svg').getBoundingClientRect().toJSON()})""")
    assert dims["canvas"]["width"]>100 and dims["canvas"]["height"]>100
    if records:assert dims["inner"][0]<records[-1]["inner"][0]
    if z==1.5:
     # Reflowed command controls should need no horizontal scroll; settings still must clamp.
     expect(q("overlay-scroll-right")).to_be_hidden();assert page.locator(".wb-overlay-main").evaluate("e=>e.scrollWidth<=e.clientWidth+2");q("overlay-settings").locator("summary").click()
     popup=q("overlay-settings").locator(".wb-overlay-settings-panel");expect(popup).to_be_visible()
     # Wait for the actual clamped geometry after browser zoom / details toggle,
     # not merely visibility (a fixed panel below viewport is technically visible).
     page.wait_for_function("""()=>{const p=document.querySelector('[data-wb=overlay-settings] .wb-overlay-settings-panel'),s=document.querySelector('.wb-stage');if(!p||!s)return false;const b=p.getBoundingClientRect(),r=s.getBoundingClientRect();return b.width>0&&b.height>0&&b.left>=r.left-1&&b.right<=r.right+1&&b.top>=r.top-1&&b.bottom<=r.bottom+2&&p.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2));}""",timeout=10000)
     pb=popup.bounding_box();sb=page.locator(".wb-stage").bounding_box()
     assert pb["x"]>=sb["x"]-1 and pb["x"]+pb["width"]<=sb["x"]+sb["width"]+1 and pb["y"]>=sb["y"]-1 and pb["y"]+pb["height"]<=sb["y"]+sb["height"]+2,(pb,sb)
     assert popup.evaluate("(e)=>{const b=e.getBoundingClientRect();return e.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2))}")
     dims["settings_popover"]={"bounds":pb,"stage":sb,"hit":True}
     q("overlay-scope").select_option("selected");q("overlay-settings").locator("summary").click()
     legend=q("overlay-legend").locator('[data-overlay-legend="positive3"]');legend.click();expect(legend).to_have_attribute("aria-pressed","true");legend.click()
     expect(svg.locator('[data-overlay-field="result_component"][data-overlay-entity="M1"][data-component-end="j"]')).to_have_count(1)
     dims["legend_filter_verified"]=True
    page.screenshot(path=str(a.evidence/f"overlay-{round(z*100)}.png"));records.append({"zoom":got,**dims,"exact_Fu":expected})
   if a.css_viewport_only:page.set_viewport_size({"width":1440,"height":900})
   elif not a.renumber_only:zoom(1);page.wait_for_function("(v)=>Math.abs(devicePixelRatio-v)<.025",arg=base)
   assert raw()==original
   # Renumber an exact member with all explicit references, then render draft.
   # No stale joint-source can remain tied to pre-edit M1; undo/redo must
   # select the owning canonical ID, not whichever member shares its section.
   renamed="REN-M1";old="M1"
   def rewrite(v):
    if isinstance(v,dict):return {(renamed if k==old else k):rewrite(w) for k,w in v.items()}
    if isinstance(v,list):return [rewrite(x) for x in v]
    return renamed if v==old else v
   changed=rewrite(original)
   q("json").evaluate("(e,v)=>{e.value=JSON.stringify(v);e.dispatchEvent(new Event('input',{bubbles:true}));}",changed);expect(q("overlay-mode")).to_have_value("off");expect(svg.locator('[data-overlay-field="result_component"]')).to_have_count(0);q("render").click();expect(q("status")).to_contain_text("Draft view updated")
   q("overlay-preset").select_option("model")
   def source_id(id):
    pick("members",id);l=svg.locator(f'[data-overlay-field="section"][data-overlay-entity="{id}"]');expect(l).to_be_visible();l.focus();l.press("Enter");expect(q("edit-sec")).to_be_focused();assert "wb-svg-label-active" in l.get_attribute("class")
   source_id(renamed);q("undo").click();source_id(old);q("redo").click();source_id(renamed)
   assert not errors,errors
   (a.evidence/"receipt.json").write_text(json.dumps({"actual_chrome_zoom":[] if a.css_viewport_only else records,"native_zoom_verified":not (a.renumber_only or a.css_viewport_only),"css_viewport_only":a.css_viewport_only,"css_viewport_checks_NOT_native_zoom":records if a.css_viewport_only else [],"actual_pointer_orbit":True,"renumber_exact_input":True,"undo_redo_exact_id":True,"stale_removed":True,"offline":True,"page_errors":errors},indent=2));c.close()
finally:s.shutdown()
