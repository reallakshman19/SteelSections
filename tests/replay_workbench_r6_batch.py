"""Reviewed batch and six source context routes on real T1/T2 examples."""
import argparse,json,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import serve,EXAMPLES

def run(page,url,out):
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    raw=lambda:json.loads(q("json").input_value())
    page.goto(url);page.get_by_role("button",name="3D Workbench",exact=True).click()
    q("example").select_option(EXAMPLES[0]);expect(q("status")).to_contain_text(EXAMPLES[0])
    m=raw();ids=[x["id"] for x in m["members"] if not x.get("pinned")];target=ids[2:5]
    lookup=page.locator(".wb-lookup");sets=page.locator(".wb-set-lookup")
    def choose(ids):
        if not lookup.evaluate("e=>e.open"):lookup.locator(":scope > summary").click()
        if not sets.evaluate("e=>e.open"):sets.locator("summary").click()
        sets.get_by_label("Exact member IDs (one per line)").fill("\n".join(ids))
        sets.get_by_role("button",name="Select exact member set").click()
        expect(q("selection")).to_contain_text(f"Selected {len(ids)} members")
        sets.locator("summary").click()
    def exact(kind,id):
        if not lookup.evaluate("e=>e.open"):lookup.locator(":scope > summary").click()
        q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click();expect(q("selection")).to_contain_text(id)
    def dialog():
        q("mini-toolbar").get_by_role("button",name="Review batch",exact=True).click()
        d=page.locator("[data-reviewed-batch]");expect(d).to_be_visible();return d
    def review(d,operation):
        d.get_by_label("Reviewed batch operation").select_option(operation)
        d.get_by_role("button",name="Review batch",exact=True).click()
        expect(d.locator("output")).to_contain_text("Preview only")
        assert d.locator("tbody tr").count()==len(target)
        assert all(d.get_by_text(i,exact=True).count()==1 for i in target)
    results=[]
    for op in ("rotate-90","rotate-minus-90","pin-both","fix-both"):
        # To prove fix is an actual change, first use the same native release planner.
        choose(target)
        if op=="fix-both":
            q("mini-toolbar").get_by_role("button",name="Pin both",exact=True).click()
            expect(q("status")).to_contain_text("Applied pin-both")
        before=raw()
        d=dialog();review(d,op);assert raw()==before
        page.screenshot(path=out/(op+"-review.png"))
        if op=="rotate-90":
            d.get_by_label("Batch schedule reference").fill("T1 actual exact batch")
            d.get_by_role("button",name="Save reviewed batch").click()
            expect(d.get_by_text("Saved exact target set",exact=False)).to_be_visible()
            # A changed operation invalidates the reviewed plan.
            d.get_by_label("Reviewed batch operation").select_option("rotate-minus-90")
            d.get_by_role("button",name="Apply reviewed batch").click()
            expect(d.locator("output")).to_contain_text("changed since preview")
            assert raw()==before
            d.get_by_role("button",name="Load saved batch").click()
            expect(d.get_by_text("Saved batch matches this model",exact=False)).to_be_visible()
            assert raw()==before
            review(d,op)
        d.get_by_role("button",name="Apply reviewed batch").click()
        expect(q("status")).to_contain_text("Applied reviewed batch")
        a=raw();assert before!=a
        changed=[x["id"] for x,y in zip(before["members"],a["members"]) if x!=y]
        assert set(changed)==set(target),(changed,target)
        for k in ("joint_ports","supports","interface_loads","load_combinations"):assert a[k]==before[k]
        if op.startswith("rotate"):
            delta=90 if op=="rotate-90" else -90
            for x,y in zip(before["members"],a["members"]):
                if x["id"] in target:assert y["rotation_deg"]==(x.get("rotation_deg",0)+delta)%360
        else:
            for x in a["members"]:
                if x["id"] in target:
                    for end in ("i","j"):
                        assert x["releases_"+end][4:]==[op=="pin-both"]*2
        results.append({"operation":op,"exact_changed":changed,"other_records_preserved":True})
        if op=="rotate-90":
            choose(target);d=dialog();d.get_by_label("Batch schedule reference").fill("T1 actual exact batch")
            d.get_by_role("button",name="Load saved batch").click()
            expect(d.get_by_text("Original snapshot differs",exact=False)).to_be_visible();assert raw()==a
            d.get_by_role("button",name="Apply reviewed batch").click();expect(d.locator("output")).to_contain_text("changed since preview")
            assert raw()==a;d.get_by_role("button",name="Close").click()
        q("undo").click();assert raw()==before
        if op=="fix-both":q("undo").click()
        assert raw()==m
    # Verify the action menu itself; these are navigation-only, never Apply.
    contexts=[]
    member=next(l["target_id"] for l in m["interface_loads"] if l["target_type"]=="member")
    foundation=m["foundations"][0]["id"]
    def route(kind,id,label,target,route):
        exact(kind,id);before=raw();q("view-actions").click()
        page.get_by_role("menuitem",name=label,exact=True).click()
        expect(q(route)).to_be_visible()
        if target:
            box=page.locator('[data-source-draft='+json.dumps(target)+']')
            expect(box).to_have_count(1);assert box.evaluate("e=>e.open")
        assert raw()==before
        page.screenshot(path=out/(label.replace(" ","-").replace("/","-")+".png"))
        contexts.append(label)
    route("members",member,"Paste point load source",member+"/add-point","member-loads-box")
    route("members",member,"Paste native line load source",member+"/new-line","member-loads-box")
    route("members",member,"Paste physical stub source",member,"physical-stub-box")
    route("members",member,"Paste weld / bolt source",None,"joint-box")
    q("joint-type").select_option("weld")
    expect(q("joint-box").locator("[data-source-draft]")).to_have_count(1)
    route("foundations",foundation,"Paste foundation reinforcement source",foundation,"foundation-rebar-box")
    q("example").select_option(EXAMPLES[1]);expect(q("status")).to_contain_text(EXAMPLES[1])
    route("sleepers","SL_WINK","Paste sleeper reinforcement source","SL_WINK/reinforcement","sleeper-box")
    return {"operations":results,"current_and_stale_batch_reuse":True,"operation_change_rejected":True,"context_routes":contexts,"passed":True}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--site",type=Path,required=True);ap.add_argument("--evidence",type=Path,required=True);a=ap.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw,serve(a.site) as url:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        page=browser.new_page(viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        try:
            r=run(page,url,a.evidence);assert not errors,errors;r["page_errors"]=errors
            (a.evidence/"receipt.json").write_text(json.dumps(r,indent=2))
        except Exception:
            page.screenshot(path=a.evidence/"failed.png");raise
        finally:browser.close()
if __name__=="__main__":main()
