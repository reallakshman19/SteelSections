"""Actual Chrome/WASM R17 witness renderer and independent wall shear benchmark."""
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
  # Preserve merged main's existing initial benchmark selection.
  expect(shell.get_by_label("Trench shell benchmark")).to_have_value("fixed")
  witness=shell.locator("[data-trench-rc-witness]");witness.locator("summary").first.click()
  witness.get_by_role("button",name="Run native P-M witness benchmark",exact=True).click()
  expect(witness.get_by_role("status")).to_contain_text("NATIVE_SECTION_WITNESS_REVIEW_NOT_DESIGN_APPROVAL",timeout=180000)
  assert model()==before
  with page.expect_download(timeout=60000) as ev:witness.get_by_role("button",name="Download native witness JSON").click()
  ev.value.save_as(a.evidence/"native-witness.json");r=json.loads((a.evidence/"native-witness.json").read_text())
  mixed=r["response"]["regions"]["mixed"]["combined_rc"]
  assert mixed["status"]=="FAIL_DIRECTIONAL_P_M_SCREEN" and math.isclose(mixed["max_individual_PM_ratio"],.8,rel_tol=1e-9)
  f=mixed["failure_witness"]["directions"]["x"]
  assert math.isclose(f["Pu_compression_positive_kn_per_m"],-1099.3366376247334,rel_tol=1e-10)
  assert math.isclose(f["M_native_knm_per_m"],0,abs_tol=1e-8) and f["individual_PM_ratio"] is None
  assert all(math.isclose(x,y,rel_tol=1e-9) for x,y in zip(f["interval_knm_per_m"],[6.445496314143647,6.775582209223638]))
  witness.locator("table").first.scroll_into_view_if_needed();page.screenshot(path=a.evidence/"witness-summary.png")
  assert witness.locator("table").first.evaluate("(t)=>t.getBoundingClientRect().width <= t.parentElement.clientWidth+2 && [...t.querySelectorAll('th,td')].every(c=>getComputedStyle(c).whiteSpace==='normal')")
  witness.get_by_text("Exact governing Gauss actions, face-layer P-M intervals and source",exact=True).click()
  group=witness.locator('[data-rc-witness-region="mixed"]')
  fail=group.locator('[data-rc-witness="Failed action witness"]');num=group.locator('[data-rc-witness="Highest numeric ratio witness (not verdict)"]');held=group.locator('[data-rc-witness="Held direction witness"]')
  expect(fail).to_contain_text("NONNUMERIC_FAILURE");expect(fail).to_contain_text("No conventional ratio");expect(fail).to_contain_text("[6.445496, 6.775582]")
  expect(num).to_contain_text("NUMERIC_REVIEW");expect(num).to_contain_text("Ratio 0.8")
  expect(held).to_contain_text("HELD_TENSION_BOUNDARY")
  allnon=witness.locator('[data-rc-witness-region="all_nonnumeric_failure"]')
  expect(allnon).to_contain_text("No numeric directional ratio available");expect(allnon.locator('[data-rc-witness="Failed action witness"]')).to_contain_text("NONNUMERIC_FAILURE")
  heldonly=witness.locator('[data-rc-witness-region="held_only"]')
  expect(heldonly).to_contain_text("No numeric directional ratio available");expect(heldonly.locator('[data-rc-witness="Held direction witness"]')).to_contain_text("HELD_TENSION_BOUNDARY")
  fail.scroll_into_view_if_needed();page.screenshot(path=a.evidence/"failed-nonnumeric-witness.png")
  witness.locator("summary").first.click()
  def load():
   shell.get_by_label("Trench shell benchmark").select_option("wall_shear")
   shell.get_by_role("button",name="Load shell benchmark",exact=True).click()
  def solve():
   shell.get_by_role("button",name="Solve current trench shell",exact=True).click()
   # Witness details closed; main status alone visible.
   expect(shell.get_by_role("status")).to_contain_text("REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL",timeout=240000)
   assert model()==before
  load()
  expect(shell.get_by_label("Enable one-way wall concrete shear screen")).to_be_checked()
  expect(shell.get_by_label("Wall one-way strip direction")).to_have_value("y")
  solve()
  with page.expect_download(timeout=60000) as ev:shell.get_by_role("button",name="Download shell receipt JSON",exact=True).click()
  ev.value.save_as(a.evidence/"wall-shear.json");native=json.loads((a.evidence/"wall-shear.json").read_text())
  assert len(native["section_samples"])==352
  for s in native["section_samples"]:
   c=s["combined_rc"];a0=c["wall_shear"]["concurrent_native"]
   assert a0["membrane_tension_positive_kn_per_m"]==s["membrane_kn_per_m"] and a0["moments_knm_per_m"]==s["moments_knm_per_m"] and a0["shear_kn_per_m"]==s["shear_kn_per_m"]
  regions=native["response"]["regions"]
  for z,ratio in [("left",.3232867127763466),("right",.010465064349861743)]:
   c=regions[z]["combined_rc"]["wall_shear"];assert c["status"]=="REVIEW_WALL_ONE_WAY_VC_ONLY" and c["reviewed_samples"]==112
   assert math.isclose(c["max_numeric_ratio"],ratio,rel_tol=1e-7)
  base=regions["base"]["combined_rc"]["wall_shear"];assert base["held_samples"]==128 and base["max_numeric_ratio"] is None
  expect(shell.get_by_role("heading",name="ACI out-of-plane one-way wall shear screen")).to_be_visible()
  shell.get_by_role("heading",name="ACI out-of-plane one-way wall shear screen").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"wall-shear-summary.png")
  d=shell.get_by_text("Exact one-way shear witnesses, source and terms",exact=True);d.click()
  expect(d.locator("..")).to_contain_text("Code reference phiVc")
  expect(d.locator("..")).to_contain_text("NOT_EVALUATED_P_M_Q_TWIST_INTERACTION")
  d.scroll_into_view_if_needed();page.screenshot(path=a.evidence/"wall-shear-review.png")
  d.click()
  shell.get_by_role("button",name="Save shell input snapshot",exact=True).click();expect(q("status")).to_contain_text("Shell input snapshot saved")
  after=model();assert after["metadata"]["trench_shell_review"]["shell"]["rc_combined"]["wall_shear"]==native["inputs"]["shell"]["rc_combined"]["wall_shear"]
  for k in set(before)|set(after):
   if k not in ("revision","metadata"):assert before.get(k)==after.get(k),k
  q("undo").click();assert model()==before
  load();solve()
  shell.get_by_text("Shell inputs & optional design",exact=True).click()
  shell.get_by_label("Wall volume-change axial tension basis").select_option("")
  expect(shell.get_by_role("button",name="Download shell receipt JSON",include_hidden=True)).to_be_disabled()
  shell.get_by_role("button",name="Solve current trench shell",exact=True).click()
  expect(shell.get_by_role("status")).to_contain_text("volume-change axial tension basis",timeout=120000)
  expect(shell.get_by_role("button",name="Download shell receipt JSON",include_hidden=True)).to_be_disabled()
  assert not errors,errors
  summary={"witness_sha":r["input_sha256"],"mixed_status":mixed["status"],"numeric_ratio":mixed["max_individual_PM_ratio"],"failed_witness":f,"all_nonnumeric_status":r["response"]["regions"]["all_nonnumeric_failure"]["combined_rc"]["status"],"held_only_status":r["response"]["regions"]["held_only"]["combined_rc"]["status"],"wall_shear_sha":native["input_sha256"],"equilibrium":native["equilibrium"],"wall_shear_regions":{z:{k:v["combined_rc"]["wall_shear"][k] for k in ("status","reviewed_samples","held_samples","failed_samples","max_numeric_ratio")} for z,v in regions.items()},"save_undo_exact":True,"model_unchanged_in_witness":True,"stale_and_missing_source_held":True,"page_errors":errors}
  (a.evidence/"browser-receipt.json").write_text(json.dumps(summary,indent=2))
  b.close()
finally:server.shutdown()
