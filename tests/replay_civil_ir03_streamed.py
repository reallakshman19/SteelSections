"""Actual 1000-member streamed result: verify on-demand full review/report."""
import argparse,functools,http.server,json,os,threading,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from ir03_reporting_fixture import rack
from clause_browser_perf import measure
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
m=rack(1000);source=a.evidence/"synthetic-1000-model.json";source.write_text(json.dumps(m))
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start();errors=[]
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    q("file").set_input_files(source);expect(q("status")).to_contain_text("Draft model loaded")
    start=time.monotonic();q("solve").click();expect(q("download-result")).to_be_visible(timeout=300000);solve_seconds=time.monotonic()-start
    e=q("results-explorer");expect(e).to_contain_text("Large result preview only")
    # Report directly from summary before loading complete review: must hydrate
    # and validate the full result on export rather than omit the last failure.
    page.locator('[data-hud="schedule-report-box"]').click()
    with page.expect_download(timeout=120000) as dl:q("schedule-report").get_by_role("button",name="Export printable engineering report (HTML)").click()
    path=a.evidence/"synthetic-1000-report.html";dl.value.save_as(path);html=path.read_text()
    section=html.split("<h3>Member screening: governing checks reported by solver</h3>")[1].split("<h3>Exhausted bending")[0]
    assert "M-0999" in section and section.count("<tr>")==1001 and "First 300" not in section
    page.locator('[data-hud="results-box"]').click()
    button=e.get_by_role("button",name="Load complete verified review details")
    if button.count():button.click()
    expect(e.locator("[data-review-row]").first).to_have_attribute("data-review-row","M-0999",timeout=120000)
    expect(e.locator('[data-review-row="M-0999"]')).to_contain_text("No residual capacity")
    with page.expect_download() as dl:q("download-result").click()
    out=a.evidence/"synthetic-1000-analysis.json";dl.value.save_as(out);r=json.loads(out.read_text())["result"]
    assert len(r["steel_design"]["members"])==1000 and r["steel_design"]["members"]["M-0999"]["Gov. UR"] is None
    assert abs(sum(v["SLS_combos"]["S"]["Fy_kn"] for v in r["reactions"].values())-1999.)<1e-6
    timing=measure(page,q,"M-0000",json.loads(q("json").input_value()))
    (a.evidence/"clause-click-pairs-1000.json").write_text(json.dumps(timing,indent=2))
    assert not errors,errors;page.screenshot(path=str(a.evidence/"01-streamed-governing-visible.png"))
    receipt={"count":1000,"separated_cantilevers_not_connected_rack":True,"solve_seconds_single_sample":solve_seconds,"all_report_rows":1000,"governing":"M-0999","full_json_bytes":out.stat().st_size,"reaction_Ry_kn":1999,"page_errors":errors}
    (a.evidence/"streamed-report-receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));b.close()
finally:server.shutdown()
