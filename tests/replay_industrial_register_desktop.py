"""All 12 source recipes via main benchmark icon, no mutation on replay."""
import argparse,functools,http.server,json,hashlib,os,threading
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright,expect
from core.industrial_benchmark_register import catalogue
p=argparse.ArgumentParser();p.add_argument("--site",required=True,type=Path);p.add_argument("--evidence",required=True,type=Path);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start();errs=[];cases=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errs.append(str(e)))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        engine="document.querySelector('#engine').textContent.includes('PyNite ready')";page.wait_for_function(engine,timeout=180000);page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
        ctx.set_offline(True);page.reload(wait_until="domcontentloaded");page.wait_for_function(engine,timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]')
        def download(locator,dest):
            with page.expect_download(timeout=180000) as d:locator.click()
            d.value.save_as(dest)
        def open_register():
            q("benchmark-icon").click();q("project-settings").get_by_role("button",name="Industrial references",exact=True).click()
            panel=q("project-settings").locator("[data-industrial-register]")
            expect(panel.get_by_label("Industrial benchmark",exact=True).locator("option")).to_have_count(2,timeout=60000)
            return panel
        panel=open_register();before=q("json").input_value();method=q("method").input_value()
        for c in catalogue()["cases"]:
            panel.get_by_label("Industrial benchmark",exact=True).select_option(c["id"])
            model=a.evidence/(c["id"]+"-frame.json")
            download(panel.get_by_role("button",name="Download frame JSON",exact=True),model)
            assert hashlib.sha256(model.read_bytes()).hexdigest()==c["model_sha256"] and q("json").input_value()==before
            for recipe in c["recipes"]:
                panel.get_by_label("Industrial benchmark recipe",exact=True).select_option(recipe["id"])
                expect(panel.get_by_role("button",name="Download validation receipt",exact=True)).to_be_disabled()
                panel.get_by_role("button",name="Run isolated reference recipe",exact=True).click()
                expect(panel.get_by_role("status")).to_contain_text("MATCH_HISTORICAL_REFERENCE",timeout=180000)
                dest=a.evidence/(c["id"]+"-"+recipe["id"]+".json")
                download(panel.get_by_role("button",name="Download validation receipt",exact=True),dest)
                r=json.loads(dest.read_text());assert r["comparison"]=="MATCH_HISTORICAL_REFERENCE" and all(r["checks"].values()) and not r["engineering_qualified"]
                assert q("json").input_value()==before and q("method").input_value()==method
                cases.append({"case":c["id"],"recipe":recipe["id"],"checks":r["checks"]})
            page.screenshot(path=a.evidence/(c["id"]+"-register.png"))
        page.once("dialog",lambda dlg:dlg.dismiss());panel.get_by_role("button",name="Load editable frame",exact=True).click()
        expect(panel.get_by_role("status")).to_contain_text("Load cancelled")
        assert q("json").input_value()==before
        page.once("dialog",lambda dlg:dlg.accept());panel.get_by_role("button",name="Load editable frame",exact=True).click()
        expect(q("status")).to_contain_text("Draft model loaded");assert json.loads(q("json").input_value())["project_id"]==json.loads(model.read_text())["project_id"]
        assert not errs,errs
        (a.evidence/"receipt.json").write_text(json.dumps({"cases":cases,"page_errors":errs,"offline":True,"cancelled_load_nonmutating":True,"explicit_load":True},indent=2));b.close()
finally:s.shutdown()
