"""Exact desktop source-frame modal mass seat and spectra workflow."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
# Desktop harness intentionally runs in a browser-only Python environment.
# The model projection and D/g witness use only the original JSON and stdlib.
ROOT=Path(__file__).resolve().parents[1]
SOURCES=("T1_2Tier_Rack_BS5950.json","T3_Equipment_Combined_Footing_Plate2D_EC3.json")
def projection(source):
    import copy
    model=copy.deepcopy(source);excluded=[f["id"] for f in model["foundations"]];model["foundations"]=[]
    for support in model["supports"]:support["foundation_id"]=None
    return model,excluded
def source_station_rows(model):
    g=model["analysis"]["gravity_m_s2"]
    return [{"id":ld["id"],"member_id":ld["target_id"],"station_ratio":ld["station_ratio"],"mass_kg":-ld["actions_by_case"]["D"]["FY"]*1000/g,
      "source":"Explicit sensitivity: source D vertical force divided by model gravity, not a reviewed actual mass schedule"} for ld in model["interface_loads"]]
p=argparse.ArgumentParser();p.add_argument("--site",required=True,type=Path);p.add_argument("--evidence",required=True,type=Path);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start();errs=[];receipts=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errs.append(str(e)))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]')
        for ix,fn in enumerate(SOURCES):
            m,_=projection(json.loads((ROOT/"data/examples"/fn).read_bytes()))
            path=a.evidence/(Path(fn).stem+"-frame-only.json");path.write_text(json.dumps(m))
            q("file").set_input_files(path.resolve());expect(q("status")).to_contain_text("Draft model loaded")
            original=json.loads(q("json").input_value());legacy=q("method").input_value()
            page.locator('[data-ux-stage="analyze"]').click();nav=page.locator('[data-hud="shear-panel"]')
            if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
            nav.click();q("shear-method").select_option("modal_spectrum_3d")
            expect(q("modal-formulation")).to_have_value("timoshenko")
            q("modal-formulation").select_option("euler_bernoulli")
            q("shear-combination").select_option("U1");q("shear-subdivisions").select_option("4")
            q("modal-steel").check();q("modal-count").fill("60");q("modal-damping").fill("0.05")
            q("modal-spectra").fill(json.dumps({a:[[0,v],[100,v]] for a,v in zip("XYZ",[1,2,3])}))
            q("modal-combine").select_option("CQC");q("modal-direction").select_option("100/30")
            prev=None
            for label,rows,freq,status in [("steel-only",[],2.64548605 if ix==0 else 5.04371392,"HOLD_INSUFFICIENT_PARTICIPATION" if ix==0 else "REVIEW_ONLY"),
                       ("D-sensitivity",source_station_rows(m),.98893569 if ix==0 else 2.64828330,"REVIEW_ONLY")]:
                q("modal-source").fill("Explicit source-frame review sensitivity; not actual mass schedule or project hazard")
                q("modal-station-masses").fill(json.dumps(rows));expect(q("shear-download")).to_be_disabled()
                q("shear-run").click();expect(q("shear-status")).to_contain_text(status,timeout=180000);expect(q("shear-status")).to_contain_text("60 modes")
                with page.expect_download() as dl:q("shear-download").click()
                dest=a.evidence/(f"T{ix}-{label}-receipt.json");dl.value.save_as(dest);r=json.loads(dest.read_text())
                assert abs(r["modes"][0]["frequency_hz"]/freq-1)<1e-5
                assert r["spectrum_qualification"]==status and r["mass"]["formulation"]=="euler_bernoulli"
                assert len(r["mass"]["station_mass_records"])==len(rows)
                assert abs(r["mass"]["ledger_residual_kg"])<1e-7
                if prev:assert r["analysis_input_sha256"]!=prev["analysis_input_sha256"] and r["input_sha256"]==prev["input_sha256"]
                prev=r
                assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
                q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/(f"T{ix}-{label}.png"))
                receipts.append({"case":fn,"label":label,"frequency_hz":r["modes"][0]["frequency_hz"],"mass_kg":r["mass"]["total_kg"],"status":status})
        assert not errs,errs
        (a.evidence/"receipt.json").write_text(json.dumps({"cases":receipts,"page_errors":errs,"legacy_unchanged":True},indent=2));b.close()
finally:s.shutdown()
