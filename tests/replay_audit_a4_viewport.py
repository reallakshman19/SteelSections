"""Actual desktop work surface, pinned analysis controls and exact layout-only state."""
import argparse,functools,http.server,json,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[];receipts=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
        page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        q("file").set_input_files(Path(__file__).parent/"fixtures/audit-a1-mixed-span.json")
        expect(q("status")).to_contain_text("Draft model loaded");q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
        getmodel=lambda:json.loads(q("json").input_value())
        original=getmodel()
        def dims():
            return page.evaluate("""()=>{const r=k=>document.querySelector(k).getBoundingClientRect().toJSON();return {screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],canvas:r('[data-wb=canvas]'),solve:r('[data-wb=solve]'),method:r('[data-wb=method]'),finder:r('.wb-lookup'),project:r('.wb-project-toolbar'),dock:document.querySelector('.wb-floating-panel')?.getBoundingClientRect().toJSON()??null};}""")
        for w,h in [(1440,900),(1280,800),(960,650)]:
            page.set_viewport_size({"width":w,"height":h});page.wait_for_timeout(150)
            before=dims()
            # Scroll the original project controls, not the independent pinned analysis group.
            page.locator(".wb-project-toolbar").evaluate("e=>e.scrollLeft=e.scrollWidth")
            end=dims()
            assert before["solve"]==end["solve"] and before["method"]==end["method"]
            assert 0<=end["solve"]["left"]<end["solve"]["right"]<=w and end["method"]["right"]<=w
            page.screenshot(path=a.evidence/f"normal-{w}.png")
            region=page.get_by_role("region",name="Physical-span serviceability table, scroll for all columns")
            expect(region).to_be_visible()
            region.evaluate("e=>e.scrollLeft=e.scrollWidth")
            table=region.evaluate("""e=>({scroll:e.scrollLeft,client:e.clientWidth,full:e.scrollWidth,last:e.querySelector('th:last-child').getBoundingClientRect().right,edge:e.getBoundingClientRect().right})""")
            assert table["last"]<=table["edge"]+2,table
            q("canvas-focus").click();expect(q("canvas-focus")).to_have_attribute("aria-pressed","true")
            expect(page.locator(".wb-hud")).to_be_hidden();expect(page.locator(".wb-brush-palette")).to_be_hidden()
            focused=dims();assert focused["canvas"]["width"]>before["canvas"]["width"]+200,(before,focused)
            assert focused["document"][0]<=w+1 and focused["document"][1]<=h+1,focused
            assert getmodel()==original
            page.screenshot(path=a.evidence/f"focus-{w}.png")
            q("canvas-focus").click();expect(q("canvas-focus")).to_have_attribute("aria-pressed","false")
            expect(page.locator(".wb-hud")).to_be_visible()
            restored=dims();assert abs(before["canvas"]["width"]-restored["canvas"]["width"])<=1
            assert getmodel()==original and restored["document"][0]<=w+1 and restored["document"][1]<=h+1
            receipts.append({"normal":before,"focused":focused,"restored":restored,"scroll_pinned":True,"span_table":table,"exact_model":True})
        page.set_viewport_size({"width":1440,"height":900})
        q("dock-toggle").click();expect(page.locator(".wb-floating-panel")).to_be_visible()
        q("canvas-focus").click();expect(page.locator(".wb-floating-panel")).to_be_visible()
        q("canvas-focus").click();expect(page.locator(".wb-floating-panel")).to_be_visible()
        expect(q("dock-toggle")).to_have_attribute("aria-pressed","true")
        assert getmodel()==original
        page.screenshot(path=a.evidence/"restored-data-dock.png")
        q("dock-close").click();assert getmodel()==original
        assert not errors,errors
        (a.evidence/"receipt.json").write_text(json.dumps({"layouts":receipts,"exact_dock_restore":True,"errors":errors},indent=2));print(json.dumps(receipts));b.close()
finally:srv.shutdown()
