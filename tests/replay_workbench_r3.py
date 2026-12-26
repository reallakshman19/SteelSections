"""Matched real static-browser replay. Writes evidence even if an assertion fails.

Engineering parity compares the full canonical hash, named equilibrium,
reactions and deflection from the same bundled models and WASM runtime.
Browser zoom simulation is identified as such (not native browser zoom).
"""
import argparse
import contextlib
import functools
import http.server
import json
import os
import threading
import time
import traceback
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

EXAMPLES = (
    "T1_2Tier_Rack_BS5950",
    "T2_Mixed_Sleeper_Corridor_EC3",
    "T3_Equipment_Combined_Footing_Plate2D_EC3",
)
VIEWPORTS = [(1920,1080),(1440,900),(1280,720),(1024,768),(960,650),(720,450)]
SURFACES = [".wb-project-toolbar",".wb-pinned-analysis",".wb-workflow-nav",
            ".wb-hud-nav","[data-wb=view-tools]",".wb-tool-strip:has([data-wb=tool]) .wb-tools",
            ".wb-overlay-main",".wb-mini-toolbar"]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

@contextlib.contextmanager
def serve(root):
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=root.resolve()))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try: yield f"http://127.0.0.1:{server.server_port}/web/index.html"
    finally: server.shutdown()

