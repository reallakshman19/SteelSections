"""Actual built/offline spatial candidate and separate STAAD downloads."""
import argparse,functools,http.server,json,hashlib,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--b1",type=Path);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
fx=json.loads((Path(__file__).parent/"fixtures/shear-3d-opensees-reference.json").read_text())
mfile=a.evidence/"spatial-model.json";mfile.write_text(json.dumps(fx["model"]))
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page()
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
    page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]')
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
    page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
    assert page.evaluate("""async()=>{const cfg=await (await fetch('runtime-config.json')).json();return !!(await caches.match(new URL(cfg.bundleURL,location.href)));}""")
    ctx.set_offline(True);page.reload(wait_until="domcontentloaded")
    page.get_by_role("button",name="3D Workbench",exact=True).click()
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    def open_model(path):
        q("file").set_input_files(path.resolve());expect(q("status")).to_contain_text("Draft model loaded")
        page.locator('[data-ux-stage="analyze"]').click();nav=page.locator('[data-hud="shear-panel"]')
        if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
        nav.click();return json.loads(q("json").input_value())
    def download(key,name):
        with page.expect_download() as d:q(key).click()
        dest=a.evidence/name;d.value.save_as(dest);return dest
    original=open_model(mfile);q("shear-method").select_option("linear_shear_3d");q("shear-combination").select_option("C")
    q("shear-run").click();expect(q("shear-status")).to_contain_text("both principal effective shear areas required",timeout=180000)
    expect(q("shear-std")).to_be_disabled();expect(q("status")).to_contain_text("Shear comparison held:")
    assert "Traceback" not in q("status").inner_text()
    row=next(iter(fx["options"]["shear_areas"].values()))
    for i,key in enumerate(("major_mm2","minor_mm2","source")):q("shear-area-rows").locator("input").nth(i).fill(str(row[key]))
    q("shear-run").click();expect(q("shear-status")).to_contain_text("physical equilibrium PASS",timeout=180000)
    expect(q("status")).to_contain_text("Shear-flexible comparison returned")
    result=json.loads(download("shear-download","spatial-result.json").read_text())
    assert result["schema"].endswith("/v2")
    ref=fx["reference"];receipt={}
    for k,field in (("nodes","node_displacements_m_rad"),("reactions","support_reactions_kn_knm"),("member_actions","member_actions")):
        actual=result[field]
        if k=="member_actions":actual={n:v["local_end_actions"] for n,v in actual.items()}
        err=max(abs(x-y) for n,v in ref[k].items() for x,y in zip(v,actual[n]));assert err<1e-7
        receipt[k+"_max_abs_error"]=err
    std=download("shear-std","spatial-compare.std").read_bytes();mp=json.loads(download("shear-staad-map","spatial-mapping.json").read_text())
    assert hashlib.sha256(std).hexdigest()==mp["std_sha256"] and std==result["staad_comparison"]["std_text"].encode("ascii")
    assert "SET SHEAR" not in std.decode() and "AY " in std.decode() and "AZ " in std.decode() and "2 END MZ" in std.decode()
    assert json.loads(q("json").input_value())==original and q("method").input_value()=="linear"
    q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"spatial.png")
    q("shear-method").select_option("two_step_reference_3d");expect(q("shear-std")).to_be_disabled();q("shear-run").click()
    expect(q("shear-download")).to_be_enabled(timeout=180000);r=json.loads(download("shear-download","spatial-two-step.json").read_text())
    assert r["convergence"]["updates"]==2 and "PDELTA 2 ANALYSIS SMALLDELTA" in r["staad_comparison"]["std_text"]
    assert json.loads(q("json").input_value())==original
    receipt.update({"source_reference_version":ref["version"],"physical_equilibrium":"PASS","release_residual":result["member_actions"]["BC"]["released_force_residual_max"],"std_sha256":mp["std_sha256"],"stale_std_disabled":True,"legacy_default_unchanged":True,"two_step_equilibrium":r["equilibrium"]["status"]})
    if a.b1:
        original=open_model(a.b1);q("shear-method").select_option("two_step_reference_3d");q("shear-combination").select_option("B1");q("shear-aisc").check()
        q("shear-run").click();expect(q("shear-status")).to_contain_text("physical equilibrium FAIL",timeout=180000)
        r=json.loads(download("shear-download","B1-result.json").read_text());assert abs(r["node_displacements_m_rad"]["41"][0]-.219798138)<1e-6
        download("shear-std","B1-compare.std");download("shear-staad-map","B1-mapping.json")
        receipt["B1_roof_x_mm"]=r["node_displacements_m_rad"]["41"][0]*1000
        receipt["B1_physical_equilibrium"]=r["equilibrium"]["status"];assert json.loads(q("json").input_value())==original
    assert not errors,errors
    (a.evidence/"receipt.json").write_text(json.dumps({"offline":True,"offline_reload":True,"results":receipt,"page_errors":errors},indent=2))
    print(receipt);browser.close()
finally:s.shutdown()
