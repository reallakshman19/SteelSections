"""Actual 100/1000 solved independent cantilevers, and 5000 model-only viewport."""
import argparse,functools,http.server,json,math,os,platform,re,statistics,threading,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from ir03_reporting_fixture import rack
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(exist_ok=True,parents=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start()
receipt={"machine":platform.platform(),"cpu_count":os.cpu_count(),"cases":[],"method":"Synthetic independent cantilevers, actual WASM solved 100/1000; 5000 geometry only. Same candidate model-only/heat timings. JS draw time excludes composition, five pan/zoom/rotate each."}
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);errors=[]
  for n in [100,1000,5000]:
   page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
   page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
   q=lambda k:page.locator(f'[data-wb="{k}"]');canvas=q("canvas");svg=canvas.locator("svg").first
   page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
   path=a.evidence/f"scale-{n}-model.json";path.write_text(json.dumps(rack(n)));q("file").set_input_files(path)
   expect(q("status")).to_contain_text("Draft model loaded");expect(svg).to_have_attribute("data-last-frame-ms",re.compile(r"[0-9.]+"))
   record={"members":n,"actual_solver_run":n!=5000,"modes":[]}
   if n!=5000:
    t=time.monotonic();q("solve").click();expect(q("download-result")).to_be_visible(timeout=300000);record["solve_seconds"]=time.monotonic()-t
    btn=q("results-explorer").get_by_role("button",name="Load complete verified review details")
    if btn.count():btn.click()
    expect(q("canvas-result-overlay")).to_be_enabled(timeout=120000)
    with page.expect_download(timeout=120000) as dl:q("download-result").click()
    dest=a.evidence/f"scale-{n}-analysis.json";dl.value.save_as(dest);envelope=json.loads(dest.read_text());r=envelope["result"]
    assert len(r["steel_design"]["members"])==n and all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
    assert abs(sum(v["SLS_combos"]["S"]["Fy_kn"] for v in r["reactions"].values())-(n+999))<1e-6
    assert r["steel_design"]["members"][f"M-{n-1:04d}"]["Status"]=="FAIL"
    record.update(result_identity=envelope["input_sha256"],signed_reaction_Ry_kn=n+999)
   for mode in ["off","utilization_heat"] if n!=5000 else ["off"]:
    if n!=5000:q("canvas-result-overlay").select_option(mode)
    q("fit").click();page.wait_for_timeout(150);samples=[]
    for i in range(5):
     for movement in ["pan","zoom","rotate"]:
      box=svg.bounding_box();x=box["x"]+box["width"]*.5;y=box["y"]+box["height"]*.5;t=time.monotonic()
      if movement=="pan":
       page.mouse.move(x,y);page.mouse.down(button="middle");page.mouse.move(x+12,y+5,steps=3);page.mouse.up(button="middle")
      elif movement=="zoom":q("plus" if i%2==0 else "minus").click()
      else:q("view").select_option("front" if i%2==0 else "iso")
      page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
      warm=float(svg.get_attribute("data-last-frame-ms"));elapsed=(time.monotonic()-t)*1000
      page.wait_for_timeout(120);settled=float(svg.get_attribute("data-last-frame-ms"))
      num=canvas.locator("[data-ur-label-member]").count();assert num<=150
      samples.append({"movement":movement,"warm_frame_ms":warm,"settled_draw_ms":settled,"automation_ms":elapsed,"labels":num,"svg_descendants":svg.locator("*").count()})
    vals=[v["warm_frame_ms"] for v in samples];p95=sorted(vals)[math.ceil(len(vals)*.95)-1]
    record["modes"].append({"mode":mode,"samples":samples,"median_frame_ms":statistics.median(vals),"p95_frame_ms":p95,"max_svg_descendants":max(v["svg_descendants"] for v in samples),"max_labels":max(v["labels"] for v in samples),"target_ms":16.7 if n==100 else 33 if n==1000 else None})
    if mode=="utilization_heat":
     q("fit").click();q("canvas-ur-labels").select_option("all")
     legend=q("heat-legend");legend.get_by_label("Heat map filter",exact=True).select_option("fail")
     failure=canvas.locator(f'[data-ur-label-member="M-{n-1:04d}"]');expect(failure).to_be_visible(timeout=20000)
     assert canvas.locator("[data-ur-label-member]").count()==1 and failure.get_attribute("data-ur-status")=="FAIL"
     expect(canvas.locator('[data-layer="result-overlay"]')).to_have_attribute("data-result-identity",record["result_identity"])
     legend.get_by_label("Heat map filter",exact=True).select_option("high");field=legend.get_by_label("Heat map utilization threshold",exact=True);field.fill("1.25");field.press("Tab");expect(failure).to_be_visible()
    page.screenshot(path=str(a.evidence/f"scale-{n}-{mode}.png"))
   receipt["cases"].append(record);(a.evidence/"performance-receipt.json").write_text(json.dumps(receipt,indent=2));page.close()
  assert not errors,errors;receipt["page_errors"]=errors;(a.evidence/"performance-receipt.json").write_text(json.dumps(receipt,indent=2));b.close()
finally:server.shutdown()
