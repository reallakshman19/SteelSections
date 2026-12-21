"""Real Chromium viewport smoke replay using actual canonical synthetic input."""
import functools, http.server, threading, tempfile, json, time, statistics, sys
from pathlib import Path
from dataclasses import replace
from playwright.sync_api import sync_playwright
from scripts.baseline_bench import generate_synthetic_rack
from core.workbench_schema import SleeperSpec
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(sys.argv[1]).resolve()
OUT.mkdir(exist_ok=True,parents=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path="/usr/bin/chromium",headless=True,args=["--no-sandbox"])
        small=generate_synthetic_rack(250)
        small=replace(small,sleepers=(SleeperSpec("SL-demo","pedestal_rc",(0,0,4),(3,0,4),pedestal_stations_m=(0,3)),))
        large=generate_synthetic_rack(5000)
        for tag,model in (("246",small),("4998",large)):
            path=Path(tmp)/f"{tag}.json";path.write_text(model.to_json())
            for name,viewport in (("desktop",{"width":1280,"height":900}),("mobile",{"width":390,"height":844})):
                page=browser.new_page(viewport=viewport)
                page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
                page.get_by_role("button",name="3D Workbench").click()
                page.locator('[data-wb="file"]').set_input_files(str(path))
                svg=page.locator('[data-wb="canvas"] svg')
                page.wait_for_function('document.querySelector(\'[data-wb="canvas"] svg path:nth-child(3)\').getAttribute("d")?.length > 0')
                assert svg.locator("path").count()==5
                assert "Draft model loaded" in page.locator('[data-wb="status"]').inner_text()
                initial=svg.locator("path").nth(2).get_attribute("d")
                page.locator('[data-wb="view"]').select_option("top")
                page.wait_for_function('(old)=>document.querySelector(\'[data-wb="canvas"] svg path:nth-child(3)\').getAttribute("d")!==old',arg=initial)
                page.locator('[data-wb="view"]').select_option("iso")
                page.wait_for_timeout(50)
                svg.scroll_into_view_if_needed()
                bounds=svg.bounding_box();x=bounds["x"]+bounds["width"]/2;y=bounds["y"]+bounds["height"]/2
                elapsed=[]
                for _ in range(12):
                    t=time.perf_counter()
                    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+15,y+5);page.mouse.up()
                    page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                    elapsed.append((time.perf_counter()-t)*1000)
                page.locator('[data-wb="fit"]').click()
                page.wait_for_timeout(100)
                before=svg.locator("path").nth(2).get_attribute("d")
                page.locator('[data-wb="plus"]').click()
                page.wait_for_function('(old)=>document.querySelector(\'[data-wb="canvas"] svg path:nth-child(3)\').getAttribute("d")!==old',arg=before)
                page.locator('[data-wb="fit"]').click()
                page.wait_for_timeout(100)
                p95=sorted(elapsed)[-1]
                overflow=page.evaluate("document.documentElement.scrollWidth>innerWidth")
                print(json.dumps({"case":"SYNTH-RACK-"+tag,"members":len(model.members),"viewport":name,"paths":5,"interaction_n":12,"max_ms":round(p95,2),"median_ms":round(statistics.median(elapsed),2),"page_overflow":overflow}),flush=True)
                svg.screenshot(path=str(OUT/f"spatial-{tag}-{name}.png"))
                page.close()
        browser.close()
finally:server.shutdown()
