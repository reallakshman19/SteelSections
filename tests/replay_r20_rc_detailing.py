"""Actual desktop browser R20 source binding, edits, stale and native invariance."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[]
def same_native(a,b):
 for k in ('nodes','elements','signed_reactions','soil_contact','equilibrium','supports','section_samples'):assert a[k]==b[k],k
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
  page.on('pageerror',lambda e:errors.append(str(e)));page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  page.get_by_role('button',name='3D Workbench',exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q('json').input_value())
  q('file').set_input_files(a.site/'data/examples/T1_2Tier_Rack_BS5950.json');expect(q('status')).to_contain_text('Draft model loaded');before=model()
  page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="foundation-rebar-box"]').click();shell=q('trench-shell');shell.locator('summary').first.click()
  def load(name):
   shell.get_by_label('Trench shell benchmark').select_option(name);shell.get_by_role('button',name='Load shell benchmark',exact=True).click();expect(shell.get_by_label('Enable source-bound RC detailing review')).to_be_checked()
  def solve(name):
   shell.get_by_role('button',name='Solve current trench shell',exact=True).click();expect(shell.get_by_role('status')).to_contain_text('REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL',timeout=240000)
   with page.expect_download(timeout=60000) as dl:shell.get_by_role('button',name='Download shell receipt JSON',exact=True).click()
   f=a.evidence/(name+'.json');dl.value.save_as(f);r=json.loads(f.read_text());assert r['equilibrium']['status']=='PASS' and model()==before
   assert r['rc_detailing']['source_input_sha256']==r['input_sha256'];return r
  def setup():
   s=shell.get_by_text('Shell inputs & optional design',exact=True).locator('..')
   if not s.evaluate('(x)=>x.open'):s.locator('summary').first.click()
  def detail():
   setup();x=shell.locator('[data-trench-rc-detailing]');
   if not x.evaluate('(e)=>e.open'):x.locator('summary').first.click()
   return x
  def pm():
   setup();x=shell.locator('[data-trench-rc-combined]');
   if not x.evaluate('(e)=>e.open'):x.locator('summary').first.click()
   return x
  def rebind():detail().get_by_role('button',name='Bind current detailing source').click();expect(detail()).to_contain_text('Bound current geometry')
  load('detailing');r=solve('strength');d=r['rc_detailing'];assert d['status']=='FAIL_BOUNDED_DETAILING_SCREEN';assert d['regions']['base']['cover']['x']['positive']['actual']==40.45;assert d['regions']['base']['minimum_steel']['y']['negative']['limit']==540
  expect(shell.get_by_role('heading',name='ACI source-bound RC detailing review')).to_be_visible();page.screenshot(path=a.evidence/'strength-fail.png')
  x=pm();x.get_by_label('PM x +z centroid depth (mm)',exact=True).fill('60');x.get_by_label('PM x -z centroid depth (mm)',exact=True).fill('84');x.get_by_label('PM y -z centroid depth (mm)',exact=True).fill('105');x.get_by_label('PM y -z bar spacing (mm)',exact=True).fill('200')
  expect(shell.get_by_role('button',name='Download shell receipt JSON',include_hidden=True)).to_be_disabled()
  stale=solve('strength-stale');assert stale['rc_detailing']['status']=='NOT_EVALUATED' and 'stale' in stale['rc_detailing']['reason']
  x=detail();dd=x.get_by_text('Selected full-yield straight tension development',exact=True).locator('..')
  if not dd.evaluate('(e)=>e.open'):dd.locator('summary').click()
  x.get_by_label('Development continuous length minus (mm)',exact=True).fill('650');rebind();rr=solve('strength-rebound');same_native(stale,rr)
  assert rr['rc_detailing']['status']=='REVIEW_INCOMPLETE_DETAILING_ONLY' and rr['rc_detailing']['counts']['failed']==0
  page.screenshot(path=a.evidence/'strength-rebound.png')
  shell.get_by_role('button',name='Save shell input snapshot',exact=True).click();expect(q('status')).to_contain_text('Shell input snapshot saved');after=model();assert after['metadata']['trench_shell_review']['shell']['rc_detailing']==rr['inputs']['shell']['rc_detailing']
  q('undo').click();assert model()==before
  load('detailing_service');s=solve('service');a0=s['rc_detailing']['service_spacing'];assert a0['status']=='FAIL_BOUNDED_DETAILING_SCREEN' and math.isclose(a0['limit'],278.875,abs_tol=1e-8)
  pm().get_by_label('PM x +z bar spacing (mm)',exact=True).fill('200');st=solve('service-stale');assert st['rc_detailing']['status']=='NOT_EVALUATED'
  rebind();ss=solve('service-rebound');same_native(st,ss);s2=ss['rc_detailing']['service_spacing'];assert s2['status']=='REVIEW_BOUNDED_DETAILING_SCREEN' and s2['actual']==200
  page.screenshot(path=a.evidence/'service-rebound.png');assert not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'initial_strength_verdict':d['status'],'rebound_strength_verdict':rr['rc_detailing']['status'],'strength_failed_count_before':d['counts']['failed'],'strength_failed_count_after':rr['rc_detailing']['counts']['failed'], 'service_spacing_limit_mm':a0['limit'],'service_before_mm':a0['actual'],'service_after_mm':s2['actual'],'two_actual_edited_shell_sources':True,'stale_hold_twice':True,'exact_native_unchanged_after_source_rebind':True,'save_undo_exact':True,'frame_unchanged':True,'page_errors':errors},indent=2));b.close()
finally:server.shutdown()
