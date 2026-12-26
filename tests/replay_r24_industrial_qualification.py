"""Actual isolated benchmark icon source, receipt, 12 independent recipe replays."""
import argparse, functools, http.server, json, os, threading, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
s=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start();errors=[];checks=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);ctx=b.new_context(viewport={'width':1440,'height':900},accept_downloads=True);page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(f'http://127.0.0.1:{s.server_port}/web/index.html')
  engine="document.querySelector('#engine').textContent.includes('PyNite ready')";page.wait_for_function(engine,timeout=180000);page.wait_for_function('navigator.serviceWorker.controller !== null',timeout=60000);ctx.set_offline(True);page.reload(wait_until='domcontentloaded');page.wait_for_function(engine,timeout=180000)
  page.get_by_role('button',name='3D Workbench',exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');before=q('json').input_value();method=q('method').input_value();q('benchmark-icon').click();nav=q('project-settings').locator('[data-benchmark-nav]');height=nav.evaluate('(e)=>e.getBoundingClientRect().height');assert height<=180;reachable=[]
  for i in range(nav.get_by_role('button').count()):
   btn=nav.get_by_role('button').nth(i);btn.scroll_into_view_if_needed();expect(btn).to_be_in_viewport(ratio=.5);reachable.append(btn.inner_text())
  assert len(reachable)>=14;q('project-settings').get_by_role('button',name='Independent industrial qualification',exact=True).click();panel=q('project-settings').locator('[data-industrial-qualification]');cs=panel.get_by_label('Independent source fixture');rs=panel.get_by_label('Independent qualification recipe');expect(cs.locator('option')).to_have_count(3,timeout=60000)
  def dl(loc,path):
   with page.expect_download(timeout=180000) as ev:loc.click()
   ev.value.save_as(path)
  cat=json.loads((a.site/'data/industrial_qualification_r24.json').read_text())
  for c in cat['cases']:
   cs.select_option(c['id']);f=a.evidence/(c['id']+'-frame.json');dl(panel.get_by_role('button',name='Download frame JSON',exact=True),f);assert hashlib.sha256(f.read_bytes()).hexdigest()==c['model_semantic_sha256'];assert q('json').input_value()==before
   for recipe in c['recipes']:
    rs.select_option(recipe['id']);expect(panel.get_by_role('button',name='Download qualification receipt',exact=True)).to_be_disabled();expect(panel.get_by_role('status')).not_to_contain_text('MATCH_INDEPENDENT_REFERENCE');panel.get_by_role('button',name='Run independent comparison',exact=True).click();expect(panel.get_by_role('status')).to_contain_text('MATCH_INDEPENDENT_REFERENCE',timeout=240000)
    f=a.evidence/(c['id']+'-'+recipe['id']+'.json');dl(panel.get_by_role('button',name='Download qualification receipt',exact=True),f);r=json.loads(f.read_text());assert r['comparison']=='MATCH_INDEPENDENT_REFERENCE' and r['failure_count']==0 and not r['engineering_qualified'];assert r['source_normalized_lf_sha256']==c['source_git_sha256'] and r['model_sha256']==c['model_semantic_sha256'];assert q('json').input_value()==before and q('method').input_value()==method
    if recipe['id']=='participation-hold':assert r['result']['spectrum_qualification']=='HOLD_INSUFFICIENT_PARTICIPATION'
    if recipe['id'] in ('cqc','srss'):assert all(k in r['result']['directional_peak'] for k in ('node_peak_m_rad','support_peak_kn_knm','member_end_peak_local_kn_knm'))
    checks.append({'case':c['id'],'recipe':recipe['id'],'numeric_values':r['checked_numeric_values'],'max_abs':r['maximum_absolute_difference'],'comparison':r['comparison']});print(checks[-1],flush=True)
   panel.get_by_role('status').scroll_into_view_if_needed();page.screenshot(path=a.evidence/(c['id']+'-panel.png'))
  page.once('dialog',lambda d:d.dismiss());panel.get_by_role('button',name='Load editable frame',exact=True).click();expect(panel.get_by_role('status')).to_contain_text('Load cancelled');assert q('json').input_value()==before
  page.once('dialog',lambda d:d.accept());panel.get_by_role('button',name='Load editable frame',exact=True).click();expect(q('status')).to_contain_text('Draft model loaded');assert json.loads(q('json').input_value())['project_id']==json.loads((a.evidence/(cat['cases'][-1]['id']+'-frame.json')).read_text())['project_id']
  assert len(checks)==12 and not errors,errors;(a.evidence/'receipt.json').write_text(json.dumps({'checks':checks,'page_errors':errors,'offline':True,'cancelled_load_nonmutating':True,'explicit_load':True,'benchmark_rail_height_px':height,'reachable_benchmark_buttons':reachable},indent=2));b.close()
finally:s.shutdown()
