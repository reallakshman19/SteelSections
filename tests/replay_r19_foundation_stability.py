"""Actual desktop R19 native coupled and trench source-bound friction/stability replay."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
  page.goto(f'http://127.0.0.1:{srv.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click()
  q=lambda x:page.locator('[data-wb="'+x+'"]');expect(q('solve')).to_be_visible(timeout=120000)
  page.get_by_role('button',name='Open benchmark library').click();page.get_by_role('button',name='Foundation stability reference').click();expect(q('status')).to_contain_text('R19 synthetic contact stability')
  def solve(name):
   q('solve').click();expect(q('status')).to_contain_text('Analysis returned',timeout=240000)
   with page.expect_download() as dl:q('download-result').click()
   dest=a.evidence/(name+'.json');dl.value.save_as(dest);return json.loads(dest.read_text())['result']
  def select():
   q('entity-kind').select_option('sleepers');q('entity-id').fill('SL');q('find-entity').click();page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="sleeper-box"]').click()
   box=q('sleeper-transfer').locator('[data-foundation-stability]')
   if not box.evaluate('(x)=>x.open'):box.locator('summary').first.click()
   return box
  r=solve('coupled');s=r['coupled_sleeper_studies']['SL'];st=s['foundation_stability'];assert st['status']=='FAIL_BOUNDED_SCREEN'
  assert st['cases']['S']['meshes']['fine']['friction']['status']=='REVIEW_STATIC_ADMISSIBLE_ONLY'
  assert st['cases']['U']['meshes']['fine']['friction']['status']=='FAIL_NECESSARY_FRICTION_BOUND'
  assert r['analysis_status']=='FAIL'
  box=select();expect(box).to_contain_text('FAIL_BOUNDED_SCREEN');expect(box).to_contain_text('REVIEW_STATIC_ADMISSIBLE_ONLY');page.screenshot(path=a.evidence/'coupled.png')
  box.get_by_label('Stability named case').select_option('U');box.get_by_label('External concurrent Fx (kN)').fill('.1');box.get_by_label('Stability concurrent action and datum source').fill('Synthetic revised independent exact ground-plane 0.1 kN');box.get_by_label('Confirm exact stability named case and source').check();box.get_by_role('button',name='Apply current stability case').click();expect(q('status')).to_contain_text('Foundation stability source recorded');changed=solve('coupled-revised');r2=changed['coupled_sleeper_studies']['SL'];assert r2['cases']==s['cases'];assert r2['foundation_stability']['cases']['U']['meshes']['fine']['friction']['status']=='REVIEW_STATIC_ADMISSIBLE_ONLY'
  box=select();box.get_by_label('Stability named case').select_option('U');box.get_by_label('External concurrent My yaw (kNm)').fill('10');box.get_by_label('Stability concurrent action and datum source').fill('Synthetic discrete yaw-only falsifier, not physical width traction');box.get_by_label('Confirm exact stability named case and source').check();box.get_by_role('button',name='Apply current stability case').click();expect(q('status')).to_contain_text('Foundation stability source recorded');yaw=solve('coupled-yaw-only');yy=yaw['coupled_sleeper_studies']['SL']['foundation_stability'];assert yy['status']=='REVIEW_DISCRETE_WRENCH_INFEASIBLE' and yaw['analysis_status']!='FAIL';box=select();expect(box).to_contain_text('REVIEW_DISCRETE_WRENCH_INFEASIBLE');expect(box).to_contain_text('discrete yaw/combined infeasibility does not establish physical width traction failure');page.screenshot(path=a.evidence/'yaw-only.png')
  m=json.loads((a.site/'data/examples/R19_coupled_stability.json').read_text());m['interface_loads'][1]['actions_by_case']['D']['FY']=6;stale=a.evidence/'stale-input.json';stale.write_text(json.dumps(m));q('file').set_input_files(stale);expect(q('status')).to_contain_text('Draft model loaded');held=solve('coupled-stale');assert held['coupled_sleeper_studies']['SL']['foundation_stability']['status']=='NOT_EVALUATED';box=select();expect(box).to_contain_text('STALE stability source basis');page.screenshot(path=a.evidence/'stale.png')
  # Native trench geometry and shell inputs are detached from frame model.
  q('file').set_input_files(a.site/'data/examples/T1_2Tier_Rack_BS5950.json');expect(q('status')).to_contain_text('Draft model loaded')
  before=json.loads(q('json').input_value());page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="foundation-rebar-box"]').click();shell=q('trench-shell');shell.locator('summary').first.click()
  def shell_solve(name):
   shell.get_by_role('button',name='Solve current trench shell',exact=True).click();expect(shell.get_by_role('status')).to_contain_text('REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL',timeout=240000)
   with page.expect_download() as dl:shell.get_by_role('button',name='Download shell receipt JSON',exact=True).click()
   path=a.evidence/(name+'.json');dl.value.save_as(path);return json.loads(path.read_text())
  shell.get_by_label('Trench shell benchmark').select_option('stability');shell.get_by_role('button',name='Load shell benchmark',exact=True).click();res=shell_solve('trench');z=res['foundation_stability'];assert z['status']=='FAIL_BOUNDED_SCREEN';assert math.isclose(z['external_moment_about_base_centroid_knm'][2],-49,abs_tol=1e-6);expect(shell.locator('[data-foundation-stability-results]')).to_contain_text('FAIL_BOUNDED_SCREEN');page.screenshot(path=a.evidence/'trench.png')
  old=q('trench-review');old.locator('summary').click();old.get_by_label('Left bottom pressure (kPa)').fill('25');v=shell_solve('trench-stale');assert v['foundation_stability']['status']=='NOT_EVALUATED'
  shell.get_by_text('Shell inputs & optional design',exact=True).click();fs=shell.locator('[data-trench-foundation-stability]');
  if not fs.evaluate('(x)=>x.open'):fs.locator('summary').first.click()
  fs.get_by_label('Confirm exact trench stability case and source').check();fs.get_by_role('button',name='Bind current trench stability source').click();v=shell_solve('trench-rebound');assert v['foundation_stability']['status']=='FAIL_BOUNDED_SCREEN';assert math.isclose(v['foundation_stability']['external_force_kn'][0],50,abs_tol=1e-6)
  assert before==json.loads(q('json').input_value())
  # Existing actual isolated pad partial-contact and zero-equilibrium width
  # controls, with read-only exact pressure centroid and failure/hold witness.
  pad=json.loads((a.site/'data/examples/T2_Mixed_Sleeper_Corridor_EC3.json').read_text());pad_rows=[]
  for width in (1.,.5):
   next(x for x in pad['foundations'] if x['id']=='F_GL')['B_m']=width
   x=a.evidence/f'pad-{width}-input.json';x.write_text(json.dumps(pad));q('file').set_input_files(x);expect(q('status')).to_contain_text('Draft model loaded');r=solve(f'pad-{width}')
   q('entity-kind').select_option('foundations');q('entity-id').fill('F_GL');q('find-entity').click();f=q('foundation-detail')
   expect(f.get_by_label('Named foundation combination')).to_have_value('S1');row=r['component_design']['foundations']['F_GL']['cases']['S1'];w=row['rigid_contact_stability_geometry']
   expect(f).to_contain_text('Rigid contact stability: '+w['status'])
   if width==1.:
    assert w['status']=='REVIEW_RIGID_CONTACT_GEOMETRY_ONLY' and 0<w['contact_fraction']<1
    assert math.isclose(w['normal_kn'],row['net_compression_kn'],abs_tol=1e-5)
    assert max(abs(v) for v in w['pressure_force_first_moment_residual'])<1e-5
    expect(f).to_contain_text('Pressure centroid to nearest footprint edges')
   else:
    assert w['status']=='NOT_EVALUATED' and row['soil_contact']['status']=='NO_EQUILIBRIUM'
    expect(f).not_to_contain_text('9999')
   pad_rows.append({'width_m':width,'status':w['status'],'contact_fraction':w.get('contact_fraction')});page.screenshot(path=a.evidence/f'pad-{width}.png')
  assert not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'rigid_pad_geometry_and_no_equilibrium_hold':pad_rows,'coupled_actual_contact':True,'separate_friction_admissibility_and_necessary_failure':True,'discrete_yaw_infeasible_without_physical_fail':True,'source_only_edit_unchanged_native_mechanics':True,'coupled_stale_hold':True,'trench_concurrent_overturning':True,'trench_stale_hold_and_explicit_rebind':True,'frame_unchanged':True,'page_errors':errors},indent=2));b.close()
finally:srv.shutdown()
