"""Actual desktop connected rack local/offline analysis and full JSON verification."""
import argparse,functools,hashlib,http.server,json,os,threading,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from ws06_connected_environmental import generate,verify
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--frames",nargs="+",type=int,default=[17,50,167]);p.add_argument("--repeat",type=int,default=1);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[];summary=[]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  for frames in a.frames:
   dest=a.evidence/f"rack-{frames*6}";model,generation=generate(frames,dest);p=dest/"environmental-model.json";ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
   url=f"http://127.0.0.1:{s.server_port}/web/index.html";t0=time.monotonic()
   page.goto(url);page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]')
   page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000);ready=time.monotonic()-t0
   # Engine and static assets are ready. Actual post-ready import, solve and
   # export are performed with all network disabled, not a fake offline flag.
   ctx.set_offline(True)
   t1=time.monotonic();q("file").set_input_files(p);expect(q("status")).to_contain_text("Draft model loaded",timeout=180000);import_seconds=time.monotonic()-t1
   samples=[]
   for i in range(a.repeat):
    t=time.monotonic();q("solve").click();expect(q("download-result")).to_be_visible(timeout=420000);expect(q("status")).to_contain_text("Analysis returned",timeout=120000);elapsed=time.monotonic()-t
    d=time.monotonic()
    with page.expect_download(timeout=180000) as dl:q("download-result").click()
    path=dest/f"actual-result-{i+1}.json";dl.value.save_as(path);download_seconds=time.monotonic()-d
    data=path.read_bytes();payload=json.loads(data);r=verify(model,payload);r.update(solve_seconds=elapsed,download_seconds=download_seconds,full_json_bytes=len(data),full_json_sha256=hashlib.sha256(data).hexdigest(),offline=True,main_thread_js_heap_bytes=page.evaluate("performance.memory?.usedJSHeapSize ?? null"),repetition=i+1)
    if samples:assert r["input_sha256"]==samples[0]["input_sha256"]
    samples.append(r);print(frames*6,i+1,elapsed,download_seconds,r["status"],flush=True)
   page.screenshot(path=str(dest/"solved.png"));ctx.close();row={"generation":generation,"engine_ready_seconds":ready,"offline_import_seconds":import_seconds,"samples":samples};summary.append(row);(dest/"receipt.json").write_text(json.dumps(row,indent=2))
  assert not errors,errors;browser.close()
 (a.evidence/"environmental-connected-browser-receipt.json").write_text(json.dumps({"results":summary,"page_errors":errors,"offline_basis":"engine online ready, then actual network disabled for canonical model import/solve/full download","memory_basis":"main-thread JS used heap where Chromium exposes it, not WASM/RSS/unique memory; single samples unless repeats requested","engineering_qualification":False},indent=2))
finally:s.shutdown()
