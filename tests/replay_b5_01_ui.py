"""Browser regression of independent public B5-01 benchmark; actual app controls.
The owner's original benchmark journey was manual UI, not this harness.
"""
import argparse,functools,http.server,json,os,threading,math,re
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--model",type=Path)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
from b5_public_benchmark import public_b5_model
fixture=a.model or a.evidence/"public-synthetic-benchmark.json"
if not a.model:fixture.write_text(json.dumps(public_b5_model(),indent=2))
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start();errors=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        engine="document.querySelector('#engine').textContent.includes('PyNite ready')"
        page.wait_for_function(engine,timeout=180000);page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
        assert page.evaluate("""async()=>{let c=await (await fetch('runtime-config.json')).json();return !!(await caches.match(new URL(c.bundleURL,location.href)));}""")
        ctx.set_offline(True);page.reload(wait_until="domcontentloaded");page.wait_for_function(engine,timeout=120000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        q("file").set_input_files(fixture.resolve());expect(q("status")).to_contain_text("Draft model loaded")
        original=json.loads(q("json").input_value())
        expect(q("method")).to_have_value("p_delta")
        q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
        def download(key,name):
            with page.expect_download(timeout=180000) as d:q(key).click()
            dest=a.evidence/name;d.value.save_as(dest);return json.loads(dest.read_text())
        r=download("download-result","production.json")["result"];ex=q("results-explorer")
        assert r["frame_analysis_status"]=="FAIL" and r["equilibrium_by_combo"]["B5-01"]["status"]=="FAIL"
        assert math.isclose(r["equilibrium_by_combo"]["B5-01"]["moment_norm_knm"],(.0013592998751974505 if a.model else .0013489474973220617),rel_tol=1e-6)
        peak=r["deflection_peak"];disp=r["node_displacements_all"]["B5-01-S"]["P2"]
        assert peak["node"]=="P2" and peak["coverage"]=="DISCRETE_MESH_REVIEW"
        assert math.isclose(r["max_defl_mm"],1000*math.hypot(*disp[:3]),rel_tol=1e-10)
        expect(ex.locator('[data-review-domain="deflection"]')).to_have_attribute("data-review-status","REVIEW")
        expect(ex).to_contain_text("conforming discrete P-Delta Hermite field")
        ex.get_by_role("button",name="Inspect reported displacement peak",exact=True).click()
        expect(ex).to_contain_text("Joint / support P2")
        page.screenshot(path=a.evidence/"production-fixed-recovery-with-failure.png")
        page.locator('[data-ux-stage="analyze"]').click();nav=page.locator('[data-hud="shear-panel"]')
        if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
        nav.click();q("shear-combination").select_option("B5-01")
        q("shear-method").select_option("corotational_eb");expect(q("shear-manual")).to_be_hidden()
        q("shear-subdivisions").select_option("16");q("shear-run").click()
        expect(q("shear-status")).to_contain_text("physical equilibrium PASS",timeout=180000)
        eb=download("shear-download","corotational-eb.json");expect(q("shear-summary")).to_contain_text("Euler–Bernoulli")
        assert eb["method"]=="corotational_eb" and eb["section_properties"]["M1"]["Av_m2"] is None
        assert abs(eb["node_displacements_m_rad"]["P2"][0]/(.0254*1.14538)-1)<.01
        assert abs(eb["support_reactions_kn_knm"]["SUP1"][2]/(61.36*.0254*4.4482216152605)-1)<.005
        expect(q("shear-std")).to_be_disabled();page.screenshot(path=a.evidence/"eb-candidate.png")
        q("shear-method").select_option("corotational_3d")
        expect(q("shear-subdivisions")).to_have_value("8")
        # Playwright to_be_disabled() treats an individually disabled option
        # under an enabled select as enabled. Verify native option properties.
        spatial16=q("shear-subdivisions").locator("option").filter(has_text=re.compile(r"^16$"))
        assert spatial16.evaluate("(o)=>o.disabled && o.hidden")
        expect(spatial16).to_have_attribute("disabled","")
        expect(spatial16).to_have_attribute("hidden","")
        expect(q("shear-download")).to_be_disabled()
        assert json.loads(q("json").input_value())==original and q("method").input_value()=="p_delta"
        assert not errors,errors
        receipt={"offline_reload":True,"public_synthetic_fixture":a.model is None,"production_nodal_x_mm":1000*disp[0],"production_peak_mm":r["max_defl_mm"],
                 "independent_production_equilibrium_retained":r["equilibrium_by_combo"]["B5-01"],
                 "eb_16_x_mm":1000*eb["node_displacements_m_rad"]["P2"][0],
                 "eb_16_mz_knm":eb["support_reactions_kn_knm"]["SUP1"][2],"eb_equilibrium":eb["equilibrium"],
                 "16_hidden_for_spatial":True,"legacy_default_unchanged":True,"page_errors":errors}
        (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));b.close()
finally:s.shutdown()
