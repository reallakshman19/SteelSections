"""R8 reusable reviewed load schedules vs R7's shortest actual grouped route.

Nine real T1/T2/T3 × three work types. Both begin with identical authored
schedule source. Candidate must complete a separate genuine one-time save
through the UI, then a fresh page loads that same project and explicitly
chooses the stored name. Measure repeated use only; separately report every
preparation action and incremental save cost (not hidden in the benchmark).
Normal mode includes actual WASM solver and Download; --ui-only observes
only model/authoring/undo parity and does NOT certify solved parity.
"""
import argparse,csv,hashlib,json,os,time,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import EXAMPLES,SURFACES,serve
from replay_workbench_r5 import Journey
from replay_workbench_r4 import model_digest
from replay_workbench_r7_loads import WORKFLOWS,make_schedule,group_tsv,assert_scope,semantic,length

PREFIX='steelsections-reviewed-load-schedule:'
def dialog(j):return j.page.locator('[data-reviewed-load-schedule]')
def output(d):return d.locator('output')
def apply(d):return d.get_by_role('button',name='Apply reviewed load schedule',exact=True)
def manual_review(j,m,tsv):
    j.open('member-loads-box','loads')
    j.click(j.q('review-load-schedule'),'Open reviewed multi-target source')
    d=dialog(j);expect(d).to_be_visible()
    j.fill(d.get_by_label('Reviewed load schedule TSV'),tsv,'Paste complete exact source schedule')
    j.actions[-1]['type']='paste'
    j.click(d.get_by_role('button',name='Review load schedule',exact=True),'Review all exact targets')
    expect(output(d)).to_contain_text('3 exact loads reviewed')
    expect(apply(d)).to_be_enabled();assert j.raw()==m
    return d

def saved(j,m,name,tsv):
    picker=j.q('saved-load-schedule');expect(picker).to_be_visible()
    j.select(picker,name,'Choose exact saved reviewed schedule')
    d=dialog(j);expect(d).to_be_visible()
    expect(output(d)).to_contain_text('3 exact loads reviewed',timeout=10000)
    expect(output(d)).to_contain_text('matches the current canonical model')
    expect(apply(d)).to_be_enabled()
    assert d.get_by_label('Reviewed load schedule TSV').input_value()==tsv and j.raw()==m
    return d

def close(d):d.get_by_role('button',name='Close',exact=True).click()
def save_actions(j,d,name):
    n=len(j.actions)
    j.click(d.get_by_text('Save reviewed schedule for reuse',exact=True),'Open save reusable draft')
    j.fill(d.get_by_label('Saved schedule name'),name,'Enter exact reusable draft name')
    j.click(d.get_by_role('button',name='Save reviewed schedule',exact=True),'Save reviewed draft without applying')
    expect(output(d)).to_contain_text('Saved reviewed draft '+name)
    return len(j.actions)-n
def key_for(m,name):return PREFIX+json.dumps([m['project_id'],name],separators=(',',':'),ensure_ascii=False)
def storage_get(page,key):return page.evaluate('k=>localStorage.getItem(k)',key)
def storage_set(page,key,value):page.evaluate('([k,v])=>localStorage.setItem(k,v)',[key,value])

def prepare(ctx,url,out,index,kind):
    out.mkdir(parents=True,exist_ok=True);page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    j=Journey(page,url,out,'save-preparation',index,kind);m=j.go();ops=make_schedule(m,kind);tsv=group_tsv(m,ops)
    name='Reviewed '+kind;d=manual_review(j,m,tsv);incremental=save_actions(j,d,name)
    k=key_for(m,name);raw=storage_get(page,k);r=json.loads(raw)
    assert r['source_sha256']==hashlib.sha256(tsv.encode()).hexdigest() and r['tsv']==tsv
    assert r['project']==m['project_id'] and r['model_revision']==m['revision'] and r['status']=='reviewed-draft-only'
    assert [('memberId' in x,x['memberId'],x['id']) for x in r['targets']]==[(True,o['member_id'],o['load_id']) for o in ops]
    assert j.raw()==m and not errors,errors
    (out/'source.tsv').write_text(tsv);(out/'saved-record.json').write_text(raw)
    page.screenshot(path=out/'saved-review.png')
    j.click(d.get_by_role('button',name='Close',exact=True),'Close preparation without applying')
    receipt={'model':EXAMPLES[index],'kind':kind,'name':name,'one_time_actions':len(j.actions),
             'incremental_save_actions':incremental,'actions':j.actions,'source_digest':model_digest(m),'page_errors':errors}
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2));page.close()
    return receipt

