"""Actual desktop WASM combined ACI directional shell section journey."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start();errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q("json").input_value())
  q("file").set_input_files(a.site/"data/examples/T1_2Tier_Rack_BS5950.json");expect(q("status")).to_contain_text("Draft model loaded")
  before=model();page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="foundation-rebar-box"]').click()
  shell=q("trench-shell");shell.locator("summary").first.click()
  def load(case):
   shell.get_by_label("Trench shell benchmark").select_option(case);shell.get_by_role("button",name="Load shell benchmark",exact=True).click()
  def solve():
   shell.get_by_role("button",name="Solve current trench shell",exact=True).click()
   expect(shell.get_by_role("status")).to_contain_text("REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL",timeout=240000)
   assert model()==before
  def download(name):
   p=a.evidence/(name+".json")
   with page.expect_download(timeout=60000) as dl:shell.get_by_role("button",name="Download shell receipt JSON",exact=True).click()
   dl.value.save_as(p);return json.loads(p.read_text())
  load("combined")
  expect(shell.get_by_label("Enable ACI directional P-M screen")).to_be_checked()
  expect(shell.get_by_label("Enable declared RC flexure-only screen")).not_to_be_checked()
  expect(shell.get_by_label("PM x +z centroid depth (mm)",exact=True)).to_have_value("45")
  solve();r=download("combined")
  assert r["equilibrium"]["force_norm_kn"]<1e-6 and r["equilibrium"]["moment_norm_knm"]<1e-6
  assert len(r["section_samples"])==352
  for sample in r["section_samples"]:
   c=sample["combined_rc"];n=c["concurrent_native"]
   assert n["membrane_tension_positive_kn_per_m"]==sample["membrane_kn_per_m"] and n["moments_knm_per_m"]==sample["moments_knm_per_m"] and n["shear_kn_per_m"]==sample["shear_kn_per_m"]
   for i,axis in enumerate(("x","y")):
    assert c["directions"][axis]["Pu_compression_positive_kn_per_m"]==-sample["membrane_kn_per_m"][i]
    assert c["directions"][axis]["M_native_knm_per_m"]==sample["moments_knm_per_m"][i]
    assert c["directions"][axis]["status"]=="REVIEW_DIRECTIONAL_P_M_ONLY"
  for z,ref in (("left",.2506813317514),("right",.00357555907525),("base",.2785371684119)):
   c=r["response"]["regions"][z]["combined_rc"]
   assert c["status"]=="REVIEW_DIRECTIONAL_P_M_ONLY" and c["held_samples"]==c["failed_samples"]==0
   assert math.isclose(c["max_individual_PM_ratio"],ref,rel_tol=1e-7)
   assert c["section"]["source"]["source_sha256"]=="306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e"
  expect(shell.get_by_role("heading",name="ACI directional P-M section review")).to_be_visible()
  detail=shell.get_by_text("Exact governing Gauss actions, face-layer P-M intervals and source",exact=True);detail.click()
  expect(detail.locator("..")).to_contain_text("Concurrent native N x/y/xy")
  page.screenshot(path=a.evidence/"combined-section.png")
  detail.click()
  # Explicit source custody and save/undo; no project mechanics touched.
  shell.get_by_role("button",name="Save shell input snapshot",exact=True).click()
  expect(q("status")).to_contain_text("Shell input snapshot saved")
  after=model();assert after["metadata"]["trench_shell_review"]["shell"]["rc_combined"]==r["inputs"]["shell"]["rc_combined"]
  for k in set(before)|set(after):
   if k not in ("revision","metadata"):assert before.get(k)==after.get(k),k
  q("undo").click();assert model()==before
  # Actual shared geometry and section input stale invalidation followed by
  # invalid layer-overlap rejection.
  load("combined");solve()
  setup=shell.get_by_text("Shell inputs & optional design",exact=True)
  setup.click()
  shell.get_by_label("PM y +z centroid depth (mm)",exact=True).fill("45")
  expect(shell.get_by_role("button",name="Download shell receipt JSON",include_hidden=True)).to_be_disabled()
  shell.get_by_role("button",name="Solve current trench shell",exact=True).click()
  expect(shell.get_by_role("status")).to_contain_text("layer centroids overlap",timeout=120000)
  expect(shell.get_by_role("button",name="Download shell receipt JSON",include_hidden=True)).to_be_disabled()
  # Existing ACI pure-flexure path still runs independently.
  load("aci");solve();pure=download("pure")
  assert all("combined_rc" not in s for s in pure["section_samples"])
  assert all("combined_rc" not in v and v["rc_capacity"]["design_basis"]=="ACI_318M_19_TC_SECTION" for v in pure["response"]["regions"].values())
  assert not errors,errors
  summary={"combined_input_sha256":r["input_sha256"],"pure_input_sha256":pure["input_sha256"],"mesh":r["mesh"],"equilibrium":r["equilibrium"],"region_summary":{z:{k:v["combined_rc"][k] for k in ("status","sample_count","reviewed_samples","held_samples","failed_samples","max_individual_PM_ratio")} for z,v in r["response"]["regions"].items()},"all_concurrent_vectors_exact":True,"explicit_layer_overlap_held":True,"stale_guard":True,"input_save_undo_exact":True,"pure_independent":True,"page_errors":errors}
  (a.evidence/"browser-receipt.json").write_text(json.dumps(summary,indent=2))
  b.close()
finally:server.shutdown()
