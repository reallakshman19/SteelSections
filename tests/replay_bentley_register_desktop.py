"""Replay all five public Bentley controls through actual desktop UI, offline."""
import argparse,hashlib,json,math,os,sys
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright,expect
from core.bentley_benchmark_register import catalogue
from core.staad_export import export_staad
from test_bentley_benchmark_register import assert_source_result

def main():
    p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
    a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=str(a.site.resolve())))
    Thread(target=server.serve_forever,daemon=True).start()
    reports=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
        engine="document.querySelector('#engine').textContent.includes('PyNite ready')"
        page.wait_for_function(engine,timeout=180000);page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
        assert page.evaluate("""async()=>{let c=await (await fetch('runtime-config.json')).json();return !!(await caches.match(new URL(c.bundleURL,location.href)));}""")
        ctx.set_offline(True);page.reload(wait_until="domcontentloaded");page.wait_for_function(engine,timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        def settings():
            q("benchmark-icon").click()
            panel=q("project-settings").locator("[data-bentley-register]")
            expect(panel.locator("select")).to_be_visible(timeout=60000)
            expect(panel.get_by_label("Bentley benchmark",exact=True)).to_have_count(1)
            expect(panel.get_by_label("Bentley benchmark",exact=True).locator("option")).to_have_count(5,timeout=60000)
            expect(panel.get_by_label("Bentley benchmark",exact=True)).to_be_in_viewport(ratio=0.5)
            return panel
        def download(locator,path):
            with page.expect_download(timeout=120000) as ev:locator.click()
            ev.value.save_as(path)
        mapping_cases={"B5-02":("G2-ULS","US.WCOMP"),"B5-03":("B503-LRFD","US.WCOMP16"),"B5-04":("B504-LRFD","US.F2LTB16"),"B5-05":("B505-LRFD","US.H1B16")}
        for c in catalogue()["cases"]:
            cid=c["id"];d=a.evidence/cid;d.mkdir(exist_ok=True)
            panel=settings();panel.get_by_label("Bentley benchmark",exact=True).select_option(cid)
            expect(panel.locator("[data-bentley-detail]")).to_have_attribute("data-bentley-case",cid)
            expect(panel.locator("[data-bentley-status]")).to_contain_text(c["historical_scoped_status"])
            old=q("json").input_value();model_path=d/"public-model.json"
            download(panel.get_by_role("button",name=f"Download {cid} public model JSON",exact=True),model_path)
            assert hashlib.sha256(model_path.read_bytes()).hexdigest()==c["model_sha256"]
            assert q("json").input_value()==old,"download modified current project"
            page.screenshot(path=str(d/"source-register.png"))
            page.once("dialog",lambda d:d.accept())
            panel.get_by_role("button",name=f"Load {cid} benchmark",exact=True).click();expect(q("status")).to_contain_text("Draft model loaded")
            assert json.loads(q("json").input_value())["project_id"]==json.loads(model_path.read_text())["project_id"]
            raw=json.loads(q("json").input_value());q("solve").click()
            expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            out=d/"actual-ui-analysis.json";download(q("download-result"),out);result=json.loads(out.read_text());eb=None
            if cid=="B5-01":
                page.locator('[data-ux-stage="analyze"]').click();nav=page.locator('[data-hud="shear-panel"]')
                if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
                nav.click();q("shear-combination").select_option("B5-01");q("shear-method").select_option("corotational_eb")
                q("shear-subdivisions").select_option("16");q("shear-run").click()
                expect(q("shear-status")).to_contain_text("physical equilibrium PASS",timeout=180000)
                pth=d/"actual-ui-eb.json";download(q("shear-download"),pth);eb=json.loads(pth.read_text());page.screenshot(path=str(d/"explicit-eb.png"))
                assert json.loads(q("json").input_value())==raw and q("method").input_value()=="p_delta"
            else:
                combo,check=mapping_cases[cid];rec=next(x for x in result["clause_registry"]["receipts"] if x["check_id"]==check and x["combo_id"]==combo)
                q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
                q("heat-legend").get_by_label("Heat map case",exact=True).select_option(combo)
                q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:"+check)
                label=q("canvas").locator('[data-ur-label-member="M"]')
                expect(label).to_have_attribute("data-ur-receipt",rec["receipt_id"],timeout=30000);label.click()
                ex=q("results-explorer");row=ex.locator(f'[data-clause-check="{check}"][data-clause-case="{combo}"]')
                expect(row).to_have_attribute("data-clause-linked","true");page.screenshot(path=str(d/"linked-heat.png"))
                trace_button=ex.get_by_role("button",name=f"Open {cid} Bentley source comparison",exact=True)
                # The selected-result trace and the collapsed catalogue can both
                # contain a button, but only the trace is visible by default.
                trace_button.filter(visible=True).first.click()
                panel=q("project-settings").locator("[data-bentley-register]");expect(panel.get_by_label("Bentley benchmark",exact=True)).to_have_value(cid,timeout=60000)
                expect(panel.locator("[data-bentley-detail]")).to_have_attribute("data-bentley-case",cid)
                assert json.loads(q("json").input_value())==raw
            assert_source_result(cid,result,eb)
            # The exact user-facing STAAD export; B5-01 explicitly uses LINEAR
            # snapshot only, never a nonlinear equivalence.
            q("staad-open").click();q("staad-scope").select_option("frame")
            q("staad-method").select_option("linear_snapshot" if cid=="B5-01" else "linear_only")
            q("staad-springs").select_option("preserve");q("staad-precision").select_option("engineering")
            q("staad-preview").click();expect(q("staad-status")).to_contain_text("Preview ready",timeout=180000)
            q("staad-ack").check()
            download(q("staad-download"),d/"actual-ui.std");download(q("staad-map"),d/"actual-ui-staad-map.json")
            opt={"precision":"engineering","source_method":"linear_snapshot" if cid=="B5-01" else "linear_only"}
            native=export_staad(raw,opt)
            assert (d/"actual-ui.std").read_bytes()==native["std_text"].encode("ascii"),cid
            assert json.loads((d/"actual-ui-staad-map.json").read_text())==native["mapping"]
            page.screenshot(path=str(d/"staad-export.png"));q("staad-close").click()
            reports.append({"id":cid,"input_sha256":result["input_sha256"],"model_sha256":c["model_sha256"],"native_source_result_match":True,"staad_export_bytes_match":True,"licensed_staad":"NOT_RUN","scope":c["scope"],"historical_status":c["historical_scoped_status"]})
        assert not errors,errors
        (a.evidence/"five-case-browser-receipt.json").write_text(json.dumps({"offline":True,"cases":reports,"browser_errors":errors,"user_journey":"open fixed benchmark icon; verify downloads nonmutating; explicitly confirm loading each source fixture; solve actual UI; inspect source-linked heat result (or explicit EB comparison); export exact STAAD draft and mapping; no current model overwritten by download"},indent=2))
        browser.close()
    server.shutdown()
if __name__=="__main__":main()
