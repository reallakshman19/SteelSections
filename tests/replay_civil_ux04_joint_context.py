"""Actual 5-end rack joint and source-bound connection context, no new capacity method."""
import argparse, functools, http.server, json, math, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
fixture=Path(__file__).resolve().parent/'fixtures'
ref=json.loads((fixture/'joint-local-axes-reference.json').read_text())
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
    getmodel=lambda:json.loads(q('json').input_value())
    def select(kind,id):
      q('entity-kind').select_option(kind);q('entity-id').fill(id);q('find-entity').click()
    def solve(name):
      q('solve').click();expect(q('status')).to_contain_text('Analysis returned',timeout=180000)
      with page.expect_download() as dl:q('download-result').click()
      dl.value.save_as(a.evidence/name)
      return json.loads((a.evidence/name).read_text())['result']
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    q('file').set_input_files(a.site/'data/examples/T1_2Tier_Rack_BS5950.json')
    expect(q('status')).to_contain_text('Draft model loaded')
    original=getmodel();port=ref['joint']
    # Real industrial five-ended joint, identity from shared ports rather than coincidence.
    select('joint_ports',port);nav('joint-context-box');ctx=q('joint-context')
    expect(ctx).to_contain_text('Topology: 5 connected member ends')
    expect(ctx.locator('[data-joint-end]')).to_have_count(5)
    q('hud-wide').click()
    axes_checked=[]
    for f in ref['actual_connected_ends']:
      member,end=f['member'],f['end']
      # Pick the actual graphical sketch, not model/DOM injection.
      ctx.get_by_role('button',name='Select '+member+', end '+end,exact=True).click()
      expect(q('selection')).to_contain_text(member)
      expect(ctx.locator('[data-joint-port]')).to_have_attribute('data-joint-port',port)
      expect(ctx.locator('[data-joint-end="'+member+':'+end+'"]')).to_have_class('wb-joint-selected-row')
      values=[float(x) for x in ctx.locator('[data-joint-axes] [data-axis-value]').evaluate_all("cells=>cells.map(c=>c.dataset.axisValue)")]
      expected=[v for row in f['local_to_global_unit_axes'] for v in row]
      assert all(math.isclose(x,y,abs_tol=1e-12) for x,y in zip(values,expected)),(member,values,expected)
      states=ctx.locator('[data-joint-end="'+member+':'+end+'"] [data-release-state]').evaluate_all("cells=>cells.map(c=>c.dataset.releaseState)")
      assert states==['Released' if x else 'Retained' for x in f['stored_release']]
      axes_checked.append({'member':member,'end':end,'axis_components':values,'states':states})
      assert getmodel()==original
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-status','NOT_EVALUATED')
    # Equivalent CSS desktop sizes locally (actual Chrome tab zoom is a separate hosted gate).
    compact=[]
    for w,h in [(1152,720),(960,600)]:
      page.set_viewport_size({'width':w,'height':h})
      d=page.evaluate("()=>({doc:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],screen:[innerWidth,innerHeight]})")
      assert d['doc'][0]<=w+1 and d['doc'][1]<=h+1,d
      assert ctx.locator('[data-joint-end]').count()==5
      assert ctx.locator('[data-joint-axes] [data-axis-value]').count()==9
      assert getmodel()==original
      compact.append(d)
    page.set_viewport_size({'width':1440,'height':900})
    ctx.locator('[data-joint-end]').first.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'01-five-end-topology.png'))
    ctx.locator('[data-joint-axes]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'02-local-axes-and-releases.png'))
    # Linked array ownership must not be silently modified.
    ctx.get_by_text('Preview bending releases on multiple connected ends',exact=True).click()
    expect(ctx.get_by_label('Batch select RACK1_S2__BEAM_T1 i-end',exact=True)).to_be_disabled()
    expect(ctx).to_contain_text('Linked array station RACK1_S2')
    assert getmodel()==original
    baseline=solve('rack-baseline-analysis.json')
    assert all(x['status']=='PASS' for x in baseline['equilibrium_by_combo'].values())
    nav('arrays-box');page.locator('[data-wb-inst-detach="RACK1_S2"]').click()
    expect(q('status')).to_contain_text('Detached RACK1_S2')
    detached=getmodel();assert any(x['id']=='RACK1_S2' and x['detached'] for x in detached['array_instances'])
    select('joint_ports',port);nav('joint-context-box')
    ctx.get_by_text('Preview bending releases on multiple connected ends',exact=True).click()
    selected=['RACK1_S2__BEAM_T1','RACK1_S2__COL_L2']
    for mid in selected:ctx.get_by_label('Batch select '+mid+' i-end',exact=True).check()
    ctx.get_by_label('Batch bending behavior',exact=True).select_option('pin')
    ctx.get_by_role('button',name='Preview selected joint ends',exact=True).click()
    expect(q('status')).to_contain_text('2 end change(s) previewed')
    assert getmodel()==detached
    preview=ctx.locator('.wb-joint-batch-preview');expect(preview.locator('tbody tr')).to_have_count(2)
    assert preview.locator('.wb-joint-dof-changed').count()==4
    preview.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'03-two-end-preview.png'))
    # Selection edits clear a staged preview and do not alter the canonical model.
    ctx.get_by_label('Batch select '+selected[1]+' i-end',exact=True).uncheck()
    expect(ctx.get_by_role('button',name='Apply reviewed joint ends')).to_be_disabled()
    assert getmodel()==detached
    ctx.get_by_label('Batch select '+selected[1]+' i-end',exact=True).check()
    ctx.get_by_role('button',name='Preview selected joint ends',exact=True).click()
    ctx.get_by_role('button',name='Apply reviewed joint ends',exact=True).click()
    expect(q('status')).to_contain_text('Applied 2 reviewed member end(s)')
    edited=getmodel()
    for m in edited['members']:
      before=next(x for x in detached['members'] if x['id']==m['id'])
      if m['id'] in selected:
        assert m['releases_i']==before['releases_i'][:4]+[True,True]
        assert {k:v for k,v in m.items() if k!='releases_i'}=={k:v for k,v in before.items() if k!='releases_i'}
      else:assert m==before
    for k in ['interface_loads','joint_ports','design_opts','array_instances','supports']:assert edited[k]==detached[k]
    q('undo').click();assert getmodel()==detached
    q('redo').click();assert getmodel()==edited
    with page.expect_download() as dl:q('save').click()
    dl.value.save_as(a.evidence/'rack-edited-model.json')
    q('file').set_input_files(a.evidence/'rack-edited-model.json');expect(q('status')).to_contain_text('Draft model loaded');assert getmodel()==edited
    result=solve('rack-edited-analysis.json')
    assert all(x['status']=='PASS' for x in result['equilibrium_by_combo'].values())
    release_cases={}
    for case,actions in result['member_local_end_actions'].items():
      release_cases[case]={}
      for mid in selected:
        actual=actions[mid][:6]
        assert abs(actual[4])<1e-8 and abs(actual[5])<1e-8,(case,mid,actual)
        release_cases[case][mid]=actual
    # The real rack already reported FAIL before edits; do not confuse equilibrium with design approval.
    assert result['frame_analysis_status']==baseline['frame_analysis_status']=='FAIL'
    select('joint_ports',port);nav('joint-context-box')
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-status','NOT_EVALUATED')
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-freshness','CURRENT_RESULT')
    # Controlled source-bound existing weld example from repository native tests.
    q('file').set_input_files(fixture/'joint-s04-controlled.json');expect(q('status')).to_contain_text('Draft model loaded')
    controlled=getmodel()
    select('joint_ports','B');nav('joint-context-box')
    ctx.get_by_role('button',name='Inspect M1 j-end',exact=True).click()
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-freshness','NO_CURRENT_RESULT')
    expect(ctx).to_contain_text('Controlled independent group geometry')
    assessed=solve('existing-component-analysis.json')
    r=next(r for r in assessed['component_design']['joint_connections']['checks'] if r['member_id']=='M1' and r['end']=='j')
    select('joint_ports','B');nav('joint-context-box');ctx.get_by_role('button',name='Inspect M1 j-end',exact=True).click()
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-status',r['status'])
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-freshness','CURRENT_RESULT')
    ctx.locator('[data-capacity-status]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'04-current-component-source.png'))
    # Existing single end editor (mechanics only); current result must vanish immediately.
    ctx.get_by_label('End behaviour',exact=True).select_option('pin')
    ctx.get_by_role('button',name='Apply end releases').click()
    expect(q('status')).to_contain_text('End releases updated')
    changed=getmodel()
    assert changed['design_opts']==controlled['design_opts'] and changed['interface_loads']==controlled['interface_loads']
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-status','NOT_EVALUATED')
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-freshness','NO_CURRENT_RESULT')
    # Same existing comparable-end copy planner, now explicitly staged and previewed.
    ctx.get_by_role('button',name='Choose similar ends · copy releases').click()
    chooser=ctx.locator('[data-copy-targets]')
    checkbox=chooser.locator('label').filter(has_text='M2 · i-end · B').locator('input[type=checkbox]')
    checkbox.check()
    expect(chooser.get_by_role('button',name='Apply releases to selected ends')).to_be_disabled()
    chooser.get_by_role('button',name='Preview comparable end releases').click()
    expect(q('status')).to_contain_text('Comparable end preview ready')
    assert getmodel()==changed
    expect(chooser.locator('.wb-joint-dof-changed')).to_have_count(2)
    chooser.get_by_role('button',name='Apply releases to selected ends').click()
    expect(q('status')).to_contain_text('Copied rotational mechanics to 1 explicit end(s)')
    copied=getmodel();assert copied['design_opts']==controlled['design_opts']
    assert next(m for m in copied['members'] if m['id']=='M2')['releases_i']==[False,False,False,False,True,True]
    q('undo').click();assert getmodel()==changed
    q('undo').click();assert getmodel()==controlled
    # Undo restores input, not an obsolete result.
    expect(ctx.locator('[data-capacity-status]')).to_have_attribute('data-capacity-freshness','NO_CURRENT_RESULT')
    assert not errors,errors
    receipt={'actual_rack_joint':port,'equivalent_css_layouts':compact,'connected_ends':len(axes_checked),'axes_and_dof_parity':axes_checked,'linked_edits_held':True,
       'explicit_detach':True,'batch_exact_selected_ends':selected,'preview_no_mutation':True,'single_undo_redo_exact':True,'save_reopen_exact':True,
       'baseline_rack_frame_status':baseline['frame_analysis_status'],'edited_rack_frame_status':result['frame_analysis_status'],
       'baseline_equilibrium_checks':len(baseline['equilibrium_by_combo']),'edited_equilibrium_checks':len(result['equilibrium_by_combo']),
       'released_end_signed_local_actions':release_cases,'current_component_status':r['status'],'current_component_cases':list(r['cases']),'capacity_source':r['reference'],
       'capacity_invalidated_on_edit':True,'comparable_copy_preview_atomic':True,'physical_definitions_preserved':True,'page_errors':errors}
    (a.evidence/'joint-context-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));b.close()
finally:server.shutdown()
