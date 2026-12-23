"""Public synthetic dimensions: actual R02 quick-shape UI and WASM solve, not project qualification."""
from pathlib import Path
import argparse,json,os,math
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from threading import Thread
from playwright.sync_api import sync_playwright,expect

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--site',type=Path,required=True);parser.add_argument('--evidence',type=Path,required=True);args=parser.parse_args();p=args.evidence;p.mkdir(parents=True,exist_ok=True)
 class Handler(SimpleHTTPRequestHandler):
  def log_message(self,*args):pass
 server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(args.site.resolve())));Thread(target=server.serve_forever,daemon=True).start()
 errors=[];rows=[]
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
  page=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True);page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
  page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q('json').input_value())
  q('draw-section').locator('option[value="UB 203x133x25"]').wait_for(state='attached',timeout=60000)
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  cases=[
    ('OVERHEAD_T',{'Height H':800,'Full beam width L':1800},3,1),
    ('FLOOR_CHAIR',{'Height H':800,'Length L':1800},2,2),
    ('OVERHEAD_CHAIR',{'Height H':800,'Length L':1800},2,2),
    ('TWO_HOST_SPAN',{'Length L':1800},1,2),
    ('BRACED_WALL_ARM',{'Brace host drop H':800,'Wall to brace toe L':1600,'Beam overhang beyond toe O':300},3,2),
    ('DOUBLE_BRACED_WALL_ARM',{'Brace host drop H':800,'Wall to brace toe L':1600,'Beam overhang beyond toe O':300,'Arm centreline separation S':600},6,4)]
  for shape,dims,nmembers,nsupports in cases:
   q('new-model').click();assert not model()['members'];q('draw-section').select_option('UB 203x133x25')
   q('generic-shapes').get_by_label('Repository quick shape').select_option(shape);f=q('generic-shape-editor')
   for name,v in dims.items():f.get_by_label(name+' (mm)',exact=True).fill(str(v))
   f.get_by_label('Host idealization',exact=True).select_option('fixed')
   if 'BRACED' in shape:
    f.get_by_role('button',name='Create editable support',exact=True).click();expect(q('status')).to_contain_text('Choose explicit brace');assert not model()['members']
    f.get_by_label('Brace bending-end intent',exact=True).select_option('rigid')
   f.get_by_role('button',name='Create editable support',exact=True).click();m=model();assert len(m['members'])==nmembers and len(m['supports'])==nsupports,(shape,len(m['members']),len(m['supports']))
   assert all(x['section']=='UB 203x133x25' for x in m['members'])
   if shape=='DOUBLE_BRACED_WALL_ARM':
    assert {round(x['zi_m'],9) for x in m['members']}=={-.3,.3}
    assert all(x['zi_m']==x['zj_m'] for x in m['members'])
   if 'BRACED' in shape:assert all(not x['pinned'] and not any(x['releases_i']) for x in m['members'] if x['role']=='brace')
   beam=next(x for x in m['members'] if x['role']=='beam');q('entity-kind').select_option('members');q('entity-id').fill(beam['id']);q('find-entity').click();page.locator('[data-hud="member-loads-box"]').click()
   loads=q('member-loads');loads.get_by_role('button',name='Add member load',exact=True).click();loads.get_by_label('Station (mm)',exact=True).fill('100');loads.get_by_label('D FY (kN)',exact=True).fill('-1');loads.get_by_role('button',name='Apply member load',exact=True).click();expect(q('status')).to_contain_text('Saved load')
   page.locator('[data-hud="settings-box"]').click();settings=q('project-settings');settings.get_by_label('Include self-weight',exact=True).select_option('no');settings.get_by_label('Load combination basis',exact=True).select_option('explicit');settings.get_by_text('Stage separate checks from actual load cases',exact=True).click();settings.get_by_role('button',name='Select all actual cases').click();settings.get_by_label('Separate ULS factor',exact=True).fill('1');settings.get_by_label('Separate SLS factor',exact=True).fill('1');settings.get_by_role('button',name='Stage selected separate combinations').click();settings.get_by_role('button',name='Apply project settings').click()
   q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
   with page.expect_download() as d:q('download-result').click()
   d.value.save_as(p/(shape+'.json'));r=json.loads((p/(shape+'.json')).read_text())['result'];assert len(r['equilibrium_by_combo'])==2 and all(x['status']=='PASS' for x in r['equilibrium_by_combo'].values())
   assert math.isclose(sum(x['ULS_combos']['ULS_D']['Fy_kn'] for x in r['reactions'].values()),1,abs_tol=1e-8)
   page.screenshot(path=str(p/(shape+'.png')));rows.append({'shape':shape,'members':nmembers,'supports':nsupports,'equilibrium':2,'signed_global_reaction_sum_kn':sum(x['ULS_combos']['ULS_D']['Fy_kn'] for x in r['reactions'].values())})
  assert not errors,errors;(p/'R02-shape-browser-receipt.json').write_text(json.dumps({'rows':rows,'page_errors':errors},indent=2));print(json.dumps(rows));browser.close()
 server.shutdown()
if __name__=='__main__':main()
