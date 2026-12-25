"""Actual Workbench input and result UI: mixed-span false-pass and incomplete P-Delta."""
import argparse, functools, http.server, json, math, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=srv.serve_forever,daemon=True).start()
receipts=[];errors=[]
try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"])
        page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        for name,expected in [("audit-a1-mixed-span","FAIL"),("audit-a1-released-pdelta","REVIEW")]:
            q("file").set_input_files(Path(__file__).parent/"fixtures"/(name+".json"))
            expect(q("status")).to_contain_text("Draft model loaded")
            original=json.loads(q("json").input_value())
            q("solve").click()
            expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            with page.expect_download(timeout=180000) as dl:q("download-result").click()
            path=a.evidence/(name+"-result.json");dl.value.save_as(path)
            r=json.loads(path.read_text())["result"]
            assert r["deflection_status"]==expected
            ex=q("results-explorer")
            expect(ex.locator('[data-review-domain="deflection"]')).to_have_attribute("data-review-status",expected)
            expect(ex).to_contain_text("Physical-span serviceability:")
            expect(ex).to_contain_text("Absolute frame movement:")
            if expected=="FAIL":
                assert r["absolute_translation_screen"]["status"]=="PASS" and r["defl_ok"] is False
                arm=next(x for x in r["physical_span_serviceability"]["spans"] if x["span_id"]=="ARM")
                assert math.isclose(arm["cases"]["S"]["max_mm"],26.57,rel_tol=1e-8)
                assert math.isclose(arm["limit_mm"],1600/150)
                expect(ex).to_contain_text("Cantilever · relative to root")
            else:
                assert r["defl_ok"] is None
                assert all(e["status"]=="NOT_EVALUATED" for e in r["equilibrium_by_combo"].values())
                assert r["frame_analysis_status"]=="NOT_EVALUATED"
            assert json.loads(q("json").input_value())==original
            page.screenshot(path=a.evidence/(name+".png"),full_page=True)
            receipts.append({"fixture":name,"deflection_status":r["deflection_status"],"defl_ok":r["defl_ok"],
                             "absolute":r["absolute_translation_screen"],"spans":r["physical_span_serviceability"],
                             "equilibrium":r["equilibrium_by_combo"],"model_unchanged":True})
        assert not errors,errors
        (a.evidence/"receipt.json").write_text(json.dumps({"cases":receipts,"errors":errors},indent=2))
        print(json.dumps({"cases":receipts,"errors":errors}));browser.close()
finally:srv.shutdown()
