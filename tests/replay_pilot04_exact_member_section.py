"""Desktop static production UI: exact-member section inheritance/override.

No solver is invoked; custom inputs are explicitly user supplied/unverified.
The test creates real records using the visible app controls.
"""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
import json
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--site",type=Path,required=True)
    p.add_argument("--chrome",required=True)
    p.add_argument("--evidence",type=Path,required=True)
    a=p.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=a.site.resolve()))
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=a.chrome,args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":900},service_workers="block")
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
            expect(page.locator("#catalogue-status")).to_contain_text("from locked CSV",timeout=60000)
            page.get_by_text("Local saves & custom sections",exact=True).click()
            page.locator("#cs-name").fill("PILOT04-CUST-HEB200")
            page.locator("#add-custom-sec").click()
            expect(page.locator("#section-storage-status")).to_contain_text("Saved section PILOT04-CUST-HEB200",timeout=30000)
            page.get_by_role("button",name="3D Workbench",exact=True).click()
            q=lambda k:page.locator(f'[data-wb="{k}"]')
            q("new-model").click()
            def nav():
                page.locator('[data-hud="create-member-box"]').click()
            nav()
            section=q("create-member-editor").get_by_label("Section designation")
            follow=q("create-member-editor").get_by_label("Follow active drawing section")
            source=q("exact-section-source")
            panel=q("create-member-editor")
            def fill(start,end):
                for prefix,xyz in (("i",start),("j",end)):
                    for axis,v in zip("XYZ",xyz):panel.get_by_label(prefix+" "+axis+" (mm)",exact=True).fill(str(v))
            def create(name):
                old=json.loads(q("json").input_value())
                panel.get_by_role("button",name="Create exact member",exact=True).click()
                new=json.loads(q("json").input_value())
                assert len(new["members"])==len(old["members"])+1,(old,new,page.locator('[data-wb="status"]').inner_text())
                member=new["members"][-1]
                assert member["section"]==name,member
                return member,new
            def source_receipt():
                return {"section":section.input_value(),"follow":follow.is_checked(),"source":source.inner_text()}
            # A blank model has no active brush; an exact section can be chosen directly.
            expect(follow).to_be_disabled()
            expect(follow).not_to_be_checked()
            expect(section).to_have_value("")
            create_button=panel.get_by_role("button",name="Create exact member",exact=True)
            expect(create_button).to_be_disabled()
            fill([1000,0,0],[1500,0,0])
            section.select_option("UC 152x152x30")
            expect(create_button).to_be_enabled()
            # Selecting a brush enables inheritance without replacing an explicit override.
            q("draw-family").select_option("UC")
            q("draw-section").select_option("PILOT04-CUST-HEB200")
            expect(follow).to_be_enabled()
            expect(section).to_have_value("UC 152x152x30")
            follow.check()
            expect(section).to_have_value("PILOT04-CUST-HEB200")
            expect(panel.get_by_label("i X (mm)",exact=True)).to_have_value("1000")
            expect(source).to_contain_text("Model/custom · properties unverified")
            inherited_custom=source_receipt()
            page.screenshot(path=str(a.evidence/"01-inherited-custom.png"))
            m,model=create("PILOT04-CUST-HEB200")
            assert [m["xi_m"],m["xj_m"]]==[1,1.5]
            custom=next(s for s in model["custom_sections"] if s["name"]=="PILOT04-CUST-HEB200")
            assert "USER_SUPPLIED_UNVERIFIED" in json.dumps(custom),custom
            nav()
            expect(section).to_have_value("PILOT04-CUST-HEB200")
            expect(panel.get_by_label("i X (mm)",exact=True)).to_have_value("")
            fill([2000,0,0],[2500,0,0]);m2,_=create("PILOT04-CUST-HEB200")
            # Source and geometry retained while changing families, then override explicitly.
            nav()
            fill([3000,0,0],[3500,0,0])
            q("draw-family").select_option("UB")
            q("draw-section").select_option("UB 203x133x25")
            expect(section).to_have_value("UB 203x133x25")
            section.select_option("UC 152x152x30")
            expect(follow).not_to_be_checked()
            q("draw-section").select_option("UB 203x133x30")
            expect(section).to_have_value("UC 152x152x30")
            expect(source).to_contain_text("Exact member override")
            expect(panel.get_by_label("i X (mm)",exact=True)).to_have_value("3000")
            override=source_receipt()
            page.screenshot(path=str(a.evidence/"02-explicit-override.png"))
            m3,_=create("UC 152x152x30")
            nav()
            expect(section).to_have_value("UC 152x152x30")
            fill([4000,0,0],[4500,0,0]);m4,_=create("UC 152x152x30")
            nav()
            fill([5000,0,0],[5500,0,0])
            follow.check()
            expect(section).to_have_value("UB 203x133x30")
            restored=source_receipt()
            m5,model=create("UB 203x133x30")
            assert [m["xi_m"] for m in [m,m2,m3,m4,m5]]==[1,2,3,4,5]
            assert not errors,errors
            (a.evidence/"receipt.json").write_text(json.dumps({"records":[m,m2,m3,m4,m5],"custom":custom,"inherited_custom":inherited_custom,"override":override,"restored":restored,"page_errors":errors},indent=2))
            print("PASS: 5 actual exact member creations, custom provenance, coordinate preservation, repeated override, reset to active section")
            browser.close()
    finally:server.shutdown()
if __name__=="__main__":main()
