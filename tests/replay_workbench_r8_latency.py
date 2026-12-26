"""R8 exact trusted-click selection plus *separate*, unscored rendering diagnostics.

Default delegates to the unchanged R7 acceptance harness: three connected rack
sizes, 24 trusted native exact-member-set button selections each, capture to
next rAF, every sample and strict p95 < 50 ms. This is not every canvas hit-test.
--diagnostic starts fresh Chromium and traces the same selections solely to
understand scripting/layout/paint/GC/scheduling; those samples are never scored.
"""
import argparse
import base64
import gzip
import itertools
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from replay_workbench_r3 import serve
from replay_workbench_r4 import start, load
from replay_workbench_r5_large import p95
from ws06_connected_environmental import generate

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = ','.join(('devtools.timeline','disabled-by-default-devtools.timeline.frame',
                       'blink.user_timing','toplevel','renderer.scheduler',
                       'v8','disabled-by-default-v8.gc'))

# Diagnostic-only: performance observations and DOM identities, never dispatch
# or modify production actions. The acceptance harness is completely untraced.
OBSERVE = """()=>{
  const bar=document.querySelector('[data-wb=mini-toolbar]');
  const triad=document.querySelector('[data-wb=canvas] [data-layer=hud-triad]');
  const draw=()=>Number(document.querySelector('[data-wb=canvas] svg')?.dataset.renderMs||0);
  window.r8={samples:[],entries:[],observers:[],mutations:{toolbar:0,triad:0},
             original:document.querySelector('[data-wb=json]').value};
  for(const [name,e] of [['toolbar',bar],['triad',triad]])if(e){
    const observer=new MutationObserver(records=>{
      for(const r of records)window.r8.mutations[name]+=r.type==='childList'?r.addedNodes.length+r.removedNodes.length:1;
    });
    observer.observe(e,{childList:true,attributes:name==='triad',subtree:name==='triad'});
    window.r8.observers.push(observer);
  }
  const collect=(type,list)=>window.r8.entries.push(...list.map(e=>({type,name:e.name,start_ms:e.startTime,duration_ms:e.duration,
      processing_start_ms:e.processingStart,processing_end_ms:e.processingEnd,interaction_id:e.interactionId,
      render_start_ms:e.renderStart,style_layout_start_ms:e.styleAndLayoutStart,blocking_ms:e.blockingDuration,
      first_ui_event_ms:e.firstUIEventTimestamp,
      scripts:Array.from(e.scripts??[],s=>({duration_ms:s.duration,execution_start_ms:s.executionStart,
        pause_ms:s.pauseDuration,forced_style_layout_ms:s.forcedStyleAndLayoutDuration,source:s.sourceURL,fn:s.sourceFunctionName}))})));
  for(const type of ['longtask','long-animation-frame','event']){
    if(!PerformanceObserver.supportedEntryTypes.includes(type))continue;
    const obs=new PerformanceObserver(list=>collect(type,list.getEntries()));
    obs.observe(type==='event'?{type,durationThreshold:16}:{type});window.r8.observers.push(obs);
  }
  let pending;
  document.addEventListener('click',e=>{
    if(!e.target.closest('[data-member-set-select]'))return;
    const s={i:window.r8.samples.length+1,trusted:e.isTrusted,before_draw_ms:draw(),start_ms:performance.now()};
    const initial={...window.r8.mutations};pending=s;
    performance.mark(`r8:${s.i}:capture`);
    requestAnimationFrame(()=>{
      s.next_raf_ms=performance.now()-s.start_ms;performance.mark(`r8:${s.i}:raf`);
      requestAnimationFrame(()=>{
        s.second_raf_ms=performance.now()-s.start_ms;s.following_draw_ms=draw();
        s.toolbar_nodes_mutated=window.r8.mutations.toolbar-initial.toolbar;
        s.triad_nodes_mutated=window.r8.mutations.triad-initial.triad;
        performance.mark(`r8:${s.i}:after`);window.r8.samples.push(s);
      });
    });
  },true);
  window.addEventListener('click',e=>{
    if(!pending||!e.target.closest('[data-member-set-select]'))return;
    pending.capture_to_bubble_ms=performance.now()-pending.start_ms;
    performance.mark(`r8:${pending.i}:bubble`);pending=null;
  });
}"""


