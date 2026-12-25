"""Actual graphical weld/bolt editing, named face actions, baseplate geometry and source coverage."""
import argparse, functools, http.server, json, math, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
fixture=Path(__file__).resolve().parent/'fixtures'
ref=json.loads((fixture/'connection-detail-reference.json').read_text())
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
    def select(kind,id):
      q('entity-kind').select_option(kind);q('entity-id').fill(id);q('find-entity').click()
    def solve(name):
      q('solve').click();expect(q('status')).to_contain_text('Analysis returned',timeout=180000)
      with page.expect_download() as d:q('download-result').click()
      d.value.save_as(a.evidence/name);return json.loads((a.evidence/name).read_text())['result']
    def vec(locator):
      return [float(x) for x in locator.locator('[data-signed-value]').evaluate_all("nodes=>nodes.map(x=>x.dataset.signedValue)")]
    def close(a,b):return len(a)==len(b) and all(math.isclose(x,y,abs_tol=1e-8,rel_tol=1e-10) for x,y in zip(a,b))
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    q('file').set_input_files(fixture/'joint-s04-controlled.json');expect(q('status')).to_contain_text('Draft model loaded')
    original=model();result=solve('weld-original-analysis.json')
    # Exact selected S04 end links to the current source-bound connection face.
    select('joint_ports','B');nav('joint-context-box');ctx=q('joint-context')
    ctx.get_by_role('button',name='Inspect M1 j-end',exact=True).click()
    ctx.get_by_role('button',name='Open weld / bolt assessment',exact=True).click()
    assert q('joint-member').input_value()=='M1' and q('joint-end').input_value()=='j'
    demand=q('joint-demand');demand.get_by_label('Face demand case').select_option('U')
    expected=next(r for r in result['component_design']['joint_connections']['checks'] if r['member_id']=='M1' and r['end']=='j')['cases']['U']['face_actions']
    assert close(vec(demand.locator('[data-face-demand-vector]')),expected)
    expect(demand.locator('[data-face-receipt-match]')).to_have_attribute('data-face-receipt-match','true')
    expect(demand.locator('[data-face-capacity]')).to_have_attribute('data-face-capacity','REVIEW')
    demand.locator('[data-face-demand-vector]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'00-current-signed-face-demand.png'))
    q('joint-offset').fill('100,-40,25');demand.get_by_label('Face demand case').select_option('U')
    shift=next(f['signed_member_on_face_kN_kNm'] for f in ref['face_reference_cases'] if f['case']=='U' and f['member']=='M1' and f['end']=='j' and f['plane_normal']=='x' and f['offset_nuv_mm']==[100,-40,25])
    assert close(vec(demand.locator('[data-face-demand-vector]')),shift)
    expect(demand.locator('[data-face-capacity]')).to_have_attribute('data-face-capacity','NOT_EVALUATED')
    assert model()==original
    demand.locator('[data-face-demand-vector]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'00b-draft-face-demand.png'))
    q('joint-offset').fill('0,0,0');expect(demand.locator('[data-face-capacity]')).to_have_attribute('data-face-capacity','REVIEW')
    q('hud-wide').click()
    def outline(reference='Explicit synthetic plate drawing D1'):
      details=q('joint-plate-outline')
      if details.get_attribute('open') is None:details.locator('summary').click()
      for k,v in [('umin','-150'),('umax','150'),('vmin','-100'),('vmax','100')]:q('joint-plate-'+k).fill(v)
      q('joint-plate-reference').fill(reference)
    outline()
    editor=q('joint-geometry-table');svg=editor.locator('[data-face-canvas]')
    expect(svg.locator('[data-declared-plate-outline]')).to_have_count(1)
    # Graphical move: actual handle position and explicit declared outline define the scale.
    handle=svg.locator('[data-geometry-handle="0:0"]');handle.scroll_into_view_if_needed()
    # Shared weld corner cannot silently choose one of two overlapping handles.
    initial=handle.bounding_box();page.mouse.click(initial['x']+initial['width']/2,initial['y']+initial['height']/2)
    expect(q('status')).to_contain_text('Overlapping handles')
    assert model()==original
    editor.locator('tbody tr').first.get_by_role('button',name='Select effective geometry row').click();handle.scroll_into_view_if_needed()
    loc=svg.evaluate("""s=>{const h=s.querySelector('[data-geometry-handle="0:0"]'),r=s.querySelector('[data-declared-plate-outline]'),p=s.createSVGPoint(),m=s.getScreenCTM();const k=Number(r.getAttribute('width'))/300;p.x=Number(h.getAttribute('cx'));p.y=Number(h.getAttribute('cy'));const a=p.matrixTransform(m);p.x-=20*k;const b=p.matrixTransform(m);return [[a.x,a.y],[b.x,b.y]]}""")
    page.mouse.move(*loc[0]);page.mouse.down();page.mouse.move(*loc[1],steps=8);page.mouse.up()
    weld_click=[float(v) for v in q('joint-geometry').input_value().splitlines()[0].split(',')][:2]
    assert abs(weld_click[0]+120)<=1 and abs(weld_click[1]+50)<=1,weld_click
    # Pixel/authoring snap is approximate, precision numeric coordinates remain authoritative.
    editor.locator('tbody tr').first.locator('input').nth(0).fill('-119.75')
    editor.locator('tbody tr').first.locator('input').nth(1).fill('-50')
    assert q('joint-geometry').input_value().splitlines()[0].startswith('-119.75,-50,')
    assert model()==original
    svg.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'01-weld-actual-draft.png'))
    q('joint-apply').click();expect(q('status')).to_contain_text('Review and confirm');assert model()==original
    q('joint-template-confirm').check();q('joint-apply').click();expect(q('status')).to_contain_text('Connection saved.')
    weld=model();s=next(s for s in weld['design_opts']['joint_connection_checks'] if s['member_id']=='M1')
    assert s['segments_uv_mm'][0][0]==-119.75 and s['detail_plate_bounds_uv_mm']==[-150,150,-100,100]
    assert s['detail_plate_reference']=='Explicit synthetic plate drawing D1'
    for k in ['joint_ports','members','supports','interface_loads']:assert weld[k]==original[k]
    expect(demand.locator('[data-face-capacity]')).to_have_attribute('data-face-capacity','NOT_EVALUATED')
    q('undo').click();assert model()==original
    q('redo').click();assert model()==weld
    # Type switch must not silently reinterpret old weld endpoints as bolts.
    q('joint-member').fill('M2');q('joint-end').select_option('i');q('joint-load').click()
    q('joint-type').select_option('bolt');assert q('joint-geometry').input_value()==''
    q('joint-plane').select_option('x');q('joint-offset').fill('0,0,0');q('joint-reference').fill('Controlled explicit bolt detail')
    outline('Explicit synthetic plate drawing D2')
    editor.get_by_label('Face geometry gesture').select_option('bolt')
    svg=editor.locator('[data-face-canvas]');svg.scroll_into_view_if_needed()
    for u,v in [(-100,-60),(100,-60),(-100,60),(100,60)]:
      svg.scroll_into_view_if_needed()
      pt=svg.evaluate("""(s,[u,v])=>{const r=s.querySelector('[data-declared-plate-outline]'),p=s.createSVGPoint(),k=Number(r.getAttribute('width'))/300;p.x=210+u*k;p.y=146-v*k;const q=p.matrixTransform(s.getScreenCTM());return [q.x,q.y]}""",[u,v])
      page.mouse.click(*pt)
    click_centres=[[float(v) for v in line.split(',')] for line in q('joint-geometry').input_value().splitlines()]
    exact_centres=[[-100,-60],[100,-60],[-100,60],[100,60]]
    assert len(click_centres)==4 and all(abs(x-y)<=1 for point,expected in zip(click_centres,exact_centres) for x,y in zip(point,expected)),click_centres
    for index,centre in enumerate(exact_centres):
      for axis,v in enumerate(centre):editor.locator('tbody tr').nth(index).locator('input').nth(axis).fill(str(v))
    assert q('joint-geometry').input_value().splitlines()==['-100,-60','100,-60','-100,60','100,60']
    assert model()==weld
    q('joint-apply').click();expect(q('status')).to_contain_text('Review and confirm')
    q('joint-template-confirm').check();q('joint-apply').click();expect(q('status')).to_contain_text('All declared resistance values must be positive');assert model()==weld
    q('joint-parameters').get_by_label('Bolt shear resistance kN').fill('100')
    q('joint-parameters').get_by_label('Bolt tension resistance kN').fill('100')
    q('joint-template-confirm').check()
    svg.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'02-bolt-actual-draft.png'))
    q('joint-apply').click();expect(q('status')).to_contain_text('Connection saved.')
    bolt=model();s=next(s for s in bolt['design_opts']['joint_connection_checks'] if s['member_id']=='M2')
    assert s['bolts_uv_mm']==[[-100,-60],[100,-60],[-100,60],[100,60]]
    assert 'bearing_parts' not in s
    for k in ['joint_ports','members','supports','interface_loads']:assert bolt[k]==original[k]
    with page.expect_download() as dl:q('save').click()
    dl.value.save_as(a.evidence/'connection-model.json')
    q('file').set_input_files(a.evidence/'connection-model.json');expect(q('status')).to_contain_text('Draft model loaded');assert model()==bolt
    resolved=solve('weld-bolt-analysis.json')
    assert all(r['status']=='PASS' for r in resolved['equilibrium_by_combo'].values())
    bolt_check=next(r for r in resolved['component_design']['joint_connections']['checks'] if r['member_id']=='M2')
    assert bolt_check['status']=='NOT_EVALUATED' and all(c['bearing']['status']=='NOT_EVALUATED' for c in bolt_check['cases'].values()),bolt_check
    # S06 exact configured member-end drilldown, without guessing a governing connection case.
    nav("results-box");ex=q("results-explorer");ex.get_by_label("Review scope").select_option("Internal joint")
    row=ex.locator('[data-review-row="M2 / i"]');expect(row).to_contain_text("NOT_EVALUATED");expect(row).to_contain_text("Not reported")
    row.get_by_role("button",name="Inspect Internal joint M2 / i").click()
    expect(q("entity-id")).to_have_value("M2")
    expect(ctx.locator('[data-joint-end="M2:i"]')).to_have_count(1)
    expect(ctx.locator('[data-joint-end="M2:i"] [data-release-state]')).to_have_count(6)
    assert model()==bolt

    select('joint_ports','B');nav('joint-context-box');ctx.get_by_role('button',name='Inspect M2 i-end',exact=True).click();ctx.get_by_role('button',name='Open weld / bolt assessment').click()
    expect(demand.locator('[data-face-capacity]')).to_have_attribute('data-face-capacity','NOT_EVALUATED')
    expect(demand.locator('[data-face-capacity]')).to_have_attribute('data-face-freshness','CURRENT_RESULT')
    # Grade edit must invalidate current component coverage, with no resistance re-use.
    nav('settings-box');settings=q('project-settings');settings.get_by_label('Steel grade',exact=True).select_option('S355')
    settings.get_by_role('button',name='Apply project settings').click();expect(q('status')).to_contain_text('Project settings applied')
    grade_model=model();assert grade_model['grade']=='S355'
    grade_checks=grade_model["design_opts"]["joint_connection_checks"]
    assert all(c.get("reconfirm_required") is True and c.get("reconfirm_reason") for c in grade_checks)
    assert [{k:v for k,v in c.items() if k not in ("reconfirm_required","reconfirm_reason")} for c in grade_checks]==bolt["design_opts"]["joint_connection_checks"]
    assert {k:v for k,v in grade_model["design_opts"].items() if k!="joint_connection_checks"}=={k:v for k,v in bolt["design_opts"].items() if k!="joint_connection_checks"}
    select('joint_ports','B');nav('joint-context-box');ctx.get_by_role('button',name='Inspect M2 i-end',exact=True).click();ctx.get_by_role('button',name='Open weld / bolt assessment').click()
    expect(demand.locator('[data-face-capacity]')).to_have_attribute('data-face-capacity','NOT_EVALUATED')
    expect(demand.locator('[data-face-capacity]')).to_have_attribute('data-face-freshness','RECONFIRM_REQUIRED')
    q('undo').click();assert model()==bolt
    # Actual partial source support: explicit plate but missing anchor count/edge.
    q('file').set_input_files(a.site/'data/examples/T1_2Tier_Rack_BS5950.json');expect(q('status')).to_contain_text('Draft model loaded')
    rack=model();source=rack['supports'][0];sid=source['id'];port=source['port_id']
    rack_result=solve('rack-source-analysis.json')
    select('supports',sid);nav('inspector-box');q('inspector').get_by_role('button',name='Open graphical baseplate detail').click()
    bp=q('baseplate-detail');expect(bp).to_contain_text(sid);expect(bp.locator('[data-baseplate-outline]')).to_have_count(1)
    expect(bp.locator('[data-baseplate-anchor]')).to_have_count(0)
    expect(bp).to_contain_text('Actual detail unconfirmed')
    case=bp.get_by_label('Baseplate demand ULS case').input_value()
    rx=rack_result['reactions'][port]['ULS_combos'][case];keys=['Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm']
    assert close(vec(bp.locator('[data-baseplate-global-reaction]')),[rx[k] for k in keys])
    host=next(m for m in rack['members'] if m['role'] in ('column','post','hanger') and port in (m['ni_port'],m['nj_port']))
    bp.get_by_role('button',name='Inspect attached steel member').click()
    expect(q('selection')).to_contain_text(host['id'])
    select('supports',sid);nav('inspector-box');q('inspector').get_by_role('button',name='Open graphical baseplate detail').click()
    assert model()==rack
    bp.get_by_label('Baseplate width B (mm)',exact=True).fill('500')
    bp.get_by_label('Baseplate thickness t (mm)',exact=True).fill('20')
    bp.get_by_label('Anchor count',exact=True).select_option('6')
    bp.get_by_label('Anchor edge (mm)',exact=True).fill('50')
    bp.get_by_label('Documented baseplate detail reference',exact=True).fill('Explicit synthetic 6-anchor review')
    expect(bp.locator('[data-baseplate-anchor]')).to_have_count(6)
    expect(bp.locator('[data-baseplate-capacity]')).to_have_attribute('data-baseplate-capacity','NOT_EVALUATED')
    bp.get_by_role('button',name='Preview baseplate detail').click()
    expect(bp.get_by_role('button',name='Apply reviewed baseplate detail')).to_be_disabled()
    anchors=[json.loads(x) for x in bp.locator('[data-baseplate-anchor]').evaluate_all("nodes=>nodes.map(x=>x.dataset.anchorXy)")]
    assert anchors==[[-200,-180],[200,-180],[-200,0],[200,0],[-200,180],[200,180]],anchors
    bp.locator('[data-baseplate-svg]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'03-baseplate-layout-preview.png'))
    assert model()==rack
    bp.get_by_label('Confirm actual baseplate detail').check();bp.get_by_role('button',name='Apply reviewed baseplate detail').click()
    expect(q('status')).to_contain_text('Baseplate detail saved')
    edited=model();sp=next(s for s in edited['supports'] if s['id']==sid)
    assert sp['baseplate']['n_bolts']==6 and sp['baseplate']['plate_B_mm']==500 and sp['baseplate']['edge_dist_mm']==50
    assert sp['baseplate']['anchor_axial_k_kn_m']==source['baseplate']['anchor_axial_k_kn_m'] and sp['restraint_6dof']==source['restraint_6dof']
    for k in ['members','joint_ports','interface_loads','design_opts']:assert edited[k]==rack[k]
    q('undo').click();assert model()==rack
    q('redo').click();assert model()==edited
    actual=solve('rack-reviewed-plate-analysis.json')
    assert all(r['status']=='PASS' for r in actual['equilibrium_by_combo'].values())
    rr=actual['reactions'][port]['ULS_combos'][case];assert close([rr[k] for k in keys],[rx[k] for k in keys])
    # EC existing compression-only source: do not invent bolt/anchor assessment.
    q('file').set_input_files(a.site/'data/examples/T2_Mixed_Sleeper_Corridor_EC3.json');expect(q('status')).to_contain_text('Draft model loaded')
    ec=model();ecsp=next(s for s in ec['supports'] if s.get('baseplate'));select('supports',ecsp['id']);nav('inspector-box');q('inspector').get_by_role('button',name='Open graphical baseplate detail').click()
    expect(bp).to_contain_text('EC3 existing compression-only screen does not evaluate anchor or weld resistance')
    expect(bp.locator('[data-baseplate-anchor]')).to_have_count(0)
    assert model()==ec
    ecresult=solve('ec3-source-analysis.json')
    ec_check=ecresult['component_design']['connections'][ecsp['id']]
    assert ec_check['status']=='NOT_EVALUATED',ec_check
    select('supports',ecsp['id']);nav('inspector-box');q('inspector').get_by_role('button',name='Open graphical baseplate detail').click()
    expect(bp.locator('[data-baseplate-capacity]')).to_have_attribute('data-baseplate-capacity','NOT_EVALUATED')
    expect(bp).to_contain_text('CURRENT SCREEN')
    assert model()==ec and not errors,errors
    receipt={'actual_face_binding':'M1 j x; M2 i x','current_source_face_match':True,'signed_offset_reference_vector':shift,'weld_graphical_endpoint_exact_override':-119.75,'graphical_snap_within_1mm':True,'weld_review_required':True,'bolt_graphical_centres':s['bolts_uv_mm'],'missing_resistance_held':True,'bolt_actual_status':bolt_check['status'],'source_partial_layout_not_inferred':True,'baseplate_explicit_centres_mm':anchors,'baseplate_reaction_before':rx,'baseplate_reaction_after':rr,'baseplate_screen_before':rack_result['component_design']['connections'][sid]['status'],'baseplate_screen_after':actual['component_design']['connections'][sid]['status'],'ec3_anchor_coverage_not_evaluated':True,'ec3_actual_component_status':ec_check['status'],'grade_edit_invalidated':True,'exact_host_link':host['id'],'all_geometry_draft_not_mutation':True,'canonical_undo_redo_reopen':True,'connection_equilibrium_checks':len(resolved['equilibrium_by_combo']),'baseplate_equilibrium_checks':len(actual['equilibrium_by_combo']),'page_errors':errors}
    (a.evidence/'connection-detail-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));b.close()
finally:server.shutdown()
