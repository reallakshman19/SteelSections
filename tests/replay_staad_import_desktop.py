"""SI actual browser replay: source custody, separate solve, held draft and undo."""
import argparse,functools,hashlib,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from core.bentley_benchmark_register import model_download
from core.staad_export import export_staad
from core.staad_import import parse_staad
from core.staad_import_solver import solve_source
import numpy as np

p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
class LocalServer(http.server.ThreadingHTTPServer):
    request_queue_size=256
server=LocalServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[];records=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
    ctx=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True)
    page=ctx.new_page();page.on('pageerror',lambda err:errors.append(str(err)))
    page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html')
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
    page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
    assert page.evaluate("async()=>{const c=await(await fetch('runtime-config.json')).json();return !!(await caches.match(new URL(c.bundleURL,location.href)));}")
    ctx.set_offline(True)
    page.reload(wait_until='domcontentloaded')
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
    page.get_by_role('button',name='3D Workbench',exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    base=a.evidence/'initial-model.json'
    base.write_text(model_download('B5-02')['model_json'],encoding='utf-8')
    q('file').set_input_files(base);expect(q('status')).to_contain_text('Draft model loaded',timeout=60000)
    before=q('json').input_value()
    for idx,cid in enumerate([f'B5-{i:02}' for i in range(1,6)]):
        model=json.loads(model_download(cid)['model_json']);opts={'precision':'engineering'}
        if cid=='B5-01':opts['source_method']='linear_snapshot'
        text=export_staad(model,opts)['std_text'];path=a.evidence/(cid+'.std');path.write_bytes(text.encode())
        expected=solve_source(parse_staad(text))
        page.set_viewport_size({'width':[1440,1280,960,1440,1280][idx],'height':900})
        q('staad-import-open').click();dlg=page.get_by_role('dialog',name='Import STAAD source')
        expect(dlg).to_be_visible()
        dlg.get_by_label('STAAD input file').set_input_files(path)
        dlg.get_by_role('button',name='Preview source',exact=True).click()
        expect(dlg.get_by_role('status')).to_contain_text('Source ready',timeout=180000)
        assert q('json').input_value()==before
        assert dlg.evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
        expect(dlg.get_by_role('button',name='Replace with draft (undoable)')).to_be_disabled()
        with page.expect_download() as ev:dlg.get_by_role('button',name='Download validation JSON').click()
        rp=a.evidence/(cid+'-receipt.json');ev.value.save_as(rp);r=json.loads(rp.read_text())
        assert r['source']['source_sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
        dlg.get_by_role('button',name='Run source elastic analysis').click()
        expect(dlg.get_by_role('status')).to_contain_text('Source analysis complete',timeout=180000)
        with page.expect_download() as ev:dlg.get_by_role('button',name='Download source results').click()
        out=a.evidence/(cid+'-result.json');ev.value.save_as(out);actual=json.loads(out.read_text())
        scalars=0
        for c,rows in expected['results'].items():
            ar=actual['results'][c]
            for n,fields in rows['nodes'].items():
                for key,v in fields.items():
                    np.testing.assert_allclose(ar['nodes'][n][key],v,rtol=1e-8,atol=1e-8);scalars+=len(v)
            for m,fields in rows['member_local_end_actions'].items():
                np.testing.assert_allclose(ar['member_local_end_actions'][m],fields,rtol=1e-8,atol=1e-7);scalars+=len(fields)
        dlg.get_by_text('Source elastic results (not code checks)',exact=True).click()
        dlg.locator('svg line[data-member]').first.focus()
        dlg.locator('svg line[data-member]').first.press('Enter')
        expect(dlg.get_by_text('local signed end actions',exact=False)).to_be_visible()
        page.screenshot(path=str(a.evidence/(cid+'.png')))
        dlg.get_by_text('Source elastic results (not code checks)',exact=True).click()
        if idx==0:
            dlg.get_by_role('checkbox').check()
            dlg.get_by_role('button',name='Replace with draft (undoable)').click()
            expect(dlg.get_by_role('status')).to_contain_text('Draft applied')
            imported=json.loads(q('json').input_value())
            assert imported['metadata']['staad_import_draft'] and not imported['metadata']['include_self_weight']
            dlg.get_by_role('button',name='Close',exact=True).click()
            q('solve').click();expect(q('status')).to_contain_text('STAAD import draft')
            q('undo').click();assert json.loads(q('json').input_value())==json.loads(before)
        else:dlg.get_by_role('button',name='Close',exact=True).click()
        records.append({'case':cid,'source_sha256':r['source']['source_sha256'],'scalars':scalars,'width':page.viewport_size['width']})
    # Load the public source benchmark through the app's own button, not a local file.
    q('staad-import-open').click();dlg=page.get_by_role('dialog',name='Import STAAD source')
    dlg.get_by_label('STAAD import benchmark').select_option('B5-02')
    dlg.get_by_role('button',name='Load benchmark .std').click()
    expect(dlg.get_by_role('status')).to_contain_text('Source ready',timeout=180000)
    with page.expect_download() as ev:dlg.get_by_role('button',name='Download validation JSON').click()
    benchmark_path=a.evidence/'loadable-benchmark.json';ev.value.save_as(benchmark_path)
    assert json.loads(benchmark_path.read_text())['source']['source_sha256']==records[1]['source_sha256']
    dlg.get_by_role('button',name='Close',exact=True).click()
    # Transport performance is a generated scale control, not a structural validation.
    from test_staad_import_workbench import transport_fixture
    page.set_viewport_size({'width':720,'height':500}) # desktop 200%-equivalent CSS width, not native zoom
    scale_path=a.evidence/'transport-5000-30.std';scale_path.write_text(transport_fixture(),encoding='utf-8')
    q('staad-import-open').click();dlg=page.get_by_role('dialog',name='Import STAAD source')
    dlg.get_by_label('STAAD input file').set_input_files(scale_path)
    import time
    t=time.perf_counter();dlg.get_by_role('button',name='Preview source').click()
    expect(dlg.get_by_role('status')).to_contain_text('Source review required',timeout=180000)
    assert dlg.evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    elapsed=time.perf_counter()-t
    with page.expect_download() as ev:dlg.get_by_role('button',name='Download validation JSON').click()
    scale_receipt=a.evidence/'transport-5000-30.json';ev.value.save_as(scale_receipt)
    sr=json.loads(scale_receipt.read_text()); assert len(sr['mapped']['geometry']['members'])==5000
    assert len(sr['mapped']['source_cases'])==30 and len(sr['mapped']['geometry']['joint_ports'])==5001
    assert q('json').input_value()==before
    records.append({'case':'5000_member_30_case_transport','elapsed_s':elapsed,'members':5000,'nodes':5001,'cases':30,'action_rows':30,'solve':'NOT_RUN'})
    dlg.get_by_role('button',name='Close',exact=True).click()
    assert not errors,errors
    browser.close()
(a.evidence/'receipt.json').write_text(json.dumps({'rows':records,'errors':errors},indent=2))
print(json.dumps({'rows':records,'errors':errors},indent=2))
