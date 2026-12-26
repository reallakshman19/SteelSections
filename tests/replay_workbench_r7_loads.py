"""Matched real T1/T2/T3 R6->R7 load schedule journeys.

Three groups per model: exact multi-member native lines; independent intervals
on one member; an existing named point load edit plus two native lines. R6's
bulk point register *adds* named point loads; it cannot edit existing point
IDs or author native lines. The baseline uses R6's existing fastest context
source route for native lines and single editor source route for the point
edit. Both start with the same explicit authored schedule. Source preparation
and separate falsifier exercises do not count; all navigation (including exact
target lookup), paste, preview, apply, solve and download do count.
"""
import argparse,csv,json,math,os,time,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r5 import Journey,EXAMPLES
from replay_workbench_r3 import serve
from replay_workbench_r4 import model_digest

WORKFLOWS=('multi-member-lines','multi-station-lines','mixed-point-and-lines')
COLUMNS=('kind','operation','member_id','load_id','field','case','value')
SOURCE='R7 matched authored load schedule'
COMPONENTS=('FX','FY','FZ','MX','MY','MZ')

def semantic(m):
    return {k:v for k,v in m.items() if k!='revision'}

def length(member):
    return math.dist([member[k+'i_m'] for k in 'xyz'],[member[k+'j_m'] for k in 'xyz'])*1000

def line_op(member,seq,interval,tag):
    L=length(member)
    meta={'axes':'local' if seq%2 else 'global','start_mm':round(L*interval[0],3),'end_mm':round(L*interval[1],3)}
    intensity={'start_x_kn_m':.18+seq*.0625,'start_y_kn_m':-1.5-seq*.25,
        'start_z_kn_m':-.32,'end_x_kn_m':-.21,'end_y_kn_m':-2.1-seq*.125,'end_z_kn_m':.56}
    return {'kind':'line','operation':'add','member_id':member['id'],'load_id':'R7-'+tag+'-'+str(seq),
            'fields':meta,'cases':{'D':intensity}}

def point_op(model,load):
    member=next(m for m in model['members'] if m['id']==load['target_id'])
    return {'kind':'point','operation':'edit','member_id':member['id'],'load_id':load['id'],
      'fields':{'axes':'global','from_end':'i','station_mm':round(length(member)*.37,3),
                'name':'R7 scheduled '+load['id'],'action_reference':'interface','ecc_x_mm':25,'ecc_y_mm':65,'ecc_z_mm':-14},
      'cases':{'D':{'fx_kn':1.25,'fy_kn':-22.5,'fz_kn':2.75,'mx_knm':.35,'my_knm':-.45,'mz_knm':.65},
               'L':{'fx_kn':1.5,'fy_kn':-12.75},'W':{'fz_kn':1.4}}}

def make_schedule(model,kind):
    load=next(l for l in model['interface_loads'] if l['target_type']=='member')
    primary=next(m for m in model['members'] if m['id']==load['target_id'])
    others=[m for m in model['members'] if m['id']!=primary['id'] and not m.get('pinned') and length(m)>1000]
    assert len(others)>=2
    if kind=='multi-member-lines':
        return [line_op(m,i+1,(.13,.76),'MEMBER') for i,m in enumerate([primary,*others[:2]])]
    if kind=='multi-station-lines':
        return [line_op(primary,i+1,interval,'STATION') for i,interval in enumerate([(.05,.25),(.35,.57),(.68,.94)])]
    return [point_op(model,load),line_op(primary,1,(.13,.42),'MIXED'),line_op(others[0],2,(.35,.76),'MIXED')]

def group_tsv(m,ops):
    rows=[['project',m['project_id']],['source',SOURCE],COLUMNS]
    for o in ops:
        prefix=[o[k] for k in COLUMNS[:4]]
        rows.extend(prefix+[key,'',str(v)] for key,v in o['fields'].items())
        rows.extend(prefix+[key,case,str(v)] for case,actions in o['cases'].items() for key,v in actions.items())
    return '\n'.join('\t'.join(row) for row in rows)

