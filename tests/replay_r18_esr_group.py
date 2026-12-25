"""Actual browser native ESR combined-anchor result, heat-map and rebind."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html')
  page.get_by_role('button',name='3D Workbench',exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');expect(q('solve')).to_be_visible(timeout=120000)
  page.get_by_role('button',name='Open benchmark library').click();page.get_by_role('button',name='ACI combined anchor group reference').click();expect(q('status')).to_contain_text('R18 synthetic combined anchor control')
  def solve(name):
   q('solve').click();expect(q('status')).to_contain_text('Analysis returned',timeout=180000)
   with page.expect_download() as dl:q('download-result').click()
   f=a.evidence/(name+'.json');dl.value.save_as(f);r=json.loads(f.read_text());assert all(x['status']=='PASS' for x in r['result']['equilibrium_by_combo'].values());return r
  def case(r):return r['result']['component_design']['connections']['S']['aci_base_limit_cases']['G2-ULS']
  r=solve('current');c=case(r);assert c['status']=='FAIL' and c['steps']['tension_ratio']<1 and c['steps']['shear_ratio']<1 and c['ur']>1
  checks={v['check_id']:v for v in r['clause_registry']['receipts'] if v['entity_id']=='S' and v['combo_id']=='G2-ULS'}
  for k in ('US.ACI.INTERACTION','US.ACI.TENSION','US.ACI.SHEAR','US.ACI.STEEL.TENSION','US.ACI.STEEL.SHEAR','US.ACI.PRYOUT','US.ACI.PULLOUT','US.ACI.SPLITTING'):assert k in checks
  assert checks['US.ACI.PULLOUT']['utilization'] is None and checks['US.ACI.PULLOUT']['applicability']=='SOURCE_PRODUCT_NOT_APPLICABLE'
  q('canvas-result-overlay').select_option('utilization_heat');q('canvas-ur-labels').select_option('all');q('heat-legend').get_by_label('Heat map scope',exact=True).select_option('aci_breakout')
  q('heat-legend').get_by_label('Heat map case',exact=True).select_option('G2-ULS');q('heat-legend').get_by_label('Heat map measure',exact=True).select_option('clause:US.ACI.INTERACTION')
  label=q('canvas').locator('[data-ur-label-member="S"]');expect(label).to_have_attribute('data-ur-receipt',checks['US.ACI.INTERACTION']['receipt_id']);label.click()
  expect(q('results-explorer').locator('[data-clause-check="US.ACI.INTERACTION"][data-clause-case="G2-ULS"]')).to_have_attribute('data-clause-linked','true')
  expect(q('results-explorer')).to_contain_text('Signed structure-on-host force');page.screenshot(path=a.evidence/'combined-fail.png')
  # Run eight immutable validation records through actual WASM; model stays intact.
  before=q('json').input_value();page.locator('[data-hud="settings-box"]').click();source=q('project-settings').locator('[data-us-benchmark="aci-esr-group"]');source.locator('summary').click();expect(source.get_by_role('button',name='Load ESR group benchmark')).to_be_enabled(timeout=120000)
  source_rows=[]
  for option in source.get_by_label('ESR group benchmark').locator('option').all():
   key=option.get_attribute('value');source.get_by_label('ESR group benchmark').select_option(key);source.get_by_role('button',name='Load ESR group benchmark').click();source.get_by_role('button',name='Check ESR group benchmark').click();expect(source.get_by_role('status')).to_contain_text('Current ESR source comparison',timeout=120000)
   row=json.loads(source.locator('pre').text_content());assert row['case_id']==key and row['error_pct']<.1;source_rows.append(row)
  assert len(source_rows)==8 and q('json').input_value()==before
  (a.evidence/'source-comparisons.json').write_text(json.dumps(source_rows,indent=2))
  page.locator('[data-hud="settings-box"]').click()
  # Editing a real load invalidates the bound source. Then explicitly rebind
  # via the production form, not a fabricated solver response.
  raw=json.loads(q('json').input_value());raw['interface_loads'][0]['actions_by_case']['L']['FX']=-3.;f=a.evidence/'edited-input.json';f.write_text(json.dumps(raw));q('file').set_input_files(f);expect(q('status')).to_contain_text('Draft model loaded')
  held=solve('stale');assert case(held)['status']=='NOT_EVALUATED' and 'stale' in case(held)['reason'].lower()
  page.locator('[data-hud="settings-box"]').click();panel=q('project-settings').locator('[data-us-benchmark="aci-base-limits"]');panel.locator('summary').click()
  panel.get_by_label('Base limit support').select_option('S');panel.get_by_label('Base limit named ULS').select_option('G2-ULS');panel.get_by_label('Base limit kind').select_option('ESR_GROUP')
  for label,value in [('Base host min X (m)','-.08'),('Base host max X (m)','.20'),('Base host min Z (m)','-.25'),('Base host max Z (m)','.25'),('Base host depth (mm)','120'),('Base host top Y (m)','0'),('Concrete cylinder strength MPa','35'),('Global anchor X,Z centres (m); semicolon-separated','0,-.05;0,.05'),('Reviewed governing group capacities / product reference','Synthetic pinned ESR2691 table source'),('Base host / clause source reference','ACI 318M-19 / ESR source; synthetic'),('Base sole concentric load path reference','Actual fixed reaction port A, synthetic')]:panel.get_by_label(label,exact=True).fill(value)
  panel.get_by_label('Base anchor shear direction').select_option('-X');panel.get_by_label('ESR concrete service condition').select_option('CRACKED')
  panel.get_by_label('ESR exact two FH II 12 S M8 anchors, equal participation').check();panel.get_by_label('ESR Condition B, normal-weight concrete, no supplementary reinforcement').check()
  panel.get_by_label('Base action scope L').select_option('NONSEISMIC');panel.get_by_label('Base nonseismic source reference').fill('Synthetic static nonseismic')
  expect(panel.get_by_label('Governing group tension strength kN')).to_be_disabled();expect(panel.get_by_label('Governing group directional shear strength kN')).to_be_disabled()
  panel.get_by_label('Base isolated scope confirmed').check();panel.get_by_role('button',name='Bind isolated base limit').click();expect(q('status')).to_contain_text('Stored source-declared ACI base limit',timeout=120000)
  re=solve('rebound');v=case(re);assert v['status']=='REVIEW' and v['ur']<1 and v['shear_kn']==3 and v['source_product']['overall_anchor_status']=='NOT_EVALUATED'
  assert re['result']['reactions']==held['result']['reactions'];assert not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'actual_combined_failure':True,'individual_ratios_below_one':True,'source_scope_and_heat_link':True,'stale_held':True,'explicit_form_rebind':True,'no_user_capacity_override':True,'eight_source_controls':len(source_rows),'unchanged_native_reactions':True,'initial_ur':c['ur'],'rebound_ur':v['ur'],'errors':errors},indent=2));b.close()
finally:server.shutdown()
