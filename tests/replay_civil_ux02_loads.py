"""Actual browser graphical point-load card, draft movement and signed case proof."""
import argparse, functools, http.server, json, math, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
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
    q('view').select_option('front');q('fit').click()
    q('tool').select_option('add-load')
    markers=q('canvas').locator('[data-layer="author-dimensions"] rect')
    expect(markers).to_have_count(2)
    b0,b1=markers.nth(0).bounding_box(),markers.nth(1).bounding_box()
    x=(b0['x']+b0['width']/2+b1['x']+b1['width']/2)/2;y=(b0['y']+b0['height']/2+b1['y']+b1['height']/2)/2
    page.mouse.click(x,y)
    loads=q('member-loads');expect(loads.get_by_text('Point load at selected station',exact=True)).to_be_visible()
    expect(q('canvas').locator('[data-layer="ghost-load"]')).to_have_attribute('visibility','visible')
    assert model()==original
    # Actual point pick; switch origin and drag station along the dimensioned i/j rail.
    loads.get_by_label('Measure from',exact=True).select_option('j')
    rail=loads.get_by_role('slider',name='Draft load station along member i to j')
    rail.scroll_into_view_if_needed()
    screen=rail.evaluate("""svg=>{const p=svg.createSVGPoint(),m=svg.getScreenCTM();return [(.5),(.75)].map(r=>{p.x=28+264*r;p.y=33;const q=p.matrixTransform(m);return [q.x,q.y]})}""")
    page.mouse.move(*screen[0]);page.mouse.down();page.mouse.move(*screen[1],steps=8);page.mouse.up()
    station=loads.get_by_label('Station (mm)',exact=True);assert abs(float(station.input_value())-500)<10, station.input_value()
    assert model()==original
    rail.press('Home');assert abs(float(station.input_value())-2000)<1e-8
    rail.press('End');assert abs(float(station.input_value()))<1e-8
    station.fill('500.125')
    loads.get_by_label('Load name',exact=True).fill('Six signed actions')
    loads.get_by_label('Action reference',exact=True).select_option('interface')
    for axis,val in zip('XYZ',(100,200,300)):loads.get_by_label('Eccentricity '+axis+' (mm)',exact=True).fill(str(val))
    for key,val in {'FX (kN)':10,'FY (kN)':-20,'FZ (kN)':30,'MX (kN·m)':-1,'MY (kN·m)':2,'MZ (kN·m)':0}.items():
        loads.get_by_label(key,exact=True).fill(str(val))
    preview=loads.locator('.wb-live-action-preview')
    expect(preview).to_contain_text('Preview: D')
    expect(preview.get_by_role('row').nth(3)).to_contain_text('At target')
    assert [float(x) for x in preview.get_by_role('row').nth(3).locator('td').all_text_contents()]==[10,-20,30,11,2,-4]
    expect(q('canvas').locator('[data-draft-moment-cue]')).to_have_attribute('visibility','visible')
    # Target-referenced vectors are already transported even with a nonzero
    # geometric offset. Switching the draft datum must not apply r x F twice.
    loads.get_by_label('Action reference',exact=True).select_option('target')
    assert [float(x) for x in preview.get_by_role('row').nth(3).locator('td').all_text_contents()]==[10,-20,30,-1,2,0]
    loads.get_by_label('Action reference',exact=True).select_option('interface')
    assert [float(x) for x in preview.get_by_role('row').nth(3).locator('td').all_text_contents()]==[10,-20,30,11,2,-4]
    assert model()==original
    preview.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/'01-actual-pointer-draft.png'))
    loads.get_by_role('button',name='Apply member load',exact=True).click();expect(q('status')).to_contain_text('Saved load')
    applied=model();l=applied['interface_loads'][0];id=l['id'];assert l['action_reference']=='interface' and l['eccentricity_xyz_m']==[.1,.2,.3]
    assert l['actions_by_case']=={'D':{'FX':10,'FY':-20,'FZ':30,'MX':-1,'MY':2,'MZ':0}}
    assert math.isclose(l['station_ratio'],.7499375,abs_tol=1e-12)
    # Add a second named action on the same physical load, then review it explicitly.
    nav('member-loads-box');loads.get_by_role('button',name='Edit load '+id).click()
    loads.get_by_role('button',name='Add custom load case').click()
    case=loads.locator('fieldset.wb-load-case').last;case.get_by_label('Case name',exact=True).fill('MOMENT')
    case.get_by_label('MX (kN·m)',exact=True).fill('0');case.get_by_label('MZ (kN·m)',exact=True).fill('-3')
    loads.get_by_label('Draft preview case',exact=True).select_option('MOMENT')
    expect(preview).to_contain_text('Preview: MOMENT')
    assert preview.get_by_role('row').nth(1).locator('td').all_text_contents()==['—','—','—','0','—','-3']
    expect(q('canvas').locator('[data-draft-moment-label]')).to_contain_text('0, —, -3')
    expect(q('canvas').locator('[data-draft-moment-cue]')).to_have_attribute('visibility','visible')
    expect(q('canvas').locator('[data-layer="ghost-load"] line').nth(1)).to_have_attribute('visibility','hidden')
    loads.get_by_role('button',name='Apply member load',exact=True).click();expect(q('status')).to_contain_text('Saved load')
    base=model();assert base['interface_loads'][0]['station_ratio']==l['station_ratio']
    # A distinct explicit zero load in T is independently filterable.
    loads.get_by_role('button',name='Add member load',exact=True).click()
    loads.get_by_label('Station (mm)',exact=True).fill('750');loads.get_by_label('T FY (kN)',exact=True).fill('0')
    loads.get_by_role('button',name='Apply member load',exact=True).click();expect(q('status')).to_contain_text('Saved load')
    before=model();assert len(before['interface_loads'])==2
    loads.get_by_role('button',name='Widen load register').click();expect(q('hud-wide')).to_have_attribute('aria-pressed','true')
    loads.get_by_label('Load register case',exact=True).select_option('MOMENT')
    expect(loads.locator('tr[data-load-id]')).to_have_count(1)
    assert q('load-case').input_value()=='MOMENT'
    expect(q('canvas').locator(f'[data-moment-cue="{id}"]')).to_have_attribute('visibility','visible')
    assert model()==before
    page.screenshot(path=str(a.evidence/'02-wide-moment-filter.png'))
    # Explicitly hold invalid station, then Escape cancels the draft without model change.
    loads.get_by_role('button',name='Edit load '+id).click()
    loads.get_by_label('Station (mm)',exact=True).fill('2001');loads.get_by_role('button',name='Apply member load',exact=True).click()
    expect(q('status')).to_contain_text('outside');assert model()==before
    loads.get_by_label('Station (mm)',exact=True).press('Escape')
    expect(q('status')).to_contain_text('Draft cancelled');assert model()==before
    # Graphical edit and Undo/Redo are single logical transactions; actions remain exact.
    loads.get_by_role('button',name='Edit load '+id).click();rail.press('Home');loads.get_by_label('Station (mm)',exact=True).fill('1000')
    loads.get_by_role('button',name='Apply member load',exact=True).click();expect(q('status')).to_contain_text('Saved load')
    moved=model();assert moved['interface_loads'][0]['station_ratio']==.5 and moved['interface_loads'][0]['actions_by_case']==before['interface_loads'][0]['actions_by_case']
    assert moved['interface_loads'][1]==before['interface_loads'][1]
    q('undo').click();assert model()==before;q('redo').click();assert model()==moved;q('undo').click();assert model()==before
    if q('hud-wide').get_attribute('aria-pressed')=='true':q('hud-wide').click()
    nav('settings-box');settings=q('project-settings');settings.get_by_label('Include self-weight',exact=True).select_option('no')
    settings.get_by_label('Load combination basis',exact=True).select_option('explicit')
    settings.get_by_text('Stage separate checks from actual load cases',exact=True).click()
    settings.get_by_role('button',name='Select all actual cases').click()
    settings.get_by_label('Separate ULS factor',exact=True).fill('1');settings.get_by_label('Separate SLS factor',exact=True).fill('1')
    settings.get_by_role('button',name='Stage selected separate combinations').click();settings.get_by_role('button',name='Apply project settings').click()
    solved_model=model()
    with page.expect_download() as d:q('save').click()
    d.value.save_as(a.evidence/'source-model.json')
    q('file').set_input_files(a.evidence/'source-model.json');expect(q('status')).to_contain_text('Draft model loaded');assert model()==solved_model
    q('solve').click();expect(q('download-result')).to_be_visible(timeout=180000)
    with page.expect_download() as d:q('download-result').click()
    d.value.save_as(a.evidence/'analysis.json');result=json.loads((a.evidence/'analysis.json').read_text())['result']
    eq=result['equilibrium_by_combo'];assert all(v['status']=='PASS' for v in eq.values()),eq
    actual=result['reactions'][port]['ULS_combos']['ULS_D']
    reaction_keys=['Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm']
    # Independent equilibrium of the applied force at measured physical point relative to anchor.
    p_load=solved_model['interface_loads'][0];node=next(n for n in solved_model['joint_ports'] if n['id']==port)['xyz_m']
    r=[p_load['xyz_m'][i]+p_load['eccentricity_xyz_m'][i]-node[i] for i in range(3)]
    x,y,z=r;fx,fy,fz=10,-20,30;hand=[-fx,-fy,-fz,-(-1+y*fz-z*fy),-(2+z*fx-x*fz),-(x*fy-y*fx)]
    assert all(math.isclose(actual[k],v,abs_tol=1e-7) for k,v in zip(reaction_keys,hand)),(actual,hand)
    moment_only=result['reactions'][port]['ULS_combos']['ULS_MOMENT'];assert all(math.isclose(moment_only[k],v,abs_tol=1e-7) for k,v in zip(reaction_keys,[0,0,0,0,0,3]))
    assert not errors,errors
    receipt={'pointer_pick_and_drag':True,'exact_j_station_mm':500.125,'signed_raw_case':l['actions_by_case']['D'],'target_moment_preview_knm':[11,2,-4],'already_transported_target_preview_knm':[-1,2,0],'moment_only_preview':True,'case_filter_model_unchanged':True,'cancel_and_one_transaction_undo_redo':True,'model_reopened_exact':True,'hand_reaction':dict(zip(reaction_keys,hand)),'actual_reaction':actual,'actual_moment_only_reaction':moment_only,'equilibrium_checks':len(eq),'page_errors':errors}
    (a.evidence/'graphical-load-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));b.close()
finally:server.shutdown()
