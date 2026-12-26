"""Unchanged R7/R8 scoring and a separate R9 event/DOM timing diagnostic.

The unscored lane brackets external Playwright status expect, native canonical
textarea getter and exact string comparison. Added marks/observers introduce
instrumentation overhead; never use this trace for the acceptance matrix.
"""
import argparse
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from replay_workbench_r3 import serve
from replay_workbench_r4 import start, load
from replay_workbench_r5_large import p95
from replay_workbench_r8_latency import (
    CATEGORIES, OBSERVE, command_falsifiers, correlate, exact_picker, stop_trace,
)
from ws06_connected_environmental import generate

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINTS = ('expect_before', 'expect_after', 'getter_begin', 'getter_end', 'exact_end')

# Diagnostic-only observations on naturally mounted production nodes; never
# write a production DOM node, override native getters, or dispatch UI events.
OBSERVE_TARGETS = """()=>{
  const basis=document.querySelector('[data-wb=project-basis]');
  const context=basis?.closest('.wb-project-context');
  if(!basis||!context)throw Error('Project metadata surfaces missing');
  const nodes={basis,context,status:document.querySelector('[data-wb=status]'),
    selection:document.querySelector('[data-wb=selection]'),inspector:document.querySelector('[data-wb=inspector]')};
  const basisText=basis.textContent,basisTitle=basis.title,contextTitle=context.title,firstBasisNode=basis.firstChild;
  window.r9={targetMutations:{},records:[],observerRefs:[],phaseByPick:{},basisText,basisTitle,contextTitle};
  for(const [name,el] of Object.entries(nodes))if(el){
    const counts=window.r9.targetMutations[name]={child_records:0,added:0,removed:0,equal_text_replacements:0,attr_records:0,same_as_previous_attribute:0};
    const observer=new MutationObserver(records=>{for(const r of records){
      if(r.type==='childList'){
        counts.child_records++;counts.added+=r.addedNodes.length;counts.removed+=r.removedNodes.length;
        if(r.addedNodes.length===1&&r.removedNodes.length===1&&r.addedNodes[0].nodeType===3&&r.removedNodes[0].nodeType===3&&r.addedNodes[0].data===r.removedNodes[0].data)counts.equal_text_replacements++;
      }else if(r.type==='attributes'){
        counts.attr_records++;
        // Count matching old/flush-time attr values only, not intermediate
        // values of coalesced writes; not necessarily an exact no-op count.
        if(r.oldValue===r.target.getAttribute(r.attributeName))counts.same_as_previous_attribute++;
      }
    }});
    observer.observe(el,{childList:true,attributes:true,attributeOldValue:true,subtree:name==='inspector'});
    window.r9.observerRefs.push(observer);
  }
  document.addEventListener('click',e=>{
    if(!e.target.closest('[data-member-set-select]'))return;
    const i=window.r8.samples.length+1;
    const before=Object.fromEntries(Object.entries(window.r9.targetMutations).map(([key,v])=>[key,{...v}]));
    requestAnimationFrame(()=>requestAnimationFrame(()=>{
      const delta=Object.fromEntries(Object.entries(window.r9.targetMutations).map(([key,v])=>[key,Object.fromEntries(Object.entries(v).map(([k,n])=>[k,n-before[key][k]]))]));
      window.r9.records.push({i,delta,basisTextUnchanged:basis.textContent===basisText,basisTitleUnchanged:basis.title===basisTitle,
        contextTitle:context.title,basisTextNodeRetained:basis.firstChild===firstBasisNode});
    }));
  },true);
}"""

MARK_EXPECT = """n=>{const p=window.r9.phaseByPick[n]={};p.expect_before=performance.now();performance.mark(`r9:${n}:expect_before`);}"""
CHECK_CANONICAL = """n=>{
  const p=window.r9.phaseByPick[n];p.expect_after=performance.now();performance.mark(`r9:${n}:expect_after`);
  const node=document.querySelector('[data-wb=json]');
  p.getter_begin=performance.now();performance.mark(`r9:${n}:getter_begin`);
  const canonical=node.value;
  p.getter_end=performance.now();performance.mark(`r9:${n}:getter_end`);
  p.exact=canonical===window.r8.original;
  p.exact_end=performance.now();performance.mark(`r9:${n}:exact_end`);
  p.canonical_code_units=canonical.length;
  return p.exact;
}"""


def relation(start, end, lo, hi):
    """Classify a measured interval against the captured first-rAF window."""
    if any(t is None for t in (start, end, lo, hi)):
        return 'unavailable'
    if end <= lo:
        return 'before_capture'
    if start >= hi:
        return 'after_first_raf'
    if start >= lo and end <= hi:
        return 'within_capture_to_first_raf'
    return 'overlap_boundary'