def check_layout(j,evidence):
    rows=[]
    for width,height in [(960,650),(1024,768),(1280,720),(1440,900),(1920,1080)]:
        j.page.set_viewport_size({'width':width,'height':height});j.page.wait_for_timeout(100)
        expect(j.q('saved-load-schedule')).to_be_visible()
        row=j.page.evaluate('''surfaces=>({viewport:[innerWidth,innerHeight],overflow:surfaces.flatMap(s=>{const e=document.querySelector(s);if(!e||!e.getClientRects().length)return[];const b=e.getBoundingClientRect();return e.scrollWidth>e.clientWidth+2||b.left < -2||b.right>innerWidth+2?[{surface:s,w:e.clientWidth,scroll:e.scrollWidth,left:b.left,right:b.right}]:[];})})''',SURFACES)
        rows.append(row);j.page.screenshot(path=evidence/f'library-{width}x{height}.png')
    j.page.set_viewport_size({'width':1440,'height':900})
    (evidence/'layout-with-saved-picker.json').write_text(json.dumps(rows,indent=2))
    assert all(not r['overflow'] for r in rows),rows

def browser_falsifiers(ctx,url,out):
    out.mkdir(parents=True,exist_ok=True);page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    checks=[];receipt={'checks':checks,'page_errors':errors,'passed':False}
    try:
        exercise_falsifiers(page,url,out,checks,errors)
        receipt['passed']=len(checks)>=12 and not errors
    except Exception as e:
        receipt.update(error=str(e),trace=traceback.format_exc())
        try:page.screenshot(path=out/'failed.png')
        except Exception as image_error:receipt['screenshot_error']=str(image_error)
    finally:
        (out/'receipt.json').write_text(json.dumps(receipt,indent=2));page.close()
    return receipt

