"""Actual Workbench 301-member reporting: all governing failures visible."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from ir03_reporting_fixture import rack
from clause_browser_perf import measure
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
m=rack();source=a.evidence/"synthetic-301-model.json";source.write_text(json.dumps(m))
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    q("file").set_input_files(source);expect(q("status")).to_contain_text("Draft model loaded")
    q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
    with page.expect_download() as dl:q("download-result").click()
    analysis=a.evidence/"synthetic-301-analysis.json";dl.value.save_as(analysis);r=json.loads(analysis.read_text())["result"]
    assert r["analysis_status"]=="FAIL" and r["steel_design"]["max_ur"] is None
    assert abs(sum(v["SLS_combos"]["S"]["Fy_kn"] for v in r["reactions"].values())-1300.)<1e-6
    assert r["steel_design"]["members"]["M-0300"]["Gov. UR"] is None and r["steel_design"]["members"]["M-0300"]["Status"]=="FAIL"
    e=q("results-explorer");expect(e.locator("[data-review-row]").first).to_have_attribute("data-review-row","M-0300")
    expect(e.locator('[data-review-row="M-0300"]')).to_contain_text("No residual capacity")
    e.get_by_label("Review scope").select_option("Support / host");expect(e.locator("[data-review-row]").first).to_contain_text("NOT_EVALUATED")
    e.get_by_label("Review scope").select_option("all")
    page.screenshot(path=str(a.evidence/"01-hard-failure-review.png"))
    timing=measure(page,q,"M-0000",json.loads(q("json").input_value()))
    (a.evidence/"clause-click-pairs-301.json").write_text(json.dumps(timing,indent=2))
    page.locator('[data-hud="schedule-report-box"]').click()
    with page.expect_download() as dl:q("schedule-report").get_by_role("button",name="Export printable engineering report (HTML)").click()
    html=a.evidence/"synthetic-301-report.html";dl.value.save_as(html);content=html.read_text()
    section=content.split("<h3>Member screening: governing checks reported by solver</h3>")[1].split("<h3>Exhausted bending")[0]
    assert "M-0300" in section and "First 300" not in section and section.count("<tr>")==302
    assert "no residual bending resistance" in content.lower() and "hard failure" in content.lower()
    assert "Complete actionable exception and coverage register" in content and "S-0300" in content
    # Test ambiguous raw topology via the actual draft quantity interface.
    d=json.loads(json.dumps(m));d["joint_ports"].insert(0,{**d["joint_ports"][0],"xyz_m":[99,0,0]});bad=a.evidence/"duplicate-port-model.json";bad.write_text(json.dumps(d))
    q("file").set_input_files(bad);expect(q("status")).to_contain_text("Draft model loaded");page.locator('[data-hud="schedule-report-box"]').click()
    expect(q("schedule-report")).to_contain_text("300 physical spans verified")
    expect(q("schedule-report")).to_contain_text("1 span geometries withheld")
    assert not errors,errors
    receipt={"actual_member_count":301,"reaction_Ry_kn":1300,"governing":"M-0300","typed_no_capacity":True,"member_table_rows":301,"unassessed_support_in_report":True,"duplicate_port_withheld":True,"page_errors":errors}
    (a.evidence/"report-integrity-receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));b.close()
finally:server.shutdown()
