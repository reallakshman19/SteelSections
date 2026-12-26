"""Actual desktop frame+modal+RC study rich metadata, gzip/ZIP and historical re-import."""
import argparse,functools,http.server,json,threading,os,gzip,zipfile,hashlib,xml.etree.ElementTree as ET
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start();errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000);page.get_by_role('button',name='3D Workbench',exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');x=lambda k:page.locator(f'[data-uxml-current="{k}"]')
  def dl(locator,name):
   with page.expect_download(timeout=120000) as ev:locator.click()
   f=a.evidence/name;ev.value.save_as(f);return f
  def stage(panel,stage):
   page.locator(f'[data-ux-stage="{stage}"]').click();nav=page.locator(f'[data-hud="{panel}"]');
   if not nav.is_visible():page.get_by_text('All panels ?',exact=True).click()
   nav.click()
  model=json.loads((a.site/'data/examples/T1_2Tier_Rack_BS5950.json').read_text());model['foundations']=[]
  for s in model['supports']:s['foundation_id']=None
  f=a.evidence/'input-model.json';f.write_text(json.dumps(model));q('file').set_input_files(f);expect(q('status')).to_contain_text('Draft model loaded');before=json.loads(q('json').input_value())
  q('solve').click();expect(q('status')).to_contain_text('Analysis returned',timeout=180000);frame=json.loads(dl(q('download-result'),'frame-native.json').read_text());assert all(v['status']=='PASS' for v in frame['result']['equilibrium_by_combo'].values())
  stage('shear-panel','analyze');q('shear-method').select_option('modal_spectrum_3d');q('modal-formulation').select_option('euler_bernoulli');q('shear-combination').select_option('U1');q('shear-subdivisions').select_option('4');q('modal-steel').check();q('modal-count').fill('60');q('modal-damping').fill('0.05');q('modal-spectra').fill(json.dumps({d:[[0,v],[100,v]] for d,v in zip('XYZ',[1,2,3])}));q('modal-combine').select_option('CQC');q('modal-direction').select_option('100/30');q('modal-source').fill('Explicit synthetic steel-only qualification sensitivity; not project mass or hazard')
  q('shear-run').click();expect(q('shear-status')).to_contain_text('HOLD_INSUFFICIENT_PARTICIPATION',timeout=180000);modal=json.loads(dl(q('shear-download'),'modal-native.json').read_text());assert 'unsigned' in modal['directional_peak']['basis']
  stage('foundation-rebar-box','connections');shell=q('trench-shell');shell.locator('summary').first.click();shell.get_by_label('Trench shell benchmark').select_option('detailing');shell.get_by_role('button',name='Load shell benchmark',exact=True).click();shell.get_by_role('button',name='Solve current trench shell',exact=True).click();expect(shell.get_by_role('status').first).to_contain_text('REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL',timeout=240000);rc=json.loads(dl(shell.get_by_role('button',name='Download shell receipt JSON',exact=True),'rc-native.json').read_text());assert rc['rc_detailing']['status']=='FAIL_BOUNDED_DETAILING_SCREEN'
  witness=shell.locator('[data-trench-rc-witness="true"]');witness.locator('summary').click();witness.get_by_role('button',name='Run native P-M witness benchmark').click();expect(witness.get_by_role('status')).to_contain_text('NATIVE_SECTION_WITNESS_REVIEW_NOT_DESIGN_APPROVAL',timeout=180000);w=json.loads(dl(witness.get_by_role('button',name='Download native witness JSON'),'witness-native.json').read_text());assert w['response']['regions']['mixed']['combined_rc']['failure_witness']['max_individual_PM_ratio'] is None
  stage('uxml-current-panel','review');x('preview').click();expect(x('status')).to_have_text('CURRENT_SOURCE_BOUND',timeout=120000);expect(x('summary')).to_contain_text('independent studies 3 included');plain=dl(x('export'),'current.uxml');gz=dl(x('gzip'),'current.uxml.gz');assert gzip.decompress(gz.read_bytes())==plain.read_bytes();header=json.loads(ET.parse(plain).getroot().find('Header').attrib['data']);run=header['steelSectionsAnalysisExchange']['run'];meta=run['engineeringMetadata'];assert run['inputSha256']==frame['input_sha256'] and meta['frame']['sourceResultDigest'];assert run['independentStudies']['modal-spectrum']['receipt']==modal and run['independentStudies']['trench-shell']['receipt']==rc and run['independentStudies']['rc-validation-witness']['receipt']==w
  assert meta['studies'][0]['actionSemantics']=='UNSIGNED_INDEPENDENT_PEAKS_NOT_CONCURRENT_ACTIONS';assert set(s['state'] for s in meta['studies'])=={'INCLUDED_CURRENT_SEPARATE_STUDY_AT_EXPORT','INCLUDED_INDEPENDENT_BENCHMARK_AT_EXPORT'};assert header['recipientApplicability']['piping']=='NOT_FOR_PIPING_ONLY_RECEIVERS';page.screenshot(path=a.evidence/'current-metadata.png')
  pkg=dl(x('package'),'current.uxmlz');withheld=[]
  with zipfile.ZipFile(pkg) as z:
   manifest=json.loads(z.read('manifest.json'));assert z.testzip() is None
   for entry in manifest['entries']:
    raw=z.read(entry['path']);assert hashlib.sha256(raw).hexdigest()==entry['sha256'] and len(raw)==entry['bytes']
   assert json.loads(z.read('analysis/independent-studies.json'))==run['independentStudies'];withheld=manifest['metadata']['withheldEntries'];assert not withheld,withheld
  # Input option only: unchanged frame and no model edit, but stale study clears export lease.
  stage('shear-panel','analyze');q('modal-source').fill('Changed source; prior modal receipt stale');stage('uxml-current-panel','review');x('export').click();expect(x('status')).to_contain_text('prior exchange stale');expect(x('export')).to_be_disabled()
  x('file').set_input_files(pkg);expect(x('status')).to_have_text('EXACT_INPUT_RESTORED',timeout=120000);expect(x('summary')).to_contain_text('HISTORICAL_ATTACHMENTS_DEFERRED');att=lambda k:page.locator(f'[data-uxml-current-attachment="{k}"]');att('select').select_option('analysis/independent-studies.json');attfile=dl(att('download'),'verified-historical-studies.json');assert json.loads(attfile.read_text())==run['independentStudies'];expect(att('status')).to_contain_text('Model-index semantic digest verified');x('restore').click();expect(x('status')).to_contain_text('Local solve required');assert json.loads(q('json').input_value())['members']==before['members'];expect(q('download-result')).to_be_hidden();x('preview').click();expect(x('status')).to_have_text('NOT_RUN_OR_STALE',timeout=120000);expect(x('summary')).to_contain_text('independent studies 0 included');page.screenshot(path=a.evidence/'historical-no-current.png');assert not errors,errors
  (a.evidence/'receipt.json').write_text(json.dumps({'native_frame_input_sha256':frame['input_sha256'],'modal_input_sha256':modal['analysis_input_sha256'],'shell_input_sha256':rc['input_sha256'],'benchmark_sha256':w['input_sha256'],'native_studies_exact':3,'frame_field_ledger':len(meta['frame']['sourceFields']),'gzip_byte_equal':True,'independent_zip_checksums':len(manifest['entries']),'modal_unsigned_only':True,'nonnumeric_fail_held_exact':True,'study_edit_invalidated':True,'historical_semantic_attachment_verified':True,'no_active_result_restore':True,'page_errors':errors},indent=2));b.close()
finally:server.shutdown()