def mark_correlations(samples, events):
    """Exact trace spans and marked comparison order, missing marks disclosed.

    This accepts real R8 traces too (R9 checkpoint relation unavailable), which
    makes it usable for offline evidence replay without synthetic trace fixtures.
    The categories/union remain the R8 definitions; task durations are inclusive.
    """
    marks = {e.get('name'): e for e in events if str(e.get('name','')).startswith(('r8:', 'r9:')) and 'ts' in e}
    renderer = {}
    for e in events:
        if e.get('ph') == 'X' and e.get('dur',0)>0 and e.get('name') in (
            'RunTask', 'ThreadControllerImpl::RunTask', 'Layout', 'UpdateLayoutTree',
            'EventDispatch', 'FunctionCall', 'EvaluateScript', 'Paint', 'PrePaint'):
            renderer.setdefault((e.get('pid'), e.get('tid')), []).append(e)
    rows=[]
    for s in samples:
        i=s['i'];cap=marks.get(f'r8:{i}:capture');raf=marks.get(f'r8:{i}:raf')
        if not cap or not raf:
            rows.append({'i':i,'warning':'Capture/first-rAF marks unavailable'});continue
        lo,hi=cap['ts'],raf['ts'];key=(cap['pid'],cap['tid'])
        bounds={k:marks.get(f'r9:{i}:{k}',{}).get('ts') for k in CHECKPOINTS}
        phases={}
        for label,a,b in (('status_expect_bracket','expect_before','expect_after'),
                          ('textarea_value_getter','getter_begin','getter_end'),
                          ('exact_string_comparison','getter_end','exact_end')):
            begin,end=bounds[a],bounds[b]
            phases[label]={'relative_capture_start_ms':None if begin is None else round((begin-lo)/1000,3),
                'relative_capture_end_ms':None if end is None else round((end-lo)/1000,3),
                'inclusive_duration_ms':None if begin is None or end is None else round((end-begin)/1000,3),
                'relation_to_first_raf_window':relation(begin,end,lo,hi)}
        spans=[]
        for ev in renderer.get(key,[]):
            t=ev['ts'];end=t+ev['dur'];overlap=min(end,hi)-max(t,lo)
            if overlap<=0:continue
            args=ev.get('args',{});data=args.get('beginData',{})
            spans.append({'name':ev['name'],'relative_capture_start_ms':round((t-lo)/1000,3),
                'relative_capture_end_ms':round((end-lo)/1000,3),'duration_ms':round(ev['dur']/1000,3),
                'overlap_ms':round(overlap/1000,3),'source_file':args.get('src_file'),'source_function':args.get('src_func'),
                'source_line':args.get('src_line'),'task_annotation':args.get('chrome_task_annotator'),
                'layout_dirty_objects':data.get('dirtyObjects'),'layout_total_objects':data.get('totalObjects'),
                'partial_layout':data.get('partialLayout'),'layout_roots':args.get('endData',{}).get('layoutRoots'),
                'function_data':args.get('data')})
        rows.append({'i':i,'renderer_pid':key[0],'renderer_tid':key[1],
            'capture_to_first_raf_ms':round((hi-lo)/1000,3),'phases':phases,
            'missing_checkpoints':[k for k,v in bounds.items() if v is None],
            'largest_spans':sorted(spans,key=lambda r:r['overlap_ms'],reverse=True)[:15]})
    return rows


