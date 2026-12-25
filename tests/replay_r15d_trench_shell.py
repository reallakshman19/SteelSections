"""Actual desktop WASM trench shell: independent fixed, soil and lift controls."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start();errors=[];records=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q("json").input_value())
  q("file").set_input_files(a.site/"data/examples/T1_2Tier_Rack_BS5950.json");expect(q("status")).to_contain_text("Draft model loaded")
  before=model();page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="foundation-rebar-box"]').click()
  shell=q("trench-shell");shell.locator("summary").first.click()
  for case in ("fixed","uniform","uplift","aci"):
   shell.get_by_label("Trench shell benchmark").select_option(case);shell.get_by_role("button",name="Load shell benchmark",exact=True).click()
   if case=="uniform":
    shell.get_by_label("Soil k (kN/m³)",exact=True).fill("")
    shell.get_by_role("button",name="Solve current trench shell",exact=True).click()
    expect(shell.get_by_role("status")).to_contain_text("Winkler subgrade modulus",timeout=120000)
    expect(shell.get_by_role("button",name="Download shell receipt JSON",include_hidden=True)).to_be_disabled()
    shell.get_by_role("button",name="Load shell benchmark",exact=True).click()
   shell.get_by_role("button",name="Solve current trench shell",exact=True).click()
   expect(shell.get_by_role("status")).to_contain_text("REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL",timeout=240000)
   assert model()==before
   for label,ext in (("Download shell receipt JSON","json"),("Download shell deformation SVG","svg")):
    with page.expect_download() as dl:shell.get_by_role("button",name=label,exact=True).click()
    dl.value.save_as(a.evidence/(case+"."+ext))
   r=json.loads((a.evidence/(case+".json")).read_text());assert r["equilibrium"]["force_norm_kn"]<1e-6 and r["equilibrium"]["moment_norm_knm"]<1e-6
   if case=="fixed":
    assert abs(r["response"]["left"]["tip_center_inward_m"]/.000594944-1)<.015
    assert r["supports"]["contact_status"]=="NOT_EVALUATED_FIXED_JUNCTION"
   elif case=="uniform":
    assert math.isclose(r["response"]["max_vertical_settlement_m"],.003,rel_tol=1e-7)
    assert math.isclose(r["supports"]["max_pressure_kpa"],60,rel_tol=1e-7) and r["supports"]["lifted_nodes"]==0
   else:
    assert r["supports"]["lifted_nodes"]>0
    assert r["response"]["regions"]["left"]["rc_status"]=="REVIEW_FLEXURE_ONLY"
    assert math.isclose(sum(c["reaction_kn"] for c in r["soil_contact"]),119,abs_tol=1e-6)
    if case=="aci":
     cap=r["response"]["regions"]["left"]["rc_capacity"];assert cap["code_edition"]=="ACI 318M-19" and cap["status"]=="ACI_318M_19_TC_SECTION_REVIEW"
     As=math.pi*16**2/4*1000/150;T=As*420;assert math.isclose(cap["M_screen_knm_per_m"],.9*T*(186-T/(.85*35*1000)/2)/1e6,rel_tol=1e-10)
   page.wait_for_function('document.querySelector("[data-trench-shell] img").naturalWidth>0');shell.locator("img").scroll_into_view_if_needed();page.screenshot(path=a.evidence/(case+".png"))
   records.append({"case":case,"sha":r["input_sha256"],"mesh":r["mesh"],"equilibrium":r["equilibrium"],"supports":r["supports"],"response":r["response"]})
  # Shared analytical inputs invalidation as well as shell inputs.
  old=q("trench-review");old.locator("summary").click();old.get_by_label("Left top pressure (kPa)").fill("1")
  expect(shell.get_by_role("button",name="Download shell receipt JSON",include_hidden=True)).to_be_disabled()
  shell.get_by_role("button",name="Load shell benchmark",exact=True).click();shell.get_by_role("button",name="Solve current trench shell",exact=True).click()
  expect(shell.get_by_role("status")).to_contain_text("REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL",timeout=240000)
  shell.get_by_role("button",name="Save shell input snapshot",exact=True).click();expect(q("status")).to_contain_text("Shell input snapshot saved")
  after=model();assert after["metadata"]["trench_shell_review"]["shell"]["support_mode"]=="WINKLER_COMPRESSION_ONLY"
  for k in set(before)|set(after):
   if k not in ("revision","metadata"):assert before.get(k)==after.get(k),k
  assert after["metadata"].get("trench_review")==before["metadata"].get("trench_review")
  q("undo").click();assert model()==before
  assert not errors,errors
  (a.evidence/"browser-receipt.json").write_text(json.dumps({"cases":records,"mechanics_unchanged":True,"stale_geometry_guard":True,"missing_soil_held":True,"save_undo_exact":True,"page_errors":errors},indent=2))
  b.close()
finally:server.shutdown()
