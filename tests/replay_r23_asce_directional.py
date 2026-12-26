"""Actual static browser R23 source editor, benchmark, apply and linked native reaction replay."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start();errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());page.goto(f'http://127.0.0.1:{srv.server_port}/web/index.html');page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000);page.get_by_role('button',name='3D Workbench',exact=True).click();q=lambda x:page.locator('[data-wb="'+x+'"]');model=lambda:json.loads(q('json').input_value())
  page.get_by_role('button',name='Open benchmark library').click();page.get_by_role('button',name='ASCE directional rack reference').click();expect(q('status')).to_contain_text('R23 synthetic directional rack');before=model()
  settings=q('project-settings');panel=settings.locator('[data-asce-directional]')
  if not panel.is_visible():page.get_by_role('button',name='Open benchmark library').click()
  panel.locator('summary').first.click();edit=panel.get_by_label('R23 exact source declaration JSON');raw=json.loads(edit.input_value());assert raw['operating_state']
  def preview():
   panel.get_by_label('Confirm exact R23 source and action scope').check();panel.get_by_role('button',name='Preview exact R23 directional factors').click()
  em={**raw,'horizontal_basis':'RAW_QE_OVERSTRENGTH','rho':None,'omega0':2.5,'capacity_limited_required':False,'horizontal_reference':'Synthetic overstrength scope preview only'};edit.fill(json.dumps(em));preview();expect(panel.get_by_role('status')).to_contain_text('Overstrength preview only',timeout=120000);expect(panel.get_by_role('button',name='Apply source-reviewed ordinary R23 ULS')).to_be_disabled();assert model()==before
  panel.get_by_role('button',name='Restore saved R23 declaration').click();preview();expect(panel.get_by_role('status')).to_contain_text('109 exact rows, 8 actual Mta witnesses',timeout=120000)
  expect(panel.get_by_role('button',name='Apply source-reviewed ordinary R23 ULS')).to_be_enabled();panel.get_by_label('R23 source direction witness').select_option('X+');expect(panel.locator('[data-r23-wrenches]')).to_contain_text('4.6875 / 4.6875');page.screenshot(path=a.evidence/'preview.png')
  with page.expect_download() as d:panel.get_by_role('button',name='Download exact R23 source/factor receipt').click()
  d.value.save_as(a.evidence/'preview.json');previewed=json.loads((a.evidence/'preview.json').read_text());assert len(previewed['rows'])==109
  panel.get_by_role('button',name='Apply source-reviewed ordinary R23 ULS').click();expect(q('status')).to_contain_text('Applied exact ordinary R23 ULS');applied=model();assert applied['load_combinations']['SLS']==before['load_combinations']['SLS'];assert applied['interface_loads']==before['interface_loads'] and applied['members']==before['members'] and applied['supports']==before['supports']
  q('solve').click();expect(q('status')).to_contain_text('Analysis returned',timeout=240000)
  with page.expect_download() as d:q('download-result').click()
  d.value.save_as(a.evidence/'analysis.json');env=json.loads((a.evidence/'analysis.json').read_text());r=env['result'];g=env['clause_registry']['asce_seismic_factor_receipt'];assert g['directional_status']=='EXACT_SOURCE_BOUND_ORTHOGONAL_FACTOR_REPLAY';assert g['combinations']==previewed['combinations'];assert all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values())
  # Independent same-case 96 actual ULS orthogonal reaction balances; do not
  # derive expectations from the reported reactions or native force assembly.
  deltas=[];count=0
  for row in g['rows']:
   if row['stage']!='ORDINARY_SEISMIC':continue
   o=row['origins'][0];major,minor=o['primary_direction'],o['secondary_direction'];a_dir=o['accidental_direction'];t=1 if o['accidental_variant']=='PLUS_MY' else -1;fx=fz=my=0.
   for d,k in ((major,1.3),(minor,.39)):
    v=1 if d[1]=='+' else -1
    if d[0]=='X':fx+=10*v*k;my-=30*v*k
    else:fz+=8*v*k;my-=16*v*k
   my+=(4.6875 if a_dir[0]=='X' else 2.5)*t*(1.3 if a_dir==major else .39)
   sixth=o['clause'].endswith('-6');N=10*(1.36 if sixth else .74)+5*(1.2 if sixth else .9)+(20 if sixth and 'L:1' in o['variable_choices'] else 0)
   want=[-fx,N,-fz,3*N-3*fz,-my,-2*N+3*fx];got=[0.]*6
   for s in applied['supports']:
    p=r['reactions'][s['port_id']]['ULS_combos'][row['case_id']];F=[p[k] for k in ('Fx_kn','Fy_kn','Fz_kn')];M=[p[k] for k in ('Mx_knm','My_knm','Mz_knm')];x,y,z=s['xyz_m']
    for j,v in enumerate(F+[M[0]+y*F[2]-z*F[1],M[1]+z*F[0]-x*F[2],M[2]+x*F[1]-y*F[0]]):got[j]+=v
   for x,y in zip(got,want):assert math.isclose(x,y,abs_tol=1e-5);deltas.append(abs(x-y))
   count+=1
  assert count==96
  q('entity-kind').select_option('members');q('entity-id').fill('C1');q('find-entity').click();register=q('results-explorer').locator('[data-clause-register="true"]')
  if not register.is_visible():page.locator('[data-hud="results-box"]').click() if page.locator('[data-hud="results-box"]').count() else None
  expect(register).to_be_visible();source=register.locator('[data-asce-factor-receipt]');source.locator('summary').first.click();chosen=source.get_by_label('R23 named result combination');first=next(x for x in g['rows'] if x['stage']=='ORDINARY_SEISMIC');chosen.select_option(first['case_id']);trace=source.locator('[data-r23-case-trace]');expect(trace).to_have_attribute('data-r23-selected-case',first['case_id']);expect(trace.locator('[data-r23-reaction-case]')).to_have_count(4)
  primary='Q'+first['origins'][0]['primary_direction'];trace.locator('[data-r23-input]').filter(has_text=primary).first.click();expect(trace.locator('[data-r23-input-detail]')).to_have_attribute('data-r23-linked-input',primary);expect(trace.locator('[data-r23-input-detail]')).to_contain_text('actual force XYZ');page.screenshot(path=a.evidence/'linked-source-reactions.png')
  # Actual model action edit with same case names invalidates receipt, not just
  # the factor list. Do not relax the native US source/service gate.
  stale=json.loads(json.dumps(applied));next(l for l in stale['interface_loads'] if l['id']=='W+')['actions_by_case']['W+']['FX']=4;(a.evidence/'stale-input.json').write_text(json.dumps(stale));q('file').set_input_files(a.evidence/'stale-input.json');expect(q('status')).to_contain_text('Draft model loaded');q('solve').click();expect(q('status')).to_contain_text('US_R23_DIRECTIONAL_STALE',timeout=120000);page.screenshot(path=a.evidence/'stale.png')
  assert not errors,errors;(a.evidence/'receipt.json').write_text(json.dumps({'ordinary_and_overstrength_boundary':True,'source_bound_actual_wrench':True,'native_orthogonal_controls':count,'signed_numeric_values':len(deltas),'max_reaction_delta':max(deltas),'service_and_physical_actions_unchanged':True,'exact_combination_input_result_links':True,'actual_force_revision_stale_refused':True,'page_errors':errors},indent=2));b.close()
finally:srv.shutdown()
