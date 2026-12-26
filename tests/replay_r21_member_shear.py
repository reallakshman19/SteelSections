"""Exact static WASM browser journey: R21 source controls, actual member receipt and stale/rebind."""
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
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');expect(q('solve')).to_be_visible(timeout=120000)
  def solve(name):
   q('solve').click();expect(q('status')).to_contain_text('Analysis returned',timeout=180000)
   with page.expect_download() as dl:q('download-result').click()
   f=a.evidence/(name+'.json');dl.value.save_as(f);r=json.loads(f.read_text());assert all(x['status']=='PASS' for x in r['result']['equilibrium_by_combo'].values());return r
  def load(name):
   page.get_by_role('button',name='Open benchmark library').click();page.get_by_role('button',name=name,exact=True).click();expect(q('status')).to_contain_text('R21 source-scope shear control')
  def channel(r):return r['result']['steel_design']['members']['M']['g2_case_checks']['G2-ULS']
  def roundhss(r):return r['result']['steel_design']['members']['M']['additional_member_case_checks']['G2-ULS']['G5']
  def heat(r,cid):
   receipt=next(x for x in r['clause_registry']['receipts'] if x['check_id']==cid and x['entity_id']=='M')
   q('canvas-result-overlay').select_option('utilization_heat');q('canvas-ur-labels').select_option('all');q('heat-legend').get_by_label('Heat map case',exact=True).select_option('G2-ULS');q('heat-legend').get_by_label('Heat map measure',exact=True).select_option('clause:'+cid)
   label=q('canvas').locator('[data-ur-label-member="M"]');expect(label).to_have_attribute('data-ur-receipt',receipt['receipt_id']);label.click();register=q('results-explorer').locator('[data-clause-register="true"]');expect(register.locator(f'[data-clause-check="{cid}"][data-clause-case="G2-ULS"]')).to_have_attribute('data-clause-linked','true');return register
  load('R21 channel shear reference');r=solve('channel');c=channel(r);assert c['Status']=='REVIEW' and math.isclose(c['Gov. UR'],150/162,rel_tol=1e-10);reg=heat(r,'US.G2.MAJOR');expect(reg.locator('[data-clause-step="cv1"]')).to_be_visible();page.screenshot(path=a.evidence/'channel-heat.png')
  # All published and hand source comparisons through the production worker.
  page.get_by_role('button',name='Open benchmark library').click();panel=q('project-settings').locator('[data-us-benchmark="r21-shear"]');panel.locator('summary').click();expect(panel.get_by_role('button',name='Load R21 shear benchmark')).to_be_enabled(timeout=120000);before=q('json').input_value();rows=[]
  keys=panel.get_by_label('R21 shear benchmark').locator('option').evaluate_all('(xs)=>xs.map(x=>x.value)')
  for k in keys:
   for m in ('LRFD','ASD'):
    panel.get_by_label('R21 shear benchmark').select_option(k);panel.get_by_label('R21 comparison method').select_option(m);panel.get_by_role('button',name='Load R21 shear benchmark').click();panel.get_by_role('button',name='Check R21 shear benchmark').click();expect(panel.get_by_role('status')).to_contain_text('Current R21 source comparison',timeout=120000)
    x=json.loads(panel.locator('pre').text_content());assert x['case_id']==k and x['error_pct']<.21 and x['current']['engineering_qualified'] is False;rows.append(x)
  assert len(rows)==20 and q('json').input_value()==before;(a.evidence/'source-comparisons.json').write_text(json.dumps(rows,indent=2));page.screenshot(path=a.evidence/'source-controls.png')
  # Load actual round HSS source-bound overload and trace to exact clause inputs.
  load('R21 round HSS shear reference');rr=solve('round-hss');hh=roundhss(rr);assert hh['Status']=='FAIL' and math.isclose(hh['Gov. UR'],1.01,rel_tol=1e-10);reg=heat(rr,'US.G5');expect(reg.locator('[data-clause-step="fcr_b"]')).to_be_visible();page.screenshot(path=a.evidence/'g5-fail-heat.png')
  # Actual load edit leaves old source stale, current source form rebind.
  raw=json.loads(q('json').input_value());raw['interface_loads'][0]['actions_by_case']['L']['FZ']*=.5;fp=a.evidence/'edited-input.json';fp.write_text(json.dumps(raw));q('file').set_input_files(fp);expect(q('status')).to_contain_text('Draft model loaded');held=solve('stale');assert roundhss(held)['Status']=='NOT_EVALUATED' and 'stale' in roundhss(held)['reason'].lower()
  page.get_by_role('button',name='Open benchmark library').click();binder=q('project-settings').locator('[data-us-benchmark="member-binding"]');binder.locator('summary').click();binder.get_by_label('Scoped member ID').fill('M');binder.get_by_label('Scoped member ULS combination').select_option('G2-ULS');binder.get_by_label('Scoped member check').select_option('G5');binder.get_by_role('button',name='Copy actual custom geometry and E').click();binder.get_by_label('Source yield strength (MPa)').fill(str(50*6.894757293168361));binder.get_by_label('Actual rolled member product reference').fill('Explicit source A500 round HSS geometry');binder.get_by_label('Material grade / properties reference').fill('Explicit A500 Grade C source declaration');binder.get_by_label('Scoped member source confirmed').check();binder.get_by_role('button',name='Bind selected member clause').click();expect(q('status')).to_contain_text('Stored source-declared G5 binding',timeout=120000);re=solve('rebound');assert roundhss(re)['Status']=='REVIEW' and math.isclose(roundhss(re)['Gov. UR'],.505,rel_tol=1e-9);assert re['result']['reactions']==held['result']['reactions'] and not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'published_hand_controls':len(rows),'published':sum(x['source_class']=='PUBLISHED_WORKED_EXAMPLE' for x in rows),'channel_ur':c['Gov. UR'],'g5_fail_ur':hh['Gov. UR'],'g5_rebound_ur':roundhss(re)['Gov. UR'],'actual_heat_links':2,'stale_held':True,'explicit_ui_rebind':True,'unchanged_native_reactions':True,'errors':errors},indent=2));b.close()
finally:server.shutdown()
