"""R22 static exact native WASM integration and actual joint edit."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept());page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');expect(q("solve")).to_be_visible(timeout=120000)
  def pick(name):
   page.get_by_role("button",name="Open benchmark library").click();page.get_by_role("button",name="R22 eccentric "+name+" reference",exact=True).click();expect(q("status")).to_contain_text("R22 planar connection reference")
  def solve(name):
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as dl:q("download-result").click()
   fp=a.evidence/(name+".json");dl.value.save_as(fp);x=json.loads(fp.read_text());r=x["result"];assert r["equilibrium_by_combo"]["G2-ULS"]["status"]=="PASS"
   c=r["component_design"]["joint_connections"]["checks"][0]["cases"]["G2-ULS"];assert c["joint_balance"]["status"]=="PASS" and max(abs(x-y) for x,y in zip(c["face_actions"],[0,0,80,4,0,0]))<1e-7
   return r,c,x
  def open_joint():
   page.locator('[data-hud="joint-box"]').click();q("joint-member").fill("M2");q("joint-end").select_option("i");q("joint-load").click()
   expect(q("joint-type")).to_be_visible()
  def param(key,value):page.locator('[data-joint-param="'+key+'"]').fill(str(value))
  def apply():
   q("joint-template-confirm").check();q("joint-apply").click();expect(q("status")).to_contain_text("Connection saved",timeout=120000)
  pick("bolt");r,c,x=solve("bolt-native");assert math.isclose(c["clause_checks"]["US.J3.GROUP.SHEAR"]["steps"]["J_mm2"],12800)
  assert c["clause_checks"]["US.J3.GROUP.TEAROUT"]["ur"] is None
  open_joint();expect(q("joint-type")).to_have_value("us_eccentric_bearing_group");expect(page.locator('[data-joint-param="ply2_umin"]')).to_have_value("-80")
  param("ply1_t",5);param("ply1_fu",250);apply();re,ce,xe=solve("bolt-edited");assert re["reactions"]==r["reactions"]
  t=ce["clause_checks"]["US.J3.GROUP.TEAROUT"];assert t["status"]=="NOT_EVALUATED" and t["ur"] is None and t["conservative_screen_ur"]>1
  page.screenshot(path=a.evidence/"bolt-editor.png")
  # Current source control toolbar through production worker.
  page.get_by_role("button",name="Open benchmark library").click();panel=q("project-settings").locator('[data-us-benchmark="joint-limits"]');panel.locator("summary").click();expect(panel.get_by_role("button",name="Load Chapter J benchmark")).to_be_enabled(timeout=120000);controls=[]
  for name in ("R22-planar-bolts","R22-planar-weld"):
   panel.get_by_label("Chapter J source case").select_option(name);panel.get_by_role("button",name="Load Chapter J benchmark").click();panel.get_by_role("button",name="Check Chapter J benchmark").click();expect(panel.get_by_role("status")).to_contain_text("Current Chapter J source comparison",timeout=120000)
   data=json.loads(panel.locator("pre").text_content());assert data["case_id"]==name and all(d["error_pct"]<1e-8 for d in data["comparison"]);controls.extend(data["comparison"])
  # A second actual model and weld leg edit.
  pick("weld");rw,cw,xw=solve("weld-native");assert math.isclose(cw["clause_checks"]["US.J2.GROUP.WELD"]["steps"]["peak_mpa"],150.07496135125237,rel_tol=1e-8)
  open_joint();expect(q("joint-type")).to_have_value("us_eccentric_fillet_group");param("leg_mm",4.7625);apply();rwe,cwe,xwe=solve("weld-edited");assert rwe["reactions"]==rw["reactions"]
  assert math.isclose(cwe["ur"]/cw["ur"],6.35/4.7625,rel_tol=1e-8)
  page.screenshot(path=a.evidence/"weld-editor.png")
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"independent_quantities":len(controls),"actual_frame_solves":4,"actual_editor_edits":2,"source_controls":controls,"bolt_conservative_held":t["conservative_screen_ur"],"weld_ur_before":cw["ur"],"weld_ur_after":cwe["ur"],"signed_equilibrium":True,"unchanged_frame_reactions":True,"errors":errors},indent=2));b.close()
finally:srv.shutdown()