def native_fields(op):
    fields=op['fields']
    if op['kind']=='line':
        values={'line_id':op['load_id'],'start':fields['start_mm'],'end':fields['end_mm'],'axes':fields['axes']}
        for i,(case,actions) in enumerate(op['cases'].items(),1):
            values['case_'+str(i)+'_name']=case
            values.update({'case_'+str(i)+'_'+key:v for key,v in actions.items()})
        return values
    values={k:v for k,v in fields.items() if k!='axes'}
    for case,actions in op['cases'].items():
        values.update({case+'_'+key.split('_')[0].upper():v for key,v in actions.items()})
    return values

def native_paste(j,target,values,original):
    box=j.page.locator('[data-source-draft='+json.dumps(target)+']')
    expect(box).to_have_count(1)
    if not box.evaluate('e=>e.open'):j.click(box.locator('summary').first,'Paste source fields')
    lines=[('target',target),('source',SOURCE)]+list(values.items())
    text='\n'.join(k+'\t'+str(v) for k,v in lines)
    j.fill(box.get_by_label('Source fields TSV'),text,'Paste native source schedule')
    j.actions[-1]['type']='paste'
    j.click(box.get_by_role('button',name='Populate source draft'),'Populate source draft')
    expect(box.locator('output')).to_contain_text(str(len(values))+' explicit fields populated')
    assert j.raw()==original

def baseline(j,m,ops):
    selected=None
    for i,o in enumerate(ops,1):
        before=j.raw()
        if selected!=o['member_id']:
            j.pick('members',o['member_id']);selected=o['member_id']
        if o['kind']=='line':
            # R6 already has a direct native paste context action. This is
            # equivalent to 2 clicks even when the selected member is unchanged.
            j.click(j.q('view-actions'),'View actions')
            j.click(j.page.get_by_role('menuitem',name='Paste native line load source',exact=True),'Paste native line source context action')
            form=j.q('member-loads').locator('[data-line-load-editor]')
            native_paste(j,o['member_id']+'/new-line',native_fields(o),before)
            j.page.screenshot(path=j.out/('before-apply-'+str(i)+'.png'))
            j.click(form.get_by_role('button',name='Apply line load',exact=True),'Apply native line load')
            expect(j.q('status')).to_contain_text('Saved line '+o['load_id'])
        else:
            j.open('member-loads-box','loads')
            editor=j.q('member-loads').locator('section.wb-load-editor')
            j.click(editor.get_by_label('Edit load '+o['load_id'],exact=True),'Edit existing exact point load')
            native_paste(j,o['member_id']+'/'+o['load_id'],native_fields(o),before)
            j.page.screenshot(path=j.out/('before-apply-'+str(i)+'.png'))
            j.click(editor.get_by_role('button',name='Apply member load',exact=True),'Apply point load edit')
            expect(j.q('status')).to_contain_text('Saved load '+o['load_id'])
        assert j.raw()!=before
    return len(ops)

def candidate_falsifiers(j,dialog,m,ops,tsv):
    # Separately exercise malformed sources through the actual dialog without
    # changing canonical input or inflating the measured successful journey.
    ctrl=dialog.get_by_label('Reviewed load schedule TSV')
    review=dialog.get_by_role('button',name='Review load schedule',exact=True)
    apply=dialog.get_by_role('button',name='Apply reviewed load schedule',exact=True)
    first_row=tsv.splitlines()[3]
    broken=[('wrong project',tsv.replace(m['project_id'],'WRONG-PROJECT',1)),
            ('missing source',tsv.replace('source\t'+SOURCE,'source\t',1)),
            ('unknown exact member',tsv.replace('\t'+ops[0]['member_id']+'\t','\tMISSING-MEMBER\t',1)),
            ('duplicate target field',tsv+'\n'+first_row),
            ('wrong field units',tsv.replace('start_mm\t','start_m\t',1)),
            ('nonfinite signed action',tsv.replace('start_y_kn_m\tD\t','start_y_kn_m\tD\tNaN',1)),
            ('reserved source case',tsv.replace('\tD\t','\tENVW_RESERVED\t',1))]
    for label,bad in broken:
        ctrl.fill(bad);review.click();expect(dialog.locator('output')).to_contain_text('REVIEW')
        expect(apply).to_be_disabled();assert j.raw()==m,label
    ctrl.fill(tsv);review.click();expect(apply).to_be_enabled()
    assert j.raw()==m
    # Changing the schedule after a valid review immediately invalidates Apply.
    ctrl.fill(tsv+'\n');expect(apply).to_be_disabled();assert j.raw()==m
    ctrl.fill(tsv);review.click();expect(apply).to_be_enabled()
    with j.page.expect_download() as downloaded:
        dialog.get_by_role('button',name='Download reviewed load schedule',exact=True).click()
    exported=j.out/'downloaded-reviewed-schedule.tsv';downloaded.value.save_as(exported)
    assert exported.read_text()==tsv and j.raw()==m
    (j.out/'browser-falsifiers.json').write_text(json.dumps([x[0] for x in broken]+['changed staged schedule invalidation','valid recovery without mutation','exact source download without mutation'],indent=2))

