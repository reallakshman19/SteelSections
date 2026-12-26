"""Actual offline candidate corotational/modal UI and corrected legacy export."""
import argparse,functools,http.server,json,hashlib,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
root=Path(__file__).parent/"fixtures";fixture=json.loads((root/"roadmap-industrial-reference.json").read_text())[-1]
mf=a.evidence/"equipment-model.json";mf.write_text(json.dumps(fixture["model"]))
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start();errs=[]
try:
 with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    page=ctx.new_page();page.on("pageerror",lambda e:errs.append(str(e)))
    page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
    engine="document.querySelector('#engine').textContent.includes('PyNite ready')"
    page.wait_for_function(engine,timeout=180000)
    page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
    assert page.evaluate("""async()=>{let c=await (await fetch('runtime-config.json')).json();return !!(await caches.match(new URL(c.bundleURL,location.href)));}""")
    ctx.set_offline(True);page.reload(wait_until="domcontentloaded");page.wait_for_function(engine,timeout=120000)
    page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]')
    def load(file):
        q("file").set_input_files(file.resolve());expect(q("status")).to_contain_text("Draft model loaded")
        return json.loads(q("json").input_value())
    def download(key,name):
        with page.expect_download(timeout=180000) as d:q(key).click()
        dest=a.evidence/name;d.value.save_as(dest);return dest
    original=load(mf)
    page.locator('[data-ux-stage="analyze"]').click();nav=page.locator('[data-hud="shear-panel"]')
    if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
    nav.click();q("shear-combination").select_option("C")
    row=next(iter(fixture["options"]["shear_areas"].values()))
    for i,k in enumerate(("major_mm2","minor_mm2","source")):q("shear-area-rows").locator("input").nth(i).fill(str(row[k]))
    q("shear-method").select_option("corotational_3d");q("shear-subdivisions").select_option("1")
    q("shear-run").click();expect(q("shear-status")).to_contain_text("physical equilibrium PASS",timeout=180000)
    corr=json.loads(download("shear-download","corotational.json").read_text())
    assert corr["convergence"]["status"]=="CONVERGED_MESH_MODEL" and corr["equilibrium"]["status"]=="PASS"
    assert max(abs(v) for v in corr["equilibrium"]["residual_fx_fy_fz_mx_my_mz"])<1e-6
    expect(q("shear-std")).to_be_disabled();q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"corotational.png")
    q("shear-method").select_option("modal_spectrum_3d");expect(q("modal-options")).to_be_visible()
    q("modal-masses").fill(json.dumps({"E":300.,"F":300.,"G":300.,"H":300.,"J":1500.}))
    q("modal-source").fill("Synthetic reviewed equipment mass and project spectrum")
    q("modal-count").fill("6");q("modal-damping").fill(".05")
    q("modal-spectra").fill(json.dumps({"X":[[0,2],[100,2]],"Z":[[0,2],[100,2]]}))
    q("modal-combine").select_option("CQC")
    q("shear-run").click();expect(q("shear-status")).to_contain_text("6 modes",timeout=180000)
    r=json.loads(download("shear-download","modal.json").read_text());assert r["schema"]=="steel-sections/modal-spectrum-candidate/v1"
    err=max(abs(m["frequency_hz"]-v)/v for m,v in zip(r["modes"],fixture["modal_reference_hz"]));assert err<1e-6
    assert r["participation"]["X"]["status"]=="PASS" and r["participation"]["Y"]["status"]=="HOLD_INSUFFICIENT_MASS"
    assert all(v["modal_force_balance_max_kn"]<1e-7 and v["modal_moment_balance_max_knm"]<1e-7 for v in r["spectrum_directions"].values())
    expect(q("shear-summary")).to_contain_text("per-mode equilibrium")
    expect(q("modal-mode-label")).to_be_visible();q("modal-mode").select_option("2");expect(q("shear-node-result")).to_contain_text("Normalized mode shape")
    expect(q("modal-peak-panel")).to_be_visible();q("modal-peak-panel").locator("summary").click();expect(q("modal-support-result")).to_contain_text("kN");expect(q("modal-member-result")).to_contain_text("Local end i:");assert r["directional_peak"]["support_peak_kn_knm"] and r["directional_peak"]["member_end_peak_local_kn_knm"]
    q("modal-peak-panel").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"modal-directional-peaks.png")
    q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"modal.png")
    q("modal-count").fill("1");expect(q("shear-download")).to_be_disabled()
    q("shear-run").click();expect(q("shear-status")).to_contain_text("HOLD_INSUFFICIENT_PARTICIPATION",timeout=180000)
    assert json.loads(q("json").input_value())==original and q("method").input_value()=="linear"
    # Legacy export with mixed free and spring tokens, all rotational directions.
    original=load(root/"roadmap-legacy-spring.json");q("staad-open").click();q("staad-preview").click()
    expect(q("staad-status")).to_contain_text("Preview ready",timeout=180000);q("staad-ack").check()
    std=download("staad-download","legacy-springs.std").read_bytes();mp=json.loads(download("staad-map","legacy-springs-map.json").read_text())
    assert hashlib.sha256(std).hexdigest()==mp["std_sha256"] and b"2 FIXED BUT FZ KFX" in std
    springs=mp["supports"][1]["emitted_springs"]
    assert all(math.isclose(springs[k],v*math.pi/180,rel_tol=1e-10) for k,v in {"RX":53,"RY":127,"RZ":200}.items())
    assert json.loads(q("json").input_value())==original
    assert not errs,errs
    receipt={"offline_reload":True,"corotational_eq":corr["equilibrium"],"independent_modal_relative_frequency_error":err,"horizontal_mass_participation":{k:r["participation"][k]["cumulative_fraction"] for k in ("X","Z")},"modal_six_component_equilibrium":{k:{"force_kn":v["modal_force_balance_max_kn"],"moment_knm":v["modal_moment_balance_max_knm"]} for k,v in r["spectrum_directions"].items()},"insufficient_mass_hold_verified":True,"legacy_staad_springs_correct":True,"legacy_default_unchanged":True,"page_errors":errs}
    (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));b.close()
finally:s.shutdown()
