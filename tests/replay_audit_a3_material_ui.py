"""Actual desktop retained E on code switch, explicit adoption and solve."""
import argparse,functools,http.server,json,math,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[];receipts=[]
try:
    raw=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    raw["code_basis"]="BS5950_BS8110_LEGACY";raw["grade"]="S275";raw["analysis"]["elastic_modulus_mpa"]=205000.
    path=a.evidence/"initial.json";path.write_text(json.dumps(raw))
    with sync_playwright() as pw:
        b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"])
        page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
        page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
        def settings():
            page.locator('[data-hud="settings-box"]').click();return q("project-settings")
        s=settings();s.get_by_label("Design basis",exact=True).select_option("EUROCODE_EN1993_EN1992")
        expect(s.get_by_label("Elastic modulus (MPa)",exact=True)).to_have_value("205000")
        s.get_by_role("button",name="Apply project settings",exact=True).click();expect(q("status")).to_contain_text("Project settings applied")
        expect(q("project-settings")).to_contain_text("reference 210000 MPa")
        page.screenshot(path=a.evidence/"retained-existing-E.png",full_page=True)
        def solve(name):
            q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            with page.expect_download(timeout=180000) as event:q("download-result").click()
            path=a.evidence/(name+".json");event.value.save_as(path);r=json.loads(path.read_text())["result"]
            receipts.append({"name":name,"basis":r["material_stiffness_basis"],"max_mm":r["max_defl_mm"],"equilibrium":r["equilibrium_by_combo"]});return r
        old=solve("retained");assert old["material_stiffness_basis"]["actual_E_mpa"]==205000 and old["material_stiffness_basis"]["status"]=="REVIEW_RETAINED_EXISTING"
        s=settings();s.get_by_role("button",name="Use displayed elastic reference E").click()
        expect(s.get_by_label("Elastic modulus (MPa)",exact=True)).to_have_value("210000")
        assert json.loads(q("json").input_value())["analysis"]["elastic_modulus_mpa"]==205000
        s.get_by_role("button",name="Apply project settings",exact=True).click();expect(q("status")).to_contain_text("Project settings applied")
        page.screenshot(path=a.evidence/"adopted-explicit-E.png",full_page=True)
        new=solve("adopted");assert new["material_stiffness_basis"]["status"]=="REVIEW_REFERENCE_ACCEPTED"
        assert math.isclose(old["max_defl_mm"]/new["max_defl_mm"],210000/205000,rel_tol=1e-8)
        assert not errors,errors
        (a.evidence/"receipt.json").write_text(json.dumps({"cases":receipts,"errors":errors},indent=2));print(json.dumps(receipts));b.close()
finally:srv.shutdown()
