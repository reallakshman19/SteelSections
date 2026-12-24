"""Actual static desktop worker: opt-in US rebase, source tension replays, no fallback."""
import argparse,json,math,os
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
  picker=settings.get_by_label('AISC published tension benchmark');expect(picker.locator('option')).to_have_count(4,timeout=120000)
  checks=[]
  for cid in ('D.1','D.2','D.3','D.6'):
   for m in ('LRFD','ASD'):
    picker.select_option(cid);settings.get_by_label('AISC tension design method',exact=True).select_option(m)
    settings.get_by_role('button',name='Load AISC benchmark').click()
    settings.get_by_role('button',name='Check AISC tension').click()
    result=settings.locator('pre');expect(result).to_contain_text('"engineering_qualified": false',timeout=120000)
    r=json.loads(result.inner_text());assert r['reference']['id']==cid and r['current']['method']==m
    assert max(r['reference']['error_pct'].values())<1
    checks.append(r)
  page.screenshot(path=str(a.evidence/'AISC-tension.png'))
  settings.get_by_label('Tension demand (kN)',exact=True).fill('999999')
  settings.get_by_role('button',name='Check AISC tension').click();expect(settings.locator('pre')).to_contain_text('"status": "FAIL"',timeout=120000)
  assert json.loads(settings.locator('pre').inner_text())['reference'] is None
  q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'us01-analysis.json');r=json.loads((a.evidence/'us01-analysis.json').read_text())['result']
  assert r['us_code_receipt']['engineering_qualified'] is False and r['steel_design']['status']=='NOT_EVALUATED'
  assert math.isclose(r['reactions']['A']['ULS_combos']['US-ULS']['Fy_kn'],44.,abs_tol=1e-7) and math.isclose(r['reactions']['A']['SLS_combos']['US-SERVICE']['Fy_kn'],30.,abs_tol=1e-7)
  assert all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values())
  assert not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'benchmarks':checks,'frame_equilibrium':r['equilibrium_by_combo'],'page_errors':errors,'current_us_qualified':False},indent=2))
  b.close()
 server.shutdown()
if __name__=='__main__':main()
