"""Desktop production panel-only Chromium replay; no solver or network."""
from pathlib import Path
import argparse, csv, json
from playwright.sync_api import sync_playwright
import replay_svg_pointer as fixture

def run(chrome, evidence):
    rows = list(csv.DictReader((fixture.ROOT/"data/bs_sections_catalog.csv").open()))
    fixture.HARNESS=fixture.HARNESS.replace(b'<main><section id="test">', b'<main class="mode-workbench"><section id="workbench-panel">').replace(b"querySelector('#test')",b"querySelector('#workbench-panel')").replace(b'getTemplate:unexpected, start:unexpected, call:unexpected',b'getTemplate:unexpected, start:unexpected, call:unexpected, getSections:()=>'+json.dumps(rows).encode())
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=chrome,headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
        page=browser.new_page(viewport={"width":1440,"height":900})
        errors=[]
        page.on("pageerror", lambda e:errors.append(str(e)))
        page.route("http://workbench.test/**",fixture.fulfill_harness)
        page.goto("http://workbench.test/web/_pointer_test.html")
        page.wait_for_function("window.probe != null")
        q=lambda n:page.locator(f'[data-wb="{n}"]')
        svg=q("canvas").locator("svg")
        def metrics():
            return page.evaluate("""()=>{let s=document.querySelector('[data-wb=canvas] svg').getBoundingClientRect(), b=document.querySelector('[data-wb=mini-toolbar]').getBoundingClientRect();return {canvasHeight:s.height,canvasTop:s.top,canvasBottom:s.bottom,miniHeight:b.height,pageHeight:document.documentElement.scrollHeight,viewport:innerHeight}}""")
        initial=metrics()
        q("entity-kind").select_option("members")
        q("entity-id").fill("M1")
        q("find-entity").click()
        page.wait_for_function("!document.querySelector('[data-wb=mini-toolbar]').hidden")
        selected=metrics()
        assert selected["canvasHeight"]>=initial["canvasHeight"]-60,(initial,selected)
        assert selected["canvasBottom"]<=900 and selected["miniHeight"]<=60,selected
        assert q("mini-toolbar").get_by_role("button",name="Size ↑",exact=True).is_visible()
        q("show-flanges").check()
        path=svg.locator('[data-layer="flange-outline"] path')
        assert path.get_attribute("d"), "No range-derived UB outline"
        page.screenshot(path=str(evidence/"canvas-phase123-selected.png"))
        q("tool").select_option("add-member")
        q("draw-section").select_option("UB 203x133x25")
        draw=metrics()
        assert q("mini-toolbar").is_hidden()
        assert draw["canvasBottom"]<=900 and draw["canvasHeight"]>=250,draw
        page.screenshot(path=str(evidence/"canvas-phase123-draw.png"))
        q("draw-origin").click()
        svg.press("x")
        page.keyboard.type("500")
        page.keyboard.press("Enter")
        model=page.evaluate("probe.store.getModel()")
        assert len(model["members"])==4,model["members"]
        member=model["members"][-1]
        assert [member[k] for k in ["xj_m","yj_m","zj_m"]]==[.5,0,0],member
        assert page.evaluate("[probe.panel.getView().getAxisLock(),probe.panel.getView2().getAxisLock()]")==[None,None]
        svg.press("y")
        page.keyboard.type("600")
        page.keyboard.press("Enter")
        model=page.evaluate("probe.store.getModel()")
        assert len(model["members"])==5, model["members"]
        member=model["members"][-1]
        assert [member[k] for k in ["xj_m","yj_m","zj_m"]]==[.5,.6,0],member
        assert page.evaluate("[probe.panel.getView().getAxisLock(),probe.panel.getView2().getAxisLock()]")==[None,None]
        assert not errors,errors
        result={"initial":initial,"selected":selected,"draw":draw,"errors":errors,"keyboard_chain_end":[.5,.6,0],"solver_calls":page.evaluate("probe.status().calls")}
        (evidence/"canvas-phase123-ui.json").write_text(json.dumps(result,indent=2))
        print(json.dumps(result))
        browser.close()
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--chrome",required=True)
    parser.add_argument("--evidence",type=Path,required=True)
    args=parser.parse_args()
    args.evidence.mkdir(parents=True,exist_ok=True)
    run(args.chrome,args.evidence)
