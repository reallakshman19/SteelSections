"""Actual browser diagnostic replay on source-derived frame-only examples."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from industrial_source_preflight import projection,ROOT,SOURCES

p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[];results=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        for ix,source in enumerate(SOURCES):
            m,excluded=projection(json.loads((ROOT/"data/examples"/source).read_bytes()))
            path=a.evidence/(Path(source).stem+"-frame-only.json");path.write_text(json.dumps(m))
            q("file").set_input_files(path.resolve());expect(q("status")).to_contain_text("Draft model loaded")
            original=json.loads(q("json").input_value());legacy=q("method").input_value()
            page.locator('[data-ux-stage="analyze"]').click();nav=page.locator('[data-hud="shear-panel"]')
            if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
            nav.click();q("shear-method").select_option("spatial_stability_preflight");q("shear-subdivisions").select_option("4")
            expect(q("offset-law-label")).to_be_visible()
            q("offset-law").select_option("")
            for combo,factor,status in ([("U1",.919330,"HOLD"),("U2",1.072552,"REVIEW")] if ix==0 else [("U1",.442747,"HOLD"),("U2",.459161,"HOLD")]):
                q("shear-combination").select_option(combo);expect(q("shear-download")).to_be_disabled()
                q("shear-run").click();expect(q("shear-status")).to_contain_text(status+" · INITIAL STABILITY PREFLIGHT",timeout=180000)
                expect(q("shear-summary")).to_contain_text("Axial-only tangent sensitivity:")
                expect(q("shear-std")).to_be_disabled()
                with page.expect_download() as d:q("shear-download").click()
                receipt=a.evidence/(f"T{ix}-{combo}-receipt.json");d.value.save_as(receipt)
                r=json.loads(receipt.read_text());assert r["status"]==status and not r["solved"] and not r["engineering_qualified"]
                assert "node_displacements_m_rad" not in r
                assert abs(r["initial_screen"]["elastic_load_factor"]/factor-1)<.0001
                assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
                q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/(f"T{ix}-{combo}.png"))
                results.append({"source":source,"excluded_foundations":excluded,"combo":combo,"factor":r["initial_screen"]["elastic_load_factor"],"status":status})
                q("offset-law").select_option("fixed_global_wrench");expect(q("shear-download")).to_be_disabled()
                q("shear-run").click();expect(q("shear-status")).to_contain_text("REVIEW · INITIAL STABILITY PREFLIGHT",timeout=180000)
                expect(q("shear-summary")).to_contain_text("fixed_global_wrench (explicit_reviewer_choice)")
                with page.expect_download() as d:q("shear-download").click()
                receipt=a.evidence/(f"T{ix}-{combo}-fixed-receipt.json");d.value.save_as(receipt)
                fixed=json.loads(receipt.read_text())
                assert fixed["input_sha256"]==r["input_sha256"] and fixed["analysis_input_sha256"]!=r["analysis_input_sha256"]
                assert abs(fixed["initial_screen"]["elastic_load_factor"]/r["axial_only_diagnostic"]["elastic_load_factor"]-1)<1e-8
                assert not fixed["solved"] and not fixed["engineering_qualified"]
                assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
                q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/(f"T{ix}-{combo}-fixed.png"))
                results[-1]["fixed_law_factor"]=fixed["initial_screen"]["elastic_load_factor"]
                q("offset-law").select_option("");expect(q("shear-download")).to_be_disabled()
            q("shear-subdivisions").select_option("2");expect(q("shear-download")).to_be_disabled()
        assert not errors,errors
        (a.evidence/"browser-receipt.json").write_text(json.dumps({"cases":results,"page_errors":errors,"stale_receipt_invalidated":True,"legacy_unchanged":True},indent=2))
        print(json.dumps(results));b.close()
finally:s.shutdown()