def exercise_falsifiers(page,url,out,checks,errors):
    j=Journey(page,url,out,'falsifiers',0,WORKFLOWS[0]);m=j.go();ops=make_schedule(m,WORKFLOWS[0]);tsv=group_tsv(m,ops)
    name='Reviewed '+WORKFLOWS[0];key=key_for(m,name);original=storage_get(page,key);r=json.loads(original)
    def verify(label,expected):
        assert j.raw()==expected,label
        checks.append(label)
    d=saved(j,m,name,tsv);verify('fresh-page saved source opens read-only exact preview',m)
    # Mutating storage after a preview (same page, simulated concurrent writer)
    # exercises the Apply guard, not a shortcut to the measured user journey.
    storage_set(page,key,original+' ');apply(d).click()
    expect(output(d)).to_contain_text('Saved record changed since preview');verify('concurrent source change rejects Apply',m)
    storage_set(page,key,original);close(d)
    bad=dict(r,tsv=r['tsv'].replace('-1.75','-1750'))
    assert bad['tsv']!=r['tsv']
    storage_set(page,key,json.dumps(bad));j.q('saved-load-schedule').select_option(name)
    d=dialog(j);expect(output(d)).to_contain_text('SHA-256');expect(apply(d)).to_be_disabled();verify('corrupted source record rejected',m)
    close(d);storage_set(page,key,original)
    d=saved(j,m,name,tsv)
    d.get_by_text('Save reviewed schedule for reuse',exact=True).click()
    d.get_by_role('button',name='Save reviewed schedule',exact=True).click()
    expect(output(d)).to_contain_text('already exists');assert storage_get(page,key)==original
    verify('duplicate name retained without explicit replace',m)
    d.get_by_text('Explicitly remap saved member and load IDs',exact=True).click()
    target=d.locator('[data-remap-member="0"]');other=d.locator('[data-remap-member="1"]')
    remap=d.get_by_role('button',name='Preview explicit ID remap',exact=True)
    target.fill('MISSING');expect(apply(d)).to_be_disabled();remap.click()
    expect(output(d)).to_contain_text('Exact member');expect(apply(d)).to_be_disabled();verify('nonexistent remap target rejected',m)
    target.fill(ops[0]['member_id'])
    loadid=d.locator('[data-remap-load="0"]');loadid.fill(ops[1]['load_id']);remap.click()
    expect(output(d)).to_contain_text('unique');expect(apply(d)).to_be_disabled();verify('duplicate remap target load rejected',m)
    loadid.fill(ops[0]['load_id']);other.fill(ops[0]['member_id']);remap.click()
    expect(output(d)).to_contain_text('One-to-one');expect(apply(d)).to_be_disabled();verify('collapsed source member relationships rejected',m)
    other.fill(ops[1]['member_id'])
    used={o['member_id'] for o in ops};span=ops[0]['fields']['end_mm']
    alternative=next(x for x in m['members'] if x['id'] not in used and length(x)>=span and not x.get('pinned'))
    target.fill(alternative['id'])
    mapped_ids=['R8-REMAPPED-'+str(i+1) for i in range(3)]
    for i,new in enumerate(mapped_ids):d.locator('[data-remap-load="'+str(i)+'"]').fill(new)
    remap.click();expect(output(d)).to_contain_text('3 exact loads reviewed');expect(apply(d)).to_be_enabled()
    assert [e.get_attribute('data-reviewed-load-id') for e in d.locator('tbody tr').all()]==mapped_ids
    expect(d.get_by_text('explicitly remapped',exact=False).first).to_be_visible()
    verify('explicit current remap preview retains read-only custody',m)
    loadid.fill('R8-EDITED-AFTER-PREVIEW');expect(apply(d)).to_be_disabled()
    d.get_by_role('button',name='Review load schedule',exact=True).click()
    expect(output(d)).to_contain_text('Preview explicit ID remap');verify('mapping changed after preview invalidates Apply',m)
    loadid.fill(mapped_ids[0]);remap.click();expect(apply(d)).to_be_enabled()
    d.get_by_label('Saved schedule name').fill('Derived explicit remap')
    d.get_by_role('button',name='Save reviewed schedule',exact=True).click()
    expect(output(d)).to_contain_text('Saved reviewed draft Derived explicit remap')
    derived=json.loads(storage_get(page,key_for(m,'Derived explicit remap')))
    assert derived['origin']['record_sha256']==r['record_sha256'] and derived['origin']['mapping'][0]['targetMemberId']==alternative['id']
    assert storage_get(page,key)==original;verify('derived saved record retains exact original custody and lineage',m)
    page.screenshot(path=out/'explicit-remap-review.png')
    apply(d).click();expect(d).to_have_count(0)
    after=j.raw();remapped=[{**o,'member_id':alternative['id'] if i==0 else o['member_id'],'load_id':mapped_ids[i]} for i,o in enumerate(ops)]
    assert_scope(m,after,remapped);checks.append('remapped native group commits only the reviewed exact fields once')
    assert after['revision']==m['revision']+1
    j.q('saved-load-schedule').select_option(name);d=dialog(j);expect(output(d)).to_contain_text('stale');expect(apply(d)).to_be_enabled()
    verify('changed model hash/revision produces current preview with explicit stale warning',after)
    page.screenshot(path=out/'stale-record-review.png');close(d)
    j.q('undo').click();verify('remapped group undo restores original canonical model',m)
    j.q('redo').click();verify('remapped group redo restores exact reviewed result',after)
    j.q('undo').click();verify('original model recovered for matched journey',m)
    d=saved(j,m,name,tsv);source=d.get_by_label('Reviewed load schedule TSV')
    source.fill(tsv+'\n')
    expect(apply(d)).to_be_disabled();expect(output(d)).to_contain_text('detached')
    verify('manual source edits detach saved origin and invalidate Apply',m)
    source.fill(tsv+'\n\n')
    expect(apply(d)).to_be_disabled();expect(output(d)).to_contain_text('detached')
    verify('further textarea input retains explicit detached warning and prevents Apply',m)
    d.get_by_role('button',name='Review load schedule',exact=True).click()
    expect(apply(d)).to_be_enabled();expect(output(d)).to_contain_text('Separate detached draft reviewed')
    verify('separate edited draft requires fresh exact review before Apply',m);close(d)
    check_layout(j,out);checks.append('project toolbar retains no horizontal command overflow with saved picker at five desktop sizes')
    j.q('example').select_option(EXAMPLES[1]);expect(j.q('status')).to_contain_text('Loaded industrial prototype '+EXAMPLES[1])
    expect(j.q('saved-load-schedule')).to_be_hidden();assert j.raw()['project_id']!=m['project_id']
    checks.append('other project does not expose original saved records')
    j.q('example').select_option(EXAMPLES[0]);expect(j.q('status')).to_contain_text('Loaded industrial prototype '+EXAMPLES[0])
    expect(j.q('saved-load-schedule')).to_be_visible();assert name in j.q('saved-load-schedule').locator('option').evaluate_all('es=>es.map(e=>e.value)')
    assert not errors,errors

