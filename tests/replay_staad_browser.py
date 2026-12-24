"""Actual offline desktop .std/receipt downloads, configurable scope and stale safeguards."""
import argparse,functools,hashlib,http.server,json,os,threading,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from core.staad_export import export_staad
from staad_reference_parser import parse_std,compare_parsed
from ws06_connected_environmental import generate
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--frames",nargs="*",type=int,default=[17,50,167]);p.add_argument("--skip-small",action="store_true");a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[];rows=[];config={"scope":"frame","source_method":"linear_snapshot","unilateral":"bilateral_snapshot","precision":"roundtrip","print_results":True}

def check_download(page,q,d,model,solve=False):
    path=d/"model.json";path.write_text(json.dumps(model))
    q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded",timeout=180000)
    if solve:
        q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
    q("staad-open").click();q("staad-preview").click();expect(q("staad-status")).to_contain_text("Preview ready",timeout=180000)
    expect(q("staad-download")).to_be_disabled();q("staad-ack").check();expect(q("staad-download")).to_be_enabled()
    for button,file in [("staad-download","model.std"),("staad-map","mapping.json")]:
        with page.expect_download(timeout=180000) as event:q(button).click()
        event.value.save_as(d/file)
    m=json.loads((d/"mapping.json").read_text());text=(d/"model.std").read_bytes()
    assert hashlib.sha256(text).hexdigest()==m["std_sha256"];std=text.decode("ascii");p=parse_std(std)
    native=export_staad(model,config);assert m["source_input_sha256"]==native["mapping"]["source_input_sha256"]
    assert std==native["std_text"],"browser and native .std bytes differ"
    assert len(p["nodes"])==len(m["nodes"]) and len(p["members"])==len(m["members"])
    if solve:
        expect(q("staad-results")).to_be_enabled()
        with page.expect_download(timeout=180000) as event:q("staad-results").click()
        event.value.save_as(d/"source-result.json")
        result=json.loads((d/"source-result.json").read_text());assert result["input_sha256"]==m["source_input_sha256"]
        compare_parsed({"std_text":std,"mapping":m},result,run_solve=False)
        # Changing configuration invalidates previously exported bytes without model mutation.
        q("staad-scope").select_option("geometry");expect(q("staad-downloads")).to_be_hidden()
        q("staad-preview").click();expect(q("staad-status")).to_contain_text("Preview ready",timeout=180000)
        expect(q("staad-review")).to_contain_text("GEOMETRY_ONLY_NOT_ANALYSIS_INPUT")
        q("staad-ack").check();expect(q("staad-results")).to_be_disabled()
        with page.expect_download(timeout=180000) as event:q("staad-download").click()
        event.value.save_as(d/"geometry-only.std");assert not parse_std((d/"geometry-only.std").read_text())["analysis"]
        q("staad-close").click()
        # Explicitly configured P-Delta and directional spring snapshot; the
        # solver source mode stays P-Delta and never reinterprets as exact.
        nonlinear=json.loads(json.dumps(model));nonlinear["metadata"]["analysis_method"]="p_delta"
        sp=nonlinear["supports"][0];sp["restraint_6dof"][0]=False;sp["spring_stiffness_6dof"]={"DX":1234};sp["spring_directions"]={"DX":"+"}
        qpath=d/"nonlinear-source.json";qpath.write_text(json.dumps(nonlinear));q("file").set_input_files(qpath);expect(q("status")).to_contain_text("Draft model loaded")
        q("staad-open").click();q("staad-scope").select_option("frame");q("staad-preview").click();expect(q("staad-status")).to_contain_text("Preview ready",timeout=180000)
        expect(q("staad-review")).to_contain_text("LINEAR_SNAPSHOT");expect(q("staad-review")).to_contain_text("BILATERAL_SPRING_SNAPSHOT")
        q("staad-ack").check();expect(q("staad-results")).to_be_disabled()
        with page.expect_download(timeout=180000) as event:q("staad-map").click()
        event.value.save_as(d/"configured-snapshot-map.json")
        cm=json.loads((d/"configured-snapshot-map.json").read_text());assert cm["source_method"]=="p_delta" and not cm["reconciliation"]["comparison_eligible"]
    else:expect(q("staad-results")).to_be_disabled()
    page.screenshot(path=d/"export.png")
    return {"nodes":len(m["nodes"]),"members":len(m["members"]),"cases":len(m["primary_cases"]),"combos":len(m["combinations"]),"std_sha256":m["std_sha256"],"source_input_sha256":m["source_input_sha256"],"native_std_exact":True,"actual_source_result_download":solve,"configuration_and_stale_checks":solve}

try:
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    jobs=[]
    if not a.skip_small:
        d=a.evidence/"T1";d.mkdir(exist_ok=True)
        model=json.loads((Path(__file__).resolve().parents[1]/"data/examples/T1_2Tier_Rack_BS5950.json").read_text());jobs.append((d,model,True))
    for frames in a.frames:
        d=a.evidence/f"rack-{frames*6}";model,_=generate(frames,d);jobs.append((d,model,False))
    for d,model,solve in jobs:
        ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]')
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        ctx.set_offline(True);t0=time.monotonic();r=check_download(page,q,d,model,solve);r["elapsed_seconds"]=time.monotonic()-t0
        (d/"receipt.json").write_text(json.dumps(r,indent=2));rows.append(r);print(d.name,r,flush=True);ctx.close()
    assert not errors,errors;browser.close()
 (a.evidence/"summary.json").write_text(json.dumps({"scope":"ACTUAL_OFFLINE_BROWSER_DOWNLOADS_NOT_STAAD_EXECUTION","results":rows,"page_errors":errors},indent=2))
finally:server.shutdown()
