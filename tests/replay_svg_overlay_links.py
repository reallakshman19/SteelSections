"""OV01 real desktop selected-member label and exact input linkage."""
import argparse, functools, http.server, json, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args): pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click()
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q=lambda k:page.locator(f'[data-wb="{k}"]')
  q("example").select_option("T1_2Tier_Rack_BS5950")
  page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
  initial=json.loads(q("json").input_value());page.context.set_offline(True)
  m=initial["members"][0]; assert any(x["id"]!=m["id"] and x["section"]==m["section"] for x in initial["members"])
  q("entity-kind").select_option("members");q("entity-id").fill(m["id"]);q("find-entity").click()
  q("input-labels").check();canvas=q("canvas")
  def label(field):return canvas.locator(f'[data-overlay-field="{field}"]')
  label("section").wait_for(state="visible")
  assert label("section").get_attribute("data-overlay-entity")==m["id"]
  label("section").click();assert q("edit-sec").evaluate("(e)=>e===document.activeElement && e.classList.contains('wb-linked-input')")
  label("rotation_deg").click();assert q("edit-rot").evaluate("(e)=>e===document.activeElement")
  assert json.loads(q("json").input_value())==initial
  orig=m["rotation_deg"];draft=orig+45
  q("edit-rot").fill(str(draft));assert f"{draft}°" in label("rotation_deg").text_content() or f"{float(draft):g}°" in label("rotation_deg").text_content()
  assert "draft" in label("rotation_deg").text_content()
  assert json.loads(q("json").input_value())==initial
  q("edit-rot").press("Escape");assert "draft" not in label("rotation_deg").text_content()
  assert float(q("edit-rot").input_value())==orig
  q("edit-rot").fill(str(draft));q("apply-edit").click();page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).members.find(m=>m.id===id).rotation_deg!=="+str(orig),arg=m["id"])
  assert "draft" not in label("rotation_deg").text_content()
  q("undo").click();page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).members.find(m=>m.id===id).rotation_deg==="+str(orig),arg=m["id"])
  duplicate=next(x for x in initial["members"] if x["id"]!=m["id"] and x["section"]==m["section"])
  q("entity-id").fill(duplicate["id"]);q("find-entity").click();page.wait_for_function("(id)=>document.querySelector('[data-wb=canvas] [data-overlay-field=section]')?.getAttribute('data-overlay-entity')===id",arg=duplicate["id"])
  label("role").focus();label("role").press("Enter");assert q("edit-role").evaluate("(e)=>e===document.activeElement")
  assert not errors,errors
  q("fit").click();label("role").click();page.screenshot(path=str(a.evidence/"label-link.png"))
  q("input-labels").uncheck();assert canvas.locator("[data-overlay-field]").count()==0
  (a.evidence/"receipt.json").write_text(json.dumps({"exact_member":m["id"],"duplicate_section_member":duplicate["id"],"navigation_nonmutation":True,"live_draft_nonmutation":True,"escape_cancel":True,"apply_and_undo":True,"keyboard_activation":True,"offline":True,"page_errors":errors},indent=2))
  print("OV01 browser: exact click-to-input, draft preview, Escape, Apply/undo, duplicate section ID, keyboard all passed")
  b.close()
finally:s.shutdown()