def exact_picker(page):
    outer=page.locator('.wb-lookup'); box=page.locator('.wb-set-lookup')
    if not outer.evaluate('e=>e.open'):outer.locator(':scope > summary').click()
    def choose(ids):
        if not box.evaluate('e=>e.open'):box.locator('summary').click()
        box.get_by_label('Exact member IDs (one per line)').fill('\n'.join(ids))
        box.get_by_role('button',name='Select exact member set').click()
    return choose,box


def stop_trace(page,cdp,complete,dest):
    cdp.send('Tracing.end')
    deadline=time.monotonic()+30
    while not complete and time.monotonic()<deadline:page.wait_for_timeout(100)
    if not complete:raise RuntimeError('Chromium tracingComplete was not received')
    stream=complete[0].get('stream')
    if not stream:raise RuntimeError('Chromium did not supply a CDP trace stream')
    payload=bytearray()
    try:
        while True:
            part=cdp.send('IO.read',{'handle':stream,'size':524288})
            payload.extend(base64.b64decode(part['data']) if part.get('base64Encoded') else part['data'].encode())
            if part.get('eof'):break
    finally:cdp.send('IO.close',{'handle':stream})
    with gzip.open(dest,'wb') as f:f.write(payload)
    return json.loads(payload)['traceEvents']


def group(name):
    if name in ('UpdateLayoutTree','Layout','RecalculateStyles','RecalculateStyle'):return 'layout_style'
    if name in ('PrePaint','Paint','PaintImage','Layerize','CompositeLayers','UpdateLayerTree','Commit','RasterTask','DrawFrame'):return 'paint_composite'
    if name in ('EventDispatch','FunctionCall','EvaluateScript','FireAnimationFrame','RunMicrotasks'):return 'script'
    if 'GC' in name or 'Garbage' in name:return 'gc'
    if name in ('RunTask','ThreadControllerImpl::RunTask','BeginMainThreadFrame','BeginFrame'):return 'task_frame'
    return None


def union_ms(intervals):
    """Inclusive union within each category; categories can overlap."""
    right=None;total=0
    for start,end in sorted(intervals):
        if right is None or start>right:total+=end-start;right=end
        elif end>right:total+=end-right;right=end
    return round(total/1000,3)


def correlate(samples,events):
    marks={e.get('name'):e for e in events if str(e.get('name','')).startswith('r8:') and 'ts' in e}
    windows=[]
    for s in samples:
        begin=marks.get(f"r8:{s['i']}:capture");end=marks.get(f"r8:{s['i']}:raf");after=marks.get(f"r8:{s['i']}:after")
        if not begin or not end or not after:
            windows.append({'i':s['i'],'warning':'Trace capture markers unavailable'});continue
        lo=begin['ts'];pid=begin['pid'];tid=begin['tid'];parts=[]
        for label,hi in [('capture_to_next_raf',end['ts']),('capture_to_second_raf',after['ts'])]:
            buckets={};top=[]
            for e in events:
                g=group(str(e.get('name','')))
                if not g or e.get('pid')!=pid or e.get('tid')!=tid or not e.get('dur',0)>0:continue
                a=max(lo,e['ts']);b=min(hi,e['ts']+e['dur'])
                if b<=a:continue
                buckets.setdefault(g,[]).append((a,b));top.append({'name':e['name'],'overlap_ms':round((b-a)/1000,3)})
            parts.append({'window':label,'duration_ms':round((hi-lo)/1000,3),
                          'renderer_main_thread_category_union_ms':{k:union_ms(v) for k,v in buckets.items()},
                          'largest_inclusive_events':sorted(top,key=lambda x:x['overlap_ms'],reverse=True)[:12]})
        windows.append({'i':s['i'],'pid':pid,'renderer_main_tid':tid,'windows':parts})
    return windows


