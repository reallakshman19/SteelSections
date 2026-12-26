"""R7 exact, read-only dependency review and compact signed-action matrix.
Screenshots from the same repository model and viewport in pinned R6 and R7.
"""
import argparse,json,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import serve,EXAMPLES
from replay_workbench_r4 import start,load,route,select

VIEWPORTS=[(1920,1080),(1440,900),(1280,720),(1024,768),(960,650)]
def run(browser,url,out,candidate):
    out.mkdir(parents=True,exist_ok=True)
    ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    p=ctx.new_page();errors=[];p.on("pageerror",lambda e:errors.append(str(e)))
    q=lambda k:p.locator(f'[data-wb="{k}"]')
    raw=lambda:json.loads(q("json").input_value())
    def review(kind,id):
        select(p,kind,id);q("view-actions").click()
        p.get_by_role("menuitem",name="Review related engineering records",exact=True).click()
        box=p.locator("[data-dependency-review]");expect(box).to_be_visible()
        expect(box).to_contain_text(id);return box
    rows=[];falsifiers=[]
    try:
        start(p,url);m=load(p,0);loadrow=m["interface_loads"][0];mid=loadrow["target_id"]
        if candidate:
            box=review("members",mid)
            member=next(x for x in m["members"] if x["id"]==mid)
            for port in (member["ni_port"],member["nj_port"]):
                expect(box.get_by_role("button",name="Open Joint port "+port,exact=True)).to_be_visible()
            expect(box.get_by_role("button",name="Open Point/interface load "+loadrow["id"],exact=True)).to_be_visible()
            expect(box).to_have_attribute("data-result-state","UNSOLVED");assert raw()==m
            p.screenshot(path=out/"T1-related-exact-member.png")
            box.get_by_role("button",name="Open Point/interface load "+loadrow["id"],exact=True).click()
            expect(q("selection")).to_contain_text(loadrow["id"]);assert raw()==m
            falsifiers.extend(["member exact end and action IDs","navigate exact dependent action without mutation"])
        select(p,"members",mid);route(p,"member-loads-box","loads",[])
        q("member-loads").get_by_role("button",name="Add member load",exact=True).click()
        matrix=q("member-loads").locator(".wb-load-matrix-wrap")
        expect(matrix).to_be_visible()
        for w,h in VIEWPORTS:
            p.set_viewport_size({"width":w,"height":h})
            matrix.scroll_into_view_if_needed()
            sizes=matrix.evaluate("""e=>({width:e.clientWidth,scroll:e.scrollWidth,
              fields:[...e.querySelectorAll('input')].map(x=>x.getAttribute('aria-label')),
              clipped:[...e.querySelectorAll('input')].filter(x=>{const a=x.getBoundingClientRect(),b=e.getBoundingClientRect();return a.left<b.left-1||a.right>b.right+1}).length})""")
            sizes["viewport"]=[w,h];rows.append(sizes)
            p.screenshot(path=out/f"T1-load-matrix-{w}.png")
        assert all(r["fields"]==rows[0]["fields"] for r in rows) and len(rows[0]["fields"])==30
        if candidate:
            assert all(r["scroll"]<=r["width"]+2 and r["clipped"]==0 for r in rows),rows
            falsifiers.extend(["all 30 signed force/moment fields retained","five widths no matrix horizontal clipping"])
        assert raw()==m
        p.set_viewport_size({"width":1440,"height":900})
        if candidate:
            m=load(p,1);s=next(x for x in m["sleepers"] if any(l["target_type"]=="sleeper" and l["target_id"]==x["id"] for l in m["interface_loads"]))
            box=review("sleepers",s["id"])
            exact=[l["id"] for l in m["interface_loads"] if l["target_type"]=="sleeper" and l["target_id"]==s["id"]]
            for lid in exact:expect(box.get_by_role("button",name="Open Point/interface load "+lid,exact=True)).to_be_visible()
            for lid in [l["id"] for l in m["interface_loads"] if l["id"] not in exact]:
                expect(box.get_by_role("button",name="Open Point/interface load "+lid,exact=True)).to_have_count(0)
            p.screenshot(path=out/"T2-related-sleeper.png");box.get_by_role("button",name="Close",exact=True).click();assert raw()==m
            falsifiers.append("sleeper only exact load owner, no other load IDs")
            m=load(p,2);f=m["foundations"][0];box=review("foundations",f["id"])
            for sid in f["support_ids"]:expect(box.get_by_role("button",name="Open Support "+sid,exact=True)).to_be_visible()
            p.screenshot(path=out/"T3-related-foundation.png");box.get_by_role("button",name="Close",exact=True).click();assert raw()==m
            falsifiers.append("combined footing exact support backlinks")
            p.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
            q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=240000)
            mid=m["interface_loads"][0]["target_id"]
            box=review("members",mid);expect(box).to_have_attribute("data-result-state","SOLVED");expect(box.get_by_text("STALE —",exact=False)).to_have_count(0)
            p.screenshot(path=out/"T3-current-dependencies.png");box.get_by_role("button",name="Close",exact=True).click()
            q("mini-toolbar").get_by_role("button",name="Rot 90°",exact=True).click()
            expect(q("status")).to_contain_text("Rotated");assert raw()!=m
            box=review("members",mid);expect(box).to_contain_text("STALE — previously solved results")
            p.screenshot(path=out/"T3-stale-dependencies.png")
            box.get_by_role("button",name="Close",exact=True).click()
            q("undo").click();assert raw()==m
            falsifiers.append("real analysis current then stale after canonical edit; undo exact")
        assert not errors,errors
        (out/"receipt.json").write_text(json.dumps({"matrix":rows,"falsifiers":falsifiers,"page_errors":errors},indent=2))
    except Exception:
        p.screenshot(path=out/"failed.png");(out/"partial.json").write_text(json.dumps({"matrix":rows,"falsifiers":falsifiers,"page_errors":errors},indent=2));raise
    finally:ctx.close()
def main():
    ap=argparse.ArgumentParser()
    for k in ("site","baseline","evidence"):ap.add_argument("--"+k,type=Path,required=True)
    a=ap.parse_args()
    with sync_playwright() as pw,serve(a.site) as url,serve(a.baseline) as old:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        run(b,old,a.evidence/"baseline",False);run(b,url,a.evidence/"candidate",True);b.close()
if __name__=="__main__":main()