def trace_rack(browser,url,evidence,frames,guard_expected):
    dest=evidence/str(frames*6);model,metadata=generate(frames,dest)
    ctx=browser.new_context(viewport={'width':1440,'height':900});page=ctx.new_page();errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    report={'nodes':frames*6,'members':len(model['members']),'trace_only':True,'page_errors':errors,'model_metadata':metadata}
    try:
        start(page,url);q=lambda k:page.locator(f'[data-wb="{k}"]')
        q('file').set_input_files(dest/'environmental-model.json')
        expect(q('status')).to_contain_text('Draft model loaded',timeout=120000)
        original=json.loads(q('json').input_value());ids=[m['id'] for m in original['members']]
        choose,_=exact_picker(page);cdp=ctx.new_cdp_session(page);complete=[]
        cdp.on('Tracing.tracingComplete',lambda data:complete.append(data))
        cdp.send('Tracing.start',{'categories':CATEGORIES,'transferMode':'ReturnAsStream'})
        page.evaluate(OBSERVE);page.evaluate(OBSERVE_TARGETS)
        try:
            for i in range(24):
                n=(2,5,12,20)[i%4];offset=(i*13)%(len(ids)-n);choose(ids[offset:offset+n])
                # Bound the actual Playwright status expect call externally. The
                # extra marker round trip is unscored, and can itself schedule a
                # frame; don't label its bracket exact browser assert duration.
                page.evaluate(MARK_EXPECT,i+1)
                expect(q('selection')).to_contain_text(f'Selected {n} members')
                assert page.evaluate(CHECK_CANONICAL,i+1),'Canonical exact text changed'
                page.wait_for_function('n=>window.r8.samples.length===n&&window.r9.records.length===n',arg=i+1)
            data=page.evaluate('()=>({samples:window.r8.samples,entries:window.r8.entries,supported:PerformanceObserver.supportedEntryTypes,phases:window.r9.phaseByPick,target_records:window.r9.records,target_totals:window.r9.targetMutations})')
            report.update(data)
            assert len(data['samples'])==len(data['target_records'])==len(data['phases'])==24
            assert all(s['trusted'] for s in data['samples']) and all(x['exact'] for x in data['phases'].values())
            assert all(r['basisTextUnchanged'] and r['basisTitleUnchanged'] for r in data['target_records'])
            if guard_expected:
                assert all(r['basisTextNodeRetained'] for r in data['target_records']), 'Unchanged project-basis text node was replaced'
        finally:
            events=stop_trace(page,cdp,complete,dest/'chromium-trace.json.gz')
        report['trace_correlations']=correlate(report['samples'],events)
        report['phase_trace_correlations']=mark_correlations(report['samples'],events)
        report['trace_event_count']=len(events)
        report['unscored_next_raf_p95_ms']=p95([r['next_raf_ms'] for r in report['samples']])
        report['unscored_second_raf_p95_ms']=p95([r['second_raf_ms'] for r in report['samples']])
        report['trace_scope']='Unscored marked run with added instrumentation; status markers bracket external Playwright expect only. Canonical getter and equality are separately marked. Coverage is renderer task/style/layout/paint, not actual GPU presentation. No scored outlier attribution.'
        report['exact_canonical_preserved']=json.loads(q('json').input_value())==original
        assert report['exact_canonical_preserved'];page.screenshot(path=dest/'traced-selection.png');assert not errors,errors
        if frames==17:
            # Outside the marked click journey, replace the actual connected
            # BS/S275 model with the repository's real EC/S355 T3 model. The
            # no-op guard must not freeze changing project metadata.
            before=q('project-basis').evaluate('e=>({text:e.textContent,title:e.title})')
            assert before['text'].endswith(' · '+original['grade']) and before['title'].endswith(' · Project '+original['project_id'])
            replacement=load(page,2)
            assert replacement['code_basis']=='EUROCODE_EN1993_EN1992' and replacement['grade']=='S355'
            expect(q('project-basis')).to_have_text('EN 1993 / EN 1992 · scoped screening · S355')
            expect(q('project-basis')).to_have_attribute('title','EN 1993 / EN 1992 · scoped screening · S355 · Project '+replacement['project_id'])
            assert json.loads(q('json').input_value())==replacement
            report['project_metadata_replacement']={'before':before,'after':q('project-basis').evaluate('e=>({text:e.textContent,title:e.title})'),'canonical_unchanged':True}
            page.screenshot(path=dest/'metadata-replacement.png');assert not errors,errors
    except Exception:
        report['failure']=traceback.format_exc()
        page.screenshot(path=dest/'failed.png',timeout=10000);raise
    finally:
        (dest/'trace-receipt.json').write_text(json.dumps(report,indent=2));ctx.close()
    return report


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--site',required=True,type=Path);ap.add_argument('--evidence',required=True,type=Path);ap.add_argument('--diagnostic',action='store_true');a=ap.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True)
    if not a.diagnostic:
        # Exact R8 wrapper, ultimately invoking the proven R7 scored harness.
        # No marks, mutation probes, or diagnostic ordering in this process.
        (a.evidence/'r9-score-method.json').write_text(json.dumps({'unchanged_R8_scored_harness':'tests/replay_workbench_r8_latency.py','traced':False,'candidate_scored_clicks_per_size_trial':24,'scope':'Trusted native exact-member-set button click capture to first rAF, every sample counted; no diagnostic traces'},indent=2))
        cmd=[sys.executable,str(ROOT/'tests/replay_workbench_r8_latency.py'),'--site',str(a.site.resolve()),'--evidence',str(a.evidence.resolve())]
        env={**os.environ,'PYTHONPATH':str(ROOT)+os.pathsep+os.environ.get('PYTHONPATH','')}
        raise SystemExit(subprocess.run(cmd,cwd=ROOT,env=env).returncode)
    panel=(a.site/'web/workbench-panel.mjs').read_text()
    guard_expected='if(projectBasisNode.textContent!==basis)' in panel
    cache_expected='createMultiMemberCommandStrip' in (a.site/'web/workbench-selection-cache.mjs').read_text()
    result={'diagnostic_only':True,'project_metadata_guard_advertised':guard_expected,'racks':[],'failures':[]}
    try:
        with sync_playwright() as pw,serve(a.site) as url:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
            result['browser']=browser.version
            try:
                for frames in (17,50,167):
                    try:result['racks'].append(trace_rack(browser,url,a.evidence,frames,guard_expected))
                    except Exception:result['failures'].append({'nodes':frames*6,'error':traceback.format_exc()})
                try:result['falsifiers']=command_falsifiers(browser,url,a.evidence/'contexts',cache_expected)
                except Exception:result['failures'].append({'context_error':traceback.format_exc()})
            finally:browser.close()
    finally:(a.evidence/'diagnostic-receipt.json').write_text(json.dumps(result,indent=2))
    assert not result['failures'],result['failures']


if __name__=='__main__':main()