def replay(browser,url,evidence,version):
    out=evidence/version;out.mkdir(parents=True,exist_ok=True)
    report={"version":version,"browser":browser.version,"failures":[],"layouts":[],"solutions":{},"page_errors":[]}
    ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    page=ctx.new_page();page.on("pageerror",lambda e:report["page_errors"].append(str(e)))
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    nav=lambda k:page.locator(f'[data-hud="{k}"]')
    model=lambda:json.loads(q("json").input_value())
    def record(name,fn):
        try: fn()
        except Exception as exc:
            report["failures"].append({"check":name,"error":str(exc),"trace":traceback.format_exc()})
            print(version,name,"FAIL",exc,flush=True)
            try:page.screenshot(path=out/f"failed-{name}.png")
            except Exception:pass
        else: print(version,name,"PASS",flush=True)
    def load(name):
        page.get_by_role("combobox",name="Examples",exact=True).select_option(name)
        expect(q("status")).to_contain_text("Loaded industrial prototype "+name,timeout=30000)
    def select(kind,ident):
        if not page.locator(".wb-lookup").evaluate("e=>e.open"):page.locator(".wb-lookup summary").click()
        q("entity-kind").select_option(kind);q("entity-id").fill(ident);q("find-entity").click()
    def start():
        t=time.monotonic();page.goto(url)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        expect(q("canvas")).to_be_visible()
        report["first_canvas_ms"]=round((time.monotonic()-t)*1000)
        report["routes"]=page.locator("[data-hud]").evaluate_all("es=>es.map(e=>e.dataset.hud)")
        report["chooser"]=q("example").locator("option").evaluate_all("es=>es.map(e=>e.value).filter(Boolean)")
        report["control_ids"]=page.locator("[data-wb]").evaluate_all("es=>Array.from(new Set(es.map(e=>e.dataset.wb))).sort()")
        load(EXAMPLES[2])
    try:
        start()
        def layout():
            q("overlay-toggle").click()
            for w,h in VIEWPORTS:
                page.set_viewport_size({"width":w,"height":h});page.wait_for_timeout(150)
                row=page.evaluate("""selectors=>{const elem=s=>document.querySelector(s);const r=e=>e.getBoundingClientRect().toJSON();return {viewport:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],canvas:r(elem('[data-wb=canvas]')),workbench:r(elem('#workbench-panel')),surfaces:selectors.map(s=>{const e=elem(s);if(!e||!e.getClientRects().length)return {selector:s,hidden:true};const b=r(e);return {selector:s,width:e.clientWidth,scroll:e.scrollWidth,left:b.left,right:b.right};})}}""",SURFACES)
                row["zoom_note"]="half-size viewport, not native zoom" if w==720 else "100% desktop viewport"
                report["layouts"].append(row);page.screenshot(path=out/f"T3-{w}x{h}.png")
            page.set_viewport_size({"width":1440,"height":900});q("overlay-toggle").click()
            page.screenshot(path=out/"T3-1440x900-normal.png")
            report["normal_canvas"]=page.evaluate("()=>{let c=document.querySelector('[data-wb=canvas]').getBoundingClientRect(),w=document.querySelector('#workbench-panel').getBoundingClientRect();return {canvas:[c.width,c.height],workbench:[w.width,w.height],area_ratio:c.width*c.height/(w.width*w.height)}}")
            if version=="candidate":
                q("layout-profile").click()
                expect(q("layout-profile")).to_have_attribute("aria-pressed","true")
                page.screenshot(path=out/"T3-1440x900-canvas-first.png")
                report["canvas_first"]=page.evaluate("()=>{let c=document.querySelector('[data-wb=canvas]').getBoundingClientRect(),w=document.querySelector('#workbench-panel').getBoundingClientRect();return {canvas:[c.width,c.height],workbench:[w.width,w.height],area_ratio:c.width*c.height/(w.width*w.height)}}")
                page.get_by_text("Display options",exact=True).click();expect(q("slice-axis")).to_be_visible();expect(q("load-case")).to_be_visible();expect(q("heat-svg")).to_be_visible();expect(q("heat-png")).to_be_visible()
                q("layout-profile").click();expect(q("slice-axis")).to_be_visible();expect(q("palette-hide")).to_be_visible()
                over=[(r["viewport"],s) for r in report["layouts"] for s in r["surfaces"] if not s.get("hidden") and (s["scroll"]>s["width"]+2 or s["left"]<-2 or s["right"]>r["viewport"][0]+2)]
                assert not over,over
        record("C1-layout",layout)
        def routes():
            original=model()
            for key in report["routes"]:
                if not nav(key).is_visible():
                    stage=nav(key).get_attribute("data-workflow-group")
                    page.locator(f'[data-ux-stage="{stage}"]').click()
                if not nav(key).is_visible():page.get_by_role("button",name="All panels",exact=False).click()
                nav(key).click();expect(q(key)).to_be_visible()
                assert q(key).count()==1
                q("dock-toggle").click();popup=page.locator(".wb-floating-panel").filter(has=q(key))
                expect(popup).to_be_visible();assert q(key).count()==1
                popup.locator("[data-wb=dock-close]").click();expect(popup).to_have_count(0)
            assert model()==original
            if version=="candidate":
                search=page.get_by_role("searchbox",name="Search workbench tools")
                search.fill("point load");expect(nav("member-loads-box")).to_be_visible()
                expect(nav("settings-box")).to_be_hidden()
                search.fill("");expect(nav("settings-box")).to_be_visible()
            report["route_popup_count"]=len(report["routes"])
        record("C1-routes-C3-popups",routes)
        def contexts():
            load(EXAMPLES[2]);nav("inspector-box").click();m=model()
            seen=[]
            for kind in ["members","joint_ports","supports","interface_loads","foundations","sleepers"]:
                rows=m.get(kind,[])
                if not rows:continue
                select(kind,rows[0]["id"]);before=model()
                q("view-actions").click();expect(page.get_by_role("menu")).to_be_visible()
                seen.append({"kind":kind,"id":rows[0]["id"],"menu":page.get_by_role("menu").inner_text()})
                page.screenshot(path=out/f"menu-{kind}.png")
                page.keyboard.press("Escape");assert model()==before
            # The third industrial model has no sleepers; use the real T2 model.
            load(EXAMPLES[1]);nav("inspector-box").click();m=model()
            sleeper=m["sleepers"][0]["id"];select("sleepers",sleeper);before=model()
            q("view-actions").click();expect(page.get_by_role("menu")).to_be_visible()
            seen.append({"kind":"sleepers","id":sleeper,"menu":page.get_by_role("menu").inner_text()})
            page.screenshot(path=out/"menu-sleepers.png");page.keyboard.press("Escape");assert model()==before
            # Explicit right-click on a model support glyph, even with a different selected target.
            load(EXAMPLES[0]);nav("inspector-box").click();m=model()
            member=m["members"][0]["id"];select("members",member)
            support=m["supports"][0]["id"]
            glyph=q("canvas").locator(f'[data-entity-kind="supports"][data-entity-id="{support}"] polygon').first
            prior=q("selection").inner_text();before=model()
            glyph.click(button="right")
            expect(page.get_by_role("menu",name="Support "+support)).to_be_visible()
            assert q("selection").inner_text()==prior and model()==before
            page.screenshot(path=out/"right-click-support.png");page.keyboard.press("Escape")
            if version=="candidate":
                q("view-actions").click();page.get_by_role("menuitem",name="Select all with same section").click()
                expect(q("selection")).to_contain_text("members:")
                prior=q("selection").inner_text();q("view-actions").click()
                expect(page.get_by_role("menu")).to_contain_text("selected")
                assert q("selection").inner_text()==prior and model()==before
                seen.append({"kind":"multi-selection","selection":prior});page.screenshot(path=out/"menu-multi-selection.png");page.keyboard.press("Escape")
                q("view-actions").click();page.get_by_role("menuitem",name="Clear selection").click()
                expect(q("selection")).to_contain_text("Select an analytical member")
                q("view-actions").click();expect(page.get_by_role("menu",name="Workbench view actions")).to_be_visible()
                seen.append({"kind":"empty-canvas"});page.screenshot(path=out/"menu-empty-canvas.png");page.keyboard.press("Escape")
            report["contexts"]=seen
            assert len(seen)==(8 if version=="candidate" else 6)
        record("C2-context",contexts)
        if version=="candidate":
            def recovery():
                load(EXAMPLES[0]);old=model()
                load(EXAMPLES[2]);page.get_by_role("button",name="Recover previous model",exact=True).click()
                assert model()==old
                # Existing repository example, exact raw model text in untouched draft.
                nav("local-box").click();q("json-box").locator("summary").click() if not q("json-box").evaluate("e=>e.open") else None
                raw=q("json").input_value()+" "
                q("json").press("Control+End");q("json").press("Space");assert q("json").input_value()==raw
                load(EXAMPLES[1]);page.get_by_role("button",name="Recover previous model",exact=True).click()
                assert q("json").input_value()==raw
                load(EXAMPLES[0])
            record("C3-recovery",recovery)
        def solve():
            for name in EXAMPLES:
                load(name);t=time.monotonic();q("solve").click()
                expect(q("status")).to_contain_text("Analysis returned.",timeout=240000)
                with page.expect_download() as d:q("download-result").click()
                path=out/f"{name}-result.json";d.value.save_as(path)
                payload=json.loads(path.read_text());r=payload.get("result",payload)
                assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
                report["solutions"][name]={"input_sha256":payload.get("input_sha256"),"status":r["analysis_status"],
                    "deflection_mm":r["max_defl_mm"],"equilibrium":r["equilibrium_by_combo"],"reactions":r.get("reactions"),
                    "solve_ms":round((time.monotonic()-t)*1000)}
                page.screenshot(path=out/f"{name}-solved.png")
        record("C4-T1-T2-T3",solve)
        def keyboard():
            q("canvas").click(position={"x":10,"y":10})
            page.keyboard.press("Control+k");expect(q("entity-id")).to_be_focused()
            q("view-actions").click();expect(page.get_by_role("menu")).to_be_visible()
            page.keyboard.press("ArrowDown");page.keyboard.press("Escape");expect(q("view-actions")).to_be_focused()
        record("G1-keyboard",keyboard)
        if version=="candidate":
            def repeat():
                timings=[]
                for i in range(50):
                    t=time.monotonic()
                    nav("schedule-report-box").click();nav("uxml-civil-panel").click()
                    expect(q("uxml-civil").get_by_role("button",name="Preview current civil handover")).to_be_visible()
                    timings.append(round((time.monotonic()-t)*1000))
                report["activation_ms"]=timings
                assert q("uxml-civil").count()==1 and page.locator(".wb-floating-panel").count()==0
            record("C5-repeat",repeat)
        def offline():
            page.wait_for_function("!!navigator.serviceWorker.controller",timeout=180000)
            ctx.set_offline(True);page.reload();page.get_by_role("button",name="3D Workbench",exact=True).click()
            nav("uxml-steel-panel").click();expect(q("uxml-steel").get_by_role("button",name="Preview current steel handover",exact=False)).to_be_visible(timeout=30000)
            page.screenshot(path=out/"offline-steel.png");ctx.set_offline(False)
        record("G2-offline",offline)
    except Exception as exc:report["failures"].append({"check":"startup","error":str(exc),"trace":traceback.format_exc()})
    finally:
        ctx.close();(out/"receipt.json").write_text(json.dumps(report,indent=2))
    return report