def candidate(j,m,ops):
    tsv=group_tsv(m,ops)
    j.open('member-loads-box','loads')
    j.click(j.q('review-load-schedule'),'Open reviewed multi-target source')
    d=j.page.locator('[data-reviewed-load-schedule]');expect(d).to_be_visible()
    j.fill(d.get_by_label('Reviewed load schedule TSV'),tsv,'Paste complete exact multi-target load source')
    j.actions[-1]['type']='paste'
    j.click(d.get_by_role('button',name='Review load schedule',exact=True),'Review all exact targets')
    expect(d.locator('output')).to_contain_text('3 exact loads reviewed')
    assert d.locator('tbody tr').count()==3
    assert d.locator('tbody td').evaluate_all('cells=>cells.every(c=>c.scrollWidth<=c.clientWidth+2)'), 'Reviewed exact IDs overlap adjacent cells'
    assert [r.get_attribute('data-reviewed-load-id') for r in d.locator('tbody tr').all()]==[o['load_id'] for o in ops]
    assert j.raw()==m
    if j.index==0 and j.kind==WORKFLOWS[0]:candidate_falsifiers(j,d,m,ops,tsv)
    j.page.screenshot(path=j.out/'before-apply-1.png')
    j.click(d.get_by_role('button',name='Apply reviewed load schedule',exact=True),'Apply exact reviewed load schedule once')
    expect(j.q('status')).to_contain_text('Applied reviewed load schedule to 3 exact loads')
    expect(d).to_have_count(0)
    return 1

def assert_scope(before,after,ops):
    for k,v in before.items():
        if k not in ('revision','interface_loads','member_line_loads'):assert after[k]==v,k
    old_point={l['id']:l for l in before['interface_loads']}
    new_point={l['id']:l for l in after['interface_loads']}
    assert set(old_point)==set(new_point)
    assert {k for k,v in old_point.items() if new_point[k]!=v}=={o['load_id'] for o in ops if o['kind']=='point'}
    line_ops=[o for o in ops if o['kind']=='line']
    old_line=before.get('member_line_loads',[])
    new_line=after['member_line_loads'];assert new_line[:len(old_line)]==old_line
    assert [l['id'] for l in new_line[len(old_line):]]==[o['load_id'] for o in line_ops]
    for line,o in zip(new_line[len(old_line):],line_ops):
        assert line['member_id']==o['member_id'] and line['axes']==o['fields']['axes']
        assert line['actions_by_case']['D']['start_kn_m']==[o['cases']['D']['start_'+a+'_kn_m'] for a in 'xyz']
        assert line['actions_by_case']['D']['end_kn_m']==[o['cases']['D']['end_'+a+'_kn_m'] for a in 'xyz']

