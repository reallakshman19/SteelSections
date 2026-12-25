"""Real built offline Workbench candidate journeys; optional private B1 replay."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser()
p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
p.add_argument("--b1",type=Path);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
fx=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())
model_file=a.evidence/"cantilever.json";model_file.write_text(json.dumps(fx["model"]))
errors=[];receipts=[]
try:
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page()
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
    page.get_by_role("button",name="3D Workbench",exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
    page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
    ctx.set_offline(True)
    def open_model(path):
        q("file").set_input_files(path.resolve())
        expect(q("status")).to_contain_text("Draft model loaded")
        page.locator('[data-ux-stage="analyze"]').click()
        nav=page.locator('[data-hud="shear-panel"]')
        if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
        nav.click();expect(q("shear-panel")).to_be_visible()
        return json.loads(q("json").input_value())
    def run(method,key,expected_status):
        q("shear-method").select_option(method);q("shear-run").click()
        expect(q("shear-status")).to_contain_text("physical equilibrium "+expected_status,timeout=180000)
        expect(q("shear-download")).to_be_enabled()
        with page.expect_download() as d:q("shear-download").click()
        file=a.evidence/(key+".json");d.value.save_as(file)
        r=json.loads(file.read_text())
        assert r["status"]=="REVIEW_ONLY" and r["method"]==method and r["legacy_result_unchanged"]
        q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/(key+".png"))
        return r
    original=open_model(model_file)
    q("shear-combination").select_option("C")
    # no inferred shear property; incomplete scope must refuse, no result.
    q("shear-run").click();expect(q("shear-status")).to_contain_text("effective shear area required",timeout=180000)
    expect(q("shear-download")).to_be_disabled()
    row=next(iter(fx["options"]["shear_areas"].values()))
    for i,key in enumerate(("major_mm2","minor_mm2","source")):q("shear-area-rows").locator("input").nth(i).fill(str(row[key]))
    r=run("linear_shear","cantilever-linear","PASS")
    d=r["node_displacements_m_rad"]["B"]
    assert math.isclose(d[1],fx["expected"]["uy_m"],rel_tol=1e-8)
    assert math.isclose(d[2],fx["expected"]["rz_rad"],rel_tol=1e-8)
    assert all(abs(x-y)<1e-7 for x,y in zip(r["support_reactions_kn_knm"]["SA"],fx["expected"]["support"]))
    c=run("corotational","cantilever-corotational","PASS")
    assert c["convergence"]["status"]=="CONVERGED_MESH_MODEL"
    q("shear-subdivisions").select_option("4");expect(q("shear-download")).to_be_disabled()
    assert json.loads(q("json").input_value())==original and q("method").input_value()=="linear"
    receipts.append({"synthetic_closed_form_pass":True,"physical_equilibrium_pass":True,"stale_result_invalidated":True,"default_unchanged":True})
    if a.b1:
        original=open_model(a.b1)
        q("shear-combination").select_option("B1");q("shear-aisc").check()
        r=run("two_step_reference","B1-two-step","FAIL")
        x=r["node_displacements_m_rad"]["41"][0]
        assert abs(x-.219798138)<1e-6
        q("shear-subdivisions").select_option("2")
        c=run("corotational","B1-equilibrated","PASS")
        assert c["convergence"]["mesh_nodes"]>44
        assert abs(c["node_displacements_m_rad"]["41"][0]-.219465477429787)<1e-7
        assert json.loads(q("json").input_value())==original and q("method").input_value()=="linear"
        receipts.append({"b1_reference_top_mm":x*1000,"b1_reference_eq":r["equilibrium"],"b1_corotational_top_mm":c["node_displacements_m_rad"]["41"][0]*1000,"b1_corotational_eq":c["equilibrium"],"source_input_sha_equal":r["input_sha256"]==c["input_sha256"]})
    assert not errors,errors
    (a.evidence/"receipt.json").write_text(json.dumps({"offline":True,"receipts":receipts,"page_errors":errors},indent=2))
    print(receipts,flush=True)
    browser.close()
finally:s.shutdown()
