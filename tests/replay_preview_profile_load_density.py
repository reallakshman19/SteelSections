"""Actual desktop reproduction of projected dense load arrows; visual-only fixes."""
import argparse, functools, http.server, json, os, threading, copy
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
fixture=json.loads((Path(__file__).parent/"fixtures/us-d2-h1-case-dispatch.json").read_text())
m=fixture["members"][0]
# Explicit 40 individual point loads, not inferred UDL. Two end clusters and
# evenly spaced center, each case kept exact as received by the renderer.
ratios=[.02+i*.001 for i in range(12)]+[.12+i*.05 for i in range(16)]+[.97+i*.001 for i in range(12)]
loads=[]
for i,t in enumerate(ratios):
 l=copy.deepcopy(fixture["interface_loads"][0]);l.update(id=f"udl-{i:02}",label=f"udl-{i:02}",target_type="member",target_id=m["id"],station_ratio=t,xyz_m=[m[f"{k}i_m"]+(m[f"{k}j_m"]-m[f"{k}i_m"])*t for k in "xyz"],actions_by_case={"D":{"FY":-4.003},"L":{"FY":4.003,"MZ":-3} if i%7==0 else {"FY":4.003}})
 loads.append(l)
fixture["interface_loads"]=loads
f=a.evidence/"dense-model.json";f.write_text(json.dumps(fixture,indent=2))
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start()
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
  expect(page.locator("header p").first).to_contain_text("US code preview in 3D Workbench")
  expect(page.locator("#code-badge")).to_contain_text("legacy screening")
  page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q=lambda k:page.locator(f'[data-wb="{k}"]');raw=lambda:json.loads(q("json").input_value())
  q("file").set_input_files(f);expect(q("status")).to_contain_text("Draft model loaded")
  expect(q("project-basis")).to_contain_text("AISC 360-22 / ASCE 7-22 / ACI 318-19")
  expect(q("project-basis")).to_contain_text("preview")
  before=raw();assert len(before["interface_loads"])==40;assert all(x["actions_by_case"]==y["actions_by_case"] for x,y in zip(before["interface_loads"],loads))
  q("view").select_option("iso");q("fit").click();q("load-case").select_option("D")
  q("entity-kind").select_option("members");q("entity-id").fill("M");q("find-entity").click()
  q("input-labels").check();q("tool").select_option("connect-ports")
  c=q("canvas");counter=c.locator('[data-layer="load-cue-count"]')
  expect(counter).to_have_attribute("data-visible","40",timeout=10000)
  shown=int(counter.get_attribute("data-shown"));assert 3<shown<40
  assert c.locator('[data-entity-kind="interface_loads"]').count()==40
  def rendered_count():
   # Actual rendering oracle: child style visibility plus nonempty geometry.
   # Parent visibility alone gave a false pass with painted arrowheads.
   return c.locator('[data-force-cue] polygon').evaluate_all("els=>els.filter(e=>{const b=e.getBoundingClientRect();return getComputedStyle(e).visibility==='visible' && b.width>0 && b.height>0}).length")
  assert rendered_count()==shown,(rendered_count(),shown)
  suppressed=c.locator('[data-force-cue][visibility=hidden] *').evaluate_all("els=>els.every(e=>{const b=e.getBoundingClientRect();return b.width===0 && b.height===0})")
  assert suppressed,"Hidden projected cues still paint their descendants"
  def label_boxes():
   return c.locator('[data-force-cue][visibility=visible] text[visibility=visible]').evaluate_all("els=>els.map(e=>{const b=e.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom]})")
  def disjoint(boxes):
   for i,a1 in enumerate(boxes):
    for a2 in boxes[i+1:]:
     assert a1[2]<=a2[0]+.1 or a2[2]<=a1[0]+.1 or a1[3]<=a2[1]+.1 or a2[3]<=a1[1]+.1,(a1,a2)
  boxes=label_boxes();assert 0<len(boxes)<40;disjoint(boxes)
  page.screenshot(path=str(a.evidence/"dense-case-D.png"))
  q("tool").select_option("select");q("entity-kind").select_option("interface_loads");q("entity-id").fill("udl-09");q("find-entity").click()
  expect(c.locator('[data-force-cue="udl-09"]')).to_have_attribute("visibility","visible")
  expect(c.locator('[data-force-cue="udl-09"] polygon')).to_be_visible()
  q("load-case").select_option("L");expect(c.locator('[data-force-cue="udl-09"]')).to_have_attribute("visibility","visible")
  expect(c.locator('[data-force-cue="udl-09"] text').first).to_contain_text("L 4.003 kN")
  disjoint(label_boxes());assert rendered_count()==int(counter.get_attribute("data-shown"))
  q("view").select_option("front");q("fit").click();disjoint(label_boxes());assert rendered_count()==int(counter.get_attribute("data-shown"));assert raw()==before
  q("load-case").select_option("");expect(counter).to_have_attribute("visibility","hidden");assert c.locator('[data-force-cue][visibility=visible]').count()==0;assert rendered_count()==0;assert raw()==before
  # Mode switch does not pretend single support is US qualified.
  page.get_by_role("button",name="Single Support",exact=True).click();expect(page.locator("#code-badge")).to_contain_text("legacy screening")
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"raw_loads":40,"visible_case_cues":40,"displayed_cues":shown,"actual_painted_arrowheads":shown,"hidden_descendants_not_painted":suppressed,"displayed_labels":len(boxes),"case_direction_switched":True,"selected_hidden_load_recovered":True,"all_model_markers_retained":True,"input_unchanged":True,"labels_disjoint":True,"case_off":True,"profile_banner":True,"single_support_legacy":True,"page_errors":errors},indent=2));b.close()
finally:s.shutdown()
