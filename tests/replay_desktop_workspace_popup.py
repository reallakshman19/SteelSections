"""Desktop UX regression: concise header, true side rails and live floating panel."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
errs=[];receipt={}
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errs.append(str(e)))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]')
        header=page.locator("body>header");assert header.bounding_box()["height"]<=58
        receipt["header_height_px"]=header.bounding_box()["height"]
        expect(page.locator(".wb-project-context [data-wb=project-basis]")).to_have_count(1)
        assert "null" not in page.locator(".wb-project-context").inner_text()
        assert page.locator(".wb-desktop-help").bounding_box()["height"]>=12
        page.get_by_label("Engineering scope and supported codes").click()
        expect(page.get_by_text("Structural FEA, loads",exact=False).first).to_be_visible()
        page.get_by_label("Engineering scope and supported codes").click()
        before=q("json").input_value();stage=page.locator(".wb-stage")
        widths=[stage.bounding_box()["width"]]
        q("palette-hide").click();expect(q("palette-restore")).to_be_visible()
        expect(page.locator(".wb-brush-palette")).to_be_hidden()
        widths.append(stage.bounding_box()["width"]);assert widths[1]>widths[0]+50
        q("hud-collapse").click()
        expect(q("hud-restore")).to_be_visible();expect(page.locator(".wb-desktop-workspace>.wb-hud")).to_be_hidden()
        widths.append(stage.bounding_box()["width"]);assert widths[2]>widths[1]+200
        left=q("palette-restore").bounding_box();right=q("hud-restore").bounding_box();mid=stage.bounding_box()
        assert left["x"]+left["width"]<=mid["x"]+1 and right["x"]>=mid["x"]+mid["width"]-1
        page.screenshot(path=a.evidence/"collapsed-rails.png")
        q("hud-restore").click();expect(page.locator(".wb-desktop-workspace>.wb-hud")).to_be_visible();expect(q("palette-restore")).to_be_visible()
        q("palette-restore").click();expect(page.locator(".wb-brush-palette")).to_be_visible()
        receipt["canvas_widths_px"]=widths
        # Original panel and controls move into the nonmodal pinned popup.
        page.locator('[data-ux-stage="project"]').click()
        box=q("settings-box");expect(box).to_be_visible()
        field=box.get_by_label("Elastic modulus (MPa)",exact=True);prior=field.input_value()
        field.fill(str(float(prior)+1000));q("dock-toggle").click()
        panel=page.get_by_role("dialog",name="Project settings and load combinations")
        expect(panel).to_be_visible();expect(panel.locator('[data-wb="settings-box"]')).to_have_count(1)
        assert q("settings-box").count()==1 and field.input_value()!=prior
        assert panel.get_attribute("data-pinned")=="true"
        rect0=panel.bounding_box()
        head=panel.locator(".wb-floating-head")
        head.focus();page.keyboard.press("ArrowLeft");page.keyboard.press("ArrowDown");page.keyboard.press("Shift+ArrowRight");page.keyboard.press("Shift+ArrowDown")
        rect1=panel.bounding_box();assert rect1["width"]>=rect0["width"]+15 and rect1["height"]>=rect0["height"]+15
        assert rect1["x"]<rect0["x"] and rect1["y"]>rect0["y"]
        # Real browser native CSS resize handle, not merely keyboard sizing.
        page.mouse.move(rect1["x"]+rect1["width"]-3,rect1["y"]+rect1["height"]-3);page.mouse.down();page.mouse.move(rect1["x"]+rect1["width"]+37,rect1["y"]+rect1["height"]+27,steps=7);page.mouse.up()
        rect2=panel.bounding_box();assert rect2["width"]>=rect1["width"]+25 and rect2["height"]>=rect1["height"]+15,(rect1,rect2)
        page.locator('[data-ux-stage="model"]').click()
        expect(panel).to_be_visible();expect(q("inspector-box")).to_be_visible()
        assert q("settings-box").count()==1 and q("json").input_value()==before
        assert page.evaluate("()=>{let p=document.querySelector('.wb-floating-panel'),r=p.getBoundingClientRect(),t=document.elementFromPoint(r.left+12,r.top+12);return p.contains(t)}")
        page.screenshot(path=a.evidence/"pinned-nonmodal-panel.png")
        panel.locator("[data-wb=dock-close]").click();expect(panel).to_be_hidden();expect(q("settings-box")).to_be_hidden()
        page.locator('[data-ux-stage="project"]').click();expect(q("settings-box")).to_be_visible()
        assert field.input_value()!=prior
        # Every submenu (including the composite Files/JSON tool) floats and returns.
        keys=page.locator("[data-hud]").evaluate_all("es=>es.map(e=>e.dataset.hud)")
        for key in keys:
            print("Popup:",key,flush=True)
            nav=page.locator(f'[data-hud="{key}"]')
            if not nav.is_visible():page.locator(f'[data-ux-stage="{nav.get_attribute("data-workflow-group")}"]').click()
            nav.click()
            q("dock-toggle").click()
            popup=page.locator(".wb-floating-panel").filter(has=q(key))
            expect(popup).to_be_visible();assert popup.get_attribute("data-pinned")=="true"
            assert q(key).count()==1
            if key=="local-box":expect(popup.locator('[data-wb="json-box"]')).to_be_visible()
            popup.locator("[data-wb=dock-close]").click();expect(popup).to_have_count(0);expect(q(key)).to_be_visible()
        page.locator('[data-ux-stage="project"]').click();page.locator('[data-hud="settings-box"]').click();q("dock-toggle").click()
        page.locator('[data-ux-stage="model"]').click();page.locator('[data-hud="inspector-box"]').click();q("dock-toggle").click()
        expect(page.locator(".wb-floating-panel")).to_have_count(2)
        second=page.locator(".wb-floating-panel").filter(has=q("inspector-box"))
        expect(second).to_be_visible();expect(panel).to_be_visible()
        page.screenshot(path=a.evidence/"multiple-windows.png")
        q("canvas-focus").click();expect(second).to_be_visible();expect(panel).to_be_visible()
        q("canvas-focus").click()
        second.locator(".wb-floating-head").focus();page.keyboard.press("Escape");expect(second).to_have_count(0)
        panel.locator(".wb-floating-head").focus();page.keyboard.press("Escape");expect(panel).to_have_count(0)
        assert q("json").input_value()==before and q("settings-box").count()==1
        receipt.update(float_original_control_preserved=True,pin_keeps_panel_on_tool_switch=True,all_submenus=keys,simultaneous_windows=True,canvas_focus_stays_pinned=True,keyboard_resize=True,mouse_resize=True,escape_return=True,model_unchanged=True)
        assert not errs,errs
        receipt["page_errors"]=errs
        (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));b.close()
finally:s.shutdown()
