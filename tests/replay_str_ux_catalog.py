"""Optional real desktop Chromium catalogue/storage replay; no solver is run.

Usage: python tests/replay_str_ux_catalog.py [--chromium PATH] [--screenshot PATH]
Requires Playwright + installed Chromium. Normally run from the repository root.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Handler(SimpleHTTPRequestHandler):
    unavailable_sections = False

    def log_message(self, *_):
        pass

    def do_GET(self):
        # Deliberately make solver configuration unavailable for the entire
        # replay. This test must never mistake a running worker for UI readiness.
        if self.path.split("?")[0].endswith("/runtime-config.json"):
            self.send_error(503, "Test control: solver offline")
        elif self.unavailable_sections and self.path.endswith("/data/bs_sections_catalog.csv"):
            self.send_error(503, "Test control: section data unavailable")
        else:
            super().do_GET()


def replay(args):
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=ROOT))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/web/index.html"
    checks = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
        context = browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        expect(page.locator("#engine")).to_contain_text("Solver unavailable:")
        expect(page.locator("#catalogue-status")).to_contain_text("from locked CSV")
        expect(page.locator("#catalogue-status")).to_contain_text("anchors: reference loaded")
        expect(page.locator("#saved-list")).to_contain_text("No locally saved models yet.")
        expect(page.locator("#custom-sec-list")).to_contain_text("No custom unverified sections")
        section = page.get_by_role("combobox",name="Post / hanger",exact=True)
        expect(section).to_have_value("UC 152x152x30")
        assert section.locator("option").count() > 80
        checks.append("cold section catalogue and both legacy storage lists independent of unavailable engine")

        if not page.locator("#sec-design").evaluate("e=>e.open"):
            page.locator("#sec-design > summary").click()
        basis = page.get_by_role("combobox",name="Design code basis",exact=True)
        assert basis.locator('option[value="AISC360_ACI318_GULF"]').get_attribute("disabled") is not None
        assert page.locator('#cfg-baseplate-bolt_grade option[value="10.9"]').get_attribute("disabled") is not None
        raw = page.locator("#design").input_value()
        prior = json.loads(raw)
        assert json.loads(page.locator("#settings").input_value())["elastic_modulus_mpa"]==205000
        basis.select_option("EUROCODE_EN1993_EN1992")
        changed = json.loads(page.locator("#design").input_value())
        assert changed == {**prior,"code_basis":"EUROCODE_EN1993_EN1992"}
        assert json.loads(page.locator("#settings").input_value())["elastic_modulus_mpa"]==205000
        page.get_by_text("Catalogue provenance and reference values",exact=True).click()
        expect(page.get_by_text("catalogue E 210000 MPa",exact=False)).to_be_visible()
        checks.append("unsupported paths disabled; Eurocode catalogue factors are reference-only and payload unchanged except chosen basis")

        page.get_by_text("Local saves & custom sections",exact=True).click()
        page.get_by_role("button",name="Save current model locally").click()
        expect(page.locator("#project-storage-status")).to_contain_text("transaction committed")
        expect(page.locator("#saved-list")).to_contain_text("PS-101")
        page.wait_for_function("navigator.serviceWorker.controller!==null")
        # Cache a successful catalogue read under the active worker, then
        # sever network; the offline reload must restore names and IDB data.
        page.reload()
        expect(page.locator("#catalogue-status")).to_contain_text("from locked CSV")
        context.set_offline(True)
        page.reload()
        expect(page.locator("#catalogue-status")).to_contain_text("from locked CSV")
        expect(page.locator("#saved-list")).to_contain_text("PS-101")
        expect(page.locator("#engine")).to_contain_text("Solver unavailable:")
        checks.append("offline cached catalogue and committed model survive reload without solver")
        context.set_offline(False)

        failures = browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        Handler.unavailable_sections=True
        p2=failures.new_page()
        p2.on("pageerror",lambda e: errors.append(str(e)))
        p2.goto(url)
        expect(p2.locator("#catalogue-status")).to_contain_text("sections: unavailable")
        expect(p2.locator("#catalogue-status")).to_contain_text("materials: reference loaded")
        expect(p2.locator("#saved-list")).to_contain_text("No locally saved models yet.")
        # Unknown-but-explicit values loaded from an existing model are
        # inspectable and exported verbatim instead of silently reset.
        p2.locator("#open").set_input_files({"name":"retained.json","mimeType":"application/json",
          "buffer": json.dumps({"tag":"RETAINED","input":{
            "post_section":"UC operator override","beam_section":"UB 203x133x25",
            "brace_section":"EA 75x75x8","analysis":{"elastic_modulus_mpa":212000}},
            "design":{**prior,"code_basis":"AISC360_ACI318_GULF"}}).encode()})
        expect(p2.get_by_role("combobox",name="Post / hanger",exact=True)).to_have_value("UC operator override")
        if not p2.locator("#sec-design").evaluate("e=>e.open"):
            p2.locator("#sec-design > summary").click()
        expect(p2.get_by_role("combobox",name="Design code basis",exact=True)).to_have_value("AISC360_ACI318_GULF")
        assert p2.locator('option[value="AISC360_ACI318_GULF"]').get_attribute("disabled") is not None
        with p2.expect_download() as captured:
          p2.get_by_role("button",name="Save model JSON",exact=True).click()
        saved=json.loads(captured.value.path().read_text())
        assert saved["input"]["post_section"]=="UC operator override"
        assert saved["input"]["analysis"]["elastic_modulus_mpa"]==212000
        assert saved["design"]["code_basis"]=="AISC360_ACI318_GULF"
        checks.append("missing sections are explicit; loaded unsupported basis and custom name survive model export")

        assert not errors,errors
        if args.screenshot:
            page.screenshot(path=args.screenshot)
        print(json.dumps({"desktop":"1440x900","browser":browser.version,"verified":checks,
                          "page_errors":errors,"solver_run":False},indent=2))
        browser.close()
    server.shutdown()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot")
    replay(parser.parse_args())