def main():
    p=argparse.ArgumentParser()
    for k in ("baseline","candidate","evidence"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw,serve(a.baseline) as old,serve(a.candidate) as new:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        before=replay(browser,old,a.evidence,"baseline");after=replay(browser,new,a.evidence,"candidate");browser.close()
    comparison={"baseline_failures":before["failures"],"candidate_failures":after["failures"],"parity":{}}
    comparison["routes_equal"]=set(before.get("routes",[]))==set(after.get("routes",[])) and len(after.get("routes",[]))==28
    comparison["examples_equal"]=set(before.get("chooser",[]))==set(after.get("chooser",[])) and len(after.get("chooser",[]))==20
    for name in EXAMPLES:
        b=before["solutions"].get(name,{});a2=after["solutions"].get(name,{})
        comparison["parity"][name]=bool(b and a2 and all(b[k]==a2.get(k) for k in b if k!="solve_ms"))
    comparison["page_errors"]={"baseline":before["page_errors"],"candidate":after["page_errors"]}
    (a.evidence/"comparison.json").write_text(json.dumps(comparison,indent=2))
    print(json.dumps(comparison,indent=2))
    assert comparison["routes_equal"] and comparison["examples_equal"] and all(comparison["parity"].values())
    assert not after["failures"] and not after["page_errors"]

if __name__=="__main__":main()
