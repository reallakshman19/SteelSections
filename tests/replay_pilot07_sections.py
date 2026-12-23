"""Cold desktop repository section selection + exact D/H disclosure, no custom input."""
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
 checks=[]
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
  page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q('json').input_value())
  fixtures=[('SUP-R02 | EA 80x80x10 | AM/SCI',11.9,False),('SUP-R02 | HEA 160 | AM (elastic reference)',30.4,True),('SUP-R02 | UPN 100 | AM (elastic reference)',10.6,True)]
  for name,kg,elastic in fixtures:q('draw-section').locator('option[value="'+name+'"]').wait_for(state='attached',timeout=60000)
  for i,(name,kg,elastic) in enumerate(fixtures):
   q('new-model').click();page.wait_for_function("""() => {const f=document.querySelector('[data-wb=json]');try{return JSON.parse(f.value).members.length===0;}catch{return false;}}""",timeout=30000)
   q('draw-section').select_option(name);q('generic-shapes').get_by_label('Repository quick shape').select_option('TWO_HOST_SPAN');f=q('generic-shape-editor');card=q('build-calculation-card');f.get_by_label('Length L (mm)',exact=True).fill('2000');f.get_by_label('Host idealization',exact=True).select_option('fixed')
   if i==0:
    card.get_by_text('Create or edit calculation preset',exact=True).click();card.get_by_label('Preset name',exact=True).fill('Unit weights');card.get_by_label('Preset self-weight',exact=True).select_option('yes');card.get_by_label('Preset separate ULS factor',exact=True).fill('1');card.get_by_label('Preset separate SLS factor',exact=True).fill('1');card.get_by_role('button',name='Save new preset',exact=True).click()
   else:card.get_by_label('Project calculation preset',exact=True).select_option('Unit weights')
   header='member_id\tload_id\tload_name\tfrom_end\tstation_mm\tinterface_kind\taction_reference\tecc_x_mm\tecc_y_mm\tecc_z_mm\tcase\tFX\tFY\tFZ\tMX\tMY\tMZ\n'
   rows=['beam\tA\tA\ti\t1000\tshoe\ttarget\t0\t0\t0\tH\t0\t-10\t\t\t\t','beam\tB\tB\ti\t500\tshoe\ttarget\t0\t0\t0\tHYDROTEST\t\t-8\t\t\t\t','beam\tC\tC\ti\t1000\tshoe\ttarget\t0\t0\t0\tD\t\t-2\t\t\t\t']
   card.get_by_label('Paste actual load register (TSV or CSV)',exact=True).fill(header+'\n'.join(rows));expect(card.get_by_text('3 valid · 0 held · 3 actual rows.',exact=True)).to_be_visible();expect(card.get_by_text('Calculated member self-weight: D and exact H (hydrotest); pasted D actions retained and added separately.',exact=True)).to_be_visible();expect(card.get_by_role('button',name='Build & Calculate',exact=True)).to_be_enabled()
   before=model();assert not before['members'] and not before['custom_sections'];page.screenshot(path=str(a.evidence/f'{i}-preview.png'));card.get_by_role('button',name='Build & Calculate',exact=True).click();expect(q('download-result')).to_be_visible(timeout=180000)
   final=model();assert final['members'][0]['section']==name and not final['custom_sections'];assert final['metadata']['published_section_bindings']=={name:'e1d91999b3bc637bff665b56f11d29e79edbc4e8a9b03f0f2dd99f84b23ec6a2'}
   with page.expect_download() as d:q('download-result').click()
   d.value.save_as(a.evidence/f'{i}-analysis.json');r=json.loads((a.evidence/f'{i}-analysis.json').read_text())['result'];assert len(r['equilibrium_by_combo'])==6 and all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values());ports=sorted(final['supports'],key=lambda x:x['xyz_m'][0]);observed=[[r['reactions'][x['port_id']]['SLS_combos'][c]['Fy_kn'] for x in ports] for c in ('SLS_D','SLS_H','SLS_HYDROTEST')];wt=kg*9.81/1000;expected=[[1+wt]*2,[5+wt]*2,[6.75,1.25]];assert all(math.isclose(x,y,abs_tol=1e-8) for aa,ee in zip(observed,expected) for x,y in zip(aa,ee)),observed
   if elastic:assert r['steel_design']['status']=='NOT_EVALUATED' and r['steel_design']['max_ur'] is None
   else:assert r['steel_design']['max_ur'] is not None
   q('undo').click();assert model()==before;q('redo').click();assert model()==final;page.screenshot(path=str(a.evidence/f'{i}-solved.png'));checks.append({'section':name,'observed_kn':observed,'expected_kn':expected,'equilibria':6,'steel_status':r['steel_design']['status'],'no_custom_setup':True,'atomic_undo_redo':True});(a.evidence/'receipt.json').write_text(json.dumps(checks,indent=2))
  assert not errors,errors;b.close()
 server.shutdown();print(json.dumps(checks,indent=2))
if __name__=='__main__':main()
