"""OV06 actual solver source markers, named/explicit sampled envelopes, SLS DOFs and reactions."""
import argparse, functools, http.server, json, math, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q=lambda k:page.locator(f'[data-wb="{k}"]');raw=lambda:json.loads(q("json").input_value());layer=lambda:q("canvas").locator('[data-layer="interactive-input-labels"]');label=lambda:layer().locator('[data-overlay-field="result_signed"]')
  q("example").select_option("T1_2Tier_Rack_BS5950");page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
  page.context.set_offline(True);initial=raw();member=initial["members"][0];support=initial["supports"][0];port=support["port_id"]
  def pick(kind,id):
   q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
  def select_combo(group,name):q("overlay-combo").select_option(json.dumps([group,name],separators=(",",":")))
  def settings(opened):
   details=q("overlay-settings")
   if details.evaluate("(e)=>e.open")!=opened:details.locator("summary").click()
   expect(details).to_have_js_property("open",opened)
  q("overlay-toggle").click();q("overlay-preset").select_option("actions");expect(q("overlay-mode")).to_have_value("off");expect(label()).to_have_count(0)
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as d:q("download-result").click()
  d.value.save_as(a.evidence/"actual-result.json")
  result=json.loads((a.evidence/"actual-result.json").read_text())["result"]
  assert raw()==initial
  q("overlay-preset").select_option("actions");expect(q("overlay-mode")).to_have_value("station")
  expect(q("results-explorer").get_by_label("Result overlay",exact=True)).to_have_value("station")
  select_combo("ULS","U1");pick("members",member["id"]);q("signed-metric").select_option("Fy_kn")
  samples=result["members"][member["id"]]["combo_forces"]["U1"]["signed_station_actions"]
  expect(label()).to_have_count(len(samples))
  first=layer().locator('[data-overlay-field="result_signed"][data-signed-index="0"]')
  first.click();source=q("signed-source");expect(source).to_be_visible();expect(source).to_have_attribute("data-signed-case","U1");expect(source).to_have_attribute("data-signed-station",str(samples[0]["x_m"]))
  assert float(source.get_attribute("data-signed-value"))==samples[0]["local"]["Fy_kn"];assert source.evaluate("(e)=>e===document.activeElement && e.classList.contains('wb-linked-input')")
  assert "wb-svg-label-active" in first.get_attribute("class")
  for component in ["N_compression_kn","Fz_kn","Mx_torsion_knm","My_knm","Mz_knm"]:
   q("signed-metric").select_option(component);first.click();expect(source).to_have_attribute("data-signed-metric",component);assert float(source.get_attribute("data-signed-value"))==samples[0]["local"][component]
  q("signed-metric").select_option("Fy_kn");page.screenshot(path=str(a.evidence/"named-stations.png"))
  q("overlay-mode").select_option("station-envelope");expect(q("results-explorer").get_by_label("Result overlay",exact=True)).to_have_value("station-envelope")
  checks=result["members"][member["id"]]["combo_forces"]
  expected=[(c,row["x_m"],row["local"]["Fy_kn"]) for c in ("U1","U2") for row in checks[c]["signed_station_actions"]]
  lo=min(expected,key=lambda x:x[2]);hi=max(expected,key=lambda x:x[2]);expect(label()).to_have_count(2)
  for case,x,v in [lo,hi]:
   chosen=layer().locator(f'[data-overlay-field="result_signed"][data-overlay-case="{case}"]');chosen.click();assert float(source.get_attribute("data-signed-value"))==v and float(source.get_attribute("data-signed-station"))==x
   expect(source).to_contain_text("not a concurrent vector")
  q("signed-envelope").select_option("absolute");expect(label()).to_have_count(1);label().click();assert float(source.get_attribute("data-signed-value"))==max(expected,key=lambda x:abs(x[2]))[2]
  q("signed-case-details").locator("summary").click();expect(q("signed-case-list").locator('[data-signed-case="U1"]')).to_be_visible();q("signed-case-list").locator('[data-signed-case="U1"]').uncheck();q("signed-case-details").locator("summary").click();label().click();expect(source).to_have_attribute("data-signed-case","U2")
  page.screenshot(path=str(a.evidence/"envelope.png"))
  q("overlay-preset").select_option("service-values");expect(q("overlay-mode")).to_have_value("displacement");select_combo("SLS","S1")
  pick("joint_ports",port);q("signed-metric").select_option("D");expect(label()).to_have_count(1);label().click();assert float(source.get_attribute("data-signed-value"))==0
  nonzero=next(n for n,vals in result["node_displacements_all"]["S1"].items() if any(abs(v)>1e-12 for v in vals) and any(p["id"]==n for p in initial["joint_ports"]))
  pick("joint_ports",nonzero);vals=result["node_displacements_all"]["S1"][nonzero]
  expected_disp=[("DX",vals[0]*1000),("DY",vals[1]*1000),("DZ",vals[2]*1000),("D",math.hypot(*vals[:3])*1000),("RX",vals[3]*1000),("RY",vals[4]*1000),("RZ",vals[5]*1000),("R",math.hypot(*vals[3:])*1000)]
  for metric,v in expected_disp:
   q("signed-metric").select_option(metric);label().click();assert math.isclose(float(source.get_attribute("data-signed-value")),v,rel_tol=1e-12,abs_tol=1e-12)
  page.screenshot(path=str(a.evidence/"nodal-rotation.png"))
  q("overlay-preset").select_option("support-values");expect(q("overlay-mode")).to_have_value("reaction-values");select_combo("ULS","U1");pick("supports",support["id"])
  reaction=result["reactions"][port]["ULS_combos"]["U1"]
  for metric,key in zip(("FX","FY","FZ","MX","MY","MZ"),("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")):
   q("signed-metric").select_option(metric);q("signed-direction").select_option("structure");expect(label()).to_have_count(1);label().click();assert float(source.get_attribute("data-signed-value"))==reaction[key]
   q("signed-direction").select_option("support");expect(label()).to_have_count(1);label().click();assert float(source.get_attribute("data-signed-value"))==-reaction[key]
  q("signed-metric").select_option("FY");label().click();expect(source).to_contain_text("Port-level global");expect(source).to_contain_text(support["id"])
  settings(True);q("signed-scale").select_option("fixed");q("signed-max").fill("2");q("signed-max").press("Tab");q("signed-absolute").check()
  expect(q("overlay-legend")).to_contain_text("fixed 0…2 kN");settings(False)
  label().click();assert float(source.get_attribute("data-signed-value"))==-reaction["Fy_kn"]
  assert raw()==initial;page.screenshot(path=str(a.evidence/"support-actions.png"))
  q("overlay-preset").select_option("actions");select_combo("ULS","U1");pick("members",member["id"]);label().first.click()
  source.get_by_role("button",name="Open member inputs").click();q("edit-rot").fill("15");q("apply-edit").click()
  expect(q("overlay-mode")).to_have_value("off");expect(label()).to_have_count(0);expect(source).to_be_hidden();expect(q("canvas").locator('[data-layer="result-overlay"]')).to_have_count(0)
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"station_member":member["id"],"U1_Vy_kN":samples[0]["local"]["Fy_kn"],"station_count":len(samples),"all_six_station_components":True,"envelope_min":lo,"envelope_max":hi,"explicit_case_subset":True,"SLS_zero_node":port,"SLS_all_six_dofs_and_resultants":True,"support_port":port,"support_FY_kN":-reaction["Fy_kn"],"all_six_signs_reversed":True,"fixed_absolute_labels_signed":True,"exact_source_reverse_highlight":True,"view_nonmutation":True,"stale_removed":True,"offline":True,"page_errors":errors},indent=2))
  print("OV06 signed result overlays browser PASS");b.close()
finally:s.shutdown()