def replay(browser,url,out,version,ui_only):
    rows=[];preps=[];ctx=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True)
    try:
        for i,example in enumerate(EXAMPLES[:3]):
            for kind in WORKFLOWS:
                dest=out/(example+'-'+kind);dest.mkdir(parents=True,exist_ok=True)
                page=None;errors=[];row={'model':example,'kind':kind,'version':version}
                try:
                    if version=='candidate':
                        preps.append(prepare(ctx,url,dest/'preparation',i,kind))
                    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
                    j=Journey(page,url,dest,version,i,kind);start=time.monotonic();row['actions']=j.actions
                    m=j.go();ops=make_schedule(m,kind);tsv=group_tsv(m,ops)
                    name='Reviewed '+kind
                    (dest/'source.tsv').write_text(tsv)
                    (dest/'original-model.json').write_text(json.dumps(m,indent=2))
                    d=manual_review(j,m,tsv) if version=='baseline' else saved(j,m,name,tsv)
                    assert [e.get_attribute('data-reviewed-load-id') for e in d.locator('tbody tr').all()]==[o['load_id'] for o in ops]
                    page.screenshot(path=dest/'before-apply.png')
                    j.click(apply(d),'Apply reviewed load schedule once')
                    expect(j.q('status')).to_contain_text('Applied reviewed load schedule to 3 exact loads')
                    expect(d).to_have_count(0);applied=j.raw();assert_scope(m,applied,ops)
                    (dest/'applied-model.json').write_text(json.dumps(applied,indent=2))
                    payload=None
                    if not ui_only:payload=j.solve();page.screenshot(path=dest/'after-solve.png')
                    count=len(j.actions);j.q('undo').click();assert j.raw()==m;j.q('redo').click();assert j.raw()==applied
                    assert applied['revision']==m['revision']+1 and not errors,errors
                    row.update(passed=True,source_digest=model_digest(m),applied_digest=model_digest(semantic(applied)),
                      revisions_added=applied['revision']-m['revision'],input_sha256=payload['input_sha256'] if payload else None,
                      count=count,seconds=time.monotonic()-start)
                except Exception as e:
                    # Incomplete attempts are not zero- or partial-action successes.
                    row.update(passed=False,error=str(e),trace=traceback.format_exc(),count=None,
                               attempted_actions=len(row.get('actions',[])))
                    if page:page.screenshot(path=dest/'failed.png')
                row['page_errors']=errors;(dest/'receipt.json').write_text(json.dumps(row,indent=2));rows.append(row)
                if page:page.close()
                print(version,example,kind,row['passed'],row['count'],row.get('error',''),flush=True)
    finally:ctx.close()
    return rows,preps

def separate_falsifiers(browser,url,out):
    # Adversarial tests use their own browser context and genuine saved draft
    # preparation. Neither a failed assertion nor corrupted localStorage can
    # abort or contaminate any measured candidate journey.
    ctx=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True)
    out.mkdir(parents=True,exist_ok=True)
    try:
        preparation=prepare(ctx,url,out/'preparation',0,WORKFLOWS[0])
        receipt=browser_falsifiers(ctx,url,out)
        receipt['preparation']=preparation
    except Exception as e:
        receipt={'checks':[],'passed':False,'error':str(e),'trace':traceback.format_exc()}
    finally:ctx.close()
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2))
    return receipt

def action_summary(comparisons):
    complete=[x for x in comparisons if x['baseline'] is not None and x['candidate'] is not None]
    matched_baseline=sum(x['baseline'] for x in complete)
    matched_candidate=sum(x['candidate'] for x in complete)
    matched_reduction=100*(matched_baseline-matched_candidate)/matched_baseline if matched_baseline else None
    all_complete=len(comparisons)==9 and len(complete)==9
    return {'baseline_actions':matched_baseline if all_complete else None,
       'candidate_actions':matched_candidate if all_complete else None,
       'reduction_pct':matched_reduction if all_complete else None,
       'completed_pairs':len(complete),
       'paired_completed_baseline_actions':matched_baseline if complete else None,
       'paired_completed_candidate_actions':matched_candidate if complete else None,
       'paired_completed_reduction_pct':matched_reduction}

