"""Actual static solver, projected labels and source identity in desktop Chromium."""
import argparse, json, os, math, functools, http.server, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[];receipt={"models":[]}
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q("json").input_value())
  canvas=q("canvas");labels=canvas.locator("[data-ur-label-member]");layer=canvas.locator('[data-layer="result-overlay"]')
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  for i,path in enumerate(sorted((a.site/"data/examples").glob("T[123]*.json"))):
   q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
   before=model();q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as dl:q("download-result").click()
   dest=a.evidence/(path.stem+"-analysis.json");dl.value.save_as(dest);envelope=json.loads(dest.read_text());r=envelope["result"]
   q("canvas-result-overlay").select_option("utilization_heat");expect(layer).to_have_attribute("data-overlay-mode","utilization_heat")
   expect(layer).to_have_attribute("data-result-identity",envelope["input_sha256"]);expect(q("heat-legend")).to_be_visible()
   expect(q("results-explorer").get_by_label("Result overlay",exact=True)).to_have_value("utilization_heat")
   q("canvas-ur-labels").select_option("all");expect(labels.first).to_be_visible(timeout=20000)
   def label_values():
    rows=labels.evaluate_all("(nodes)=>nodes.map(n=>({id:n.getAttribute('data-ur-label-member'),value:n.getAttribute('data-ur-value'),status:n.getAttribute('data-ur-status'),label:n.querySelector('text').textContent,rect:Array.from(n.querySelector('rect').attributes).filter(a=>['x','y','width','height'].includes(a.name)).reduce((o,a)=>(o[a.name]=Number(a.value),o),{})}))")
    assert rows and len({v['id'] for v in rows})==len(rows)
    for v in rows:
     check=r["steel_design"]["members"].get(v["id"]);assert v["id"] in {m["id"] for m in before["members"]}
     expected_status=check.get("Status") if check else ("NOT_EVALUATED" if r["steel_design"]["status"]=="NOT_EVALUATED" else "NOT_REPORTED")
     assert v["status"]==expected_status,(v,expected_status)
     n=check.get("Gov. UR") if check else None
     if check and check.get("Status") in ("PASS","REVIEW","FAIL") and isinstance(n,(float,int)) and math.isfinite(n) and n>=0 and not check.get("resistance_limit"):
      assert math.isclose(float(v["value"]),n,abs_tol=1e-12,rel_tol=1e-12),(v,n)
     else:assert v["value"]=="",v
     if check and (check.get("Status")=="FAIL" and (n is None or n<=1) or check.get("resistance_limit")):assert v["label"].startswith("FAIL")
    for j,v in enumerate(rows):
     ar=v["rect"]
     for x in rows[:j]:
      br=x["rect"];assert ar["x"]>=br["x"]+br["width"] or br["x"]>=ar["x"]+ar["width"] or ar["y"]>=br["y"]+br["height"] or br["y"]>=ar["y"]+ar["height"]
    return rows
   initial=label_values()
   first=initial[0]["id"];labels.first.click();expect(q("selection")).to_contain_text(first)
   page.screenshot(path=str(a.evidence/(path.stem+"-heat-iso.png")))
   # Actual per-case checks are preserved through the same already evaluated
   # member loop. Verify every displayed selected case, not force envelopes.
   scoped_checks=[]
   member_map=r["steel_design"]["members"]
   case_names=list(r["combination_factors"]["ULS"])
   legend=q("heat-legend")
   if case_names and any(v.get("case_checks") for v in member_map.values()):
    for name in case_names:
     legend.get_by_label("Heat map case",exact=True).select_option(name)
     expect(labels.first).to_be_visible(timeout=10000)
     for v in labels.evaluate_all("(ns)=>ns.map(n=>({id:n.getAttribute('data-ur-label-member'),value:n.getAttribute('data-ur-value'),status:n.getAttribute('data-ur-status')}))"):
      c=member_map.get(v["id"],{}).get("case_checks",{}).get(name,{})
      u=c.get("Gov. UR")
      if c.get("Status") in ("PASS","REVIEW","FAIL") and isinstance(u,(int,float)) and math.isfinite(u) and u>=0 and not c.get("resistance_limit"):
       assert math.isclose(float(v["value"]),u,rel_tol=1e-12,abs_tol=1e-12),(name,v,c)
      else:assert v["value"]=="",(name,v,c)
      scoped_checks.append(v)
    legend.get_by_label("Heat map case",exact=True).select_option("")
    assert legend.get_by_label("Heat map measure",exact=True).locator('option[value="shear"]').count()==1
    legend.get_by_label("Heat map measure",exact=True).select_option("shear")
    expect(labels.first).to_be_visible(timeout=10000)
    for v in labels.evaluate_all("(ns)=>ns.map(n=>({id:n.getAttribute('data-ur-label-member'),value:n.getAttribute('data-ur-value')}))"):
     vals=[c["Shear UR"] for c in member_map.get(v["id"],{}).get("case_checks",{}).values() if isinstance(c.get("Shear UR"),(int,float)) and c["Shear UR"]>=0]
     if vals:assert math.isclose(float(v["value"]),max(vals),rel_tol=1e-12,abs_tol=1e-12)
     else:assert v["value"]==""
     scoped_checks.append(v)
    page.screenshot(path=str(a.evidence/(path.stem+"-shear-heat.png")))
    legend.get_by_label("Heat map filter",exact=True).select_option("fail");legend.get_by_label("Heat map filter",exact=True).select_option("all")
    legend.get_by_label("Heat map measure",exact=True).select_option("governing")
   q("view").select_option("front");expect(labels.first).to_be_visible(timeout=10000);front=label_values()
   q("view").select_option("iso");q("plus").click();expect(labels.first).to_be_visible(timeout=10000);zoomed=label_values()
   q("fit").click();q("canvas-ur-labels").select_option("off");expect(labels).to_have_count(0)
   q("canvas-ur-labels").select_option("priority");expect(labels.first).to_be_visible()
   q("canvas-result-overlay").select_option("utilization");expect(layer).to_have_attribute("data-overlay-mode","utilization")
   expect(layer.locator('[data-result-kind="pass"]')).to_have_count(1);expect(labels).to_have_count(0)
   q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all");expect(labels.first).to_be_visible()
   # Reopening an identical geometry still invalidates prior analysis; every
   # label and color is removed before another solver run.
   q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded");expect(labels).to_have_count(0);expect(layer).to_have_count(0)
   expect(q("canvas-result-overlay")).to_be_disabled()
   assert model()==before;assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
   receipt["models"].append({"file":path.name,"initial_labels":initial,"scoped_labels":scoped_checks,"front_labels":front,"zoomed_labels":zoomed,"equilibrium":r["equilibrium_by_combo"],"current_result_sha256":envelope["input_sha256"],"stale_cleared":True})
   (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2))
  assert len(receipt["models"])==3 and not errors,errors
  receipt["page_errors"]=errors;(a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2))
  b.close()
finally:server.shutdown()