def trace_rack(browser,url,evidence,frames):
    dest=evidence/str(frames*6);model,metadata=generate(frames,dest)
    ctx=browser.new_context(viewport={'width':1440,'height':900});page=ctx.new_page();errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    report={'nodes':frames*6,'members':len(model['members']),'model_metadata':metadata,'trace_only':True,'page_errors':errors}
    try:
        start(page,url);q=lambda k:page.locator(f'[data-wb="{k}"]')
        q('file').set_input_files(dest/'environmental-model.json')
        expect(q('status')).to_contain_text('Draft model loaded',timeout=120000)
        original=json.loads(q('json').input_value());ids=[m['id'] for m in original['members']]
        choose,_=exact_picker(page)
        cdp=ctx.new_cdp_session(page);complete=[]
        cdp.on('Tracing.tracingComplete',lambda data:complete.append(data))
        cdp.send('Tracing.start',{'categories':CATEGORIES,'transferMode':'ReturnAsStream'})
        page.evaluate(OBSERVE)
        try:
            for i in range(24):
                n=(2,5,12,20)[i%4];offset=(i*13)%(len(ids)-n);choose(ids[offset:offset+n])
                expect(q('selection')).to_contain_text(f'Selected {n} members')
                assert page.evaluate("()=>document.querySelector('[data-wb=json]').value===window.r8.original"), 'Canonical text changed during trace'
                page.wait_for_function('n=>window.r8.samples.length===n',arg=i+1)
            data=page.evaluate('()=>({samples:window.r8.samples,entries:window.r8.entries,supported:PerformanceObserver.supportedEntryTypes})')
            report.update(data);assert len(data['samples'])==24 and all(r['trusted'] for r in data['samples'])
        finally:
            events=stop_trace(page,cdp,complete,dest/'chromium-trace.json.gz')
        report['trace_correlations']=correlate(report['samples'],events)
        report['trace_event_count']=len(events)
        report['unscored_next_raf_p95_ms']=p95([r['next_raf_ms'] for r in report['samples']])
        report['unscored_second_raf_p95_ms']=p95([r['second_raf_ms'] for r in report['samples']])
        report['trace_scope']='Same renderer main-thread inclusive category unions; categories overlap. Second rAF is a paint opportunity proxy, not GPU presentation proof. Browser trace overhead means NO acceptance claim.'
        assert json.loads(q('json').input_value())==original
        report['exact_canonical_preserved']=True
        page.screenshot(path=dest/'traced-selection.png');assert not errors,errors
        return report
    except Exception:
        report['failure']=traceback.format_exc();page.screenshot(path=dest/'failed.png',timeout=10000);raise
    finally:
        (dest/'trace-receipt.json').write_text(json.dumps(report,indent=2));ctx.close()


