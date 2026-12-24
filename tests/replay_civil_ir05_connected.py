"""Actual connected rack browser benchmark with independent resultant checks.
Fresh browser contexts and warmed repeats, full JSON downloads on each solve.
Linux process-tree RSS sampled during solves; aggregate RSS counts shared pages.
"""
import argparse,functools,hashlib,http.server,json,os,threading,time,statistics
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from ir05_connected_racks import connected_rack,verify
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
p.add_argument("--cold-repetitions",type=int,default=2);p.add_argument("--warm-repetitions",type=int,default=2);p.add_argument("--frames",type=int,nargs="+",default=[17,50,167]);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
assert a.cold_repetitions>=1 and a.warm_repetitions>=0
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
def tree_rss_kib():
    """Sample child process tree (Playwright driver+all browser descendants)."""
    if not Path("/proc/self/status").exists():return None
    rows={}
    for path in Path("/proc").glob("[0-9]*/status"):
        try:
            fields={line.split(":",1)[0]:line.split(":",1)[1].strip() for line in path.read_text().splitlines() if ":" in line}
            rows[int(path.parent.name)]=(int(fields["PPid"]),int(fields.get("VmRSS","0 kB").split()[0]))
        except (OSError,ValueError,KeyError):continue
    children={os.getpid()};old=set()
    while children!=old:
        old=children.copy();children.update(pid for pid,(parent,_) in rows.items() if parent in children)
    return sum(rows.get(pid,(0,0))[1] for pid in children if pid!=os.getpid())
class RssSampler:
    def __init__(self):self.stop=threading.Event();self.samples=[];self.t=threading.Thread(target=self.run,daemon=True)
    def run(self):
        while not self.stop.is_set():
            v=tree_rss_kib()
            if v is not None:self.samples.append(v)
            self.stop.wait(.1)
    def __enter__(self):self.t.start();return self
    def __exit__(self,*_):self.stop.set();self.t.join()
    def peak(self):return max(self.samples) if self.samples else None
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[];receipts=[]
try:
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    for frames in a.frames:
      model=connected_rack(frames);dest=a.evidence/f"rack-{frames*6}";dest.mkdir(exist_ok=True);path=dest/"model.json";path.write_text(json.dumps(model))
      runs=[]
      for cold_i in range(a.cold_repetitions):
        ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        t0=time.monotonic();page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000);startup=time.monotonic()-t0
        q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded");expect(q("download-result")).to_be_hidden()
        for i in range(a.warm_repetitions+1 if cold_i==0 else 1):
          with RssSampler() as rss:
            t=time.monotonic();q("solve").click()
            # New solve clears the old download, then re-enables it only on new result.
            expect(q("download-result")).to_be_visible(timeout=420000)
            expect(q("status")).to_contain_text("Analysis returned",timeout=120000);elapsed=time.monotonic()-t
          with page.expect_download(timeout=120000) as dl:q("download-result").click()
          out=dest/f"result-{cold_i+1}-{i+1}.json";dl.value.save_as(out)
          data=out.read_bytes();payload=json.loads(data);r=verify(model,payload["result"])
          r.update(context=cold_i+1,repetition=i+1,phase="fresh_context" if i==0 else "warm",engine_ready_seconds=startup if i==0 else None,
                   elapsed_seconds=elapsed,full_json_bytes=len(data),full_json_sha256=hashlib.sha256(data).hexdigest(),input_sha256=payload["input_sha256"],
                   main_thread_js_heap_bytes=page.evaluate("performance.memory?.usedJSHeapSize ?? null"),sampled_tree_peak_rss_kib=rss.peak(),rss_samples=len(rss.samples))
          if runs:assert r["input_sha256"]==runs[0]["input_sha256"]
          runs.append(r);print(frames*6,cold_i+1,i+1,elapsed,r["sampled_tree_peak_rss_kib"],r["status"],flush=True)
        page.screenshot(path=str(dest/f"solved-{cold_i+1}.png"));ctx.close()
      warm=[r["elapsed_seconds"] for r in runs if r["phase"]=="warm"]
      receipt={"nodes":frames*6,"members":len(model["members"]),"connected_graphs":1,"runs":runs,"fresh_context_median_seconds":statistics.median(r["elapsed_seconds"] for r in runs if r["phase"]=="fresh_context"),"warm_median_seconds":statistics.median(warm) if warm else None,"memory_basis":"100 ms sampled aggregate Linux child RSS (driver and Chromium; shared pages double-counted), plus main thread JS heap where exposed; not true peak unique memory or WASM heap; no SLA or Windows human trial."}
      (dest/"receipt.json").write_text(json.dumps(receipt,indent=2));receipts.append(receipt)
    assert not errors,errors;browser.close()
 (a.evidence/"connected-browser-receipt.json").write_text(json.dumps({"results":receipts,"page_errors":errors,"engineering_qualification":False},indent=2))
finally:server.shutdown()
