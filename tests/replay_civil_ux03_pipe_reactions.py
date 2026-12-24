"""Desktop end-to-end original source JSON/CSV → preview → atomic model → WASM solve."""
import argparse, csv, functools, gzip, hashlib, http.server, json, math, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
fixture=Path(__file__).resolve().parent/'fixtures/pipe-reactions'
for name in ['source-current','source-stale']:
    (a.evidence/(name+'.json')).write_bytes(gzip.decompress((fixture/(name+'.json.gz')).read_bytes()))
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[]
try:
  with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=['--no-sandbox','--disable-dev-shm-usage'])
    page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(f'http://127.0.0.1:{server.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    nav=lambda k:page.locator(f'[data-hud="{k}"]').click()
    model=lambda:json.loads(q('json').input_value())
    q('draw-section').locator('option[value="UB 203x133x25"]').wait_for(state='attached',timeout=60000)
    q('draw-section').select_option('UB 203x133x25');q('generic-shapes').get_by_label('Repository quick shape').select_option('WALL_CANTILEVER')
    f=q('generic-shape-editor');f.get_by_label('Length L (mm)',exact=True).fill('2000');f.get_by_label('Host idealization',exact=True).select_option('fixed');f.get_by_role('button',name='Create editable support').click()
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    original=model();member=original['members'][0];port=member['ni_port'];assert len(original['members'])==1 and not original['interface_loads']
    nav('bulk-load-box');imp=q('pipe-reaction-import')
    imp.get_by_text('Import PipeComponentData support reactions',exact=True).click()
    inp=imp.get_by_label('Original PipeComponentData result file',exact=True)
    inp.set_input_files(a.evidence/'source-stale.json');expect(imp.get_by_role('status')).to_contain_text('No eligible source reactions')
    assert model()==original
    inp.set_input_files(fixture/'source-stale.csv');expect(imp.get_by_role('status')).to_contain_text('No eligible source reactions')
    assert model()==original
    inp.set_input_files(a.evidence/'source-current.json');expect(imp.get_by_role('status')).to_contain_text('Source read')
    expect(imp).to_contain_text('3 eligible / 13 held')
    imp.get_by_role('button',name='Select all listed absolute cases').click()
    assert all(imp.get_by_label('Import source case '+c,exact=True).is_checked() for c in ['SUS','OPE1','HYD'])
    assert imp.locator('input[aria-label^="Import source case"]').count()==3 and model()==original
    imp.get_by_role('button',name='Clear selected source cases').click()
    assert not any(imp.get_by_label('Import source case '+c,exact=True).is_checked() for c in ['SUS','OPE1','HYD'])
    assert model()==original

    imp.get_by_text('Review held source rows (13)',exact=True).click()
    expect(imp).to_contain_text('N1 / EXP')
    expect(imp).to_contain_text('not CALCULATED')
    imp.get_by_text('Review held source rows (13)',exact=True).click()
    q('hud-wide').click()
    def mapping():
      imp.get_by_label('Source axes rotation').select_option('zup-x')
      for case in ['SUS','OPE1','HYD']:imp.get_by_label('Import source case '+case,exact=True).check()
      imp.get_by_label('Source node',exact=True).select_option('N1')
      imp.get_by_role('button',name='Use selected canvas member').click()
      assert imp.get_by_label('Target steel member',exact=True).input_value()==member['id']
      imp.get_by_label('Measure station from',exact=True).select_option('j')
      imp.get_by_label('Station (mm)',exact=True).fill('500.125')
      imp.get_by_label('Physical interface type',exact=True).select_option('anchor')
      imp.get_by_label('Reaction datum',exact=True).select_option('interface')
      for axis,value in zip('XYZ',[100,200,300]):imp.get_by_label('Offset '+axis+' (mm)',exact=True).fill(str(value))
      imp.get_by_label('Confirm engineering review of source basis').check()
    mapping()
    # Explicitly hold an invalid station, then recover via the same real UI.
    imp.get_by_label('Station (mm)',exact=True).fill('2001')
    imp.get_by_role('button',name='Preview signed reactions').click();expect(imp.get_by_role('status')).to_contain_text('outside');assert model()==original
    imp.get_by_label('Station (mm)',exact=True).fill('500.125')
    imp.get_by_role('button',name='Preview signed reactions').click();expect(imp.get_by_role('status')).to_contain_text('Signed preview ready')
    table=imp.locator('.wb-pipe-preview-cards')
    expect(table.locator('.wb-pipe-preview-card')).to_have_count(3)
    assert model()==original
    json_preview=table.locator('.wb-pipe-preview-card').all_text_contents()
    table.locator('.wb-pipe-preview-card').first.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'01-json-signed-preview.png'))
    # Mapping edits invalidate the preview and do not alter model.
    imp.get_by_label('Offset Z (mm)',exact=True).fill('301')
    expect(imp.get_by_role('button',name='Apply reviewed pipe reactions')).to_have_count(0)
    assert model()==original
    # CSV original exporter has exactly same actions and no node coordinates/tag.
    inp.set_input_files(fixture/'source-current.csv');expect(imp.get_by_role('status')).to_contain_text('Source read')
    expect(imp).to_contain_text('8 non-NODE rows ignored')
    mapping();imp.get_by_role('button',name='Preview signed reactions').click();expect(imp.get_by_role('status')).to_contain_text('Signed preview ready')
    csv_preview=imp.locator('.wb-pipe-preview-card').all_text_contents()
    assert csv_preview==json_preview,(csv_preview,json_preview)
    # Apply original JSON to preserve source geometry and tag in canonical receipt.
    inp.set_input_files(a.evidence/'source-current.json');expect(imp.get_by_role('status')).to_contain_text('Source read')
    mapping();imp.get_by_role('button',name='Preview signed reactions').click();imp.get_by_role('button',name='Apply reviewed pipe reactions').click()
    expect(imp.get_by_role('status')).to_contain_text('Imported 3 complete case vector')
    applied=model();assert len(applied['interface_loads'])==1
    l=applied['interface_loads'][0];rr=applied['metadata']['pipe_reaction_imports'][0]
    assert applied['load_combinations']==original['load_combinations']
    assert applied['metadata']['include_self_weight']==original['metadata']['include_self_weight']
    assert rr['source']['sha256']==hashlib.sha256((a.evidence/'source-current.json').read_bytes()).hexdigest()
    assert rr['sourceAudit']['held']==13 and len(rr['sourceAudit']['heldRows'])==13 and rr['sourceAudit']['eligibleNotMapped']==[]
    assert rr['rows'][0]['sourceTag']=='ANCHOR' and rr['rows'][0]['sourceXYZmm']==[0,0,0]
    assert all(len(r['rawSupportOnPipe_N_Nmm'])==6 and len(r['loadOnSteel_kN_kNm'])==6 for r in rr['rows'])
    assert l['eccentricity_xyz_m']==[.1,.2,.3] and l['action_reference']=='interface'
    q('undo').click();assert model()==original
    q('redo').click();assert model()==applied
    # The user-facing source record can be downloaded and is still present after reopen.
    imp.get_by_text(rr['source']['fileName']+' · '+rr['source']['fingerprint']+' · 3 mapped case rows',exact=True).click()
    expect(imp).to_contain_text('Matches imported snapshot')
    with page.expect_download() as d:imp.get_by_role('button',name='Download source receipt').click()
    d.value.save_as(a.evidence/'import-receipt.json')
    assert json.loads((a.evidence/'import-receipt.json').read_text())==rr
    page.screenshot(path=str(a.evidence/'02-import-record.png'))
    # Reject duplicate actual export even when imported from the alternate wire format.
    inp.set_input_files(fixture/'source-current.csv');expect(imp.get_by_role('status')).to_contain_text('Source read')
    mapping();imp.get_by_role('button',name='Preview signed reactions').click()
    expect(imp.get_by_role('status')).to_contain_text('already imported')
    assert model()==applied
    # Explicit solve must not proceed with silently omitted absolute cases.
    q('solve').click();expect(q('status')).to_contain_text('explicit separate ULS and SLS',timeout=120000)
    assert model()==applied
    if q('hud-wide').get_attribute('aria-pressed')=='true':q('hud-wide').click()
    nav('settings-box');settings=q('project-settings')
    settings.get_by_label('Load combination basis',exact=True).select_option('explicit')
    settings.get_by_text('Stage separate checks from actual load cases',exact=True).click()
    settings.get_by_label('Separate ULS factor',exact=True).fill('1');settings.get_by_label('Separate SLS factor',exact=True).fill('1')
    settings.get_by_role('button',name='Stage imported absolute cases separately').click()
    expect(settings).to_contain_text('D steel-weight factor must be an explicit positive factor')
    settings.get_by_label('Steel D ULS factor',exact=True).fill('1');settings.get_by_label('Steel D SLS factor',exact=True).fill('1')
    settings.get_by_role('button',name='Stage imported absolute cases separately').click()
    expect(settings).to_contain_text('12 explicit imported-case factor rows staged')
    settings.get_by_role('button',name='Apply project settings').click();expect(q('status')).to_contain_text('Project settings applied')
    solved=model();assert len(solved['load_combinations']['ULS'])==len(solved['load_combinations']['SLS'])==3
    assert all(len(f)==2 and f['D']==1 for g in solved['load_combinations'].values() for f in g.values()) 
    with page.expect_download() as d:q('save').click()
    d.value.save_as(a.evidence/'receiver-model.json')
    q('file').set_input_files(a.evidence/'receiver-model.json');expect(q('status')).to_contain_text('Draft model loaded');assert model()==solved
    q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
    with page.expect_download() as d:q('download-result').click()
    d.value.save_as(a.evidence/'analysis-with-steel-weight.json')
    result=json.loads((a.evidence/'analysis-with-steel-weight.json').read_text())['result']
    eq=result['equilibrium_by_combo'];assert len(eq)==6 and all(v['status']=='PASS' for v in eq.values()),eq
    reaction_keys=['Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm']
    root=next(n for n in solved['joint_ports'] if n['id']==port)['xyz_m']
    x,y,z=[l['xyz_m'][i]+l['eccentricity_xyz_m'][i]-root[i] for i in range(3)]
    with (a.site/'data/bs_sections_catalog.csv').open() as f:mass=float(next(r for r in csv.DictReader(f) if r['name']==member['section'])['mass_kg_m'])
    weight=mass*2*solved['analysis']['gravity_m_s2']/1000
    hand_results={}
    for rec in rr['rows']:
      key=rec['targetCase'];fx,fy,fz,mx,my,mz=rec['loadOnSteel_kN_kNm']
      # Steel member centre of gravity at x=1 m; pipe original action at x,y,z.
      hand=[-fx,-fy+weight,-fz,-(mx+y*fz-z*fy),-(my+z*fx-x*fz),-(mz+x*fy-y*fx)+weight]
      actual=result['reactions'][port]['ULS_combos']['ULS_'+key]
      assert all(math.isclose(actual[k],v,abs_tol=1e-7) for k,v in zip(reaction_keys,hand)),(actual,hand)
      hand_results[key]={'hand':dict(zip(reaction_keys,hand)),'actual':actual}
    # F01: direct persisted JSON bypass must fail at actual WASM solve.
    # Importing a draft stays possible for diagnosis; it must never solve.
    tampered=json.loads(json.dumps(solved))
    tampered["interface_loads"][0]["actions_by_case"]["PCD_1c45cdcd_SUS"]["FY"]*=2
    bad=a.evidence/"held-tampered-model.json";bad.write_text(json.dumps(tampered))
    q("file").set_input_files(bad);expect(q("status")).to_contain_text("Draft model loaded")
    q("solve").click();expect(q("status")).to_contain_text("Pipe source custody",timeout=120000)
    expect(q("download-result")).not_to_be_visible()
    page.screenshot(path=str(a.evidence/"03-source-custody-hold.png"))
    q("file").set_input_files(a.evidence/"receiver-model.json")
    expect(q("status")).to_contain_text("Draft model loaded");assert model()==solved
    q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
    nav('bulk-load-box')
    imp=q('pipe-reaction-import')
    if imp.locator('details.wb-pipe-import').get_attribute('open') is None:
      imp.get_by_text('Import PipeComponentData support reactions',exact=True).click()
    imp.get_by_label('Hypothetical scenario reason').fill('Synthetic sensitivity only')
    imp.get_by_label('Confirm separate hypothetical study').check()
    with page.expect_download() as d:imp.get_by_role('button',name='Export hypothetical study JSON').click()
    studyPath=a.evidence/'hypothetical-study.json';d.value.save_as(studyPath)
    study=json.loads(studyPath.read_text())
    assert model()==solved and study['project_id'].endswith('-HYPOTHETICAL')
    assert study['metadata']['pipe_hypothetical_scenario']['original_receipts']==solved['metadata']['pipe_reaction_imports']
    assert all(c.startswith('HYP_PCD_') for c in study['interface_loads'][0]['actions_by_case'])
    q('file').set_input_files(studyPath);expect(q('status')).to_contain_text('Draft model loaded')
    q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
    page.screenshot(path=str(a.evidence/'04-hypothetical-study.png'))
    # Ensure the new source-custody module and bundle work from the warmed
    # service-worker cache, not only through online module fetches.
    page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
    assert page.evaluate("async () => !!(await caches.match(new URL('workbench-pipe-custody.mjs', location.href)))")
    assert page.evaluate("""async()=>{const cfg=await (await fetch('runtime-config.json')).json();
      return !!cfg.bundleURL && !!(await caches.match(new URL(cfg.bundleURL,location.href)));}"""), "Exact solver bundle absent from service worker cache"
    page.context.set_offline(True);page.reload(wait_until='domcontentloaded')
    page.get_by_role('button',name='3D Workbench',exact=True).click()
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    q('file').set_input_files(a.evidence/'receiver-model.json');expect(q('status')).to_contain_text('Draft model loaded')
    q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
    page.context.set_offline(False)
    assert not errors,errors
    report={'source_sha256':rr['source']['sha256'],'source_fingerprint':rr['source']['fingerprint'],'eligible_node_cases':3,'held_node_cases':13,'stale_json_csv_refused':True,'json_csv_preview_equal':True,'duplicate_refused':True,'source_tag_and_xyz_preserved':True,'no_model_mutation_before_apply':True,'undo_redo_exact':True,'save_reopen_exact':True,'explicit_combinations_required':True,'steel_self_weight_kn':weight,'steel_weight_added_once':True,'source_custody_tampered_draft_held':True,'separate_hypothetical_study_reopened_and_solved':True,'warmed_offline_source_receipt_reopened_and_solved':True,'equilibrium_checks':len(eq),'reactions':hand_results,'page_errors':errors}
    (a.evidence/'pipe-reaction-browser-receipt.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2));b.close()
finally:server.shutdown()
