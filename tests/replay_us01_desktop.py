"""Actual static desktop worker: opt-in US rebase, source tension replays, no fallback."""
import argparse,json,math,os,re
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright,expect
def main():
 p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
 class Handler(SimpleHTTPRequestHandler):
  def log_message(self,*args):pass
 server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(a.site.resolve())));Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
  page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]')
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  fixture=Path(__file__).parent/'fixtures/us01-workbench-control.json'
  q('file').set_input_files(fixture);expect(q('status')).to_contain_text('Draft model loaded')
  before=json.loads(q('json').input_value());assert before['code_basis']=='BS5950_BS8110_LEGACY'
  page.locator('[data-hud="settings-box"]').click();settings=q('project-settings')
  settings.get_by_label('Design basis',exact=True).select_option('AISC360_ASCE7_ACI318')
  settings.get_by_label('Steel grade',exact=True).select_option('PROJECT_UNVERIFIED')
  settings.get_by_role('button',name='Apply project settings').click();expect(q('status')).to_contain_text('US development requires')
  assert json.loads(q('json').input_value())==before
  settings.get_by_label('US jurisdiction / project design basis',exact=True).fill('Test jurisdiction, not adoption')
  settings.get_by_label('US load combination reference',exact=True).fill('AISC Companion v16 Chapter D gravity control')
  settings.get_by_role('button',name='Apply project settings').click();expect(q('status')).to_contain_text('Project settings applied')
  model=json.loads(q('json').input_value());assert model['code_basis']=='AISC360_ASCE7_ACI318' and model['load_combinations']==before['load_combinations'];assert model['members']==before['members']
  page.locator('[data-hud="settings-box"]').click() if not settings.is_visible() else None
  settings.get_by_text('AISC 360-22 tension benchmarks (D2/D3)',exact=True).click()
  tension=settings.locator('[data-us-benchmark="tension"]');picker=tension.get_by_label('AISC published tension benchmark');expect(picker.locator('option')).to_have_count(4,timeout=120000)
  checks=[]
  for cid in ('D.1','D.2','D.3','D.6'):
   for m in ('LRFD','ASD'):
    picker.select_option(cid);settings.get_by_label('AISC tension design method',exact=True).select_option(m)
    settings.get_by_role('button',name='Load AISC benchmark').click()
    settings.get_by_role('button',name='Check AISC tension').click()
    result=tension.locator('pre');expect(result).to_contain_text('"engineering_qualified": false',timeout=120000)
    r=json.loads(result.inner_text());assert r['reference']['id']==cid and r['current']['method']==m
    assert max(r['reference']['error_pct'].values())<1
    checks.append(r)
  page.screenshot(path=str(a.evidence/'AISC-tension.png'))
  settings.get_by_label('Tension demand (kN)',exact=True).fill('999999')
  settings.get_by_role('button',name='Check AISC tension').click();expect(tension.locator('pre')).to_contain_text('"status": "FAIL"',timeout=120000)
  assert json.loads(tension.locator('pre').inner_text())['reference'] is None
  settings.get_by_text('AISC 360-22 compact I-shape flexure benchmarks (F2)',exact=True).click()
  flex=settings.locator('[data-us-benchmark="flexure"]')
  pick=flex.get_by_label('AISC published flexure benchmark');expect(pick.locator('option')).to_have_count(3,timeout=120000)
  flex_checks=[]
  for cid,regime in [('F.1-1B','YIELDING'),('F.1-2B','INELASTIC_LTB'),('F.1-3B','ELASTIC_LTB')]:
   for m in ('LRFD','ASD'):
    pick.select_option(cid);flex.get_by_label('AISC flexure design method').select_option(m)
    flex.get_by_role('button',name='Load AISC flexure benchmark').click();flex.get_by_role('button',name='Check AISC flexure').click()
    pre=flex.locator('pre');expect(pre).to_contain_text('"engineering_qualified": false',timeout=120000)
    rr=json.loads(pre.inner_text());assert rr['reference']['id']==cid and rr['current']['method']==m and rr['current']['regime']==regime
    assert rr['reference']['available_error_pct']<1;flex_checks.append(rr)
  page.screenshot(path=str(a.evidence/'AISC-flexure.png'))
  flex.get_by_label('Flexural demand (kN·m)',exact=True).fill('999999');flex.get_by_role('button',name='Check AISC flexure').click()
  expect(flex.locator('pre')).to_contain_text('"status": "FAIL"');assert json.loads(flex.locator('pre').inner_text())['reference'] is None
  flex.get_by_label('Compact doubly symmetric I-shape and brace basis confirmed').uncheck();flex.get_by_role('button',name='Check AISC flexure').click()
  expect(flex.get_by_role('status')).to_contain_text('Explicitly verify compact');expect(flex.locator('pre')).to_be_empty()
  settings.get_by_text('AISC 360-22 compression and shear benchmarks (E3/G2/G6)',exact=True).click()
  eg=settings.locator('[data-us-benchmark="eg"]')
  pick=eg.get_by_label('AISC published compression or shear benchmark');expect(pick.locator('option')).to_have_count(6,timeout=120000)
  eg_checks=[]
  for cid in ('E.1C','E.1D','G.1B','G.2B','W24x55-G2.1b','G.6'):
   for m in ('LRFD','ASD'):
    pick.select_option(cid);eg.get_by_label('AISC compression/shear method').select_option(m)
    eg.get_by_role('button',name='Load AISC compression/shear benchmark').click();eg.get_by_role('button',name='Check AISC compression/shear').click()
    expect(eg.locator('pre')).to_contain_text('"engineering_qualified": false',timeout=120000)
    rr=json.loads(eg.locator('pre').inner_text());assert rr['reference']['id']==cid and rr['current']['method']==m and rr['reference']['available_error_pct']<1
    eg_checks.append(rr)
  page.screenshot(path=str(a.evidence/'AISC-compression-shear.png'))
  pick.select_option("W24x55-G2.1b");eg.get_by_label("AISC compression/shear method").select_option("LRFD")
  eg.get_by_role("button",name="Load AISC compression/shear benchmark").click()
  eg.get_by_label("Shear branch").select_option("W_MAJOR_G2_1A")
  eg.get_by_label("Clear web h/tw (optional if gross depth bound qualifies)").fill("54.6")
  eg.get_by_label("Clear web ratio source (required for explicit h/tw)").fill("Nucor Skyline p.66 W24x55")
  eg.get_by_label("E3/G scope confirmed").check()
  eg.get_by_role("button",name="Check AISC compression/shear").click()
  expect(eg.get_by_role("status")).to_contain_text("G2.1(a) clear-web limit exceeded")
  expect(eg.locator("pre")).to_be_empty()
  pick.select_option("G.6");eg.get_by_role("button",name="Load AISC compression/shear benchmark").click()

  eg.get_by_label('Compression/shear demand (kN)',exact=True).fill('999999');eg.get_by_role('button',name='Check AISC compression/shear').click()
  expect(eg.locator('pre')).to_contain_text('"status": "FAIL"');assert json.loads(eg.locator('pre').inner_text())['reference'] is None
  eg.get_by_label('E3/G scope confirmed').uncheck();eg.get_by_role('button',name='Check AISC compression/shear').click()
  expect(eg.get_by_role('status')).to_contain_text('Explicit scope confirmation');expect(eg.locator('pre')).to_be_empty()
  settings.get_by_text("ACI 318M-19 static two-anchor breakout diagnostic",exact=True).click()
  aci=settings.locator('[data-us-benchmark="aci-breakout"]')
  pk_aci=aci.get_by_label("ACI static breakout benchmark")
  expect(pk_aci.locator("option")).to_have_count(2,timeout=120000)
  aci_checks=[]
  for cid in ("ESR2691-F5-TENSION","ESR2691-F7-SHEAR"):
   pk_aci.select_option(cid);aci.get_by_role("button",name="Load ACI breakout benchmark").click()
   aci.get_by_role("button",name="Check ACI breakout diagnostic").click()
   expect(aci.locator("pre")).to_contain_text("ACI_318M_19_SI_ERRATA_NOT_RECEIVED",timeout=120000)
   rr=json.loads(aci.locator("pre").inner_text());assert rr["reference"]["id"]==cid and rr["reference"]["error_pct"]<.1 and rr["current"]["overall_anchor_status"]=="NOT_EVALUATED" and not rr["current"]["engineering_qualified"]
   aci_checks.append(rr)
   with page.expect_download() as d:aci.get_by_role("button",name="Download ACI diagnostic receipt").click()
   d.value.save_as(a.evidence/(cid+".json"))
  page.screenshot(path=str(a.evidence/"ACI-static-breakout-diagnostic.png"))
  aci.get_by_label("ACI diagnostic scope confirmed").uncheck()
  aci.get_by_role("button",name="Check ACI breakout diagnostic").click()
  expect(aci.get_by_role("status")).to_contain_text("Confirm two equal")
  expect(aci.locator("pre")).to_be_empty()
  settings.get_by_text("ACI source-specific anchor steel / pryout benchmark diagnostics",exact=True).click()
  ap=settings.locator('[data-us-benchmark="aci-product"]');picker=ap.get_by_label("ACI product benchmark")
  expect(picker.locator("option")).to_have_count(3,timeout=120000);aci_product_checks=[]
  for pid in ("ESR2691-F5-STEEL","ESR2691-F7-STEEL","ESR2691-F7-PRYOUT"):
   picker.select_option(pid);ap.get_by_role("button",name="Load ACI product benchmark").click();ap.get_by_role("button",name="Check ACI product diagnostic").click()
   expect(ap.locator("pre")).to_contain_text('"engineering_qualified": false',timeout=120000)
   rrr=json.loads(ap.locator("pre").inner_text());assert rrr["reference"]["id"]==pid and rrr["reference"]["error_pct"]<.1
   aci_product_checks.append(rrr)
   with page.expect_download() as d:ap.get_by_role("button",name="Download ACI product receipt").click()
   d.value.save_as(a.evidence/(pid+".json"))
  page.screenshot(path=str(a.evidence/"ACI-product-source-diagnostic.png"))
  settings.get_by_text("ASCE 7-22 wind / tornado velocity pressure & rooftop diagnostic",exact=True).click()
  wd=settings.locator('[data-us-benchmark="asce-wind"]');wp=wd.get_by_label("ASCE wind reference benchmark")
  expect(wp.locator("option")).to_have_count(7,timeout=120000)
  wind_checks=[]
  for wid in ("NIST-WIND-ROOF-Q","NIST-WIND-PARAPET-Q","NIST-TORNADO-Q","NIST-WIND-ROOFTOP-H","NIST-WIND-ROOFTOP-V","NIST-TORNADO-ROOFTOP-H","NIST-TORNADO-ROOFTOP-V"):
   wp.select_option(wid);wd.get_by_role("button",name="Load wind reference").click();wd.get_by_role("button",name="Check wind diagnostic").click()
   expect(wd.locator("pre")).to_contain_text('"engineering_qualified": false',timeout=120000)
   rr=json.loads(wd.locator("pre").inner_text());assert rr["reference"]["id"]==wid and rr["reference"]["error_pct"]<.15 and rr["current"]["project_load_status"]=="NOT_EVALUATED"
   wind_checks.append(rr)
   with page.expect_download() as d:wd.get_by_role("button",name="Download wind receipt").click()
   d.value.save_as(a.evidence/(wid+".json"))
  page.screenshot(path=str(a.evidence/"ASCE-wind-tornado-diagnostic.png"))
  before_wind=json.loads(q("json").input_value())
  wd.get_by_label("Optional declared area (ft²)").fill("25")
  expect(wd.get_by_role("button",name="Download wind receipt")).to_be_disabled()
  wd.get_by_label("Wind diagnostic scope confirmed").check();wd.get_by_role("button",name="Check wind diagnostic").click()
  expect(wd.locator("pre")).to_contain_text("force_magnitude",timeout=120000)
  wr=json.loads(wd.locator("pre").inner_text());assert wr["reference"] is None and math.isclose(wr["current"]["steps"]["force_magnitude"],25*41.1064896,abs_tol=1e-7)
  wd.get_by_label("Wind diagnostic units").select_option("SI")
  expect(wd.get_by_label("Wind speed (m/s)")).to_have_value("")
  wd.get_by_label("Wind speed (m/s)").fill("50");wd.get_by_label("Optional declared area (m²)").fill("2")
  wd.get_by_label("Wind diagnostic scope confirmed").check();wd.get_by_role("button",name="Check wind diagnostic").click()
  expect(wd.locator("pre")).to_contain_text("force_magnitude",timeout=120000)
  si=json.loads(wd.locator("pre").inner_text());assert si["reference"] is None and math.isclose(si["current"]["steps"]["force_magnitude"],2*.613*50**2*.85*1.5*1.1,abs_tol=1e-7)
  assert json.loads(q("json").input_value())==before_wind
  settings.get_by_text('AISC 360-22 combined axial and biaxial bending (H1)',exact=True).click()
  hp=settings.locator('[data-us-benchmark="h"]');pk=hp.get_by_label('AISC published H1 benchmark');expect(pk.locator('option')).to_have_count(3,timeout=120000)
  h_checks=[]
  for cid,clause in [('H.1B','H1-1a'),('H.3','H1-1b'),('H.4','H1-1b')]:
   for m in ('LRFD','ASD'):
    pk.select_option(cid);hp.get_by_label('H1 design method').select_option(m)
    hp.get_by_role('button',name='Load H1 benchmark').click();hp.get_by_role('button',name='Check H1 interaction').click()
    expect(hp.locator('pre')).to_contain_text('"engineering_qualified": false',timeout=120000)
    rr=json.loads(hp.locator('pre').inner_text());assert rr['reference']['id']==cid and rr['current']['method']==m and rr['current']['clause']==clause and rr['reference']['ur_error_pct']<.5
    h_checks.append(rr)
  page.screenshot(path=str(a.evidence/'AISC-interaction.png'))
  hp.get_by_label('Major moment (kN·m)',exact=True).fill('999999');hp.get_by_role('button',name='Check H1 interaction').click()
  expect(hp.get_by_role('status')).to_contain_text('Confirm H1 applicability');expect(hp.locator('pre')).to_be_empty()
  hp.get_by_label('H1 capacity and second-order basis confirmed').check();hp.get_by_role('button',name='Check H1 interaction').click()
  expect(hp.locator('pre')).to_contain_text('"status": "FAIL"');assert json.loads(hp.locator('pre').inner_text())['reference'] is None
  settings.get_by_text('AISC F3/F6/E4: local buckling, minor-axis bending and tee compression',exact=True).click()
  ex=settings.locator('[data-us-benchmark="f3-f6-e4"]');pk=ex.get_by_label('AISC F3/F6/E4 published benchmark');expect(pk.locator('option')).to_have_count(5,timeout=120000)
  extra_checks=[]
  for cid in ('F.3B','F.5','H.3-F6','H.4-F6','E.7'):
   for m in ('LRFD','ASD'):
    pk.select_option(cid);ex.get_by_label('F3/F6/E4 design method').select_option(m)
    ex.get_by_role('button',name='Load F3/F6/E4 benchmark').click();ex.get_by_role('button',name='Check F3/F6/E4').click()
    expect(ex.locator('pre')).to_contain_text('"engineering_qualified": false',timeout=120000)
    rr=json.loads(ex.locator('pre').inner_text());assert rr['reference']['id']==cid and rr['current']['method']==m and rr['reference']['available_error_pct']<1
    extra_checks.append(rr)
  page.screenshot(path=str(a.evidence/'AISC-f3-f6-e4.png'))
  ex.get_by_label('Stem depth/thickness ratio',exact=True).fill('100');ex.get_by_label('F3/F6/E4 scope confirmed').check()
  ex.get_by_role('button',name='Check F3/F6/E4').click();expect(ex.get_by_role('status')).to_contain_text('Slender tee elements');expect(ex.locator('pre')).to_be_empty()
  q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'us01-analysis.json');r=json.loads((a.evidence/'us01-analysis.json').read_text())['result']
  assert r['us_code_receipt']['engineering_qualified'] is False and r['steel_design']['status']=='NOT_EVALUATED'
  assert math.isclose(r['reactions']['A']['ULS_combos']['US-ULS']['Fy_kn'],44.,abs_tol=1e-7) and math.isclose(r['reactions']['A']['SLS_combos']['US-SERVICE']['Fy_kn'],30.,abs_tol=1e-7)
  assert all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values())
  # Actual solver transport and source custody control, NOT a verified ASTM
  # capacity benchmark: existing elastic UB fixture and deliberately declared
  # test-only strengths exercise binding, sampled actions, failure and staleness.
  if not settings.is_visible():page.locator('[data-hud="settings-box"]').click()
  settings.get_by_label('Steel grade',exact=True).select_option('ASTM A992')
  settings.get_by_role('button',name='Apply project settings').click();expect(q('status')).to_contain_text('Project settings applied')
  q('method').select_option('p_delta');expect(q('status')).to_contain_text('Analysis method changed')
  if not settings.is_visible():page.locator('[data-hud="settings-box"]').click()
  settings.get_by_text('Bind project-reviewed H1 capacities to a 3D member',exact=True).click()
  bind=settings.locator('[data-us-benchmark="h-binding"]')
  bind.get_by_label('H1 model member ID').fill('M');bind.get_by_label('H1 current ULS combination').select_option('US-ULS')
  for name,value in [('H1 available compression (kN)','1000'),('H1 available tension (kN)','1000'),('H1 available major bending (kN·m)','50'),('H1 available minor bending (kN·m)','100'),('H1 section and material reference','TEST CONTROL ONLY: elastic UB model, not ASTM product qualification'),('H1 available capacity reference','TEST CONTROL ONLY: selected strengths not published capacities'),('H1 project Chapter C basis reference','TEST CONTROL ONLY: PDelta transport, not Chapter C qualification')]:
   bind.get_by_label(name,exact=True).fill(value)
  bind.get_by_label('H1 project scope and source confirmed').check();bind.get_by_role('button',name='Bind H1 capacity record').click()
  expect(q('status')).to_contain_text('Stored project-declared H1 binding',timeout=120000)
  model=json.loads(q('json').input_value());assert model['design_opts']['us_h_bindings']['M']['US-ULS']['source_class']=='PROJECT_DECLARED_NOT_INDEPENDENTLY_VERIFIED'
  q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'us-h-model-binding-control.json');bound=json.loads((a.evidence/'us-h-model-binding-control.json').read_text())['result']
  row=bound['steel_design']['members']['M'];assert row['Status']=='FAIL' and row['Gov. UR is lower bound'] and row['engineering_qualified'] is False
  case=row['case_checks']['US-ULS'];assert case['station_count']==case['station_expected'] and case['station_count']>=5
  actual=bound['members']['M']['combo_forces']['US-ULS']['h1_concurrent_sample_actions']
  assert [s['actions'] for s in case['station_checks']]==[s['section'] for s in actual]
  assert math.isclose(row['Gov. UR'],88/50,abs_tol=1e-6)
  assert math.isclose(bound['reactions']['A']['ULS_combos']['US-ULS']['Fy_kn'],44,abs_tol=1e-6)
  q('canvas-result-overlay').select_option('utilization_heat');q('canvas-ur-labels').select_option('all')
  legend=q('heat-legend');legend.get_by_label('Heat map measure',exact=True).select_option('h1')
  label=q('canvas').locator('[data-ur-label-member="M"]');expect(label).to_be_visible(timeout=20000)
  assert math.isclose(float(label.get_attribute('data-ur-value')),row['Gov. UR'],abs_tol=1e-10)
  expect(label).to_contain_text('≥');expect(label).to_have_attribute('data-ur-status','FAIL')
  expect(q('canvas').locator('[data-layer="result-overlay"]')).to_have_attribute('data-result-identity',json.loads((a.evidence/'us-h-model-binding-control.json').read_text())['input_sha256'])
  page.screenshot(path=str(a.evidence/'AISC-h1-actual-heat.png'))
  # Explicit Oman adoption is a different source edition, not a location guess.
  # Preserve actual signed analysis, but the known US-only member check must
  # be withheld (NOT_EVALUATED), never displayed as a passing value.
  if not settings.is_visible():page.locator('[data-hud="settings-box"]').click()
  adoption=settings.get_by_label('Declared adoption reference',exact=True)
  adoption.select_option('OMAN_BUILDING_CODE_2025');expect(settings.get_by_role('status').filter(has_text='EDITION_MISMATCH')).to_be_visible()
  settings.get_by_role('button',name='Apply project settings').click();expect(q('status')).to_contain_text('Project settings applied')
  q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'us-oman-edition-mismatch-control.json')
  oman=json.loads((a.evidence/'us-oman-edition-mismatch-control.json').read_text())['result']
  oa=oman['us_code_receipt']['jurisdiction_applicability'];assert oa['status']=='EDITION_MISMATCH'
  assert oa['references']['aisc']=='360-16' and oa['references']['asce']=='7-16 with Supplement 1' and oa['references']['aci']=='318-19'
  assert oa['references']['source_pdf_sha256']=='2687cc9d9301b40a719cf57e1e130a76175eecd3eab9b94378ac1bc8718a6460'
  assert oman['reactions']==bound['reactions'] and oman['steel_design']['members']['M']['Status']=='NOT_EVALUATED'
  assert oman['steel_design']['members']['M']['Gov. UR'] is None
  assert all(v['status']=='PASS' for v in oman['equilibrium_by_combo'].values())
  page.screenshot(path=str(a.evidence/'Oman-edition-review.png'))
  if not settings.is_visible():page.locator('[data-hud="settings-box"]').click()
  settings.get_by_label('Declared adoption reference',exact=True).select_option('')
  settings.get_by_role('button',name='Apply project settings').click();expect(q('status')).to_contain_text('Project settings applied')
  q('method').select_option('linear');q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'us-h-stale-binding-control.json');stale=json.loads((a.evidence/'us-h-stale-binding-control.json').read_text())['result']['steel_design']['members']['M']
  assert stale['Status']=='NOT_EVALUATED' and stale['Gov. UR'] is None
  # Independent hand statics falsifier: simply supported 8 m, factored
  # point action 80 kN at x=3 m; capacity is test-only, not a product value.
  q('file').set_input_files(Path(__file__).parent/'fixtures/us-h1-off-quarter-control.json')
  expect(q('status')).to_contain_text('Draft model loaded')
  if q('method').input_value()!='p_delta':q('method').select_option('p_delta')
  if not settings.is_visible():page.locator('[data-hud="settings-box"]').click()
  bind=settings.locator('[data-us-benchmark="h-binding"]')
  if not bind.get_by_label('H1 model member ID').is_visible():
   settings.get_by_text('Bind project-reviewed H1 capacities to a 3D member',exact=True).click()
  bind.get_by_label('H1 model member ID').fill('M');bind.get_by_label('H1 current ULS combination').select_option('US-ULS')
  for name,value in [('H1 available compression (kN)','1000'),('H1 available tension (kN)','1000'),('H1 available major bending (kN·m)','135'),('H1 available minor bending (kN·m)','100'),('H1 section and material reference','TEST ONLY: elastic carrier'),('H1 available capacity reference','TEST ONLY: 135 kNm declared hand-check capacity'),('H1 project Chapter C basis reference','TEST ONLY: PDelta transport')]:
   bind.get_by_label(name,exact=True).fill(value)
  bind.get_by_label('H1 project scope and source confirmed').check();bind.get_by_role('button',name='Bind H1 capacity record').click()
  expect(q('status')).to_contain_text('Stored project-declared H1 binding',timeout=120000)
  q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'us-h-off-quarter-control.json')
  off=json.loads((a.evidence/'us-h-off-quarter-control.json').read_text())['result']
  cr=off['members']['M']['combo_forces']['US-ULS'];quarter=cr['signed_station_actions'];cuts=cr['h1_concurrent_sample_actions']
  assert len(quarter)==5 and [s['x_m'] for s in quarter]==[0,2,4,6,8]
  assert math.isclose(max(abs(s['section']['M_major_knm']) for s in quarter),120,abs_tol=1e-5)
  seat=[s for s in cuts if math.isclose(s['x_m'],3,abs_tol=1e-9)]
  assert {s['sample_side'] for s in seat}=={'left','right'} and all(math.isclose(abs(s['section']['M_major_knm']),150,abs_tol=1e-5) for s in seat)
  assert math.isclose(abs(seat[0]['section']['Vy_kn']-seat[1]['section']['Vy_kn']),80,abs_tol=1e-5)
  assert all(math.isclose(off['reactions'][node]['ULS_combos']['US-ULS']['Fy_kn'],v,abs_tol=1e-5) for node,v in [('A',50),('B',30)])
  oo=off['steel_design']['members']['M'];case2=oo['case_checks']['US-ULS']
  assert oo['Status']=='FAIL' and oo['Gov. UR is lower bound'] and math.isclose(oo['Gov. UR'],150/135,abs_tol=1e-6)
  assert math.isclose(case2['Gov. station_m'],3,abs_tol=1e-9) and [s['actions'] for s in case2['station_checks']]==[s['section'] for s in cuts]
  q('canvas-result-overlay').select_option('utilization_heat');q('canvas-ur-labels').select_option('all')
  q('heat-legend').get_by_label('Heat map measure',exact=True).select_option('h1')
  label=q('canvas').locator('[data-ur-label-member="M"]');expect(label).to_be_visible(timeout=20000)
  expect(label).to_contain_text('≥');expect(label).to_have_attribute('data-ur-status','FAIL')
  assert math.isclose(float(label.get_attribute('data-ur-value')),150/135,abs_tol=1e-6)
  page.screenshot(path=str(a.evidence/'AISC-h1-off-quarter-heat.png'))
  off_receipt={'quarter_only_ur':120/135,'actual_lower_bound_ur':oo['Gov. UR'],'governing_station_m':case2['Gov. station_m'],'reactions_kn':[50,30],'native_cuts':len(cuts),'status':oo['Status'],'engineering_control_only':True}
  # Cross-combination dispatch falsifier. D2 binding is imported with
  # the loadable fixture; the actual UI creates the separate H1 receipt.
  q('file').set_input_files(Path(__file__).parent/'fixtures/us-d2-h1-case-dispatch.json')
  expect(q('status')).to_contain_text('Draft model loaded')
  if q('method').input_value()!='p_delta':q('method').select_option('p_delta')
  if not settings.is_visible():page.locator('[data-hud="settings-box"]').click()
  bind=settings.locator('[data-us-benchmark="h-binding"]')
  if not bind.get_by_label('H1 model member ID').is_visible():
   settings.get_by_text('Bind project-reviewed H1 capacities to a 3D member',exact=True).click()
  bind.get_by_label('H1 model member ID').fill('M');bind.get_by_label('H1 current ULS combination').select_option('ULS-C')
  for name,value in [('H1 available compression (kN)','1000'),('H1 available tension (kN)','1000'),('H1 available major bending (kN·m)','100'),('H1 available minor bending (kN·m)','100'),('H1 section and material reference','TEST ONLY: elastic carrier'),('H1 available capacity reference','TEST ONLY: declared strengths'),('H1 project Chapter C basis reference','TEST ONLY: PDelta transport')]:
   bind.get_by_label(name,exact=True).fill(value)
  bind.get_by_label('H1 project scope and source confirmed').check();bind.get_by_role('button',name='Bind H1 capacity record').click()
  expect(q('status')).to_contain_text('Stored project-declared H1 binding',timeout=120000)
  q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'us-d2-h1-case-dispatch.json')
  dual=json.loads((a.evidence/'us-d2-h1-case-dispatch.json').read_text())['result']
  u=dual['steel_design']['members']['M'];cc=u['case_checks']
  assert u['Status']=='FAIL' and u['Gov. Combo']=='ULS-T' and not u['engineering_qualified']
  assert math.isclose(u['Gov. UR'],160/135,abs_tol=1e-7)
  assert math.isclose(cc['ULS-C']['H1 Interaction UR'],.045,abs_tol=1e-7)
  assert math.isclose(cc['ULS-T']['D2 Tension UR'],160/135,abs_tol=1e-7)
  assert cc['ULS-T']['method_checks']['H1']['Status']=='NOT_EVALUATED'
  assert all(v['status']=='PASS' for v in dual['equilibrium_by_combo'].values())
  # Exact previously retained native PDelta result, whose finite residual
  # already satisfies the independent 1e-7 action-scaled equilibrium bound.
  # Separate signed hand statics from cross-runtime parity; do not round or
  # change solver convergence. Initial browser artifact 17765641167 matched
  # these native reactions exactly (failed only the inconsistent absolute gate).
  refs={'ULS-C':(90,89.99999830550993),'ULS-T':(-160,-159.99999048649735)}
  reaction_receipt={}
  for cname,(hand,native) in refs.items():
   fx=dual['reactions']['A']['ULS_combos'][cname]['Fx_kn']
   assert math.isclose(fx,native,rel_tol=0,abs_tol=1e-10),(cname,fx,native)
   assert abs(fx-hand)<=abs(hand)*1e-7,(cname,fx,hand)
   assert dual['equilibrium_by_combo'][cname]['force_norm_kn']<=abs(hand)*1e-7
   reaction_receipt[cname]={'hand_kn':hand,'native_kn':native,'actual_kn':fx,'absolute_residual_kn':abs(fx-hand),'native_parity_abs_kn':abs(fx-native)}
  q('canvas-result-overlay').select_option('utilization_heat');q('canvas-ur-labels').select_option('all')
  q('heat-legend').get_by_label('Heat map measure',exact=True).select_option('d2')
  q('heat-legend').get_by_label('Heat map case',exact=True).select_option('ULS-T')
  label=q('canvas').locator('[data-ur-label-member="M"]');expect(label).to_be_visible(timeout=20000)
  expect(label).to_have_attribute('data-ur-status','FAIL')
  assert math.isclose(float(label.get_attribute('data-ur-value')),160/135,abs_tol=1e-7)
  page.screenshot(path=str(a.evidence/'AISC-D2-H1-dispatch.png'))
  dispatch_receipt={'status':u['Status'],'governing_case':u['Gov. Combo'],'D2_tension_ur':cc['ULS-T']['D2 Tension UR'],'H1_compression_ur':cc['ULS-C']['H1 Interaction UR'],'reactions_kn':[90,-160],'reaction_receipt':reaction_receipt,'all_equilibrium':True,'engineering_control_only':True}
  # Manufacturer geometry-only catalogue is visible under the explicit US
  # profile, not the legacy default list. Exact selection changes no loads.
  q('file').set_input_files(Path(__file__).parent/'fixtures/us-source-reference-cantilever.json')
  expect(q('status')).to_contain_text('Draft model loaded')
  premodel=json.loads(q('json').input_value())
  q('entity-kind').select_option('members');q('entity-id').fill('M')
  page.get_by_role('button',name='Select and inspect',exact=True).click()
  page.locator('[data-hud="section-catalogue-box"]').click()
  cat=q('section-catalogue');count=cat.locator('[data-cat=count]')
  expect(count).to_have_text(re.compile(r"^([1-9]\d*) of \1 sections\b"),timeout=20000)
  cat.get_by_label('Search sections').fill('Nucor Skyline')
  expect(count).to_have_text(re.compile(r"^8 of \d+ sections\b"))
  cat.locator('[data-cat=body] button').filter(has_text='W18x50').click()
  assert json.loads(q('json').input_value())==premodel
  expect(cat.locator('[data-cat=detail]')).to_contain_text('no steel resistance')
  page.screenshot(path=str(a.evidence/'US-manufacturer-catalogue.png'))
  cat.get_by_role('button',name='Apply section to M',exact=True).click()
  applied=json.loads(q('json').input_value());name='SUP-US01 | W18x50 | Nucor Skyline (elastic reference)'
  assert applied['members'][0]['section']==name and applied['grade']==premodel['grade'] and applied['interface_loads']==premodel['interface_loads']
  assert applied['metadata']['published_section_bindings'][name]=='01363d8ae5a937aa803eaed88758c331c0a36ecffd8386e3973d7e34aac9d753'
  q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'us-manufacturer-source-analysis.json')
  geom=json.loads((a.evidence/'us-manufacturer-source-analysis.json').read_text())['result']
  dd=abs(geom['node_displacements_all']['US-SERVICE']['B'][1])*1000
  hand=30*2**3/(3*205000*1000*800*.0254**4)*1000
  assert math.isclose(dd,hand,rel_tol=.001),(dd,hand)
  assert geom['steel_design']['members']['M']['Status']=='NOT_EVALUATED'
  assert all(v['status']=='PASS' for v in geom['equilibrium_by_combo'].values())
  us_geom_receipt={'selected':name,'available_geometry_rows':8,'legacy_rows':98,'service_tip_mm':dd,'hand_tip_mm':hand,'status':'NOT_EVALUATED','all_equilibrium':True}
  # ASCE source-generated basic factor preview, explicit model apply, actual FE.
  q("file").set_input_files(Path(__file__).parent/"fixtures/us-source-reference-cantilever.json")
  expect(q("status")).to_contain_text("Draft model loaded")
  page.locator('[data-hud="settings-box"]').click()
  asce=settings.locator('[data-asce-basic="true"]')
  asce.locator("summary").click()
  untouched=json.loads(q("json").input_value())
  asce.get_by_label("ASCE action type D",exact=True).select_option("D")
  asce.get_by_label("ASCE action type L",exact=True).select_option("L")
  asce.get_by_label("ASCE basic project reference",exact=True).fill("TEST ONLY cantilever gravity source control")
  asce.get_by_label("Confirm basic ASCE scope and absent actions").check()
  asce.get_by_role("button",name="Preview ASCE basic ULS").click()
  expect(asce.locator("pre")).to_contain_text("CODE_FORMULA_LRFD_BASIC",timeout=120000)
  assert json.loads(q("json").input_value())==untouched
  asce_receipt=json.loads(asce.locator("pre").inner_text())
  assert asce_receipt["engineering_qualified"] is False
  with page.expect_download() as d:asce.get_by_role("button",name="Download factor receipt").click()
  d.value.save_as(a.evidence/"ASCE-basic-factor-receipt.json")
  expect(asce.locator("[data-asce-factor-row]")).to_have_count(len(asce_receipt["rows"]))
  assert asce.locator("table").first.evaluate("(el) => el.getBoundingClientRect().width <= el.closest('details').getBoundingClientRect().width + 2")
  asce.locator("[data-asce-factor-matrix]").scroll_into_view_if_needed()
  page.screenshot(path=str(a.evidence/"ASCE-basic-preview.png"))
  asce.get_by_role("button",name="Apply preview to ULS only").click()
  expect(q("status")).to_contain_text("Applied preview to ULS only")
  generated=json.loads(q("json").input_value())
  assert generated["load_combinations"]["ULS"]==asce_receipt["combinations"]
  assert generated["load_combinations"]["SLS"]==untouched["load_combinations"]["SLS"]
  assert generated["analysis"]==untouched["analysis"] and generated["interface_loads"]==untouched["interface_loads"]
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as d:q("download-result").click()
  d.value.save_as(a.evidence/"ASCE-basic-actual-analysis.json")
  ab=json.loads((a.evidence/"ASCE-basic-actual-analysis.json").read_text())["result"]
  assert ab["us_code_receipt"]["asce_basic_factor_receipt"]["status"]=="EXACT_BASIC_LRFD_FACTOR_REPLAY"
  comparisons=[]
  for name,f in asce_receipt["combinations"].items():
   exp=10*f.get("D",0)+20*f.get("L",0)
   actual=ab["reactions"]["A"]["ULS_combos"][name]
   assert math.isclose(actual["Fy_kn"],exp,abs_tol=1e-7)
   assert math.isclose(abs(actual["Mz_knm"]),2*exp,abs_tol=1e-6)
   comparisons.append({"case":name,"hand_reaction_kn":exp,"actual_reaction_kn":actual["Fy_kn"],"hand_moment_knm":2*exp,"actual_moment_knm":abs(actual["Mz_knm"])})
  assert all(x["status"]=="PASS" for x in ab["equilibrium_by_combo"].values())
  asce_result={"comparisons":comparisons,"unchanged_service":True,"no_default_change":True,"engineering_qualified":False}
  # Exact user-visible seismic coefficient witness + actual model application.
  seismic_model=json.loads((Path(__file__).parent/"fixtures/us-source-reference-cantilever.json").read_text())
  seismic_model["interface_loads"][0]["actions_by_case"].update({"Q+":{"FZ":4.},"Q-":{"FZ":-4.}})
  seismic_model["load_combinations"]["SLS"]={"SERVICE-QPLUS":{"D":1,"L":1,"Q+":1},"SERVICE-QMINUS":{"D":1,"L":1,"Q-":1}}
  seismic_fixture=a.evidence/"ASCE-seismic-control-model.json";seismic_fixture.write_text(json.dumps(seismic_model))
  q("file").set_input_files(seismic_fixture);expect(q("status")).to_contain_text("Draft model loaded")
  page.locator('[data-hud="settings-box"]').click() if not settings.is_visible() else None
  sx=settings.locator('[data-asce-seismic="true"]');sx.locator("summary").click()
  before_seismic=json.loads(q("json").input_value())
  sx.get_by_role("button",name="Load FEMA coefficient witness (preview only)").click()
  expect(sx.locator("pre")).to_contain_text("FEMA-P2192-V1-4.5-ORDINARY",timeout=120000)
  witness=json.loads(sx.locator("pre").inner_text());assert all(x["exact_match"] for x in witness["coefficient_controls"]) and witness["vertical_match"] and witness["horizontal_match"]
  expect(sx.get_by_role("button",name="Apply ordinary seismic ULS only")).to_be_disabled()
  assert json.loads(q("json").input_value())==before_seismic
  for action_case_id,typ in (("D","D"),("L","L"),("Q+","HORIZ"),("Q-","HORIZ")):sx.get_by_label("Seismic action type "+action_case_id,exact=True).select_option(typ)
  sx.get_by_label("Seismic horizontal input basis").select_option("RAW_QE_ORDINARY")
  sx.get_by_label("Seismic vertical input basis").select_option("DERIVED_SDS_D")
  sx.get_by_label("Seismic design category").select_option("D")
  sx.get_by_label("Seismic redundancy rho").fill("1")
  sx.get_by_label("Seismic SDS").fill("1.1")
  sx.get_by_label("Seismic horizontal source reference").fill("FEMA P2192 rho 1.0; signed test actions")
  sx.get_by_label("Seismic vertical source reference").fill("ASCE 12.4.2.2 SDS 1.1")
  sx.get_by_label("Seismic project design basis").fill("TEST only, scope limited, supplemental cantilever check separate")
  sx.get_by_label("Seismic combination 6 live load factor").select_option("reduced")
  sx.get_by_label("Applicable original Lo (psf)").fill("40")
  sx.get_by_label("Garage or public assembly occupancy").select_option("no")
  sx.get_by_label("Live-load exception source").fill("FEMA residential coefficient witness")
  sx.get_by_label("Confirm limited seismic source and scope").check()
  sx.get_by_role("button",name="Preview ASCE seismic factors").click()
  expect(sx.locator("pre")).to_contain_text("CODE_FORMULA_LRFD_SEISMIC_FACTORS",timeout=120000)
  ordinary=json.loads(sx.locator("pre").inner_text());assert ordinary["ordinary_apply_eligible"] and abs(ordinary["vertical_D_multiplier"]-.22)<1e-12 and ordinary["horizontal_multiplier"]==1
  assert json.loads(q("json").input_value())==before_seismic
  with page.expect_download() as d:sx.get_by_role("button",name="Download seismic factor receipt").click()
  d.value.save_as(a.evidence/"ASCE-seismic-ordinary-factor-receipt.json")
  expect(sx.locator("[data-asce-factor-row]")).to_have_count(len(ordinary["rows"]))
  assert sx.locator("table").first.evaluate("(el) => el.getBoundingClientRect().width <= el.closest('details').getBoundingClientRect().width + 2")
  sx.locator("[data-asce-factor-matrix]").scroll_into_view_if_needed()
  page.screenshot(path=str(a.evidence/"ASCE-seismic-ordinary-preview.png"))
  # Overstrength is a separate preview; never apply to ordinary ULS globally.
  sx.get_by_label("Seismic horizontal input basis").select_option("RAW_QE_OVERSTRENGTH")
  sx.get_by_label("Seismic overstrength Omega0").fill("2.5")
  sx.get_by_label("Capacity-limited requirement (overstrength only)").select_option("no")
  sx.get_by_label("Confirm limited seismic source and scope").check()
  sx.get_by_role("button",name="Preview ASCE seismic factors").click()
  expect(sx.get_by_role("status")).to_contain_text("preview only",timeout=120000)
  over=json.loads(sx.locator("pre").inner_text());assert over["horizontal_multiplier"]==2.5 and not over["ordinary_apply_eligible"] and over["input"]["rho"] is None
  expect(sx.get_by_role("button",name="Apply ordinary seismic ULS only")).to_be_disabled()
  assert json.loads(q("json").input_value())==before_seismic
  sx.get_by_label("Seismic horizontal input basis").select_option("RAW_QE_ORDINARY")
  sx.get_by_label("Seismic redundancy rho").fill("1")
  sx.get_by_label("Confirm limited seismic source and scope").check()
  sx.get_by_role("button",name="Preview ASCE seismic factors").click()
  expect(sx.locator("pre")).to_contain_text('"ordinary_apply_eligible": true',timeout=120000)
  sx.get_by_role("button",name="Apply ordinary seismic ULS only").click()
  expect(q("status")).to_contain_text("Applied ordinary seismic ULS")
  changed=json.loads(q("json").input_value())
  assert changed["load_combinations"]["ULS"]==ordinary["combinations"] and changed["load_combinations"]["SLS"]==before_seismic["load_combinations"]["SLS"]
  assert changed["analysis"]==before_seismic["analysis"] and changed["interface_loads"]==before_seismic["interface_loads"]
  q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
  with page.expect_download() as d:q("download-result").click()
  d.value.save_as(a.evidence/"ASCE-seismic-actual-analysis.json")
  sr=json.loads((a.evidence/"ASCE-seismic-actual-analysis.json").read_text())["result"]
  assert sr["us_code_receipt"]["asce_seismic_factor_receipt"]["status"]=="EXACT_ORDINARY_SEISMIC_FACTOR_REPLAY"
  eqchecks=[]
  for name,f in ordinary["combinations"].items():
   vy=10*f.get("D",0)+20*f.get("L",0);vz=-4*f.get("Q+",0)+4*f.get("Q-",0);actual=sr["reactions"]["A"]["ULS_combos"][name]
   assert math.isclose(actual["Fy_kn"],vy,abs_tol=1e-6) and math.isclose(actual["Fz_kn"],vz,abs_tol=1e-6)
   assert math.isclose(abs(actual["Mz_knm"]),2*abs(vy),abs_tol=1e-5) and math.isclose(abs(actual["My_knm"]),2*abs(vz),abs_tol=1e-5)
   eqchecks.append({"case":name,"hand_Fy_kn":vy,"actual_Fy_kn":actual["Fy_kn"],"hand_Fz_kn":vz,"actual_Fz_kn":actual["Fz_kn"]})
  assert all(v["status"]=="PASS" for v in sr["equilibrium_by_combo"].values())
  asce_seismic_control={"source_witness":witness,"overstrength_preview":over,"statics":eqchecks,"unchanged_service":True,"no_default_change":True,"engineering_qualified":False}
  assert not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'benchmarks':checks,'flexure_benchmarks':flex_checks,'eg_benchmarks':eg_checks,'aci_breakout_benchmarks':aci_checks,'aci_product_benchmarks':aci_product_checks,'asce_wind_controls':wind_checks,'asce_basic_factor_control':asce_result,'asce_seismic_factor_control':asce_seismic_control,'h_benchmarks':h_checks,'f3_f6_e4_benchmarks':extra_checks,'h_binding_control':{'status':row['Status'],'ur':row['Gov. UR'],'station_count':case['station_count'],'source_class':case['source_class'],'stale_status':stale['Status'],'engineering_control_only':True},'off_quarter_h1_control':off_receipt,'d2_h1_case_dispatch':dispatch_receipt,'us_manufacturer_geometry_control':us_geom_receipt,'oman_adoption_control':{'status':oa['status'],'references':oa['references'],'reaction_unchanged':True,'member_status':oman['steel_design']['members']['M']['Status']},'frame_equilibrium':r['equilibrium_by_combo'],'page_errors':errors,'current_us_qualified':False},indent=2))
  b.close()
 server.shutdown()
if __name__=='__main__':main()
