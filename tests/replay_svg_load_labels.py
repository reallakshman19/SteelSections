"""OV03 exact case/component/station linkage, no automatic model edits."""
import argparse, copy, functools, http.server, json, math, os, subprocess, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
fixture=lambda name:json.loads(subprocess.check_output(["node",str(Path(__file__).parent/"fixtures"/name)],text=True))[0]["model"]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q=lambda k:page.locator(f'[data-wb="{k}"]')
  raw=lambda:json.loads(q("json").input_value())
  q("example").select_option("T1_2Tier_Rack_BS5950");page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
  initial=raw();load=initial["interface_loads"][0];duplicate=copy.deepcopy(load);duplicate["id"]="OV03_OVERLAP";duplicate["actions_by_case"]["L"]["FY"]=-99;load["actions_by_case"]["D"]["MX"]=0;initial["interface_loads"].append(duplicate)
  def upload(m):
   q("file").set_input_files({"name":"ov03-model.json","mimeType":"application/json","buffer":json.dumps(m).encode()})
   page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).interface_loads.some(s=>s.id===id)",arg=m["interface_loads"][-1]["id"])
  upload(initial);page.context.set_offline(True);initial=raw();q("input-labels").check()
  def pick(id):
   q("entity-kind").select_option("interface_loads");q("entity-id").fill(id);q("find-entity").click()
   page.wait_for_function("(id)=>document.querySelector('[data-wb=canvas] [data-overlay-entity]')?.getAttribute('data-overlay-entity')===id",arg=id)
  def label(f,case="",component=""):
   return q("canvas").locator(f'[data-overlay-field="{f}"][data-overlay-case="{case}"][data-overlay-component="{component}"]')
  def click(f,control,case="",component=""):
   label(f,case,component).click();assert q(control).evaluate("(e)=>document.activeElement===e && e.classList.contains('wb-linked-input')"),(f,control)
  def action(case,comp):return "overlay-action-"+''.join(f'{ord(c):04x}' for c in case)+"-"+comp
  pick(load["id"]);click("station_ratio","overlay-load-station");assert float(q("overlay-load-station").input_value())==.5
  click("signed_action",action("D","FY"),"D","FY");assert float(q(action("D","FY")).input_value())==-22
  click("signed_action",action("L","FY"),"L","FY");assert float(q(action("L","FY")).input_value())==-14
  click("signed_action",action("D","MX"),"D","MX");assert float(q(action("D","MX")).input_value())==0
  assert label("signed_action","D","FZ").count()==0
  q(action("L","FY")).focus();assert "wb-svg-label-active" in label("signed_action","L","FY").get_attribute("class")
  q(action("L","FY")).fill("-17.25");assert "draft" in label("signed_action","L","FY").get_attribute("aria-label");assert raw()==initial
  q(action("L","FY")).press("Escape");assert float(q(action("L","FY")).input_value())==-14
  q(action("L","FY")).fill("-17.25");q("inspector").get_by_role("button",name="Apply entity edits").click()
  page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).interface_loads.find(l=>l.id===id).actions_by_case.L.FY===-17.25",arg=load["id"])
  changed=raw();expected=copy.deepcopy(initial);next(l for l in expected["interface_loads"] if l["id"]==load["id"])["actions_by_case"]["L"]["FY"]=-17.25
  assert changed["interface_loads"]==expected["interface_loads"]
  q("undo").click();page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).interface_loads.find(l=>l.id===id).actions_by_case.L.FY===-14",arg=load["id"])
  assert raw()["interface_loads"]==initial["interface_loads"]
  pick(duplicate["id"]);click("signed_action",action("L","FY"),"L","FY");assert float(q(action("L","FY")).input_value())==-99
  page.screenshot(path=str(a.evidence/"signed-case.png"))
  wind=fixture("wind_ws02_fixtures.mjs");upload(wind);w=wind["interface_loads"][0];pick(w["id"]);click("source_pressure","overlay-load-pressure")
  assert float(q("overlay-load-pressure").input_value())==1.25 and q("overlay-load-pressure").get_attribute("readonly") is not None
  click("line_force_X","overlay-load-line-X");assert math.isclose(float(q("overlay-load-line-X").input_value()),wind["metadata"]["environmental_wind_receipts"][0]["members"][0]["total_force_kN"][0]/3)
  case=next(iter(w["actions_by_case"]));click("signed_action",action(case,"FX"),case,"FX");assert q(action(case,"FX")).get_attribute("readonly") is not None
  assert q("inspector").get_by_role("button",name="Apply entity edits").count()==0;page.screenshot(path=str(a.evidence/"wind-source.png"))
  seismic=fixture("seismic_ws03_fixtures.mjs");upload(seismic);sl=seismic["interface_loads"][0];pick(sl["id"]);click("source_acceleration","overlay-load-acceleration")
  assert math.isclose(float(q("overlay-load-acceleration").input_value()),seismic["metadata"]["environmental_seismic_receipts"][0]["inputs"]["acceleration_m_s2"])
  assert q("overlay-load-acceleration").get_attribute("readonly") is not None;page.screenshot(path=str(a.evidence/"seismic-source.png"))
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"load":load["id"],"overlapping_load":duplicate["id"],"exact_case_component_station":True,"signed_and_zero_vs_absent":True,"preview_escape_apply_undo":True,"other_cases_unchanged":True,"read_only_wind_source_pressure_and_equivalent_intensity":True,"read_only_seismic_source_acceleration":True,"offline":True,"page_errors":errors},indent=2))
  print("OV03 load labels browser PASS")
  b.close()
finally:s.shutdown()
