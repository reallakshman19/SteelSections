"""Actual browser Steel handover: geometry, solved demand, export, stale guard."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start();errors=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]');steel=lambda k:page.locator(f'[data-uxml-steel="{k}"]')
        root=Path(__file__).resolve().parents[1];model=root/"data/examples/T1_2Tier_Rack_BS5950.json"
        q("file").set_input_files(model.resolve());expect(q("status")).to_contain_text("Draft model loaded")
        original=json.loads(q("json").input_value())
        def select():
            page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-steel-panel"]').click()
            expect(steel("preview")).to_be_visible()
        def export(key,name):
            dest=a.evidence/name
            with page.expect_download(timeout=120000) as ev:steel(key).click()
            ev.value.save_as(dest);return dest
        select();steel("preview").click();expect(steel("status")).to_contain_text("GEOMETRY_ONLY",timeout=60000)
        draft=json.loads(export("json","geometry-receipt.json").read_text())
        assert draft["schema"]=="steel-sections/steel-handover-v1" and len(draft["members"])==len(original["members"])
        assert not draft["endActions"] and not draft["stationActions"]
        assert draft["quantityTotals"]["knownLength"]>0
        expect(steel("plan")).to_be_visible();page.screenshot(path=a.evidence/"geometry-only.png")
        q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
        select();expect(steel("json")).to_be_disabled()
        steel("preview").click();expect(steel("status")).to_contain_text("SOURCE_BOUND_STEEL_HANDOVER_NOT_DESIGN_APPROVAL",timeout=60000)
        solved=json.loads(export("json","solved-receipt.json").read_text())
        assert len(solved["endActions"])>0 and len(solved["stationActions"])>0 and solved["resultInputSha256"]
        assert solved["quantityTotals"]["knownLength"]==draft["quantityTotals"]["knownLength"]
        for key in ("members","mto","actions","connections","svg"):
            path=export(key,"steel-"+key+(".svg" if key=="svg" else ".csv"))
            assert path.stat().st_size>30
        page.screenshot(path=a.evidence/"source-bound.png")
        assert json.loads(q("json").input_value())==original
        q("method").select_option("linear" if q("method").input_value()=="p_delta" else "p_delta");expect(steel("json")).to_be_disabled()
        assert not errors,errors
        (a.evidence/"browser-receipt.json").write_text(json.dumps({"model":original["project_id"],"members":len(solved["members"]),
            "end_vectors":len(solved["endActions"]),"station_samples":len(solved["stationActions"]),"connection_interfaces":len(solved["connections"]),
            "result_input_sha256":solved["resultInputSha256"],"geometry_only":True,"stale_guard":True,"six_downloads":True,"page_errors":errors},indent=2))
        b.close()
finally:s.shutdown()
