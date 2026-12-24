"""OV02 authoritative model labels, exact inputs and explicit support spring edits."""
import argparse, functools, http.server, json, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q=lambda k:page.locator(f'[data-wb="{k}"]')
  q("example").select_option("T1_2Tier_Rack_BS5950");page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
  initial=json.loads(q("json").input_value());sup=initial["supports"][0];sup["restraint_6dof"][1]=False;sup["spring_stiffness_6dof"]={"UY":2400};sup["spring_directions"]={"UY":"-"}
  q("file").set_input_files({"name":"ov02-model.json","mimeType":"application/json","buffer":json.dumps(initial).encode()});page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).supports.find(s=>s.id===id)?.spring_stiffness_6dof?.UY===2400",arg=sup["id"])
  page.context.set_offline(True);initial=json.loads(q("json").input_value())
  m=initial["members"][0];port=next(p for p in initial["joint_ports"] if p["id"]==sup["port_id"])
  q("input-labels").check()
  def pick(kind,id):
   q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
   page.wait_for_function("(id)=>document.querySelector('[data-wb=canvas] [data-overlay-entity]')?.getAttribute('data-overlay-entity')===id",arg=id)
  def label(f):return q("canvas").locator(f'[data-overlay-field="{f}"]')
  def click(f,control):
   label(f).click();assert q(control).evaluate("(e)=>document.activeElement===e && e.classList.contains('wb-linked-input')"),(f,control)
  pick("members",m["id"])
  click("id","overlay-member-id");assert q("overlay-member-id").get_attribute("readonly") is not None
  click("length_m","overlay-member-length");assert float(q("overlay-member-length").input_value())>0
  click("project_grade","overlay-project-grade");assert q("overlay-project-grade").input_value()==initial["grade"]
  click("release_Ryi","rel-Ryi");assert q("rel-Ryi").is_checked()==m["releases_i"][4]
  assert json.loads(q("json").input_value())==initial;page.screenshot(path=str(a.evidence/"member-labels.png"))
  pick("supports",sup["id"]);click("restraint_UY","overlay-restraint-UY");assert not q("overlay-restraint-UY").is_checked()
  click("spring_UY","overlay-spring-UY");assert float(q("overlay-spring-UY").input_value())==2400
  q("overlay-spring-UY").fill("3000");assert "draft" in label("spring_UY").get_attribute("aria-label");assert json.loads(q("json").input_value())==initial
  q("overlay-spring-UY").press("Escape");assert float(q("overlay-spring-UY").input_value())==2400
  q("overlay-spring-UY").fill("3000");q("inspector").get_by_role("button",name="Apply entity edits").click()
  page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).supports.find(s=>s.id===id)?.spring_stiffness_6dof?.UY===3000",arg=sup["id"])
  q("undo").click();page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).supports.find(s=>s.id===id)?.spring_stiffness_6dof?.UY===2400",arg=sup["id"])
  click("spring_UY","overlay-spring-UY");page.screenshot(path=str(a.evidence/"support-labels.png"))
  pick("joint_ports",port["id"]);click("id","overlay-joint-id");click("xyz_m","move-xyz")
  assert [float(x)/1000 for x in q("move-xyz").input_value().split(",")]==port["xyz_m"]
  assert q("tool").input_value()=="move-port";page.screenshot(path=str(a.evidence/"joint-xyz.png"))
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"member":m["id"],"support":sup["id"],"port":port["id"],"read_only_id_length":True,"global_grade":True,"local_release":True,"global_restraint":True,"explicit_directional_spring_edit_undo":True,"xyz_exact_existing_move_tool":True,"offline":True,"page_errors":errors},indent=2))
  print("OV02 model label browser PASS")
  b.close()
finally:s.shutdown()