def replay(browser,url,out,version):
    rows=[];ctx=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True)
    try:
        for i,example in enumerate(EXAMPLES[:3]):
            for kind in WORKFLOWS:
                dest=out/(example+'-'+kind);dest.mkdir(parents=True,exist_ok=True)
                page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                j=Journey(page,url,dest,version,i,kind);start=time.monotonic()
                row={'model':example,'kind':kind,'version':version,'actions':j.actions}
                try:
                    m=j.go();ops=make_schedule(m,kind);(dest/'source.tsv').write_text(group_tsv(m,ops))
                    (dest/'original-model.json').write_text(json.dumps(m,indent=2))
                    steps=(baseline if version=='baseline' else candidate)(j,m,ops)
                    applied=j.raw();assert_scope(m,applied,ops)
                    (dest/'applied-model.json').write_text(json.dumps(applied,indent=2))
                    payload=j.solve();page.screenshot(path=dest/'after-solve.png')
                    count=len(j.actions)
                    for _ in range(steps):j.q('undo').click()
                    assert j.raw()==m
                    for _ in range(steps):j.q('redo').click()
                    assert j.raw()==applied
                    assert not errors,errors
                    row.update(passed=True,source_digest=model_digest(m),applied_digest=model_digest(semantic(applied)),
                      revisions_added=applied['revision']-m['revision'],input_sha256=payload['input_sha256'],count=count,
                      seconds=time.monotonic()-start,targets=[o['member_id']+'/'+o['load_id'] for o in ops],
                      equilibrium={k:v['status'] for k,v in payload['result']['equilibrium_by_combo'].items()})
                except Exception as e:
                    row.update(passed=False,error=str(e),trace=traceback.format_exc(),count=len(j.actions))
                    page.screenshot(path=dest/'failed.png')
                row['page_errors']=errors;(dest/'receipt.json').write_text(json.dumps(row,indent=2));rows.append(row);page.close()
                print(version,example,kind,row['passed'],row['count'],row.get('error',''),flush=True)
    finally:ctx.close()
    return rows

def main():
    ap=argparse.ArgumentParser()
    for k in ('baseline','candidate','evidence'):ap.add_argument('--'+k,type=Path,required=True)
    a=ap.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw,serve(a.baseline) as b,serve(a.candidate) as c:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
        old=replay(browser,b,a.evidence/'baseline','baseline');new=replay(browser,c,a.evidence/'candidate','candidate');browser.close()
    comparisons=[]
    for x,y in zip(old,new):
        row={'model':x['model'],'kind':x['kind'],'baseline':x['count'],'candidate':y['count'],'pass':False}
        if x['passed'] and y['passed']:
            folder=x['model']+'-'+x['kind']
            br=json.loads((a.evidence/'baseline'/folder/'result.json').read_text())
            cr=json.loads((a.evidence/'candidate'/folder/'result.json').read_text())
            keys=['members','reactions','node_displacements_all','steel_design','component_design','physical_stubs','equilibrium_by_combo']
            parity={k:br['result'].get(k)==cr['result'].get(k) for k in keys}
            row.update(parity=parity,baseline_revisions=x['revisions_added'],candidate_revisions=y['revisions_added'])
            row['pass']=x['source_digest']==y['source_digest'] and x['applied_digest']==y['applied_digest'] and x['input_sha256']==y['input_sha256'] and br['hashes']==cr['hashes'] and all(parity.values()) and x['revisions_added']==3 and y['revisions_added']==1
        comparisons.append(row)
    btotal=sum(x['count'] for x in old);ctotal=sum(x['count'] for x in new)
    reduction=100*(btotal-ctotal)/btotal
    receipt={'baseline':old,'candidate':new,'comparisons':comparisons,'baseline_actions':btotal,'candidate_actions':ctotal,
       'reduction_pct':reduction,'passed':len(comparisons)==9 and all(x['pass'] for x in comparisons) and reduction>=20}
    (a.evidence/'receipt.json').write_text(json.dumps(receipt,indent=2))
    with (a.evidence/'action-benchmark.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['model','workflow','baseline_actions','candidate_actions','reduction_pct','canonical_and_result_parity'])
        for x in comparisons:w.writerow([x['model'],x['kind'],x['baseline'],x['candidate'],100*(x['baseline']-x['candidate'])/x['baseline'],x['pass']])
        w.writerow(['TOTAL','',btotal,ctotal,reduction,receipt['passed']])
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('baseline','candidate')},indent=2),flush=True)
    assert receipt['passed'],'End-to-end or exact engineering parity target not attained'
if __name__=='__main__':main()
