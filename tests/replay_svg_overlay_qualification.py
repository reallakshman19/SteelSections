"""OV08: actual connected rack offline overlays, exact snapshot export, bounded view timings."""
import argparse,functools,hashlib,http.server,json,math,os,struct,threading,time,xml.etree.ElementTree as ET
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from ws06_connected_environmental import generate,verify
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--frames",type=int,nargs="+",default=[17,50,167]);p.add_argument("--baseline",type=Path);a=p.parse_args();a.evidence=a.evidence.resolve();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
NS="{http://www.w3.org/2000/svg}";results=[]
def p95(a):return sorted(a)[math.ceil(len(a)*.95)-1]
def assertclose(a,b):
 if isinstance(a,(int,float)) and not isinstance(a,bool) and isinstance(b,(int,float)) and not isinstance(b,bool):assert math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8),(a,b)
 elif isinstance(a,dict):assert a.keys()==b.keys();[assertclose(v,b[k]) for k,v in a.items()]
 elif isinstance(a,list):assert len(a)==len(b);[assertclose(x,y) for x,y in zip(a,b)]
 else:assert a==b,(a,b)
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH",pw.chromium.executable_path),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  for frames in a.frames:
   dest=a.evidence/f"{frames*6}";model,generation=generate(frames,dest);ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
   q=lambda k:page.locator(f'[data-wb="{k}"]');svg=q("canvas").locator("svg");layer=lambda field:svg.locator(f'[data-overlay-field="{field}"]');raw=lambda:json.loads(q("json").input_value())
   def settings(opened):
    d=q("overlay-settings")
    if d.evaluate("(e)=>e.open")!=opened:d.locator("summary").click()
    expect(d).to_have_js_property("open",opened)
   def pick(kind,id):
    q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
   def download(button,name):
    with page.expect_download(timeout=180000) as d:q(button).click()
    path=dest/name;d.value.save_as(path);return path
   ctx.set_offline(True);q("file").set_input_files(dest/"environmental-model.json");expect(q("status")).to_contain_text("Draft model loaded",timeout=180000);original=raw();t=time.monotonic();q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=420000);solve_seconds=time.monotonic()-t
   path=download("download-result","actual-result.json");payload=json.loads(path.read_text());r=payload["result"];result_sha=hashlib.sha256(path.read_bytes()).hexdigest();independent=verify(model,payload)
   # Same exact input and actual signed engineering arrays as baseline, where supplied.
   baseline_match=None
   if a.baseline:
    old=json.loads((a.baseline/str(frames*6)/"actual-result.json").read_text());assert old["input_sha256"]==payload["input_sha256"]
    for k in ["members","reactions","node_displacements_all","steel_design","component_design"]:
     assertclose(old["result"][k],r[k])
    baseline_match=True
   preview=page.get_by_role("button",name="Load complete verified review details",exact=True);had_preview=preview.is_visible()
   if had_preview:
    t=time.monotonic();preview.click();expect(preview).to_have_count(0,timeout=120000);full_seconds=time.monotonic()-t
   else:full_seconds=0
   # Check bounded, searchable physical results against the complete actual
   # downloaded named-case records, not a generated fixture table.
   span_scope=r.get("physical_span_serviceability",{});span_rows=[(sp["span_id"],c,v["status"]) for sp in span_scope.get("spans",[]) for c,v in (sp.get("cases") or {"—":{"status":sp["status"]}}).items()]
   if span_rows:
    region=page.get_by_role("region",name="Physical-span serviceability table, scroll for all columns"); count=q("results-explorer").locator("[data-span-page-count]")
    expect(count).to_contain_text(f"/ {len(span_rows)} total")
    assert region.locator("tbody tr").count()<=50
    if len(span_rows)>50:
     first=region.locator("tbody tr").all_text_contents();page.get_by_role("button",name="Next 50",exact=True).click();assert region.locator("tbody tr").count()<=50 and region.locator("tbody tr").all_text_contents()!=first
     page.get_by_role("button",name="Previous 50",exact=True).click();assert region.locator("tbody tr").all_text_contents()==first
    target=span_rows[-1];search=page.get_by_role("searchbox",name="Search physical-span results",exact=True);search.fill(target[0]);actual=region.locator("tbody tr").evaluate_all("rows=>rows.map(r=>[r.cells[0].textContent,r.cells[1].textContent,r.cells[7].textContent])");assert list(target) in actual,(target,actual)
    search.fill("");expect(count).to_contain_text(f"/ {len(span_rows)} total")
    assert raw()==original
    (dest/"span-pagination.json").write_text(json.dumps({"source_rows":len(span_rows),"mounted_rows":region.locator("tbody tr").count(),"searched_source_row":target,"model_unchanged":True},indent=2))
   q("overlay-toggle").click();opts=q("overlay-mode").locator("option").evaluate_all("e=>e.map(x=>x.value)");inspector=q("results-explorer").get_by_label("Result overlay",exact=True).locator("option").evaluate_all("e=>e.map(x=>x.value)")
   assert opts==inspector and {"ur","station","displacement","reaction-values"}.issubset(opts),(opts,inspector)
   q("overlay-preset").select_option("strength-ur");settings(True);q("overlay-scope").select_option("visible");settings(False)
   times=page.evaluate("""async ()=>{const sel=document.querySelector('[data-wb=view]'),svg=document.querySelector('[data-wb=canvas] svg'),times=[];for(let i=0;i<24;i++){const t=performance.now();sel.value=['iso','front','rear_iso','left'][i%4];sel.dispatchEvent(new Event('change',{bubbles:true}));await new Promise(r=>requestAnimationFrame(r));times.push({interaction:performance.now()-t,render:Number(svg.dataset.renderMs),coincidentPaintOmitted:Number(svg.dataset.coincidentPaintOmitted||0)});}return times;}""")
   ip95=p95([x["interaction"] for x in times]);rp95=p95([x["render"] for x in times])
   # Record the full distribution even when the acceptance gate fails. Do not
   # change / retry individual samples or hide a real compositor delay.
   (dest/"view-timing-raw.json").write_text(json.dumps({"frames":frames,"interaction_p95_ms":ip95,"render_p95_ms":rp95,"24_view_timings":times},indent=2))
   print(json.dumps({"frames":frames,"interaction_p95_ms":ip95,"render_p95_ms":rp95,"24_view_timings":times}),flush=True)
   if ip95>250 or rp95>200:
    # Diagnostic only, performed after the real gate has already failed.
    # Separate the synchronous handler from frame/paint wait, and isolate
    # SVG vs inspector vs overlays without changing model/results or gate.
    treatment=page.evaluate("""async ()=>{const sel=document.querySelector('[data-wb=view]'),svg=document.querySelector('[data-wb=canvas] svg'),results=[];
      const trial=async(label,selector)=>{let targets=selector?[...document.querySelectorAll(selector)]:[],old=targets.map(e=>e.style.display);
       for(const e of targets)e.style.display='none';
       await new Promise(r=>requestAnimationFrame(r));const rows=[];
       for(let i=0;i<6;i++){const view=['iso','front'][i%2],t=performance.now();sel.value=view;sel.dispatchEvent(new Event('change',{bubbles:true}));const sync=performance.now()-t;await new Promise(r=>requestAnimationFrame(r));rows.push({view,sync_ms:sync,interaction_ms:performance.now()-t,draw_ms:Number(svg.dataset.renderMs)});}
       targets.forEach((e,i)=>e.style.display=old[i]);await new Promise(r=>requestAnimationFrame(r));results.push({label,rows});};
      await trial('unchanged',null);
      await trial('hide_svg','[data-wb=canvas] svg');
      await trial('hide_results_dom','[data-wb=results-explorer]');
      await trial('hide_inspector',' .wb-hud');
      await trial('hide_result_lines','[data-wb=canvas] [data-layer=result-overlay]');
      await trial('hide_heat_label_overlay','[data-wb=canvas] [data-layer=utilization-labels],[data-wb=canvas] [data-layer=utilization-label-count]');
      return results;}""")
    (dest/"front-view-isolation.json").write_text(json.dumps(treatment,indent=2))
    print(json.dumps({"front_view_isolation":treatment}),flush=True)
    assert raw()==original
   assert ip95<=250 and rp95<=200,(frames,ip95,rp95)
   assert 0<layer("result_ur").count()<=24
   # Select a visible actual reported numeric result, then keyboard activate exact source.
   q("view").select_option("iso");checks=r["steel_design"]["members"]
   ids=layer("result_ur").evaluate_all("e=>e.map(x=>x.dataset.overlayEntity)")
   chosen=next(x for x in ids if isinstance(checks[x].get("Gov. UR"),(int,float)))
   label=svg.locator(f'[data-overlay-field="result_ur"][data-overlay-entity="{chosen}"]')
   label.focus();label.press("Enter");source=q("ur-source");expect(source).to_have_attribute("data-ur-member",chosen);assert float(source.get_attribute("data-ur-value"))==checks[chosen]["Gov. UR"];expect(source).to_have_attribute("data-ur-case",checks[chosen]["Gov. Combo"])
   page.screenshot(path=str(dest/"light_ur.png"));settings(True)
   light=download("annotation-svg","annotated_light.svg");root=ET.parse(light).getroot();meta=json.loads(root.find(NS+"metadata").text)
   assert meta["state"]=="CURRENT SOLVED RESULT" and meta["input_sha256"]==payload["input_sha256"] and meta["result_sha256"]==result_sha and meta["mode"]=="ur" and meta["labels"]["density"]==24
   assert "per member" in meta["case_label"] and 0<len(meta["visible_sources"])<=24 and any(row["entity"]==chosen and checks[chosen]["Gov. Combo"] in row["exact_label"] for row in meta["visible_sources"])
   assert root.find(NS+"svg") is not None and any(x.get("d") for x in root.iter(NS+"path") if x.get("data-result-kind"))
   assert any(x.get("style") and "stroke:" in x.get("style") for x in root.iter(NS+"rect"))
   q("canvas-theme").select_option("dark");expect(svg).to_have_attribute("data-wb-canvas-theme","dark");assert svg.evaluate("(e)=>getComputedStyle(e).backgroundColor")=="rgb(24, 43, 62)"
   dark=download("annotation-svg","annotated_dark.svg");dark_root=ET.parse(dark).getroot();dark_meta=json.loads(dark_root.find(NS+"metadata").text);assert dark_meta["theme"]=="dark" and dark_meta["result_sha256"]==result_sha
   png=download("annotation-png","annotated_dark.png");data=png.read_bytes();assert data[:8]==b"\x89PNG\r\n\x1a\n";width,height=struct.unpack(">II",data[16:24]);assert width==int(float(dark_root.attrib["width"])*2) and height==math.ceil(float(dark_root.attrib["height"])*2)
   settings(False);page.screenshot(path=str(dest/"dark_ur.png"))
   # Named SLS exact point markers must agree with the shared slice.
   q("overlay-mode").select_option("displacement");q("signed-metric").select_option("DY");q("slice-axis").select_option("Y")
   opts_y=q("slice-station").locator("option").evaluate_all("e=>e.map(x=>x.value)");yy=next(v for v in opts_y if v and float(v)==3);q("slice-station").select_option(yy)
   ports={p["id"]:p["xyz_m"] for p in model["joint_ports"]}
   # setSlice schedules the next animation frame; wait for the actual visible
   # labels to settle, not a fixed sleep or the previous frame's DOM. A wrong
   # or empty slice after settlement still fails the same exact source gate.
   allowed=[id for id,xyz in ports.items() if abs(xyz[1]-3)<=.05]
   page.wait_for_function("""ids=>{const s=new Set(ids),ls=[...document.querySelectorAll('[data-wb=canvas] [data-overlay-field=result_signed]')];return ls.length>0&&ls.every(e=>s.has(e.dataset.overlayEntity));}""",arg=allowed,timeout=10000)
   nodes=layer("result_signed").evaluate_all("e=>e.map(x=>x.dataset.overlayEntity)");assert nodes and all(abs(ports[id][1]-3)<=.05 for id in nodes)
   q("slice-axis").select_option("all");q("canvas").locator("svg").focus();page.keyboard.press("Escape");assert raw()==original
   # Draft never retains result labels, or claims solved result in annotations.
   q("json").evaluate("(e)=>{e.value+=' ';e.dispatchEvent(new Event('input',{bubbles:true}));}");expect(layer("result_signed")).to_have_count(0);expect(q("overlay-mode")).to_have_value("off");settings(True)
   draft=download("annotation-svg","draft.svg");draft_meta=json.loads(ET.parse(draft).getroot().find(NS+"metadata").text);assert draft_meta["state"]=="DRAFT / VIEW ONLY" and draft_meta["mode"]=="off" and draft_meta["result_sha256"] is None
   assert raw()==original and not errors,errors
   receipt={"nodes":frames*6,"members":len(model["members"]),"solve_seconds":solve_seconds,"full_result_bytes":path.stat().st_size,"streamed_preview":had_preview,"full_review_seconds":full_seconds,"toolbar_matches_inspector":True,"render_p95_ms":rp95,"interaction_p95_ms":ip95,"24_view_timings":times,"label_limit":24,"exact_ur_member":chosen,"exact_ur":checks[chosen]["Gov. UR"],"input_sha256":payload["input_sha256"],"result_sha256":result_sha,"independent_equilibrium_checks":len(independent["checks"]),"baseline_engineering_match":baseline_match,"dark_png_pixels":[width,height],"slice_nodes":len(nodes),"view_nonmutation":True,"stale_draft_removed":True,"offline":True,"page_errors":errors}
   (dest/"receipt.json").write_text(json.dumps(receipt,indent=2));results.append(receipt);print(json.dumps(receipt),flush=True);ctx.close()
  b.close()
 (a.evidence/"receipt.json").write_text(json.dumps({"results":results,"engineering_qualification":False},indent=2))
finally:s.shutdown()
