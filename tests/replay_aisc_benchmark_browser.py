"""Local authorised CSV and frozen B1 model; actual offline browser import/solve/export."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from core.aisc_benchmark_sections import validate_aisc_reference
from core.staad_export import export_staad
p=argparse.ArgumentParser()
for k in ("site","csv","evidence","b1"):p.add_argument("--"+k,type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
    page.get_by_role("button",name="3D Workbench",exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
    # First warm the static manifest; import never fetches the dataset.
    page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
    page.locator('[data-ux-stage="model"]').click();page.locator('[data-hud="section-catalogue-box"]').click()
    q("aisc-source-file").set_input_files(a.csv.resolve())
    expect(q("aisc-import-status")).to_contain_text("13 pinned W profiles")
    model=json.loads(q("json").input_value());assert len(model["custom_sections"])==13
    for r in model["custom_sections"]:validate_aisc_reference(r)
    assert q("draw-section").locator('option[value="AISC-V16 | W16X40"]').count()==1
    expect(page.locator('[data-cat=count]')).to_contain_text("13 project AISC")
    page.screenshot(path=a.evidence/"import.png")
    q("undo").click();assert not json.loads(q("json").input_value())["custom_sections"]
    q("redo").click();assert len(json.loads(q("json").input_value())["custom_sections"])==13
    ctx.set_offline(True)
    # Prove browser can re-import pinned source without a network fetch.
    q("aisc-source-file").set_input_files(a.csv.resolve())
    expect(q("aisc-import-status")).to_contain_text("13 pinned W profiles")
    opts={"source_method":"linear_snapshot","precision":"engineering","unilateral":"bilateral_snapshot"}
    receipts=[]
    for method in ("linear","p_delta"):
        source=a.b1/f"b1-{method}-model.json";raw=json.loads(source.read_text())
        q("file").set_input_files(source.resolve());expect(q("status")).to_contain_text("Draft model loaded",timeout=180000)
        q("method").select_option(method);q("solve").click()
        expect(q("download-result")).to_be_visible(timeout=180000)
        with page.expect_download(timeout=180000) as e:q("download-result").click()
        e.value.save_as(a.evidence/f"{method}-result.json")
        r=json.loads((a.evidence/f"{method}-result.json").read_text())
        n=json.loads((a.b1/f"b1-{method}-result.json").read_text())
        assert r["input_sha256"]==n["input_sha256"],(r["input_sha256"],n["input_sha256"])
        dr=r["result"]["node_displacements_all"]["B1"];dn=n["result"]["node_displacements_all"]["B1"]
        max_abs=max(abs(x-y) for id in dr for x,y in zip(dr[id],dn[id]))
        assert max_abs<1e-7,max_abs
        assert r["result"]["steel_design"]["status"]=="NOT_EVALUATED"
        q("staad-open").click();q("staad-precision").select_option("engineering");q("staad-preview").click()
        expect(q("staad-status")).to_contain_text("Preview ready",timeout=180000);q("staad-ack").check()
        with page.expect_download(timeout=180000) as e:q("staad-download").click()
        e.value.save_as(a.evidence/f"{method}.std")
        native=export_staad(raw,opts)
        assert (a.evidence/f"{method}.std").read_bytes()==native["std_text"].encode("ascii")
        receipts.append({"method":method,"input_sha":r["input_sha256"],"max_abs_node_drift":max_abs,"std_exact":True,"steel_design":"NOT_EVALUATED"})
        page.screenshot(path=a.evidence/f"{method}.png");q("staad-close").click()
    b2=a.b1.parent/"B2"/"b2-model.json"
    q("file").set_input_files(b2.resolve());expect(q("status")).to_contain_text("Draft model loaded")
    q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
    with page.expect_download(timeout=180000) as e:q("download-result").click()
    e.value.save_as(a.evidence/"b2-result.json")
    rr=json.loads((a.evidence/"b2-result.json").read_text());nr=json.loads((b2.parent/"b2-result.json").read_text())
    assert rr["input_sha256"]==nr["input_sha256"]
    rb=rr["result"];assert rb["equilibrium_by_combo"]["B2"]["status"]=="PASS"
    q("staad-open").click();q("staad-precision").select_option("engineering");q("staad-preview").click();expect(q("staad-status")).to_contain_text("Preview ready",timeout=180000);q("staad-ack").check()
    with page.expect_download(timeout=180000) as e:q("staad-download").click()
    e.value.save_as(a.evidence/"b2.std")
    assert (a.evidence/"b2.std").read_bytes()==export_staad(json.loads(b2.read_text()),opts)["std_text"].encode("ascii")
    q("staad-close").click()
    # Reveal the actual environmental workspace via the application's menu.
    panel=page.locator('[data-floor-distribution="panel"]')
    page.locator('[data-ux-stage="loads"]').click();page.locator('[data-hud="environmental-loads-box"]').click()
    q("env-seismic-tab").click()
    panel.locator("summary").click()
    floor=lambda k:page.locator('[data-floor-distribution="'+k+'"]')
    floor("base").fill("388.55625");floor("exponent").fill("1.35");floor("direction").select_option("+X")
    panel.get_by_role("button",name="Add floor",exact=True).click();panel.get_by_role("button",name="Add floor",exact=True).click()
    for tr,values in zip(panel.locator("[data-floor-row]").all(),[("1","3","345","-.054",".45"),("2","6","345","-.01",".45"),("R","9","345",".017",".45")]):
        for key,val in zip(("id","height","weight","inherent","accidental"),values):tr.locator('[data-floor-field="'+key+'"]').fill(val)
    panel.get_by_role("button",name="Preview signed floor forces").click()
    expect(floor("result")).to_contain_text("48.83923");expect(floor("result")).to_contain_text("215.2199");expect(floor("status")).to_contain_text("no code or diaphragm qualification")
    floor_text=floor("result").inner_text();(a.evidence/"b3-preview.txt").write_text(floor_text)
    floor("result").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"b3-preview.png")
    assert not errors,errors
    receipts.append({"method":"B2 linear","input_sha":rr["input_sha256"],"std_exact":True,"equilibrium":"PASS"})
    receipts.append({"method":"B3 preview","floor_forces_verified":True,"full_concrete_diaphragm_solve":False})
    (a.evidence/"receipt.json").write_text(json.dumps({"actual_offline":True,"imported_rows":13,"undo_redo":True,"results":receipts,"page_errors":errors},indent=2))
    print(receipts,flush=True);browser.close()
finally:server.shutdown()
