"""Actual desktop replay against a packaged static build. No mobile."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
from playwright.sync_api import sync_playwright, expect

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--site",required=True,type=Path)
    parser.add_argument("--chromium",default=None)
    parser.add_argument("--evidence",required=True,type=Path)
    args=parser.parse_args()
    args.evidence.mkdir(parents=True,exist_ok=True)
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*args): pass
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=args.site))
    Thread(target=server.serve_forever,daemon=True).start()
    root=f"http://127.0.0.1:{server.server_port}/web/"
    key="SUP-R01 | CHS 76.1x5 | Celsius 355"
    label="CHS 76.1x5 · Tata Celsius 355 [Published R01]"
    checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,args=["--no-sandbox"])
        ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page=ctx.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(root+"reference-catalogue.html")
        expect(page.locator('[data-cat=count]')).to_contain_text("98 of 98")
        assert page.locator('[data-cat=body] tr').count()==98
        assert page.locator('input[type=file]').count()==0
        page.get_by_label("Search sections").fill("76.1x5")
        expect(page.locator('[data-cat=count]')).to_contain_text("1 of 98")
        page.get_by_role("button",name=label,exact=True).click()
        expect(page.locator('[data-cat=detail]')).to_contain_text("Source-bound published geometry")
        page.get_by_label("Search sections").fill("")
        page.screenshot(path=str(args.evidence/"01-auto-catalogue.png"))
        checks.append("Automatic standalone 98; no upload, search and source details")
        page.goto(root+"index.html")
        expect(page.locator("#catalogue-status")).to_contain_text("6 separately selectable published sections",timeout=30000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        page.locator('[data-wb="example"]').select_option("T1_2Tier_Rack_BS5950")
        modelbox=page.locator('[data-wb="json"]')
        # Example load is asynchronous; the model textarea can legitimately
        # be empty during initialization. Wait for the exact requested fixture.
        page.wait_for_function("""() => {
          const field=document.querySelector('[data-wb=json]');
          if(!field?.value?.trim())return false;
          try { const m=JSON.parse(field.value);return m.project_id==='T1-2TIER-RACK-BS5950'&&m.members?.length===36; }
          catch { return false; }
        }""",timeout=30000)
        before=json.loads(modelbox.input_value())
        members=before["members"]; target=members[0]["id"]
        page.locator('[data-wb="entity-kind"]').select_option("members")
        page.locator('[data-wb="entity-id"]').fill(target)
        page.get_by_role("button",name="Select and inspect",exact=True).click()
        page.locator('[data-hud="section-catalogue-box"]').click()
        table=page.locator('[data-wb="section-catalogue"]')
        european_sections=json.loads((args.site/"data/staad_european_authoring.json").read_text(encoding="utf-8"))["sections"]
        workbench_section_count=98+len(european_sections)
        expect(table.locator('[data-cat=count]')).to_contain_text(f"{workbench_section_count} of {workbench_section_count} sections")
        table.get_by_label("Search sections").fill("76.1x5")
        table.get_by_role("button",name=label,exact=True).click()
        assert json.loads(modelbox.input_value())==before, "Row selection changed model"
        table.get_by_role("button",name=f"Apply section to {target}",exact=True).click()
        after=json.loads(modelbox.input_value())
        assert next(m for m in after["members"] if m["id"]==target)["section"]==key
        assert [m for m in after["members"] if m["id"]!=target]==[m for m in members if m["id"]!=target]
        assert after["code_basis"]==before["code_basis"] and after["grade"]==before["grade"]
        assert after["interface_loads"]==before["interface_loads"]
        assert after["supports"]==before["supports"]
        page.screenshot(path=str(args.evidence/"02-member-section-assignment.png"))
        page.get_by_role("button",name="Undo",exact=True).click()
        assert json.loads(modelbox.input_value())==before
        page.get_by_role("button",name="Redo",exact=True).click()
        assert json.loads(modelbox.input_value())==after
        checks.append(f"{workbench_section_count} Workbench rows with exact member-only assignment and undo/redo")
        # Assignment/undo/redo must retain the catalogue operation context,
        # not merely keep the controls in a hidden DOM subtree.
        expect(table).to_be_visible()
        expect(table.get_by_role("button",name="Use for array beam / arm")).to_be_enabled()
        table.get_by_role("button",name="Use for array beam / arm").click()
        expect(page.locator('[data-wb="arr-beam"]')).to_be_visible()
        expect(page.locator('[data-wb="arr-beam"]')).to_have_value(key)
        assert json.loads(modelbox.input_value())==after
        checks.append("Array beam staged, model unchanged until Build / Update Array")
        with page.expect_download() as d: page.get_by_role("button",name="Export JSON",exact=True).click()
        d.value.save_as(args.evidence/"03-selected-model.json")
        exported=json.loads((args.evidence/"03-selected-model.json").read_text())
        assert exported["metadata"]["published_section_bindings"][key]=="7a3a97fac2078080d7d0fd007b7827c469b7e30b8cc78fa34b48b0911ff79605"
        page.locator('[data-wb="file"]').set_input_files(args.evidence/"03-selected-model.json")
        expect(page.locator('[data-wb="status"]')).to_contain_text("Draft model loaded",timeout=30000)
        assert json.loads(modelbox.input_value())==after
        checks.append("Export and reopen preserves exact source-bound published identity")
        page.get_by_role("button",name="Solve workbench",exact=True).click()
        expect(page.locator('[data-wb="download-result"]')).to_be_visible(timeout=180000)
        with page.expect_download() as d: page.get_by_role("button",name="Download full analysis JSON").click()
        d.value.save_as(args.evidence/"04-analysis.json")
        result=json.loads((args.evidence/"04-analysis.json").read_text())
        eq=result["result"].get("equilibrium_by_combo",{})
        assert eq and max(v["force_norm_kn"] for v in eq.values())<1e-7
        page.screenshot(path=str(args.evidence/"05-solved-workbench.png"))
        checks.append(f"Actual runtime solve, {len(eq)} equilibrium combinations")
        assert not errors,errors
        browser.close()
    server.shutdown()
    receipt={"checks":checks,"page_errors":errors,"selected_section":key,"target_member":target,"equilibrium":eq}
    (args.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