def main():
    ap=argparse.ArgumentParser()
    for k in ('baseline','candidate','evidence'):ap.add_argument('--'+k,type=Path,required=True)
    ap.add_argument('--ui-only',action='store_true',help='Authoring/browser custody only; skip solve and Download, do not certify full end-to-end')
    a=ap.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw,serve(a.baseline) as b,serve(a.candidate) as c:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
        old,_=replay(browser,b,a.evidence/'baseline','baseline',a.ui_only)
        new,prep=replay(browser,c,a.evidence/'candidate','candidate',a.ui_only)
        falsifier_report=separate_falsifiers(browser,c,a.evidence/'candidate'/'falsifiers')
        falsifiers=falsifier_report['checks']
        browser.close()
    comparisons=[]
    for x,y in zip(old,new):
        folder=x['model']+'-'+x['kind'];row={'model':x['model'],'kind':x['kind'],'baseline':x['count'],'candidate':y['count'],'pass':False}
        if x['passed'] and y['passed']:
            brp=a.evidence/'baseline'/folder;crp=a.evidence/'candidate'/folder
            exact=json.loads((brp/'applied-model.json').read_text())==json.loads((crp/'applied-model.json').read_text())
            parity={'canonical_model':exact}
            if not a.ui_only:
                br=json.loads((brp/'result.json').read_text());cr=json.loads((crp/'result.json').read_text())
                keys=['members','reactions','node_displacements_all','steel_design','component_design','physical_stubs','equilibrium_by_combo']
                parity.update({k:br['result'].get(k)==cr['result'].get(k) for k in keys})
                parity.update(solver_hashes=br['hashes']==cr['hashes'] and x['input_sha256']==y['input_sha256'])
            row.update(parity=parity)
            row['pass']=all(parity.values()) and x['source_digest']==y['source_digest'] and x['applied_digest']==y['applied_digest'] and x['revisions_added']==y['revisions_added']==1
        comparisons.append(row)
    summary=action_summary(comparisons)
    btotal,ctotal,reduction=(summary[k] for k in ('baseline_actions','candidate_actions','reduction_pct'))
    receipt={'mode':'ui-only; no solver or download' if a.ui_only else 'actual browser end-to-end including solve and download',
       'baseline':old,'candidate':new,'preparation':prep,'comparisons':comparisons,'falsifiers':falsifiers,
       'falsifier_report':falsifier_report,**summary,
       'one_time_preparation_actions':sum(x['one_time_actions'] for x in prep),
       'incremental_save_actions':sum(x['incremental_save_actions'] for x in prep),
       'passed':len(comparisons)==9 and all(x['pass'] for x in comparisons) and reduction is not None and reduction>=20 and falsifier_report['passed'] and len(falsifiers)>=12 and len(prep)==9 and (a.ui_only or (btotal==81 and ctotal<=64))}
    (a.evidence/'receipt.json').write_text(json.dumps(receipt,indent=2))
    with (a.evidence/'action-benchmark.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['model','workflow','baseline_actions','candidate_actions','reduction_pct','parity','measured_mode'])
        for x in comparisons:
            w.writerow([x['model'],x['kind'],x['baseline'],x['candidate'],
               100*(x['baseline']-x['candidate'])/x['baseline'] if x['baseline'] and x['candidate'] is not None else '',
               x['pass'],receipt['mode']])
        w.writerow(['TOTAL','',btotal,ctotal,reduction,receipt['passed'],receipt['mode']])
        if summary['completed_pairs']<9:
            w.writerow(['COMPLETED PAIRS ONLY',summary['completed_pairs'],summary['paired_completed_baseline_actions'],
              summary['paired_completed_candidate_actions'],summary['paired_completed_reduction_pct'],False,receipt['mode']])
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('baseline','candidate','preparation')},indent=2),flush=True)
    assert receipt['passed'],'Matched reuse workflow or engineering parity objective not attained'
if __name__=='__main__':main()
