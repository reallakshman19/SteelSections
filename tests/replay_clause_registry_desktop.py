"""Actual static WASM/Chromium source-linked clause journeys."""
import argparse,json,math,os
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright,expect
FIX=Path(__file__).parent/"fixtures"

def main():
 p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--interim-csv",type=Path);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
 class Handler(SimpleHTTPRequestHandler):
  def log_message(self,*args):pass
 server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=str(a.site.resolve())))
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  errors=[];page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept())
  page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]')
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  journeys=[]
  def check(name):journeys.append(name)
  def hud(key):
   page.locator(f'[data-hud="{key}"]').click()
  def select():
   q("entity-kind").select_option("members");q("entity-id").fill("M")
   page.get_by_role("button",name="Select and inspect",exact=True).click()
  def solve(name):
   q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
   with page.expect_download() as d:q("download-result").click()
   f=a.evidence/(name+".json");d.value.save_as(f)
   data=json.loads(f.read_text())
   assert data["clause_registry"]["input_sha256"]==data["input_sha256"]
   assert all(v["status"]=="PASS" for v in data["result"]["equilibrium_by_combo"].values())
   return data
  q("file").set_input_files(FIX/"us-d2-h1-case-dispatch.json");expect(q("status")).to_contain_text("Draft model loaded")
  if q("method").input_value()!="p_delta":q("method").select_option("p_delta")
  hud("settings-box");settings=q("project-settings")
  settings.get_by_text("Bind project-reviewed H1 capacities to a 3D member",exact=True).click()
  bind=settings.locator('[data-us-benchmark="h-binding"]');bind.get_by_label("H1 model member ID").fill("M");bind.get_by_label("H1 current ULS combination").select_option("ULS-C")
  for label,value in [("H1 available compression (kN)","1000"),("H1 available tension (kN)","1000"),("H1 available major bending (kN·m)","100"),("H1 available minor bending (kN·m)","100"),("H1 section and material reference","TEST ONLY"),("H1 available capacity reference","TEST ONLY"),("H1 project Chapter C basis reference","TEST ONLY")]:bind.get_by_label(label,exact=True).fill(value)
  bind.get_by_label("H1 project scope and source confirmed").check();bind.get_by_role("button",name="Bind H1 capacity record").click()
  expect(q("status")).to_contain_text("Stored project-declared H1 binding",timeout=120000)
  data=solve("US-clause-actual")
  r=data["clause_registry"];assert len([c for c in r["receipts"] if c["evaluation"]=="EVALUATED"])==3
  assert data["result"]["steel_design"]["members"]["M"]["Status"]=="FAIL"
  check("actual_US_receipts")
  select();hud("inspector-box");insp=q("inspector");raw=q("json").input_value()
  insp.get_by_role("button",name="Net area An",exact=True).click()
  register=q("results-explorer").locator('[data-clause-register="true"]')
  expect(register).to_be_visible()
  net=register.locator('[data-clause-check="US.D2.RUPTURE"][data-clause-case="ULS-T"]')
  gross=register.locator('[data-clause-check="US.D2.YIELD"][data-clause-case="ULS-T"]')
  h=register.locator('[data-clause-check="US.H1"][data-clause-case="ULS-C"]')
  expect(net).to_have_attribute("data-clause-linked","true")
  expect(gross).to_have_attribute("data-clause-linked","false");expect(h).to_have_attribute("data-clause-linked","false")
  assert q("json").input_value()==raw;check("An_label_links_only_net_rupture")
  expect(register.locator('[data-clause-step="effective_area"]')).to_have_attribute("data-clause-linked","true")
  page.screenshot(path=str(a.evidence/"An-forward-link.png"));check("actual_formula_term_link")
  gross.locator("button").click()
  expect(gross).to_have_attribute("data-clause-linked","true")
  expect(register.locator('button[data-clause-input-field="ag_mm2"][data-clause-input]')).to_have_attribute("aria-pressed","true")
  expect(register.locator('button[data-clause-input-field="an_mm2"][data-clause-input]')).to_have_attribute("aria-pressed","false")
  check("gross_result_reverse_link")
  h.locator("button").click()
  expect(h).to_have_attribute("data-clause-linked","true")
  expect(register.locator('button[data-clause-input-field="axial_compression_kn"][data-clause-input]')).to_have_attribute("aria-pressed","true")
  expect(register.locator('button[data-clause-input-field="an_mm2"][data-clause-input]')).to_have_attribute("aria-pressed","false")
  check("H1_distinct_case_and_capacity_links")
  net.locator("button").click();hud("inspector-box")
  expect(insp.get_by_role("button",name="Net area An",exact=True)).to_have_attribute("aria-pressed","true")
  expect(insp.get_by_role("button",name="Gross area Ag",exact=True)).to_have_attribute("aria-pressed","false")
  check("result_links_actual_inspector_label")
  assert q("json").input_value()==raw
  insp.get_by_role("button",name="Net area An",exact=True).click()
  register.get_by_role("button",name="Related only",exact=True).click()
  expect(register.locator("[data-clause-receipt]")).to_have_count(1)
  register.get_by_role("button",name="Clear highlights",exact=True).click()
  expect(register.locator("[data-clause-receipt]")).to_have_count(3)
  check("related_filter_and_clear")
  # Source custody and implementation placeholders remain separate from ratios.
  src=register.locator('[data-source-intake="true"]')
  src.locator(":scope > summary").click()
  for missing in ("AISC_V16_FULL","ACI_318M_19_ERR"):
   expect(src.locator(f'[data-source-id="{missing}"]')).to_have_attribute("data-source-custody","MISSING_SOURCE")
  for held in ("AISC_360_22","ACI_318M_19","AISC_V16_INTERIM"):
   expect(src.locator(f'[data-source-id="{held}"]')).to_have_attribute("data-source-custody","BYTES_VERIFIED")
  expect(src.locator('[data-source-id="ASCE_7_22"]')).to_have_attribute("data-source-custody","OWNER_COPY_BYTES_VERIFIED")
  assert r["coverage_complete"] is False
  expect(register.locator('[data-normative-formula="US.D2.RUPTURE"]')).to_contain_text("FORMULA_REVIEWED_BOUNDED")
  check("verified_source_and_explicit_placeholders")
  if a.interim_csv:
   src.get_by_label("Load reviewed v16 CSV",exact=True).set_input_files(a.interim_csv)
   expect(src.locator('[data-interim-status]')).to_contain_text("2299 shape records",timeout=20000)
   src.get_by_label("Interim shape label",exact=True).fill("HSS34X10X1")
   expect(src.locator('[data-interim-field="B"]')).to_contain_text("254 mm")
   expect(src.locator('[data-interim-field="b"]')).to_contain_text("183.134 mm")
   expect(src.locator('[data-interim-preview]')).to_contain_text("INTERIM_REFERENCE_ONLY")
   assert q("json").input_value()==raw
   page.screenshot(path=str(a.evidence/"US-source-intake-HSS.png"))
   src.get_by_role("button",name="Clear local CSV",exact=True).click()
   expect(src.locator('[data-interim-status]')).to_contain_text("No local CSV loaded")
   assert q("json").input_value()==raw
   check("exact_local_catalogue_B_b_and_no_model_mutation")
  src.locator(":scope > summary").click()

  # Dynamic metric comes from the native registry, not hardcoded D2 UI fields.
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option("ULS-T")
  q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.D2.RUPTURE")
  label=q("canvas").locator('[data-ur-label-member="M"]')
  expect(label).to_be_visible(timeout=20000);expect(label).to_have_attribute("data-ur-status","FAIL")
  exact=next(c for c in r["receipts"] if c["check_id"]=="US.D2.RUPTURE" and c["combo_id"]=="ULS-T")
  expect(label).to_have_attribute("data-ur-receipt",exact["receipt_id"])
  assert math.isclose(float(label.get_attribute("data-ur-value")),exact["utilization"],abs_tol=1e-12)
  check("dynamic_exact_clause_heat")
  label.click()
  expect(net).to_have_attribute("data-clause-linked","true")
  expect(register.locator('button[data-clause-input-field="an_mm2"][data-clause-input]')).to_have_attribute("aria-pressed","true")
  page.screenshot(path=str(a.evidence/"Clause-heat-label-reverse-link.png"))
  check("heat_label_opens_exact_receipt")
  # A passing gross-yielding check must never inherit the status of the
  # distinct net-rupture failure. Independent badge points to exact receipt.
  q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.D2.YIELD")
  expect(label).to_have_attribute("data-ur-status","REVIEW")
  assert math.isclose(float(label.get_attribute("data-ur-value")),next(c for c in r["receipts"] if c["check_id"]=="US.D2.YIELD" and c["combo_id"]=="ULS-T")["utilization"],abs_tol=1e-12)
  badge=q("canvas").locator('[data-other-clause-failure-member="M"]');expect(badge).to_be_visible(timeout=20000)
  label.click();expect(gross).to_have_attribute("data-clause-linked","true")
  badge.click();expect(net).to_have_attribute("data-clause-linked","true")
  check("separate_clause_review_and_other_failure_badge")
  # Linked reference workspace uses current independent source values and
  # existing worker calculation, never overwriting the active project model.
  register.get_by_role("button",name="Open tension loadable benchmarks",exact=True).click()
  tension=settings.locator('[data-us-benchmark="tension"]')
  picker=tension.get_by_label("AISC published tension benchmark");expect(picker.locator("option")).to_have_count(4,timeout=120000)
  picker.select_option("D.1");tension.get_by_label("AISC tension design method").select_option("LRFD")
  tension.get_by_role("button",name="Load AISC benchmark",exact=True).click()
  tension.get_by_role("button",name="Check AISC tension",exact=True).click()
  expect(tension.locator("pre")).to_contain_text('"engineering_qualified": false',timeout=120000)
  ref=json.loads(tension.locator("pre").inner_text())
  assert ref["reference"]["id"]=="D.1" and max(ref["reference"]["error_pct"].values())<1
  (a.evidence/"linked-benchmark-D1.json").write_text(json.dumps(ref,indent=2))
  check("linked_source_benchmark_actual_worker_isolated")
  assert q("json").input_value()==raw
  hud("inspector-box")
  insp.get_by_label("Net area An (mm²)",exact=True).fill("500")
  insp.get_by_text("Confirm updated D2 section, material and connection input references",exact=True).locator("input").check()
  insp.get_by_role("button",name="Apply declared D2 edits",exact=True).click()
  expect(q("status")).to_contain_text("previous results stale")
  model=json.loads(q("json").input_value());assert model["design_opts"]["us_tension_bindings"]["M"]["an_mm2"]==500
  hud("results-box");expect(q("result-headline")).to_contain_text("STALE")
  expect(q("results-explorer").locator("[data-clause-receipt]")).to_have_count(0)
  check("explicit_edit_invalidates_old_trace")
  updated=solve("US-edited-clause")
  rs=updated["clause_registry"]["receipts"]
  edited=next(c for c in rs if c["check_id"]=="US.D2.RUPTURE" and c["combo_id"]=="ULS-T")
  assert math.isclose(edited["utilization"],160/168.75,abs_tol=1e-6)
  assert edited["status"]=="REVIEW"
  assert next(c for c in rs if c["check_id"]=="US.H1" and c["combo_id"]=="ULS-C")["evaluation"]=="NOT_EVALUATED"
  check("resolve_uses_new_net_area_and_h1_stale")
  # Actual source geometry and published demand transferred through an explicit custom project declaration.
  q("file").set_input_files(FIX/"us-g2-major-control.json");expect(q("status")).to_contain_text("Draft model loaded")
  if q("method").input_value()!="linear":q("method").select_option("linear")
  hud("settings-box");settings.get_by_text("Bind AISC G2 major-web shear to a 3D member",exact=True).click()
  g2=settings.locator('[data-us-benchmark="g2-binding"]');g2.get_by_label("G2 model member ID").fill("M")
  g2.get_by_label("G2 current ULS combination").select_option("G2-ULS")
  g2.get_by_label("G2 source branch").select_option("W_MAJOR_G2_1A")
  g2.get_by_role("button",name="Use current custom section geometry and analysis E").click()
  expect(g2.get_by_role("status")).to_contain_text("Actual model geometry and E copied")
  for label,value in [("G2 source yield strength (MPa)",str(50*6.894757293168361)),("G2 clear h/tw (optional G2.1a)","50.1"),("G2 clear web source (if declared)","Nucor PDF p66 W24x62"),("G2 actual rolled section product reference","Nucor pp66–67 TEST project geometry"),("G2 material grade / properties reference","AISC G.1B 50 ksi / 29000 ksi TEST")]:g2.get_by_label(label,exact=True).fill(value)
  g2.get_by_label("G2 project scope and source confirmed").check();g2.get_by_role("button",name="Bind G2 shear record").click()
  expect(q("status")).to_contain_text("Stored project-declared G2 binding",timeout=120000)
  ga=solve("US-G2-actual");gr=next(x for x in ga["clause_registry"]["receipts"] if x["check_id"]=="US.G2.MAJOR")
  assert gr["status"]=="REVIEW" and gr["clause"]=="G2.1(a)" and abs(gr["resistance"]["value"]/(306*4.4482216152605)-1)<.001
  assert math.isclose(gr["demand"]["value"],290*4.4482216152605,abs_tol=1e-6)
  check("actual_source_bound_G2_signed_shear")
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS")
  q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.G2.MAJOR")
  gl=q("canvas").locator('[data-ur-label-member="M"]');expect(gl).to_be_visible(timeout=20000);expect(gl).to_have_attribute("data-ur-receipt",gr["receipt_id"])
  assert math.isclose(float(gl.get_attribute("data-ur-value")),gr["utilization"],abs_tol=1e-12)
  gl.click();gg=q("results-explorer").locator('[data-clause-check="US.G2.MAJOR"][data-clause-case="G2-ULS"]')
  expect(gg).to_have_attribute("data-clause-linked","true")
  expect(q("results-explorer").locator('button[data-clause-input-field="G2.min_Vy_kn"][data-clause-input]')).to_have_attribute("aria-pressed","true")
  page.screenshot(path=str(a.evidence/"G2-source-bound-clause-heat.png"))
  check("G2_exact_heat_and_reverse_source_link")
  changed=json.loads(q("json").input_value());changed["interface_loads"][0]["actions_by_case"]["L"]["FY"]*=1.1
  changed_path=a.evidence/"G2-stale-reimport.json";changed_path.write_text(json.dumps(changed,indent=2))
  q("file").set_input_files(changed_path);expect(q("status")).to_contain_text("Draft model loaded")
  stale_g2=solve("US-G2-stale");sg=next(x for x in stale_g2["clause_registry"]["receipts"] if x["check_id"]=="US.G2.MAJOR")
  assert sg["evaluation"]=="NOT_EVALUATED" and sg["utilization"] is None and "stale" in sg["reason"]
  check("G2_source_binding_stale_after_load_change")
  # Source-declared additional scoped checks, genuine browser worker runs and exact clause heat links.
  for name,kind,cid,expected_demand,expected_capacity,ratio,lx,ly,lb in (
    ("g6","G6","US.G6.MINOR",120*4.4482216152605,189*4.4482216152605,None,None,None,None),
    ("e3","E3","US.E3",840*4.4482216152605,892*4.4482216152605,17.7,9144,9144,None),
    ("f2y","F2Y","US.F2Y",266*4.4482216152605*.3048,379*4.4482216152605*.3048,None,None,None,0),
    ("f3","F3","US.F3",396*4.4482216152605*.3048,398*4.4482216152605*.3048,None,None,None,None),
    ("f6","F6","US.F6",113*4.4482216152605*.3048,122*4.4482216152605*.3048,None,None,None,None)):
   q("file").set_input_files(FIX/("us-member-"+name+"-control.json"));expect(q("status")).to_contain_text("Draft model loaded")
   if q("method").input_value()!="linear":q("method").select_option("linear")
   hud("settings-box");settings.get_by_text("Bind source-declared AISC E3 / E4 / F2 / F3 / F6 / G6 / H3 to a 3D member",exact=True).click()
   sb=settings.locator('[data-us-benchmark="member-binding"]');sb.get_by_label("Scoped member ID").fill("M");sb.get_by_label("Scoped member ULS combination").select_option("G2-ULS")
   sb.get_by_label("Scoped member check").select_option(kind)
   sb.get_by_role("button",name="Copy actual custom geometry and E").click();expect(sb.get_by_role("status")).to_contain_text("Actual geometry and E copied")
   sb.get_by_label("Source yield strength (MPa)").fill(str(50*6.894757293168361));sb.get_by_label("Actual rolled member product reference").fill("Nucor TEST source geometry");sb.get_by_label("Material grade / properties reference").fill("AISC TEST 50 ksi / 29000 ksi")
   if kind not in ("G6","F6"):
    sb.get_by_label("Reviewed effective length / bracing reference").fill("AISC example TEST source effective or braced lengths")
    if ratio is not None:
     sb.get_by_label("Clear h/tw (optional conservative gross bound)").fill(str(ratio));sb.get_by_label("Clear web source (if entered)").fill("AISC v16 printed example")
   if kind=="E3":
    sb.get_by_label("E3 major effective length (mm)").fill(str(lx));sb.get_by_label("E3 minor effective length (mm)").fill(str(ly))
   if kind=="F3":sb.get_by_label("Reviewed continuous bracing coverage").select_option("BOTH_FLANGES_AND_END_TWIST")
   if kind=="F2Y":sb.get_by_label("F2 maximum unbraced length (mm)").fill(str(lb))
   sb.get_by_label("Scoped member source confirmed").check();sb.get_by_role("button",name="Bind selected member clause").click()
   expect(q("status")).to_contain_text("Stored source-declared "+kind+" binding",timeout=120000)
   dd=solve("US-"+kind+"-actual");rr=next(c for c in dd["clause_registry"]["receipts"] if c["check_id"]==cid)
   assert rr["status"]=="REVIEW" and abs(rr["resistance"]["value"]/expected_capacity-1)<(.01 if kind in ("F3","F6") else .003) and math.isclose(rr["demand"]["value"],expected_demand,abs_tol=1e-6)
   check(kind+"_actual_source_bound_member")
   q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
   q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS")
   q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:"+cid)
   ll=q("canvas").locator('[data-ur-label-member="M"]');expect(ll).to_have_attribute("data-ur-receipt",rr["receipt_id"])
   assert math.isclose(float(ll.get_attribute("data-ur-value")),rr["utilization"],abs_tol=1e-12)
   ll.click();row=q("results-explorer").locator(f'[data-clause-check="{cid}"][data-clause-case="G2-ULS"]');expect(row).to_have_attribute("data-clause-linked","true")
   field={"G6":"G6.bf_mm","E3":"E3.lx_eff_mm","F2Y":"F2Y.lb_mm","F3":"F3.continuous_brace_coverage","F6":"F6.sy_mm3"}[kind]
   input_label=q("results-explorer").locator(f'button[data-clause-input-field="{field}"][data-clause-input]')
   expect(input_label).to_have_attribute("aria-pressed","true");input_label.click();expect(row).to_have_attribute("data-clause-linked","true")
   page.screenshot(path=str(a.evidence/(kind+"-source-bound-clause-heat.png")))
   check(kind+"_exact_heat_receipt_link")
  # E.7 actual 20-ft source WT, not a W family alias.
  q("file").set_input_files(FIX/"us-member-e4-tee-control.json");expect(q("status")).to_contain_text("Draft model loaded")
  if q("method").input_value()!="linear":q("method").select_option("linear")
  hud("settings-box");settings.get_by_text("Bind source-declared AISC E3 / E4 / F2 / F3 / F6 / G6 / H3 to a 3D member",exact=True).click()
  sb=settings.locator('[data-us-benchmark="member-binding"]');sb.get_by_label("Scoped member ID").fill("M");sb.get_by_label("Scoped member ULS combination").select_option("G2-ULS")
  sb.get_by_label("Scoped member check").select_option("E4");sb.get_by_role("button",name="Copy actual custom geometry and E").click();expect(sb.get_by_role("status")).to_contain_text("Actual geometry and E copied")
  sb.get_by_label("Source yield strength (MPa)").fill(str(50*6.894757293168361));sb.get_by_label("Actual rolled member product reference").fill("AISC E.7 WT7x34 test source geometry");sb.get_by_label("Material grade / properties reference").fill("AISC E.7 TEST ASTM A992 E and G")
  sb.get_by_label("Reviewed effective length / bracing reference").fill("E.7 declared 20-ft x-x/y-y/torsional effective lengths")
  for label in ("E4 effective x-x length (mm)","E4 effective y-y length (mm)","E4 effective torsional length (mm)"):sb.get_by_label(label).fill("6096")
  sb.get_by_label("Scoped member source confirmed").check();sb.get_by_role("button",name="Bind selected member clause").click()
  expect(q("status")).to_contain_text("Stored source-declared E4 binding",timeout=120000)
  dd=solve("US-E4-WT-actual");rr=next(c for c in dd["clause_registry"]["receipts"] if c["check_id"]=="US.E4")
  assert rr["status"]=="REVIEW" and math.isclose(rr["demand"]["value"],120*4.4482216152605,abs_tol=1e-6) and abs(rr["resistance"]["value"]/(128*4.4482216152605)-1)<.01
  assert rr["source"]["governing_mode"]=="FLEXURAL_X"
  check("E4_actual_source_bound_WT_axial")
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS");q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.E4")
  ll=q("canvas").locator('[data-ur-label-member="M"]');expect(ll).to_have_attribute("data-ur-receipt",rr["receipt_id"])
  ll.click();row=q("results-explorer").locator('[data-clause-check="US.E4"][data-clause-case="G2-ULS"]');expect(row).to_have_attribute("data-clause-linked","true")
  term=q("results-explorer").locator('button[data-clause-input-field="E4.cw_mm6"][data-clause-input]');expect(term).to_have_attribute("aria-pressed","true");term.click();expect(row).to_have_attribute("data-clause-linked","true")
  page.screenshot(path=str(a.evidence/"E4-WT-source-bound-clause-heat.png"));check("E4_WT_exact_heat_warping_term")
  # Loadable native benchmarks from the actual served example selector.
  for name,cid,expected in (("US_F3_W21x48_F3B","US.F3",.9950974039931446),("US_F6_W12x58_F5","US.F6",.9271794871794866),("US_E4_WT7x34_E7","US.E4",None)):
   q("example").select_option(name);expect(q("status")).to_contain_text("Loaded US source benchmark")
   loadable=solve(name+"-loadable-check");row=next(x for x in loadable["clause_registry"]["receipts"] if x["check_id"]==cid)
   assert row["status"]=="REVIEW" and row["utilization"] is not None
   if expected is not None:assert math.isclose(row["utilization"],expected,abs_tol=1e-10)
   else:assert math.isclose(row["utilization"],rr["utilization"],abs_tol=1e-10)
   check(name+"_loadable_native_benchmark")
  # Chapter C source diagnostic: reference agreement must never erase strict equilibrium failure.
  for mode,expected,eq in (("first","NOT_EVALUATED","PASS"),("second","FAIL","FAIL")):
   q("example").select_option("US_C1A_DAM_"+mode+"_order");expect(q("status")).to_contain_text("Loaded US source benchmark")
   assert q("method").input_value()==("linear" if mode=="first" else "p_delta")
   if mode=="first":data_c=solve("C1A-first-reference")
   else:
    q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
    with page.expect_download() as dd:q("download-result").click()
    fp=a.evidence/"C1A-second-retained-equilibrium-failure.json";dd.value.save_as(fp);data_c=json.loads(fp.read_text())
    assert data_c["clause_registry"]["input_sha256"]==data_c["input_sha256"] and all(v["status"]=="FAIL" for v in data_c["result"]["equilibrium_by_combo"].values())
   receipt_c=data_c["clause_registry"]["chapter_c_review"]
   assert receipt_c["status"]==expected and receipt_c["equilibrium"]["status"]==eq and receipt_c["notional_check"]==receipt_c["stiffness_check"]=="MATCH" and receipt_c["reference_comparison"]["error_pct"]<2 and not receipt_c["engineering_qualified"]
   hud("results-box");diag=q("results-explorer").locator('[data-chapter-c-scope="true"]');expect(diag).to_contain_text("AISC Chapter C source diagnostic · "+expected)
   expect(diag).to_contain_text("Published drift comparison (not qualification)")
   if mode=="second":expect(diag).to_contain_text("Native physical equilibrium · FAIL")
   page.screenshot(path=str(a.evidence/("C1A-"+mode+"-source-diagnostic.png")));check("C1A_"+mode+"_actual_scope_and_equilibrium")
  # A hand-derived continuous H1 falsifier: previous native quarter/boundary cuts below unity, interior actual failure.
  q("example").select_option("US_H1_interior_maximum");expect(q("status")).to_contain_text("Loaded US source benchmark")
  hh=solve("H1-interior-maximum");rrh=next(x for x in hh["clause_registry"]["receipts"] if x["check_id"]=="US.H1")
  assert rrh["status"]=="FAIL" and rrh["utilization"]>1 and rrh["source"]["continuous_enclosure"]["upper_bound_ur"]>=.245/.2444
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all");q("heat-legend").get_by_label("Heat map case",exact=True).select_option("LTB-ULS");q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.H1")
  ll=q("canvas").locator('[data-ur-label-member="M"]');expect(ll).to_have_attribute("data-ur-receipt",rrh["receipt_id"]);ll.click()
  pane=q("results-explorer").locator('[data-h1-continuous="true"]');expect(pane).to_contain_text("DEMONSTRATED_FAILURE");expect(pane).to_contain_text("conservative upper bound")
  page.screenshot(path=str(a.evidence/"H1-interior-failure-enclosure.png"));check("H1_interior_actual_failure_and_enclosure_trace")
  # Loadable H3.1 isolated round HSS analytical witness using source design wall.
  q("example").select_option("US_H3_round_HSS_handcheck");expect(q("status")).to_contain_text("Loaded US source benchmark")
  h3=solve("H3-round-HSS-handcheck");rh=next(x for x in h3["clause_registry"]["receipts"] if x["check_id"]=="US.H3T")
  assert rh["status"]=="REVIEW" and math.isclose(rh["demand"]["value"],40,abs_tol=1e-6) and math.isclose(rh["resistance"]["value"],50.55405383543693,rel_tol=.002)
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all");q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS");q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.H3T")
  label=q("canvas").locator('[data-ur-label-member="M"]');expect(label).to_have_attribute("data-ur-receipt",rh["receipt_id"]);label.click()
  row=q("results-explorer").locator('[data-clause-check="US.H3T"][data-clause-case="G2-ULS"]');expect(row).to_have_attribute("data-clause-linked","true")
  term=q("results-explorer").locator('button[data-clause-input-field="H3T.nominal_wall_mm"][data-clause-input]');term.click();expect(row).to_have_attribute("data-clause-linked","true")
  page.screenshot(path=str(a.evidence/"H3-round-HSS-wall-source-trace.png"));check("H3_round_HSS_actual_handcheck_and_trace")
  # Algebraic PDelta convergence is insufficient: one actual physically unbalanced ULS, one balanced neighbor.
  q("example").select_option("US_H1_paired_demand_integrity");expect(q("status")).to_contain_text("Loaded US source benchmark")
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as d:q("download-result").click()
  fp=a.evidence/"H1-named-physical-integrity-pair.json";d.value.save_as(fp);pair=json.loads(fp.read_text())
  assert pair["result"]["equilibrium_by_combo"]["UNBALANCED"]["status"]=="FAIL" and pair["result"]["equilibrium_by_combo"]["BALANCED"]["status"]=="PASS"
  recs={x["combo_id"]:x for x in pair["clause_registry"]["receipts"] if x["check_id"]=="US.H1"};bad=recs["UNBALANCED"];good=recs["BALANCED"]
  assert bad["utilization"] is None and bad["diagnostic_utilization"]>0 and bad["status"]=="NOT_EVALUATED";assert good["evaluation"]=="EVALUATED" and math.isclose(good["utilization"],.0025,abs_tol=1e-10)
  q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all");q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.H1")
  for name,rr in (("BALANCED",good),("UNBALANCED",bad)):
   q("heat-legend").get_by_label("Heat map case",exact=True).select_option(name)
   l=q("canvas").locator('[data-ur-label-member="M"]');expect(l).to_have_attribute("data-ur-receipt",rr["receipt_id"])
   if name=="UNBALANCED":expect(l).to_contain_text("N/E diag")
   l.click();row=q("results-explorer").locator(f'[data-clause-check="US.H1"][data-clause-case="{name}"]');expect(row).to_have_attribute("data-clause-linked","true")
   if name=="UNBALANCED":expect(q("results-explorer")).to_contain_text("UNBALANCED NATIVE DEMAND")
  page.screenshot(path=str(a.evidence/"H1-physical-equilibrium-guard.png"));check("H1_physical_equilibrium_guard_balanced_neighbor")
  # H3.2 exact hand-check thresholds, actual signed native moments and source trace.
  for name,branch,expected in (("US_H3_combined_high_torque","H3-6",.2+15/80+(40/50.55405383543693)**2),("US_H3_combined_low_torque","H1_LOW_TORSION",.2+15/80)):
   q("example").select_option(name);expect(q("status")).to_contain_text("Loaded US source benchmark")
   h3c=solve(name+"-actual");rr=next(x for x in h3c["clause_registry"]["receipts"] if x["check_id"]=="US.H3C")
   assert rr["source"]["branch"]==branch and math.isclose(rr["utilization"],expected,abs_tol=1e-6) and rr["source"]["continuous_enclosure"]["upper_bound_ur"]>=expected-1e-9
   q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all");q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS");q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.H3C")
   ll=q("canvas").locator('[data-ur-label-member="M"]');expect(ll).to_have_attribute("data-ur-receipt",rr["receipt_id"]);ll.click()
   row=q("results-explorer").locator('[data-clause-check="US.H3C"][data-clause-case="G2-ULS"]');expect(row).to_have_attribute("data-clause-linked","true");expect(q("results-explorer")).to_contain_text("Native continuous H3 enclosure")
   page.screenshot(path=str(a.evidence/(name+"-trace.png")));check(name+"_actual_continuous_UR")
  # Source J.1/J.3: exact native member-end, independent printed available strengths.
  for name,checks in (("US_J2_longitudinal_fillet",(("US.J2.WELD",200/206),("US.J2.BASE",200/395))),("US_J3_single_bearing_bolt",(("US.J3.SHEAR",8/(math.pi*.75**2/4*.75*54)),("US.J3.TENSION",23.4/25.5)))):
   q("example").select_option(name);expect(q("status")).to_contain_text("Loaded US source benchmark")
   j=solve(name+"-actual")
   for cid,expected in checks:
    rr=next(x for x in j["clause_registry"]["receipts"] if x["check_id"]==cid)
    assert rr["entity_kind"]=="member_end" and rr["entity_id"]=='["M2","i"]' and math.isclose(rr["utilization"],expected,rel_tol=.005)
    q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
    q("heat-legend").get_by_label("Heat map scope",exact=True).select_option("joints")
    q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS")
    q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:"+cid)
    label=q("canvas").locator('[data-ur-label-member="M2 / i"]');expect(label).to_have_attribute("data-ur-receipt",rr["receipt_id"]);label.click()
    row=q("results-explorer").locator(f'[data-clause-check="{cid}"][data-clause-case="G2-ULS"]');expect(row).to_have_attribute("data-clause-linked","true")
    expect(q("results-explorer")).to_contain_text("Signed member-on-connection face")
    page.screenshot(path=str(a.evidence/(name+"-"+cid+"-trace.png")));check(name+"_"+cid+"_actual_source_trace")
  # Load explicitly and execute each independent source formula control in WASM.
  hud("settings-box");settings=q("project-settings");settings.get_by_text("AISC Chapter J isolated weld and bolt benchmarks",exact=True).click()
  jp=settings.locator('[data-us-benchmark="joint-limits"]');expect(jp.get_by_role("button",name="Load Chapter J benchmark")).to_be_enabled(timeout=120000)
  for case_id in ("J.1","J.3"):
   for method in ("LRFD","ASD"):
    jp.get_by_label("Chapter J source case").select_option(case_id);jp.get_by_label("Chapter J method").select_option(method)
    jp.get_by_role("button",name="Load Chapter J benchmark").click();jp.get_by_role("button",name="Check Chapter J benchmark").click()
    expect(jp.get_by_role("status")).to_contain_text("Current Chapter J source comparison",timeout=120000)
    jr=json.loads(jp.locator("pre").text_content());assert jr["case_id"]==case_id and jr["method"]==method and all(x["error_pct"]<.5 for x in jr["comparison"])
    (a.evidence/("Chapter-J-"+case_id+"-"+method+".json")).write_text(json.dumps(jr,indent=2));check("Chapter_J_"+case_id+"_"+method+"_source_formula")
  # Independent ACI normative hand checks through the actual support reaction.
  for name,cid,expected in (("US_ACI_square_bearing","US.ACI.BEARING",1000/2237.625),("US_ACI_anchor_interaction","US.ACI.INTERACTION",1.3/1.2)):
   q("example").select_option(name);expect(q("status")).to_contain_text("Loaded US source benchmark")
   aa=solve(name+"-actual");rr=next(x for x in aa["clause_registry"]["receipts"] if x["check_id"]==cid)
   assert rr["entity_id"]=="S" and math.isclose(rr["utilization"],expected,abs_tol=1e-7)
   q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all");q("heat-legend").get_by_label("Heat map scope",exact=True).select_option("aci_breakout")
   q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS");q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:"+cid)
   label=q("canvas").locator('[data-ur-label-member="S"]');expect(label).to_have_attribute("data-ur-receipt",rr["receipt_id"]);label.click()
   row=q("results-explorer").locator(f'[data-clause-check="{cid}"][data-clause-case="G2-ULS"]');expect(row).to_have_attribute("data-clause-linked","true")
   expect(q("results-explorer")).to_contain_text("Signed structure-on-host force")
   page.screenshot(path=str(a.evidence/(name+"-trace.png")));check(name+"_actual_support_clause")
  q("example").select_option("US_ACI_square_pad");expect(q("status")).to_contain_text("Loaded US source benchmark")
  pad=solve("US_ACI_square_pad-actual");pr=[x for x in pad["clause_registry"]["receipts"] if x["entity_kind"]=="foundations"];assert len(pr)==6
  assert math.isclose(pad["result"]["component_design"]["foundations"]["F"]["gross_sls_kpa"],80.08,abs_tol=1e-7)
  for rr in pr:
   cid=rr["check_id"];q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
   scope="footing_bearing" if cid=="US.ACI.PAD.BEARING" else "footing_rc"
   q("heat-legend").get_by_label("Heat map scope",exact=True).select_option(scope);q("heat-legend").get_by_label("Heat map case",exact=True).select_option(rr["combo_id"])
   q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:"+cid)
   label=q("canvas").locator('[data-ur-label-member="F"]');expect(label).to_have_attribute("data-ur-receipt",rr["receipt_id"]);label.click()
   row=q("results-explorer").locator(f'[data-clause-check="{cid}"][data-clause-case="{rr["combo_id"]}"]');expect(row).to_have_attribute("data-clause-linked","true")
   page.screenshot(path=str(a.evidence/(cid+"-trace.png")));check(cid+"_actual_square_pad")
  q("example").select_option("US_ACI_RC_sleeper");expect(q("status")).to_contain_text("Loaded US source benchmark")
  sl=solve("US_ACI_RC_sleeper-actual");sr=[x for x in sl["clause_registry"]["receipts"] if x["entity_kind"]=="sleepers"];assert len(sr)==2
  assert math.isclose(sl["result"]["component_design"]["sleepers"]["SL"]["action"]["max_abs_moment_knm"],7.016,abs_tol=1e-7)
  for rr in sr:
   cid=rr["check_id"];q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
   q("heat-legend").get_by_label("Heat map scope",exact=True).select_option("sleepers");q("heat-legend").get_by_label("Heat map case",exact=True).select_option(rr["combo_id"])
   q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:"+cid)
   label=q("canvas").locator('[data-ur-label-member="SL"]');expect(label).to_have_attribute("data-ur-receipt",rr["receipt_id"]);label.click()
   row=q("results-explorer").locator(f'[data-clause-check="{cid}"][data-clause-case="{rr["combo_id"]}"]');expect(row).to_have_attribute("data-clause-linked","true")
   page.screenshot(path=str(a.evidence/(cid+"-trace.png")));check(cid+"_actual_simple_sleeper")
  # Published 35-ft beam: exact actual uniform-load segment moments, not full-member quarters reused.
  for segments,cap_kipft,expected_cb in [(3,304,1.01),(2,288,1.30)]:
   q("file").set_input_files(FIX/"us-member-f2ltb-control.json");expect(q("status")).to_contain_text("Draft model loaded")
   if q("method").input_value()!="linear":q("method").select_option("linear")
   hud("settings-box");settings.get_by_text("Bind source-declared AISC E3 / E4 / F2 / F3 / F6 / G6 / H3 to a 3D member",exact=True).click()
   sb=settings.locator('[data-us-benchmark="member-binding"]');sb.get_by_label("Scoped member ID").fill("M");sb.get_by_label("Scoped member ULS combination").select_option("LTB-ULS")
   sb.get_by_label("Scoped member check").select_option("F2LTB");sb.get_by_role("button",name="Copy actual custom geometry and E").click()
   expect(sb.get_by_role("status")).to_contain_text("Actual geometry and E copied")
   sb.get_by_label("Source yield strength (MPa)").fill(str(50*6.894757293168361));sb.get_by_label("Actual rolled member product reference").fill("Nucor W18x50 TEST source geometry");sb.get_by_label("Material grade / properties reference").fill("AISC F.1-2B/F.1-3B TEST")
   sb.get_by_label("Reviewed effective length / bracing reference").fill("Source beam braced at ends and intermediate points, TEST reviewed layout")
   length=35*.3048;sb.get_by_label("Reviewed brace stations (m, comma-separated)").fill(",".join(str(i*length/segments) for i in range(segments))+","+str(length))
   sb.get_by_label("F2 source rts (mm)").fill(str(1.98*25.4));sb.get_by_label("F2 source ho (mm)").fill(str(17.4*25.4))
   sb.get_by_label("Scoped member source confirmed").check();sb.get_by_role("button",name="Bind selected member clause").click()
   expect(q("status")).to_contain_text("Stored source-declared F2LTB binding",timeout=120000)
   ltb=solve("F2LTB-"+str(segments)+"-actual");lc=next(x for x in ltb["clause_registry"]["receipts"] if x["check_id"]=="US.F2LTB")
   assert lc["station"]["kind"]=="NATIVE_EXACT_EXTREMUM" and len(lc["source"]["unbraced_intervals"])==segments
   gov=next(x for x in lc["source"]["unbraced_intervals"] if x["governing"]);assert abs(gov["cb"]-expected_cb)<.01 and abs(lc["resistance"]["value"]/(cap_kipft*4.4482216152605*.3048)-1)<.01
   check("F2LTB_"+str(segments)+"_actual_native_intervals")
   q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all");q("heat-legend").get_by_label("Heat map case",exact=True).select_option("LTB-ULS")
   q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.F2LTB")
   label=q("canvas").locator('[data-ur-label-member="M"]');expect(label).to_have_attribute("data-ur-receipt",lc["receipt_id"])
   label.click();row=q("results-explorer").locator('[data-clause-check="US.F2LTB"][data-clause-case="LTB-ULS"]');expect(row).to_have_attribute("data-clause-linked","true")
   table=q("results-explorer").locator('[data-ltb-intervals="true"]')
   expect(table.locator('tbody tr')).to_have_count(segments);expect(table.locator('[data-ltb-governing="true"]')).to_have_count(1)
   page.screenshot(path=str(a.evidence/("F2LTB-"+str(segments)+"-interval-trace.png")))
   check("F2LTB_"+str(segments)+"_heat_and_interval_trace")
  # Physical sign is independent of absolute Cb. Same source beam geometry,
  # mirrored test-only loads; typed flange declarations are test witnesses.
  before=json.loads((FIX/"us-member-f2ltb-control.json").read_text())
  mirror=json.loads(json.dumps(before));mirror["load_combinations"]["ULS"]["LTB-ULS"]["D"]*=-1
  mirror_path=a.evidence/"F2LTB-mirrored-test-input.json";mirror_path.write_text(json.dumps(mirror,indent=2))
  witness=[]
  for name,path,coverage,accepted in [
      ("downward-plus",FIX/"us-member-f2ltb-control.json","SECTION_PLUS_Y",True),
      ("upward-plus-refused",mirror_path,"SECTION_PLUS_Y",False),
      ("upward-both",mirror_path,"BOTH_FLANGES",True)]:
   q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
   if q("method").input_value()!="linear":q("method").select_option("linear")
   hud("settings-box");sb=settings.locator('[data-us-benchmark="member-binding"]')
   if not sb.get_by_label("Scoped member ID").is_visible():settings.get_by_text("Bind source-declared AISC E3 / E4 / F2 / F3 / F6 / G6 / H3 to a 3D member",exact=True).click()
   sb.get_by_label("Scoped member ID").fill("M");sb.get_by_label("Scoped member ULS combination").select_option("LTB-ULS")
   sb.get_by_label("Scoped member check").select_option("F2LTB");sb.get_by_role("button",name="Copy actual custom geometry and E").click()
   sb.get_by_label("Source yield strength (MPa)").fill(str(50*6.894757293168361));sb.get_by_label("Actual rolled member product reference").fill("Nucor W18x50 TEST source geometry");sb.get_by_label("Material grade / properties reference").fill("AISC F.1-3B TEST")
   sb.get_by_label("Reviewed effective length / bracing reference").fill("TEST signed local brace coverage, not installed restraint verification")
   length=35*.3048;sb.get_by_label("Reviewed brace stations (m, comma-separated)").fill(",".join(map(str,[0,length/2,length])))
   covers=sb.locator('select[aria-label^="Brace coverage at "]');expect(covers).to_have_count(3)
   covers.nth(0).select_option("TWIST_RESTRAINT");covers.nth(1).select_option(coverage);covers.nth(2).select_option("TWIST_RESTRAINT")
   sb.get_by_label("F2 source rts (mm)").fill(str(1.98*25.4));sb.get_by_label("F2 source ho (mm)").fill(str(17.4*25.4))
   sb.get_by_label("Scoped member source confirmed").check();sb.get_by_role("button",name="Bind selected member clause").click()
   expect(q("status")).to_contain_text("Stored source-declared F2LTB binding",timeout=120000)
   result=solve("F2LTB-"+name);rr=next(x for x in result["clause_registry"]["receipts"] if x["check_id"]=="US.F2LTB")
   if accepted:
    assert rr["evaluation"]=="EVALUATED" and all(x["brace_side_status"]=="SOURCE_DECLARED_SIDE_COMPATIBLE" for x in rr["source"]["unbraced_intervals"])
    witness.append((rr["utilization"],rr["resistance"]["value"],rr["demand"]["value"]))
    q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
    q("heat-legend").get_by_label("Heat map case",exact=True).select_option("LTB-ULS");q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.F2LTB")
    ll=q("canvas").locator('[data-ur-label-member="M"]');expect(ll).to_have_attribute("data-ur-receipt",rr["receipt_id"]);ll.click()
    table=q("results-explorer").locator('[data-ltb-intervals="true"]');expect(table).to_contain_text("SECTION_PLUS_Y" if name=="downward-plus" else "SECTION_MINUS_Y")
    page.screenshot(path=str(a.evidence/("F2LTB-"+name+"-signed-brace-trace.png")))
   else:
    assert rr["evaluation"]=="NOT_EVALUATED" and rr["utilization"] is None and "does not cover actual interval compression" in rr["reason"]
   check("F2LTB_signed_brace_"+name)
  assert all(math.isclose(a,b,rel_tol=1e-10) for a,b in zip(*witness))
  # Actual support component clauses: source-declared two-anchor independent host, exact signed support ULS.
  def bind_aci(mode,product_limits=False,offset=0,expect_refusal=False,action_id="L",action_class="NONSEISMIC",refusal_text=None):
   hud("settings-box");ac=settings.locator('[data-us-benchmark="aci-group-binding"]')
   if not ac.get_by_label("ACI support ID").is_visible():settings.get_by_text("Bind ACI static two-anchor breakout to actual support",exact=True).click()
   ac.get_by_label("ACI support ID").fill("S");ac.get_by_label("ACI support ULS combination").select_option("G2-ULS")
   ac.get_by_label("ACI action scope: "+action_id,exact=True).select_option(action_class);ac.get_by_label("ACI nonseismic action source",exact=True).fill("TEST explicit action classification")
   ac.get_by_label("ACI group breakout mode").select_option(mode);ac.get_by_label("ACI nearest free-edge direction").select_option("-X");ac.get_by_label("ACI source-specific anchor product").select_option("ESR2691_FHII12S_M8")
   for label,value in [("Host min X (m)","-.08"),("Host max X (m)",".20"),("Host min Z (m)","-.25"),("Host max Z (m)",".25"),("Host concrete thickness (mm)","120"),("Host top / group transfer plane Y (m)",str(offset)),("Anchor 1 X (m)","0"),("Anchor 1 Z (m)","-.05"),("Anchor 2 X (m)","0"),("Anchor 2 Z (m)",".05"),("ACI cylinder concrete strength (MPa)","35"),("Effective embedment (mm)","60"),("ACI source resistance factor",".65" if mode=="TENSION" else ".7"),("ACI source concrete modifier","1"),("Independent concrete host geometry source","ESR2691 TEST geometry with explicit remote edges"),("Actual anchor product / qualification reference","ESR2691 TEST source declaration"),("ACI breakout calculation / factor source","ESR2691 SI Figures 5/7 TEST"),("Reviewed sole concentric load-path reference","Actual test port isolated static force")]:ac.get_by_label(label,exact=True).fill(value)
   if mode=="SHEAR":
    ac.get_by_label("Anchor diameter for shear (mm)").fill("12");ac.get_by_label("Effective shear bearing length (mm)").fill("24")
   expect(ac.locator('svg[aria-label="Declared concrete anchor host plan"]')).to_be_visible()
   if product_limits:ac.get_by_label("Reviewed product limit states / equal participation source").fill("ESR2691 Table3/Fig5/7 TEST equal participating anchors")
   ac.get_by_label("ACI sole concentric path confirmed").check();ac.get_by_label("ACI source scope confirmed").check()
   if product_limits:ac.get_by_label("ACI additional product limit states confirmed").check()
   ac.get_by_role("button",name="Bind ACI support group").click()
   expect(q("status")).to_contain_text(refusal_text or ("transfer plane" if expect_refusal else "Stored source-declared ACI support binding"),timeout=120000)
  def aci_heat(mode,receipt):
   q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
   q("heat-legend").get_by_label("Heat map scope",exact=True).select_option("aci_breakout")
   q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS")
   q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:US.ACI."+mode)
   label=q("canvas").locator('[data-ur-label-member="S"]');expect(label).to_be_visible(timeout=20000);expect(label).to_have_attribute("data-ur-receipt",receipt["receipt_id"])
   assert math.isclose(float(label.get_attribute("data-ur-value")),receipt["utilization"],abs_tol=1e-12)
   expect(label).to_have_attribute("data-ur-status",receipt["status"])
   # Actual click target must be the painted label, not the bounding box of
   # a displaced, non-interactive leader line. No force click or DOM event.
   assert label.evaluate("""g=>{const r=g.querySelector('rect'),a=g.getBBox(),b=r.getBBox();return Math.abs(a.x-b.x)<.1&&Math.abs(a.y-b.y)<.1&&Math.abs(a.width-b.width)<.1&&Math.abs(a.height-b.height)<.1&&!!g.parentNode.querySelector('[data-ur-label-leader="S"]')}""")
   label.click()
   row=q("results-explorer").locator(f'[data-clause-check="US.ACI.{mode}"][data-clause-case="G2-ULS"]')
   expect(row).to_have_attribute("data-clause-linked","true")
   shape=q("results-explorer").locator('[data-aci-group-geometry="true"]');expect(shape).to_be_visible()
   term=shape.locator('[data-aci-geometry-term="ACI.edge_mm"]');expect(term).to_have_attribute("aria-pressed","true");term.click()
   expect(row).to_have_attribute("data-clause-linked","true")
   hud("inspector-box");label=q("inspector").locator('[data-aci-support-inspector="true"]').get_by_role("button",name="Near edge (mm)",exact=True)
   expect(label).to_have_attribute("aria-pressed","true");label.click()
   expect(row).to_have_attribute("data-clause-linked","true")
  for mode,demand,cap in [("TENSION",10,17.76687226937811),("SHEAR",8,10.0226505972956)]:
   q("file").set_input_files(FIX/("us-aci-group-"+mode.lower()+".json"));expect(q("status")).to_contain_text("Draft model loaded")
   if q("method").input_value()!="linear":q("method").select_option("linear")
   if mode=="SHEAR":
    before_offset=json.loads(q("json").input_value());bind_aci(mode,offset=-.2,expect_refusal=True)
    assert json.loads(q("json").input_value())==before_offset;check("ACI_noncoincident_anchor_plane_refused")
   bind_aci(mode);aa=solve("ACI-"+mode+"-actual");rr=next(c for c in aa["clause_registry"]["receipts"] if c["check_id"]=="US.ACI."+mode)
   assert rr["entity_kind"]=="supports" and rr["entity_id"]=="S" and rr["status"]=="REVIEW"
   assert math.isclose(rr["demand"]["value"],demand,abs_tol=1e-7) and math.isclose(rr["resistance"]["value"],cap,abs_tol=1e-7)
   assert aa["result"]["component_design"]["connections"]["S"]["overall_anchor_status"]=="NOT_EVALUATED"
   check("ACI_"+mode+"_actual_support_group")
   aci_heat(mode,rr);page.screenshot(path=str(a.evidence/("ACI-"+mode+"-geometry-heat.png")));check("ACI_"+mode+"_support_heat_and_geometry_term")
  changed=json.loads(q("json").input_value());changed["interface_loads"][0]["actions_by_case"]["L"]["FX"]=-12
  changed_path=a.evidence/"ACI-stale-reimport.json";changed_path.write_text(json.dumps(changed,indent=2))
  q("file").set_input_files(changed_path);expect(q("status")).to_contain_text("Draft model loaded")
  aa=solve("ACI-stale");rr=next(c for c in aa["clause_registry"]["receipts"] if c["check_id"]=="US.ACI.SHEAR")
  assert rr["evaluation"]=="NOT_EVALUATED" and "stale" in rr["reason"];check("ACI_support_binding_stale")
  bind_aci("SHEAR");aa=solve("ACI-shear-fail");rr=next(c for c in aa["clause_registry"]["receipts"] if c["check_id"]=="US.ACI.SHEAR")
  assert rr["status"]=="FAIL" and rr["utilization"]>1 and aa["result"]["component_design"]["connections"]["S"]["overall_anchor_status"]=="NOT_EVALUATED"
  aci_heat("SHEAR",rr);page.screenshot(path=str(a.evidence/"ACI-shear-failure-heat.png"));check("ACI_scoped_known_failure_not_generic_approval")
  # Separate source-product steel and pryout confirmations; no automatic promotion of L breakout binding.
  def product_heat(cid,receipt,field):
   q("canvas-result-overlay").select_option("utilization_heat");q("canvas-ur-labels").select_option("all")
   q("heat-legend").get_by_label("Heat map scope",exact=True).select_option("aci_breakout")
   q("heat-legend").get_by_label("Heat map case",exact=True).select_option("G2-ULS");q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:"+cid)
   label=q("canvas").locator('[data-ur-label-member="S"]');expect(label).to_have_attribute("data-ur-receipt",receipt["receipt_id"])
   assert math.isclose(float(label.get_attribute("data-ur-value")),receipt["utilization"],abs_tol=1e-12)
   label.click();row=q("results-explorer").locator(f'[data-clause-check="{cid}"][data-clause-case="G2-ULS"]');expect(row).to_have_attribute("data-clause-linked","true")
   term=q("results-explorer").locator(f'button[data-clause-input-field="{field}"][data-clause-input]');expect(term).to_have_attribute("aria-pressed","true")
   term.click();expect(row).to_have_attribute("data-clause-linked","true")
  q("file").set_input_files(FIX/"us-aci-group-tension.json");expect(q("status")).to_contain_text("Draft model loaded")
  bind_aci("TENSION",True);ap=solve("ACI-source-steel-tension");rr=next(c for c in ap["clause_registry"]["receipts"] if c["check_id"]=="US.ACI.STEEL.TENSION")
  assert rr["status"]=="REVIEW" and math.isclose(rr["resistance"]["value"],43.5,abs_tol=1e-7)
  assert next(c for c in ap["clause_registry"]["receipts"] if c["check_id"]=="US.ACI.PULLOUT")["evaluation"]=="NOT_EVALUATED"
  product_heat("US.ACI.STEEL.TENSION",rr,"ACI.STEEL_TENSION.per_anchor_kn");check("ACI_product_steel_tension_and_pullout_placeholder")
  q("file").set_input_files(FIX/"us-aci-group-shear.json");expect(q("status")).to_contain_text("Draft model loaded")
  bind_aci("SHEAR",True);ap=solve("ACI-source-steel-shear-pryout")
  for cid,field,v in [("US.ACI.STEEL.SHEAR","ACI.STEEL_SHEAR.per_anchor_kn",42.9),("US.ACI.PRYOUT","ACI.PRYOUT.kcp",19.133554751638)]:
   rr=next(c for c in ap["clause_registry"]["receipts"] if c["check_id"]==cid);assert rr["status"]=="REVIEW" and math.isclose(rr["resistance"]["value"],v,abs_tol=1e-6)
   product_heat(cid,rr,field);page.screenshot(path=str(a.evidence/(cid+"-exact-support-heat.png")));check(cid+"_actual_source_product_heat")
  assert ap["result"]["component_design"]["connections"]["S"]["overall_anchor_status"]=="NOT_EVALUATED"
  # Same actual signed 8 kN reaction, different explicit action scope.
  for action_id,classification,eligible in [("QE_X_NEG","SEISMIC",False),("WIND_X_NEG","NONSEISMIC",True)]:
   manual=json.loads((FIX/"us-aci-group-shear.json").read_text())
   manual["interface_loads"][0]["actions_by_case"]={action_id:{"FX":-8}}
   manual["load_combinations"]={"ULS":{"G2-ULS":{action_id:1}},"SLS":{"SVC":{action_id:1}}}
   path=a.evidence/("ACI-"+action_id+"-input.json");path.write_text(json.dumps(manual,indent=2))
   q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
   if q("method").input_value()!="linear":q("method").select_option("linear")
   if not eligible:
    before=json.loads(q("json").input_value())
    bind_aci("SHEAR",action_id=action_id,action_class=classification,refusal_text="Declared seismic action")
    assert json.loads(q("json").input_value())==before
    result=solve("ACI-manual-seismic-FEA-continues")
    assert math.isclose(abs(result["result"]["reactions"]["A"]["ULS_combos"]["G2-ULS"]["Fx_kn"]),8,abs_tol=1e-7)
    assert not any(x.get("evaluation")=="EVALUATED" and x.get("check_id","").startswith("US.ACI.") for x in result["clause_registry"]["receipts"])
    check("ACI_named_seismic_action_refused_FEA_retained")
   else:
    bind_aci("SHEAR",action_id=action_id,action_class=classification)
    result=solve("ACI-manual-nonseismic-alias");rr=next(x for x in result["clause_registry"]["receipts"] if x["check_id"]=="US.ACI.SHEAR")
    assert math.isclose(rr["utilization"],.7981920473371215,abs_tol=1e-9) and rr["source"]["action_provenance"]["action_roles"]=={action_id:"NONSEISMIC"}
    aci_heat("SHEAR",rr)
    term=q("results-explorer").locator('button[data-clause-input-field="ACI.action_scope.'+action_id+'"][data-clause-input]');expect(term).to_be_visible();term.click()
    expect(q("results-explorer").locator('[data-clause-step="nonseismic_scope"]')).to_have_attribute("data-clause-linked","true")
    page.screenshot(path=str(a.evidence/"ACI-manual-nonseismic-source-trace.png"));check("ACI_named_nonseismic_alias_scope_trace")
  # Existing physical gravity model for independent legacy shear witnesses.
  q("file").set_input_files(FIX/"us01-workbench-control.json");expect(q("status")).to_contain_text("Draft model loaded")
  if q("method").input_value()!="linear":q("method").select_option("linear")
  for profile,cid in [("BS5950_BS8110_LEGACY","BS.SHEAR"),("EUROCODE_EN1993_EN1992","EC.SHEAR")]:
   if profile.startswith("EUROCODE"):
    hud("settings-box");settings.get_by_label("Design basis",exact=True).select_option(profile)
    settings.get_by_label("Steel grade",exact=True).select_option("S275")
    settings.get_by_role("button",name="Apply project settings").click();expect(q("status")).to_contain_text("Project settings applied")
   actual=solve(profile)
   c=next(c for c in actual["clause_registry"]["receipts"] if c["check_id"]==cid and c["combo_id"]=="US-ULS")
   assert math.isclose(c["utilization"],actual["result"]["steel_design"]["members"]["M"]["case_checks"]["US-ULS"]["Shear UR"],abs_tol=.0005)
   select();hud("inspector-box");insp.get_by_role("button",name="Trace section",exact=True).click()
   row=q("results-explorer").locator(f'[data-clause-check="{cid}"][data-clause-case="US-ULS"]')
   expect(row).to_have_attribute("data-clause-linked","true")
   page.screenshot(path=str(a.evidence/(profile+"-source-link.png")))
   check(profile+"_same_contract_and_trace")
  # Combined stack: both selector surfaces must control one current result.
  # Switch from an actual signed station layer to a clause heat receipt and
  # back. Model mutation is unnecessary and invalidation must clear both.
  before=q("json").input_value()
  if q("overlay-toggle").get_attribute("aria-expanded")!="true":q("overlay-toggle").click()
  q("overlay-mode").select_option("station")
  expect(q("canvas-result-overlay")).to_have_value("station")
  expect(q("canvas").locator('[data-layer="result-overlay"]')).to_have_attribute("data-overlay-mode","station")
  q("canvas-result-overlay").select_option("utilization_heat")
  expect(q("overlay-mode")).to_have_value("utilization_heat")
  q("canvas-ur-labels").select_option("all")
  q("heat-legend").get_by_label("Heat map scope",exact=True).select_option("steel")
  q("heat-legend").get_by_label("Heat map case",exact=True).select_option("US-ULS")
  q("heat-legend").get_by_label("Heat map measure",exact=True).select_option("clause:EC.SHEAR")
  marker=q("canvas").locator('[data-ur-label-member="M"]')
  expect(marker).to_have_attribute("data-ur-receipt",c["receipt_id"])
  marker.click();expect(row).to_have_attribute("data-clause-linked","true")
  q("overlay-mode").select_option("station")
  expect(q("canvas-result-overlay")).to_have_value("station")
  expect(marker).to_have_count(0)
  assert q("json").input_value()==before
  check("combined_signed_and_clause_overlay_single_current_state")
  q("file").set_input_files(FIX/"us01-workbench-control.json")
  expect(q("status")).to_contain_text("Draft model loaded")
  expect(q("overlay-mode")).to_have_value("off")
  expect(q("canvas-result-overlay")).to_have_value("off")
  expect(marker).to_have_count(0)
  check("combined_overlay_state_invalidates_on_model_reload")
  assert not errors,errors
  (a.evidence/"receipt.json").write_text(json.dumps({"journeys":journeys,"count":len(journeys),"page_errors":errors,"source_scope":"Actual native-WASM member check receipts; not full code qualification."},indent=2))
  browser.close()
 server.shutdown()
if __name__=="__main__":main()