def command_falsifiers(browser,url,evidence,candidate):
    """Independent T1/T3 browser challenge for stable native command nodes."""
    evidence.mkdir(parents=True,exist_ok=True);ctx=browser.new_context(viewport={'width':1440,'height':900});page=ctx.new_page();errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    report={'candidate_cache_advertised_by_source':candidate,'passed':[],'page_errors':errors}
    done=lambda name:report['passed'].append(name)
    q=lambda k:page.locator(f'[data-wb="{k}"]');raw=lambda:json.loads(q('json').input_value())
    bar=q('mini-toolbar');triad=q('canvas').locator('[data-layer="hud-triad"]')
    try:
        start(page,url);m=load(page,0);members=m['members'];choose,box=exact_picker(page)
        ordinary=lambda rows:len({r[e] for r in rows for e in ('ni_port','nj_port')})!=4
        a=next(rows for rows in itertools.combinations(members,3) if ordinary(rows));aset={r['id'] for r in a}
        b=next(rows for rows in itertools.combinations([r for r in members if r['id'] not in aset],3) if ordinary(rows));bset={r['id'] for r in b}
        choose([r['id'] for r in a]);expect(q('selection')).to_contain_text('Selected 3 members')
        page.wait_for_function("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))")
        bar.evaluate('e=>window.r8BarChildren=Array.from(e.children)');triad.evaluate('e=>window.r8Triad=e.outerHTML')
        choose([r['id'] for r in b]);expect(q('selection')).to_contain_text('Selected 3 members')
        page.wait_for_function("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))")
        retained=bar.evaluate('e=>window.r8BarChildren.length===e.children.length&&window.r8BarChildren.every((n,i)=>n===e.children[i])')
        report['ordinary_native_controls_same_identity']=retained
        if candidate:assert retained,'Ordinary multi-member controls rebuilt despite unchanged schema'
        assert raw()==m;done('C1 ordinary multi-member picks preserve canonical input and rebind exact current target')
        assert triad.evaluate('e=>e.outerHTML===window.r8Triad');done('C2 unchanged camera orientation remains byte-exact')
        # Reused physical button must act on B, never stale A.
        bar.get_by_role('button',name='Rot 90°',exact=True).click();expect(q('status')).to_contain_text('Rotated 3 member(s)')
        changed=raw();actual={x['id'] for x,y in zip(changed['members'],m['members']) if x!=y};assert actual==bset,(actual,bset)
        for x,y in zip(changed['members'],m['members']):
            if x['id'] in bset:assert x['rotation_deg']==(y.get('rotation_deg',0)+90)%360
            else:assert x==y
        for k in ('joint_ports','supports','interface_loads','load_combinations'):assert changed[k]==m[k]
        done('C3 retained rotation button modifies only exact new member IDs; protected data unchanged')
        q('undo').click();assert raw()==m;done('C4 exact full model undo')
        bay=next(rows for rows in itertools.combinations(members,2) if not ordinary(rows))
        choose([r['id'] for r in bay]);expect(bar.get_by_role('button',name='X-brace',exact=True)).to_be_visible()
        expect(bar.get_by_label('Brace bending-end intent')).to_be_visible()
        choose([members[0]['id']]);expect(bar.get_by_role('button',name='+ Load',exact=True)).to_be_visible()
        expect(bar.get_by_role('button',name='Split ▾',exact=True)).to_be_visible();assert raw()==m
        done('C5 bay-bracing and single-member command paths remain accessible, no changes from navigation')
        choose([r['id'] for r in b]);expect(bar.get_by_role('button',name='X-brace',exact=True)).to_have_count(0)
        choose([members[0]['id'],'R8-INVALID-EXACT-ID']);expect(box.locator('output')).to_contain_text('Unknown member IDs')
        expect(q('selection')).to_contain_text('Selected 3 members');assert raw()==m;done('C6 invalid member request leaves selection and model unchanged')
        q('view').select_option('front');assert triad.evaluate('e=>e.outerHTML!==window.r8Triad')
        m3=load(page,2);choose([m3['members'][0]['id']]);expect(q('selection')).to_contain_text(m3['members'][0]['id'])
        assert raw()==m3;done('G1 changed pose and replacement example refresh orientation and exact model target')
        # Separate unscored physical canvas hit-test. Pick a visible isolated
        # actual port marker (the renderer resolves glyphs within 7 SVG units)
        # so an overlapping glyph cannot make the expectation ambiguous.
        q('tool').select_option('select');q('view').select_option('iso');q('fit').click()
        canvas=q('canvas').locator('svg');canvas.scroll_into_view_if_needed()
        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        glyph=canvas.evaluate("""svg=>{
          const inverse=svg.getScreenCTM().inverse();
          const visible=Array.from(svg.querySelectorAll('[data-layer=entity-glyphs] > [data-entity-kind]')).filter(g=>g.getAttribute('visibility')==='visible'&&g.getAttribute('display')!=='none').map(g=>{
            const point=new DOMPoint(0,0).matrixTransform(g.getScreenCTM()),local=point.matrixTransform(inverse);return {g,point,local};
          });
          const hit=visible.find(a=>a.g.dataset.entityKind==='joint_ports'&&visible.every(b=>a===b||Math.hypot(a.local.x-b.local.x,a.local.y-b.local.y)>10)&&document.elementFromPoint(a.point.x,a.point.y)?.closest('[data-entity-kind]')===a.g);
          return hit?{id:hit.g.dataset.entityId,x:hit.point.x,y:hit.point.y}:null;
        }""")
        assert glyph,'No isolated and physically clickable port glyph in actual T3 view'
        assert glyph['id'] in {r['id'] for r in m3['joint_ports']}
        canvas.evaluate("svg=>{window.r8GlyphTrusted=null;svg.addEventListener('pointerup',e=>window.r8GlyphTrusted=e.isTrusted,{once:true,capture:true});}")
        page.mouse.click(glyph['x'],glyph['y']);expect(q('selection')).to_contain_text('Selected entity: '+glyph['id']+' · Joint port')
        assert page.evaluate('()=>window.r8GlyphTrusted') and raw()==m3
        report['unscored_canvas_port_pick']={**glyph,'trusted_pointerup':True,'canonical_unchanged':True}
        done('G3 trusted physical canvas glyph click returns exact actual T3 port with unchanged canonical model')
        page.screenshot(path=evidence/'replacement-context.png');assert not errors,errors;done('G2 no page errors')
        report['expected_rotation_target_ids']=sorted(bset);report['actual_rotation_target_ids']=sorted(actual)
    except Exception:
        report['failure']=traceback.format_exc();page.screenshot(path=evidence/'failed.png',timeout=10000);raise
    finally:
        (evidence/'command-falsifiers.json').write_text(json.dumps(report,indent=2));ctx.close()
    return report


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--site',required=True,type=Path);ap.add_argument('--evidence',required=True,type=Path);ap.add_argument('--diagnostic',action='store_true');a=ap.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True)
    if not a.diagnostic:
        # Preserve the exact R7 acceptance harness and threshold. No CDP trace,
        # mutation observer, or diagnostic work runs inside scored processes.
        (a.evidence/'measurement-method.json').write_text(json.dumps({
            'interaction':'Trusted native exact-member-set button selection capture event to next requestAnimationFrame',
            'model_sizes_nodes':[102,300,1002],'trusted_samples_per_model':24,'p95_threshold_ms_strictly_below':50,
            'trace_in_scored_process':False,'scope':'Exact member-set route, not every possible direct canvas hit test or paint presentation',
            'raw_sample_policy':'No omitted samples; same unchanged R7 acceptance harness and canonical/undo verification.'},indent=2))
        cmd=[sys.executable,str(ROOT/'tests/replay_workbench_r5_large.py'),'--site',str(a.site.resolve()),'--evidence',str(a.evidence.resolve())]
        env={**os.environ,'PYTHONPATH':str(ROOT)+os.pathsep+os.environ.get('PYTHONPATH','')}
        raise SystemExit(subprocess.run(cmd,cwd=ROOT,env=env).returncode)
    result={'diagnostic_only':True,'racks':[],'failures':[]}
    # R7 baseline is intentionally allowed to rebuild the ordinary toolbar;
    # candidate must retain nodes. Both run the same exact target falsifiers.
    candidate='createMultiMemberCommandStrip' in (a.site/'web/workbench-selection-cache.mjs').read_text()
    try:
      with sync_playwright() as pw,serve(a.site) as url:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--disable-dev-shm-usage'])
        result['browser']=browser.version
        try:
          for frames in (17,50,167):
            try:result['racks'].append(trace_rack(browser,url,a.evidence,frames))
            except Exception:result['failures'].append({'nodes':frames*6,'error':traceback.format_exc()})
          try:result['falsifiers']=command_falsifiers(browser,url,a.evidence/'contexts',candidate)
          except Exception:result['failures'].append({'context_error':traceback.format_exc()})
        finally:browser.close()
    finally:(a.evidence/'diagnostic-receipt.json').write_text(json.dumps(result,indent=2))
    assert not result['failures'],result['failures']


if __name__=='__main__':main()
