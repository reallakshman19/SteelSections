"""Actual Chromium R25BC exports and geometry-edit/stale controls."""
import argparse,functools,http.server,json,math,os,threading,zipfile,hashlib,csv
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[]
near=lambda x,y:math.isclose(x,y,rel_tol=0,abs_tol=1e-8)
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());page.goto(f'http://127.0.0.1:{srv.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');steel=lambda k:page.locator(f'[data-uxml-steel="{k}"]');civil=lambda k:page.locator(f'[data-uxml-civil="{k}"]');current=lambda k:page.locator(f'[data-uxml-current="{k}"]')
  def download(loc,name):
   f=a.evidence/name
   with page.expect_download(timeout=120000) as dl:loc.click()
   dl.value.save_as(f);return f
  def load(name):
   q('file').set_input_files(a.site/'data/examples'/name);expect(q('status')).to_contain_text('Draft model loaded')
  def nav(stage,key):
   page.locator(f'[data-ux-stage="{stage}"]').click();page.locator(f'[data-hud="{key}"]').click()
  def preview_steel(name):
   nav('review','uxml-steel-panel');steel('preview').click();expect(steel('status')).to_contain_text('GEOMETRY_ONLY',timeout=120000)
   return json.loads(download(steel('json'),name).read_text())
  load('R22_eccentric_bolt.json');nav('review','uxml-steel-panel');page.get_by_label('Explicit steel plate density kg/m3').fill('7850');r=preview_steel('bolt-initial.json')
  assert r['declaredDetails']['summary']['knownBoltCount']==4 and near(r['declaredDetails']['summary']['knownPlateMassKg'],2*160*160*10/1e9*7850)
  f=download(steel('detail-svg'),'bolt-detail.svg');assert f.read_text().count('data-bolt=')==8;download(steel('detail-mto'),'bolt-mto.csv');download(steel('svg'),'bolt-ga.svg');page.screenshot(path=a.evidence/'bolt-handover.png')
  nav('connections','joint-box');q('joint-member').fill('M2');q('joint-end').select_option('i');q('joint-load').click();page.locator('[data-joint-param="ply2_t"]').fill('15');q('joint-template-confirm').check();q('joint-apply').click();expect(q('status')).to_contain_text('Connection saved')
  rr=preview_steel('bolt-edited.json');assert rr['declaredDetails']['summary']['knownBoltCount']==4 and near(rr['declaredDetails']['summary']['knownPlateGrossVolumeM3'],160*160*25/1e9)
  # Editing a connected carrier invalidates current details; exact geometry-only model export remains.
  raw=json.loads(q('json').input_value());raw['members'][0]['rotation_deg']=30;f=a.evidence/'edited-stale-model.json';f.write_text(json.dumps(raw));q('file').set_input_files(f);expect(q('status')).to_contain_text('Draft model loaded');st=preview_steel('bolt-stale.json');assert not st['declaredDetails']['items'] and st['declaredDetails']['holds']
  load('R22_eccentric_weld.json');w=preview_steel('weld.json');assert w['declaredDetails']['summary']['knownEffectiveLineMm']==240;download(steel('detail-svg'),'weld-detail.svg')
  # Actual current package through the production worker; independently verify all ZIP hashes.
  nav('review','uxml-current-panel');current('preview').click();expect(current('status')).to_contain_text('NOT_RUN_OR_STALE',timeout=120000)
  f=download(current('package'),'weld-current.uxmlz')
  with zipfile.ZipFile(f) as z:
   m=json.loads(z.read('manifest.json'));assert z.testzip() is None
   for e in m['entries']:assert hashlib.sha256(z.read(e['path'])).hexdigest()==e['sha256']
   assert {'drawings/analytical-level-ga.svg','drawings/declared-connections.svg','mto/declared-connection-receipt.json','mto/civil-receipt.json'}<=set(z.namelist())
   assert json.loads(z.read('mto/declared-connection-receipt.json'))['summary']['knownEffectiveLineMm']==240
  # Separate current native trench solve. Editing spacing must invalidate the
  # prior download, even though the geometry/quantity remains a declaration.
  load('R19_coupled_stability.json');nav('connections','foundation-rebar-box');shell=q('trench-shell')
  if not shell.locator('details').first.evaluate('(e)=>e.open'):shell.locator('summary').first.click()
  shell.get_by_label('Trench shell benchmark').select_option('detailing');shell.get_by_role('button',name='Load shell benchmark',exact=True).click()
  def solve_trench(name):
   shell.get_by_role('button',name='Solve current trench shell',exact=True).click();expect(shell.get_by_role('status')).to_contain_text('REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL',timeout=240000)
   f=download(shell.get_by_role('button',name='Download trench quantity CSV',exact=True),name)
   return list(csv.DictReader(f.open(encoding='utf-8',newline='')))
  tr=solve_trench('trench-initial.csv');layers=[x for x in tr if x['kind']=='TRENCH_LAYER'];assert len(layers)==12
  assert near(sum(float(x['gross concrete m3']) for x in tr if x['kind']=='TRENCH_CONCRETE'),3.02)
  assert all(x['count']==x['cut length m']==x['mass kg']=='' for x in layers)
  setup=shell.get_by_text('Shell inputs & optional design',exact=True).locator('..')
  if not setup.evaluate('(x)=>x.open'):setup.locator('summary').first.click()
  pm=shell.locator('[data-trench-rc-combined]')
  if not pm.evaluate('(e)=>e.open'):pm.locator('summary').first.click()
  pm.get_by_label('PM x +z bar spacing (mm)',exact=True).fill('150');expect(shell.get_by_role('button',name='Download trench quantity CSV',include_hidden=True)).to_be_disabled()
  after=solve_trench('trench-edited.csv');assert near(sum(float(x['reference length m (area/spacing)']) for x in after if x['kind']=='TRENCH_LAYER')-sum(float(x['reference length m (area/spacing)']) for x in layers),11.4*1000/300)
  shell.get_by_role('button',name='Save shell input snapshot',exact=True).click();expect(q('status')).to_contain_text('Shell input snapshot saved')
  nav('review','uxml-civil-panel');civil('preview').click();expect(civil('status')).to_contain_text('GEOMETRY_ONLY',timeout=120000)
  c=json.loads(download(civil('json'),'civil.json').read_text());assert near(c['quantityRegister']['summary']['separateTrenchConcreteM3'],3.02)
  download(civil('mto'),'civil-mto.csv');download(civil('svg'),'civil-plan.svg');page.screenshot(path=a.evidence/'civil-handover.png')
  assert not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'actualChrome':True,'boltInitialGrossM3':r['declaredDetails']['summary']['knownPlateGrossVolumeM3'],'boltEditedGrossM3':rr['declaredDetails']['summary']['knownPlateGrossVolumeM3'],'boltCountUnchanged':4,'staleHeld':True,'weldEffectiveMm':240,'verifiedPackageEntries':len(m['entries']),'trenchGrossM3':3.02,'explicitLayers':12,'trenchChangedSpacingHeldPriorExport':True,'civilSeparateTrench':True,'errors':errors},indent=2));b.close()
finally:srv.shutdown()
