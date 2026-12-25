"""Actual static browser control: rolled flange datum, supported split and legacy pin rejection."""
import argparse,json,math,os
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from threading import Thread
from playwright.sync_api import sync_playwright,expect

def main():
 p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
 class Handler(SimpleHTTPRequestHandler):
  def log_message(self,*args):pass
 server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=a.site.resolve()));Thread(target=server.serve_forever,daemon=True).start();errors=[]
 try:
  with sync_playwright() as pw:
   b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q('json').input_value())
   q('draw-section').locator('option[value="UB 203x133x25"]').wait_for(state='attached',timeout=60000);q('draw-section').select_option('UB 203x133x25');q('generic-shapes').get_by_label('Repository quick shape').select_option('WALL_CANTILEVER');f=q('generic-shape-editor');f.get_by_label('Length L (mm)',exact=True).fill('2000');f.get_by_label('Host idealization',exact=True).select_option('fixed');f.get_by_role('button',name='Create editable support').click();m=model()['members'][0];port=m['ni_port']
   page.locator('[data-hud="member-loads-box"]').click();loads=q('member-loads');loads.get_by_role('button',name='Add member load',exact=True).click();loads.get_by_label('Station (mm)',exact=True).fill('500');btn=loads.get_by_role('button',name='Top flange (',exact=False);expect(btn).to_contain_text('101.6');btn.click();loads.get_by_label('D FX (kN)',exact=True).fill('10');loads.get_by_label('D FY (kN)',exact=True).fill('0');page.screenshot(path=str(a.evidence/'01-flange.png'));loads.get_by_role('button',name='Apply member load',exact=True).click();expect(q('status')).to_contain_text('Saved load');l=model()['interface_loads'][0];assert l['action_reference']=='interface' and l['actions_by_case']['D']=={'FX':10,'FY':0};assert math.isclose(l['eccentricity_xyz_m'][1],.1016,abs_tol=1e-12)
   page.locator('[data-hud="settings-box"]').click();settings=q('project-settings');settings.get_by_label('Include self-weight',exact=True).select_option('no');settings.get_by_label('Load combination basis',exact=True).select_option('explicit');settings.get_by_text('Stage separate checks from actual load cases',exact=True).click();settings.get_by_role('button',name='Select all actual cases').click();settings.get_by_label('Separate ULS factor',exact=True).fill('1');settings.get_by_label('Separate SLS factor',exact=True).fill('1');settings.get_by_role('button',name='Stage selected separate combinations').click();expect(q('combination-staging').get_by_role('status')).to_contain_text('2 separate combinations staged');settings.get_by_role('button',name='Apply project settings').click();before=model();assert before['load_combinations']=={'ULS':{'ULS_D':{'D':1}},'SLS':{'SLS_D':{'D':1}}}
   page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
   def solve(name):
    q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
    with page.expect_download() as d:q('download-result').click()
    d.value.save_as(a.evidence/name);r=json.loads((a.evidence/name).read_text())['result'];assert all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values());return r
   r=solve('02-before.json');ref=r['reactions'][port]['ULS_combos']['ULS_D'];assert math.isclose(ref['Fx_kn'],-10,abs_tol=1e-8) and math.isclose(ref['Mz_knm'],1.016,abs_tol=1e-8),ref
   def select_split():
    q('tool').select_option('select');q('entity-kind').select_option('members');q('entity-id').fill(m['id']);q('find-entity').click();bar=q('mini-toolbar');bar.get_by_role('button',name='Split ▾',exact=True).click();bar.get_by_role('button',name='Midspan',exact=True).click()
   select_split();expect(q('status')).to_contain_text('Split ');split=model();assert len(split['members'])==2 and len(split['supports'])==1;assert not q('download-result').is_visible();new=split['interface_loads'][0];assert new['xyz_m']==l['xyz_m'] and new['actions_by_case']==l['actions_by_case'] and new['eccentricity_xyz_m']==l['eccentricity_xyz_m'];assert all(x[key]==(before['members'][0][key] if before['members'][0].get(key) is not None else 2) for x in split['members'] for key in ('Le_x_m','Le_y_m','L_ltb_m')),(before['members'][0],split['members']);page.screenshot(path=str(a.evidence/'03-split.png'))
   after=solve('04-after.json');actual=after['reactions'][port]['ULS_combos']['ULS_D'];assert all(math.isclose(actual[k],v,abs_tol=1e-7) for k,v in ref.items()),(ref,actual);q('undo').click();assert model()==before;q('redo').click();assert model()==split
   legacy=json.loads(json.dumps(before));legacy['members'][0]['pinned']=True;q('file').set_input_files({'name':'legacy-control.json','mimeType':'application/json','buffer':json.dumps(legacy).encode()});expect(q('status')).to_contain_text('Draft model loaded');assert model()==legacy;select_split();expect(q('status')).to_contain_text('Legacy axial-only pinned member cannot be split');assert model()==legacy;assert not errors,errors
   # Actual visible bay workflow: choose exact section and bending intent;
   # no implicit 600 mm knee value; reject repeat/blank before mutations.
   page.once('dialog',lambda dialog:dialog.accept());q('new-model').click();assert not model()['members']
   q('draw-section').select_option('UB 203x133x25');q('generic-shapes').get_by_label('Repository quick shape').select_option('GOALPOST');f=q('generic-shape-editor');f.get_by_label('Height H (mm)',exact=True).fill('2000');f.get_by_label('Length L (mm)',exact=True).fill('3000');f.get_by_label('Host idealization',exact=True).select_option('fixed');f.get_by_role('button',name='Create editable support').click()
   page.locator('[data-hud="settings-box"]').click();settings=q('project-settings');settings.get_by_label('Include self-weight',exact=True).select_option('no');settings.get_by_role('button',name='Apply project settings').click();bay=model();assert len(bay['members'])==3 and len(bay['joint_ports'])==4
   def choose_bay():
    q('tool').select_option('select');q('entity-kind').select_option('members');q('entity-id').fill(bay['members'][0]['id']);q('find-entity').click();bar=q('mini-toolbar');bar.get_by_label('Select similar members').select_option('section');bar.get_by_label('Brace section',exact=True).select_option('EA 75x75x8');bar.get_by_label('Brace bending-end intent',exact=True).select_option('pin');return bar
   bar=choose_bay();bar.get_by_role('button',name='Knee 45°',exact=True).click();expect(q('status')).to_contain_text('Enter actual knee offset');assert model()==bay
   bay_checks=[]
   for name,count,ports in [('X-brace',5,4),('Chevron V',6,5),('Knee 45°',9,8)]:
    bar=choose_bay()
    if name=='Knee 45°':bar.get_by_label('Knee offset from corner (mm)',exact=True).fill('400')
    bar.get_by_role('button',name=name,exact=True).click();expect(q('status')).to_contain_text('applied');current=model();assert len(current['members'])==count and len(current['joint_ports'])==ports,(name,len(current['members']),len(current['joint_ports']));braces=[x for x in current['members'] if x['provenance'].get('source')=='canvas_bay_bracing'];assert len(braces)==2 and all(x['section']=='EA 75x75x8' and not x['pinned'] and x['releases_i'][4:] == [True,True] for x in braces)
    if name=='X-brace':
     bar=choose_bay();bar.get_by_role('button',name='X-brace',exact=True).click();expect(q('status')).to_contain_text('already carries');assert model()==current
    if name=='Knee 45°':assert all(math.isclose(math.dist([x[k+'i_m'] for k in 'xyz'],[x[k+'j_m'] for k in 'xyz']),math.sqrt(2)*.4,abs_tol=1e-8) for x in braces)
    page.screenshot(path=str(a.evidence/('05-'+name.split()[0]+'.png')));q('undo').click();assert model()==bay;bay_checks.append(name)
   assert not errors,errors
   receipt={'hand_reaction':{'Fx_kn':-10,'Mz_knm':1.016},'actual_before':ref,'actual_after':actual,'exact_load_preservation':True,'split_equilibrium':len(after['equilibrium_by_combo']),'legacy_pin_held_without_mutation':True,'undo_redo_exact':True,'bay_checks':bay_checks,'blank_knee_offset_held':True,'repeat_x_held':True,'explicit_knee_mm':400,'page_errors':errors};(a.evidence/'canvas-mechanics-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));b.close()
 finally:server.shutdown()
if __name__=='__main__':main()
