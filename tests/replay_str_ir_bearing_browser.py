"""Desktop browser exercise: legacy binding, reconfirmation, load edit, stale section edit, undo/redo/export.

Usage: python tests/replay_str_ir_bearing_browser.py ROOT OUTPUT_DIR
The editor-only replay intentionally does not claim WASM execution. Native
solver verifies each canonical model emitted by the visible editor.
"""
import functools, http.server, json, os, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from test_str_ir_bearing_context import model_for_bearing,check
from core.workbench_schema import ProjectModel

root=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=root))
threading.Thread(target=server.serve_forever,daemon=True).start()
input_file=out/'bearing_legacy.json';input_file.write_text(model_for_bearing(confirmed=False).to_json())
evidence=[]
try:
    with sync_playwright() as p, p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'],headless=True) as b:
        page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html')
        page.get_by_role('button',name='3D Workbench').click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        q('file').set_input_files(str(input_file));page.wait_for_function("()=>document.querySelector('[data-wb=status]').textContent.includes('Draft model loaded')")
        page.get_by_text('Non-baseplate connection groups',exact=True).click()
        q('joint-member').fill('M2');q('joint-load').click()
        assert 'RECONFIRM REQUIRED' in q('joint-list').inner_text()
        assert 'M1 · UB 254x146x31' in q('joint-bound').inner_text()
        q('joint-apply').click();page.wait_for_function("()=>document.querySelector('[data-wb=status]').textContent.includes('Connection saved.')");assert 'RECONFIRM REQUIRED' not in q('joint-list').inner_text()
        page.get_by_text('Editable canonical model JSON',exact=True).click()
        def current():return json.loads(q('json').input_value())
        def replay(name,want):
            model=ProjectModel.from_dict(current());rec,c=check(model)
            assert rec['bearing_basis_status']==want,(name,rec)
            evidence.append({'step':name,'binding':want,'bearing_status':c['bearing']['status'],'bolt_status':c['bolt_component_status'],'bearing_ur':c['bearing'].get('ur_lower_bound'),'bolt_ur':c['individual_shear_ur']})
            (out/(name+'.json')).write_text(model.to_json())
        replay('confirmed','CURRENT')
        model=current();model['interface_loads'][0]['actions_by_case']['D']={'FY':-120,'MZ':240}
        q('json').fill(json.dumps(model));q('render').click();assert 'RECONFIRM REQUIRED' not in q('joint-list').inner_text();replay('load_edit','CURRENT')
        model=current();model['members'][0]['section']='UB 203x102x23';q('json').fill(json.dumps(model));q('render').click()
        assert 'RECONFIRM REQUIRED' in q('joint-list').inner_text();assert 'M1 · UB 203x102x23' in q('joint-bound').inner_text();replay('other_member_changed','RECONFIRM_REQUIRED')
        q('joint-list').scroll_into_view_if_needed();page.screenshot(path=str(out/'bearing_stale.png'))
        q('undo').click();assert 'RECONFIRM REQUIRED' not in q('joint-list').inner_text();replay('undo','CURRENT')
        q('redo').click();assert 'RECONFIRM REQUIRED' in q('joint-list').inner_text();replay('redo','RECONFIRM_REQUIRED')
        with page.expect_download() as d:q('save').click()
        d.value.save_as(str(out/'bearing_export_stale.json'))
        q('file').set_input_files(str(out/'bearing_export_stale.json'))
        page.wait_for_function("()=>document.querySelector('[data-wb=status]').textContent.includes('Draft model loaded')")
        assert 'RECONFIRM REQUIRED' in q('joint-list').inner_text();replay('reimport','RECONFIRM_REQUIRED')
        q('joint-member').fill('M2');q('joint-load').click();q('joint-apply').click();page.wait_for_function("()=>document.querySelector('[data-wb=status]').textContent.includes('Connection saved.')")
        assert 'RECONFIRM REQUIRED' not in q('joint-list').inner_text();replay('reviewed_again','CURRENT')
        assert not errors,errors
        (out/'journey_receipt.json').write_text(json.dumps({'viewport':[1440,900],'browser':b.version,'browser_wasm_executed':False,'checks':evidence,'page_errors':errors},indent=2))
        print(json.dumps(evidence,indent=2))
finally:server.shutdown()
