"""Actual desktop normal modeling area, dock/resize and keyboard custody."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start();errors=[]
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900});page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    q("example").select_option("T1_2Tier_Rack_BS5950");expect(q("status")).to_contain_text("Loaded industrial prototype")
    q("entity-id").fill("RACK1_S2__BEAM_T2");page.get_by_role("button",name="Select and inspect",exact=True).click()
    snapshot=json.loads(q("json").input_value());canvas=q("canvas").locator("svg")
    normal=canvas.bounding_box();assert normal["width"]>=850 and normal["height"]>=520,normal
    page.screenshot(path=str(a.evidence/"01-normal-modeling.png"))
    page.locator('[data-hud="member-loads-box"]').click();q("dock-toggle").click()
    dock=page.locator(".wb-floating-panel");expect(dock).to_be_visible();expect(dock.locator('[data-wb="member-loads-box"]')).to_be_visible()
    before=dock.bounding_box()["height"];handle=dock.locator(".wb-floating-head");handle.focus();page.keyboard.press("Shift+ArrowDown")
    assert dock.bounding_box()["height"]>before
    assert page.locator('[data-wb="member-loads-box"]').count()==1 and json.loads(q("json").input_value())==snapshot
    page.screenshot(path=str(a.evidence/"02-data-dock.png"))
    q("dock-close").click();expect(dock).not_to_be_visible();expect(q("member-loads-box")).to_be_visible()
    resize=page.get_by_role("separator",name="Resize context inspector");resize.focus();before=page.locator(".wb-desktop-workspace>.wb-hud").bounding_box()["width"];page.keyboard.press("ArrowLeft");assert page.locator(".wb-desktop-workspace>.wb-hud").bounding_box()["width"]>=before+15;page.keyboard.press("ArrowRight")
    # CAD keyboard shortcuts are gated off while entering numeric values.
    canvas.focus();page.keyboard.press("f");expect(q("entity-id")).to_be_focused()
    canvas.focus();page.keyboard.press("d");expect(dock).to_be_visible();canvas.focus();page.keyboard.press("d");expect(dock).not_to_be_visible()
    canvas.focus();page.keyboard.press("l");assert q("tool").input_value()=="add-load";page.keyboard.press("Escape");assert q("tool").input_value()=="select"
    assert json.loads(q("json").input_value())==snapshot
    recorded=[]
    for w,h in [(1440,900),(1152,720),(960,600)]:
       page.set_viewport_size({"width":w,"height":h});page.wait_for_timeout(100)
       dim=page.evaluate("()=>({document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],canvas:document.querySelector('[data-wb=canvas] svg').getBoundingClientRect().toJSON()})")
       assert dim["document"][0]<=w+1 and dim["document"][1]<=h+1 and dim["canvas"]["width"]>240 and dim["canvas"]["height"]>100
       recorded.append({"width":w,"height":h,"svg":dim["canvas"]})
    assert not errors,errors
    receipt={"normal_1440_selected_svg":normal,"dock_resizable":True,"inspector_resizable":True,"keyboard_find_load_dock_cancel":True,"model_unmodified":True,"viewports":recorded,"page_errors":errors}
    (a.evidence/"ir04-desktop-receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));b.close()
finally:server.shutdown()
