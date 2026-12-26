"""Exact browser selection, member rotation and undo on connected structural
rack stress models using their real production model and batch-edit handlers.
No simulated DOM clicks. Timing is trusted click capture to next actual frame;
batch mutation elapsed is reported separately, not mixed into selection p95.
"""
import argparse,json,math,os,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import serve
from ws06_connected_environmental import generate

def p95(a):return sorted(a)[math.ceil(len(a)*.95)-1]
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--site",type=Path,required=True);ap.add_argument("--evidence",type=Path,required=True);a=ap.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True);rows=[]
    with sync_playwright() as pw,serve(a.site) as url:
      b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
      for frames in (17,50,167):
        dest=a.evidence/str(frames*6);model,_=generate(frames,dest);ctx=b.new_context(viewport={"width":1440,"height":900});page=ctx.new_page();errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(url);page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        raw=lambda:json.loads(q("json").input_value())
        q("file").set_input_files(dest/"environmental-model.json");expect(q("status")).to_contain_text("Draft model loaded",timeout=120000)
        original=raw();ids=[m["id"] for m in original["members"]]
        outer=page.locator(".wb-lookup");box=page.locator(".wb-set-lookup")
        if not outer.evaluate("e=>e.open"):outer.locator(":scope > summary").click()
        inp=box.get_by_label("Exact member IDs (one per line)");btn=box.get_by_role("button",name="Select exact member set")
        # The listener is instrumentation only; the real event is Playwright's
        # native pointer click and the actual application selects from its store.
        # Compare the entire unchanged canonical textarea in the page after
        # every click. A 1002-node generated model is ~17.75 MB formatted JSON;
        # copying it through CDP and Python 24 times perturbs browser memory
        # and GC while providing no extra correctness assurance. Exact string
        # equality is stronger than a hash; retain full JSON checks at all
        # mutation/invalid-selection checkpoints. The p95 clock is unchanged.
        page.evaluate("""()=>{
          window.r5Timings=[];window.r5LongTasks=[];
          window.r5OriginalCanonicalText=document.querySelector('[data-wb=json]').value;
          const drawMs=()=>Number(document.querySelector('[data-wb=canvas] svg')?.dataset.renderMs||0);
          let pending=null;
          if(typeof PerformanceObserver!=='undefined'&&PerformanceObserver.supportedEntryTypes.includes('longtask')){
            window.r5Observer=new PerformanceObserver(list=>window.r5LongTasks.push(...list.getEntries().map(e=>({start_ms:e.startTime,duration_ms:e.duration,name:e.name}))));
            window.r5Observer.observe({type:'longtask'});
          }
          document.addEventListener('click',e=>{
            if(!e.target.closest('[data-member-set-select]'))return;
            const t=performance.now(),trusted=e.isTrusted;
            const sample={click_at_ms:t,trusted,previous_draw_ms:drawMs()};pending=sample;
            requestAnimationFrame(()=>{
              sample.frame_at_ms=performance.now();sample.ms=sample.frame_at_ms-t;
              sample.draw_at_frame_ms=drawMs();window.r5Timings.push(sample);
              requestAnimationFrame(()=>{sample.following_draw_ms=drawMs();});
            });
          },true);
          window.addEventListener('click',e=>{
            if(pending&&e.target.closest('[data-member-set-select]')){pending.capture_to_bubble_ms=performance.now()-pending.click_at_ms;pending=null;}
          });
        }""")
        def choose(identifiers):
            if not box.evaluate("e=>e.open"):box.locator("summary").click()
            inp.fill("\n".join(identifiers));btn.click()
        for i in range(24):
          n=(2,5,12,20)[i%4];offset=(i*13)%(len(ids)-n);chosen=ids[offset:offset+n]
          choose(chosen)
          expect(q("selection")).to_contain_text(f"Selected {n} members")
          assert page.evaluate("()=>document.querySelector('[data-wb=json]').value===window.r5OriginalCanonicalText"),"Canonical text changed during selection"
          page.wait_for_function("n=>window.r5Timings.length>=n",arg=i+1)
        times=page.evaluate("window.r5Timings");assert len(times)==24 and all(x["trusted"] for x in times)
        longtasks=page.evaluate("""()=>{if(window.r5Observer)window.r5LongTasks.push(...window.r5Observer.takeRecords().map(e=>({start_ms:e.startTime,duration_ms:e.duration,name:e.name})));return window.r5LongTasks}""")
        assert raw()==original
        (dest/"selection-timing-raw.json").write_text(json.dumps({"nodes":frames*6,"samples":times,"p95_ms":p95([x["ms"] for x in times]),"longtasks":longtasks,
          "canonical_validation":"Exact full string equality after every pick; raw parsed equality at checkpoints; no sample omission"},indent=2))
        # Verify exact, noncontiguous target identity through the real batch
        # rotation itself, not just the displayed count.
        target=ids[3::max(2,len(ids)//13)][:10];choose(target)
        before=q("selection").inner_text()
        choose(target+["R5_NONEXISTENT"])
        expect(box.locator("output")).to_contain_text("Unknown member IDs")
        assert q("selection").inner_text()==before and raw()==original
        box.locator("summary").click()
        # Existing generated wind receipts must not be silently invalidated.
        # Prove the established domain safeguard on the generated model, then
        # exercise rotation on the actual same connected pre-generation model.
        q("mini-toolbar").get_by_role("button",name="Rot 90°",exact=True).click()
        expect(q("status")).to_contain_text("Environmental wind HOLD")
        assert raw()==original
        page.screenshot(path=dest/"existing-wind-freshness-protection.png")
        q("file").set_input_files(dest/"base.json");expect(q("status")).to_contain_text("Draft model loaded",timeout=120000)
        original=raw();assert [m["id"] for m in original["members"]]==ids
        if not outer.evaluate("e=>e.open"):outer.locator(":scope > summary").click()
        choose(target);expect(q("selection")).to_contain_text(f"Selected {len(target)} members")
        page.screenshot(path=dest/"exact-batch-before.png")
        t=time.monotonic();q("mini-toolbar").get_by_role("button",name="Rot 90°",exact=True).click()
        expect(q("status")).to_contain_text("Rotated "+str(len(target))+" member(s)")
        batch_ms=(time.monotonic()-t)*1000;after=raw()
        changed=[m["id"] for m,n in zip(original["members"],after["members"]) if m!=n]
        assert set(changed)==set(target),(changed,target)
        for m,n in zip(original["members"],after["members"]):
          if m["id"] in target:assert n["rotation_deg"]==(m.get("rotation_deg",0)+90)%360
          else:assert m==n
        for k in ["joint_ports","supports","interface_loads","load_combinations"]:assert original[k]==after[k]
        page.screenshot(path=dest/"exact-batch-after.png")
        q("undo").click();assert raw()==original
        assert not errors,errors
        row={"nodes":len(model["joint_ports"]),"members":len(ids),"24_trusted_selection_timings":times,"selection_p95_ms":p95([x["ms"] for x in times]),
              "batch_rotation_ms_browser_wall":batch_ms,"target_ids":target,"changed_ids":changed,"invalid_selection_preserved":True,"generated_wind_freshness_protected":True,"undo_exact":True,"page_errors":errors,
              "selection_canonical_text_equality":True,"longtask_count_during_selection_window":len(longtasks)}
        (dest/"receipt.json").write_text(json.dumps(row,indent=2));rows.append(row);print(json.dumps(row),flush=True);ctx.close()
      b.close()
    (a.evidence/"receipt.json").write_text(json.dumps(rows,indent=2))
    assert all(r["selection_p95_ms"]<50 for r in rows),"Selection p95 target missed; raw timings retained."
if __name__=="__main__":main()
