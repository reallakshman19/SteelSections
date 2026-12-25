"""Actual desktop raw import hold, explicit JSON repair, solve and reopen."""
import argparse, functools, http.server, json, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
valid=json.loads((Path(__file__).parent/"fixtures/pipe-reactions/reviewed-wall-model.json").read_text())
bad=json.loads(json.dumps(valid));del bad["supports"][0]["restraint_6dof"];del bad["grade"]
path=a.evidence/"raw-omitted-restraint-grade.json";path.write_text(json.dumps(bad))
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[]
try:
  with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
    page.get_by_role("button",name="3D Workbench",exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
    q("solve").click();expect(q("status")).to_contain_text("Raw workbench input HOLD")
    expect(q("download-result")).not_to_be_visible()
    page.screenshot(path=str(a.evidence/"01-raw-held.png"))
    page.locator('[data-hud="local-box"]').click()
    json_box=q("json-box")
    # Advanced disclosure starts closed; clicking it opens the live editor.
    assert json_box.get_attribute("open") is None
    json_box.locator("summary").click();expect(q("json")).to_be_visible()
    # Moving Files to an always-on-top popup and returning must preserve the disclosure.
    q("dock-toggle").click();expect(page.locator(".wb-floating-panel").filter(has=json_box)).to_be_visible()
    expect(q("json")).to_be_visible();page.locator(".wb-floating-panel").filter(has=json_box).locator('[data-wb="dock-close"]').click()
    expect(q("json")).to_be_visible()
    expect(q("raw-repair-review")).to_contain_text("restraint_6dof")
    expect(q("raw-repair-review")).to_contain_text("$/grade")
    q("json").fill(json.dumps(valid));q("solve").click();expect(q("status")).to_contain_text("preview and apply the reviewed raw input repair")
    q("raw-repair-review").get_by_role("button",name="Preview explicit raw input repair").click()
    expect(q("raw-repair-review")).to_contain_text('"missing": true')
    q("raw-repair-review").get_by_role("button",name="Apply reviewed input repair").click()
    expect(q("status")).to_contain_text("engineering reason")
    q("raw-repair-review").get_by_label("Raw repair engineering reason").fill("Reviewed synthetic fixed host and S275 material specification")
    q("raw-repair-review").get_by_label("Confirm reviewed raw input correction").check()
    page.screenshot(path=str(a.evidence/"02-reviewed-repair.png"))
    q("raw-repair-review").get_by_role("button",name="Apply reviewed input repair").click()
    expect(q("status")).to_contain_text("Reviewed raw input repair applied")
    repaired=json.loads(q("json").input_value())
    assert repaired["supports"][0]["restraint_6dof"]==valid["supports"][0]["restraint_6dof"] and repaired["grade"]==valid["grade"]
    assert len(repaired["metadata"]["raw_input_repairs"][0]["changes"])==2
    q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
    with page.expect_download() as d:q("download-result").click()
    out=a.evidence/"repaired-analysis.json";d.value.save_as(out);result=json.loads(out.read_text())["result"]
    assert len(result["equilibrium_by_combo"])==6 and all(x["status"]=="PASS" for x in result["equilibrium_by_combo"].values())
    with page.expect_download() as d:q("save").click()
    restored=a.evidence/"corrected-model.json";d.value.save_as(restored)
    q("file").set_input_files(restored);expect(q("status")).to_contain_text("Draft model loaded")
    assert json.loads(q("json").input_value())==repaired
    assert not errors,errors
    receipt={"missing_dofs_and_grade_held":True,"preview_required":True,"explicit_confirm_and_reason_required":True,"repair_changes":repaired["metadata"]["raw_input_repairs"][0]["changes"],"equilibrium_checks":6,"export_reopen_exact":True,"page_errors":errors}
    (a.evidence/"raw-contract-browser-receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));browser.close()
finally:server.shutdown()
