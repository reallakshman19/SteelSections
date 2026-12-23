import argparse,json,math,os,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from threading import Thread
from functools import partial
parser=argparse.ArgumentParser();parser.add_argument('--site',type=Path,required=True);parser.add_argument('--evidence',type=Path,required=True);args=parser.parse_args();p=args.evidence;p.mkdir(parents=True,exist_ok=True)
site=args.site;server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(site.resolve())));Thread(target=server.serve_forever,daemon=True).start()
errors=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
 page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html',timeout=120000);page.get_by_role('button',name='3D Workbench',exact=True).click()
 q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q('json').input_value());nav=lambda k:page.locator('[data-hud="'+k+'"]').click()
 page.once('dialog',lambda d:d.accept());q('new-model').click()
 q('draw-section').locator('option[value="UB 203x102x23"]').wait_for(state='attached',timeout=60000)
 nav('create-member-box');f=q('create-member-editor')
 for k,v in {'i X (mm)':4000,'i Y (mm)':0,'i Z (mm)':0,'j X (mm)':8000,'j Y (mm)':0,'j Z (mm)':0}.items():f.get_by_label(k,exact=True).fill(str(v))
 f.get_by_label('Section designation',exact=True).select_option('UB 203x102x23');f.get_by_role('button',name='Create exact member').click()
 m=model()['members'][0];A=m['ni_port'];B=m['nj_port']
 def select(kind,ident):q('entity-kind').select_option(kind);q('entity-id').fill(ident);q('find-entity').click()
 for port,release in [(A,['RY','RZ']),(B,['UX','RX','RY','RZ'])]:
  select('joint_ports',port);nav('joint-context-box');q('joint-context').get_by_role('button',name='Add fixed support at '+port).click()
  for dof in release:q('inspector').get_by_label(dof+' fixed',exact=True).uncheck()
  q('inspector').get_by_role('button',name='Apply entity edits').click()
 select('members',m['id']);nav('member-loads-box');loads=q('member-loads');loads.get_by_role('button',name='Add member load',exact=True).click();loads.get_by_label('Station (mm)',exact=True).fill('2000');loads.get_by_label('D FY (kN)',exact=True).fill('-48.43125');loads.get_by_role('button',name='Apply member load',exact=True).click();expect(q('status')).to_contain_text('Saved load')
 nav('settings-box');s=q('project-settings');s.get_by_label('Include self-weight',exact=True).select_option('no');s.get_by_label('Load combination basis',exact=True).select_option('explicit');s.get_by_text('Stage separate checks from actual load cases',exact=True).click();s.get_by_role('button',name='Select all actual cases').click();s.get_by_label('Separate ULS factor',exact=True).fill('1');s.get_by_label('Separate SLS factor',exact=True).fill('1');s.get_by_role('button',name='Stage selected separate combinations').click();s.get_by_role('button',name='Apply project settings').click()
 before=model();assert not before['metadata'].get('defl_ref_m');(p/'model-before.json').write_text(json.dumps(before,indent=2))
 page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
 def solve(name):
  q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(p/(name+'.json'));r=json.loads((p/(name+'.json')).read_text())['result'];assert all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values());page.screenshot(path=str(p/(name+'.png')));return r
 r=solve('before')
 select('members',m['id']);q('mini-toolbar').get_by_role('button',name='Split ▾',exact=True).click();q('mini-toolbar').get_by_role('button',name='Midspan',exact=True).click();expect(q('status')).to_contain_text('Split ')
 split=model();(p/'model-split.json').write_text(json.dumps(split,indent=2));a=solve('after')
 o={'before':{k:r[k] for k in ['max_defl_mm','defl_limit_mm','defl_ok','max_sls_translation_reference_ratio']},'after':{k:a[k] for k in ['max_defl_mm','defl_limit_mm','defl_ok','max_sls_translation_reference_ratio']},'reactions_before':[r['reactions'][x]['ULS_combos']['ULS_D'] for x in [A,B]],'reactions_after':[a['reactions'][x]['ULS_combos']['ULS_D'] for x in [A,B]],'equilibrium':[len(r['equilibrium_by_combo']),len(a['equilibrium_by_combo'])],'page_errors':errors,'physical_span':[{k:v for k,v in x.items() if 'span' in k} for x in split['members']]}
 assert math.isclose(o['before']['max_defl_mm'],o['after']['max_defl_mm'],abs_tol=1e-9) and o['before']['defl_limit_mm']==o['after']['defl_limit_mm']==20 and o['before']['defl_ok'] is True and o['after']['defl_ok'] is True
 assert all(math.isclose(v,o['reactions_after'][i][k],abs_tol=1e-8) for i,row in enumerate(o['reactions_before']) for k,v in row.items())
 # A second pure split on the retained first member must survive save/reopen,
 # preserve the original load location and restore both revisions via undo/redo.
 select('members',m['id']);q('mini-toolbar').get_by_role('button',name='Split ▾',exact=True).click();q('mini-toolbar').get_by_role('button',name='Midspan',exact=True).click();expect(q('status')).to_contain_text('Split ')
 repeated=model();assert len(repeated['members'])==3 and repeated['interface_loads']==split['interface_loads']
 q('undo').click();assert model()==split;q('redo').click();assert model()==repeated
 with page.expect_download() as dl:q('save').click()
 dl.value.save_as(p/'model-repeated.json');q('file').set_input_files(p/'model-repeated.json');expect(q('status')).to_contain_text('Draft model loaded');assert model()==repeated
 rr=solve('repeated-reopened')
 assert math.isclose(rr['max_defl_mm'],r['max_defl_mm'],abs_tol=1e-8) and rr['defl_limit_mm']==20 and rr['defl_ok']
 o['repeated_reopened']={k:rr[k] for k in ['max_defl_mm','defl_limit_mm','defl_ok']};o['repeated_equilibrium']=len(rr['equilibrium_by_combo']);o['undo_redo_exact']=True
 (p/'receipt.json').write_text(json.dumps(o,indent=2));print(json.dumps(o,indent=2));assert not errors; b.close()
server.shutdown()
