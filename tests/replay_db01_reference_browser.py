"""Desktop-only browser replay of private staged data; no solver invocation.

python tests/replay_db01_reference_browser.py PRIVATE.json PORTABLE.html --screenshot /tmp/overlay.png
"""
import argparse
import json
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("overlay",type=Path);parser.add_argument("portable",type=Path)
    parser.add_argument("--screenshot",type=Path);parser.add_argument("--chromium")
    args=parser.parse_args()
    d=json.loads(args.overlay.read_text());n=len(d["datasets"]["sections"])
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=ROOT))
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=args.chromium,args=["--no-sandbox"])
        c=browser.new_context(viewport={"width":1440,"height":900})
        errors=[];checks=[]
        page=c.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        c.route("**/runtime-config.json",lambda route:route.fulfill(status=503,body="Test deliberately disables solver"))
        page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
        expect(page.locator("#catalogue-status")).to_contain_text("89")
        section=page.get_by_role("combobox",name="Post / hanger",exact=True)
        prior=section.evaluate("e=>[e.value,...[...e.options].map(o=>o.value)]")
        page.get_by_role("textbox",name="Support tag").fill("DB-REFERENCE-UNSAVED")
        with c.expect_page() as popup:
            page.get_by_role("link",name="Reference catalogue").click()
        v=popup.value;v.on("pageerror",lambda e:errors.append(str(e)))
        expect(v.locator("#dataset")).to_be_disabled()
        v.locator("#file").set_input_files(str(args.overlay.resolve()))
        expect(v.locator("#summary")).to_contain_text(f"{n} of {n}")
        assert v.locator("#body tr").count()==n
        checks.append("private import all candidate rows")
        v.locator("#search").fill("UC 203x203x46")
        expect(v.locator("#summary")).to_contain_text("1 of")
        v.get_by_role("button",name="UC 203x203x46",exact=True).click()
        expect(v.locator("#details")).to_contain_text("baseline_comparison")
        expect(v.locator("#details")).to_contain_text("British Steel")
        checks.append("nominal comparison and source drilldown")
        v.locator("#search").clear()
        v.locator("#dataset").select_option("anchor_products")
        expect(v.locator("#summary")).to_contain_text("18 of 18")
        v.locator("#body tr").first.locator("button").click()
        expect(v.locator("#details")).to_contain_text("eta_annex_B_C_component_parameters_pending_DIBt_PDF")
        checks.append("anchor annex blanks and product identity")
        if "section_compatibility" in d["datasets"]:
            v.locator("#dataset").select_option("section_compatibility")
            expect(v.locator("#summary")).to_contain_text(f"{n} of {n}")
            v.locator("#search").fill("REJECTED")
            expect(v.locator("#summary")).to_contain_text("12 of")
            assert v.locator("#body tr").count()==12
            v.locator("#search").clear()
            v.locator("#dataset").select_option("source_corrections")
            expect(v.locator("#summary")).to_contain_text("6 of 6")
            v.locator("#dataset").select_option("anchor_eta_corrections")
            expect(v.locator("#summary")).to_contain_text("18 of 18")
            v.locator("#dataset").select_option("material_corrections")
            expect(v.locator("#summary")).to_contain_text(f"{len(d['datasets']['material_corrections'])} of {len(d['datasets']['material_corrections'])}")
            checks.append("corrected source fields and cold-formed scope independently visible")
        v.locator("#dataset").select_option("protected_baseline_sections")
        expect(v.locator("#summary")).to_contain_text("89 of 89")
        checks.append("89 protected reference rows retained")
        v.locator("#file").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":b'{"schema":"wrong"}'})
        expect(v.locator("#error")).to_contain_text("previous reference retained")
        expect(v.locator("#summary")).to_contain_text("89 of 89")
        checks.append("malformed import atomic")
        v.locator("#clear").click();expect(v.locator("#dataset")).to_be_disabled()
        checks.append("clear removes only staged reference")
        v.close()
        assert section.evaluate("e=>[e.value,...[...e.options].map(o=>o.value)]")==prior
        expect(page.get_by_role("textbox",name="Support tag")).to_have_value("DB-REFERENCE-UNSAVED")
        checks.append("original model and all solver selector options unchanged")
        offline=browser.new_context(viewport={"width":1440,"height":900},offline=True)
        p2=offline.new_page();p2.on("pageerror",lambda e:errors.append(str(e)))
        p2.goto(args.portable.resolve().as_uri())
        expect(p2.locator("#summary")).to_contain_text(f"{n} of {n}")
        assert p2.locator("#body tr").count()==n
        p2.locator("#dataset").select_option("intake_findings")
        expect(p2.locator("#summary")).to_contain_text("7 of 7")
        p2.locator("#dataset").select_option("sections")
        checks.append("offline file prepopulated and source findings accessible")
        if args.screenshot:p2.screenshot(path=str(args.screenshot))
        assert not errors,errors
        print(json.dumps({"desktop":"1440x900","checks":checks,"page_errors":errors,"solver":"not run; deliberately unavailable"},indent=2))
        browser.close()
    server.shutdown()
if __name__=="__main__":main()
