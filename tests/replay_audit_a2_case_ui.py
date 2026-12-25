"""Desktop actual L input, omitted-case status, explicit case and STAAD receipt."""
import argparse,functools,http.server,json,math,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[];receipts=[]
try:
    raw=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    raw["interface_loads"]=[];raw["load_combinations"]={}
    path=a.evidence/"initial-model.json";path.write_text(json.dumps(raw))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"])
        page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
        q("entity-kind").select_option("members");q("entity-id").fill("M");q("find-entity").click()
        nav=lambda k:page.locator(f'[data-hud="{k}"]').click()
        nav("member-loads-box");f=q("member-loads")
        f.get_by_role("button",name="Add member load").click();f.get_by_label("Station (mm)",exact=True).fill("2000")
        f.get_by_label("D FY (kN)",exact=True).fill("-1")
        f.get_by_label("L FY (kN)",exact=True).fill("-2")
        f.get_by_role("button",name="Apply member load",exact=True).click()
        expect(q("status")).to_contain_text("Saved load")
        model=json.loads(q("json").input_value())
        assert model["interface_loads"][0]["actions_by_case"]=={"D":{"FY":-1},"L":{"FY":-2}}
        for stage in ("legacy","explicit"):
            if stage=="explicit":
                model["load_combinations"]={"ULS":{"U":{"D":1.35,"L":1.5}},"SLS":{"S":{"D":1.,"L":1.}}}
                path=a.evidence/"explicit-model.json";path.write_text(json.dumps(model));q("file").set_input_files(path)
                expect(q("status")).to_contain_text("Draft model loaded")
            q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            with page.expect_download(timeout=180000) as d:q("download-result").click()
            dst=a.evidence/(stage+"-result.json");d.value.save_as(dst);r=json.loads(dst.read_text())["result"]
            lc=r["load_case_coverage"]
            if stage=="legacy":
                assert lc["omitted_from_all"]==["L"] and lc["status"]=="NOT_EVALUATED"
                expect(q("results-explorer")).to_contain_text("omitted nonzero cases: L")
            else:
                assert lc["status"]=="PASS" and lc["omitted_from_all"]==[]
                assert math.isclose(r["reactions"]["A"]["ULS_combos"]["U"]["Fy_kn"],4.35,abs_tol=1e-8)
                assert math.isclose(r["reactions"]["A"]["SLS_combos"]["S"]["Fy_kn"],3,abs_tol=1e-8)
            page.screenshot(path=a.evidence/(stage+".png"),full_page=True)
            receipts.append({"stage":stage,"load_case_coverage":lc,"reactions":r["reactions"]})
        assert not errors,errors
        (a.evidence/"receipt.json").write_text(json.dumps({"cases":receipts,"errors":errors},indent=2));print(json.dumps(receipts))
        browser.close()
finally:srv.shutdown()
