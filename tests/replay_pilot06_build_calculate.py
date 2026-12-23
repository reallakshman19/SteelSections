"""Actual desktop one-card draft and full-case coverage control."""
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
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
  page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
  page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q('json').input_value())
  q('draw-section').locator('option[value="UB 203x133x25"]').wait_for(state='attached',timeout=60000)
  q('new-model').click()
  page.wait_for_function("""() => {const field=document.querySelector('[data-wb=json]');try{return !!field?.value?.trim()&&JSON.parse(field.value).schema==='steel-sections/workbench-v2';}catch{return false;}}""",timeout=30000)
  q('draw-section').select_option('UB 203x133x25')
  q('generic-shapes').get_by_label('Repository quick shape').select_option('TWO_HOST_SPAN')
  f=q('generic-shape-editor');card=q('build-calculation-card')
  f.get_by_label('Length L (mm)',exact=True).fill('2000');f.get_by_label('Host idealization',exact=True).select_option('fixed')
  card.get_by_text('Create or edit calculation preset',exact=True).click();card.get_by_label('Preset name',exact=True).fill('Unit test no self-weight')
  card.get_by_label('Preset self-weight',exact=True).select_option('no');card.get_by_label('Preset separate ULS factor',exact=True).fill('1')
  card.get_by_role('button',name='Save new preset',exact=True).click();expect(card.get_by_role('button',name='Build & Calculate',exact=True)).to_be_disabled();expect(card.get_by_text('Enter an explicit finite SLS factor.',exact=True)).to_be_visible()
  card.get_by_label('Preset separate SLS factor',exact=True).fill('1');card.get_by_role('button',name='Save new preset',exact=True).click();expect(card.get_by_label('Project calculation preset',exact=True)).to_have_value('Unit test no self-weight')
  before=model();assert not before['members']
  header='member_id\tload_id\tload_name\tfrom_end\tstation_mm\tinterface_kind\taction_reference\tecc_x_mm\tecc_y_mm\tecc_z_mm\tcase\tFX\tFY\tFZ\tMX\tMY\tMZ\n'
  text=header+'beam\tA\tA\ti\t1000\tshoe\ttarget\t0\t0\t0\tOPER_A\t0\t-10\t\t\t\t\nunknown\tB\tB\ti\t500\tshoe\ttarget\t0\t0\t0\tOPER_B\t\t-8\t\t\t\t'
  card.get_by_label('Paste actual load register (TSV or CSV)',exact=True).fill(text)
  expect(card.get_by_text('1 valid · 1 held · 2 actual rows.',exact=True)).to_be_visible()
  expect(card.get_by_role('button',name='Build & Calculate',exact=True)).to_be_disabled();assert model()==before
  card.get_by_role('button',name='Edit line 3',exact=True).click();card.get_by_label('Edit Shape member key',exact=True).select_option('beam');card.get_by_role('button',name='Confirm edited row',exact=True).click()
  expect(card.get_by_text('2 valid · 0 held · 2 actual rows.',exact=True)).to_be_visible()
  expect(card.get_by_role('button',name='Build & Calculate',exact=True)).to_be_enabled();assert model()==before
  page.screenshot(path=str(a.evidence/'01-reviewed.png'))
  card.get_by_role('button',name='Build & Calculate',exact=True).click();expect(q('download-result')).to_be_visible(timeout=180000)
  final=model();assert len(final['members'])==1 and len(final['supports'])==2 and len(final['interface_loads'])==2
  assert final['load_combinations']=={'ULS':{'ULS_OPER_A':{'OPER_A':1},'ULS_OPER_B':{'OPER_B':1}},'SLS':{'SLS_OPER_A':{'OPER_A':1},'SLS_OPER_B':{'OPER_B':1}}};assert final['interface_loads'][0]['actions_by_case']['OPER_A']['FX']==0
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'analysis.json');result=json.loads((a.evidence/'analysis.json').read_text())['result'];assert len(result['equilibrium_by_combo'])==4 and all(x['status']=='PASS' for x in result['equilibrium_by_combo'].values())
  ports=sorted(final['supports'],key=lambda x:x['xyz_m'][0]);reaction=[[result['reactions'][x['port_id']]['SLS_combos'][name]['Fy_kn'] for x in ports] for name in ('SLS_OPER_A','SLS_OPER_B')]
  assert all(math.isclose(v,e,abs_tol=1e-8) for actual,expected in zip(reaction,[[5,5],[6.75,1.25]]) for v,e in zip(actual,expected)),reaction
  q('undo').click();assert model()==before;q('redo').click();assert model()==final
  page.screenshot(path=str(a.evidence/'02-committed.png'))
  q('new-model').click();q('generic-shapes').get_by_label('Repository quick shape').select_option('OVERHEAD_T');card=q('build-calculation-card')
  assert card.get_by_label('Project calculation preset',exact=True).locator('option[value="Unit test no self-weight"]').count()==1
  assert card.get_by_label('Project calculation preset',exact=True).input_value()==''
  assert not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'held_no_mutation':True,'explicit_both_factors':True,'case_reactions_kn':reaction,'expected_kn':[[5,5],[6.75,1.25]],'equilibrium':4,'single_undo_redo':True,'preset_retained_not_auto_selected':True,'page_errors':errors},indent=2));b.close()
 server.shutdown()
if __name__=='__main__':main()
