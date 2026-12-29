"""Actual source-bound catalogue, revision custody and all report records."""
import argparse,csv,functools,http.server,json,math,os,threading,re
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

p=argparse.ArgumentParser()
p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[];receipt={}
url=f"http://127.0.0.1:{server.server_port}/web/"
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page()
  page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(url+"reference-catalogue.html")
  c=page.locator("#active-catalogue")
  expect(c.locator('[data-cat=count]')).to_contain_text("98 of 98")
  c.get_by_label("Source / eligibility").select_option("elastic")
  expect(c.locator('[data-cat=count]')).to_contain_text("2 of 98")
  for key in ["HEA 160","UPN 100"]:
   c.locator('[data-cat=body] button').filter(has_text=key).click()
   expect(c.locator('[data-cat=detail]')).to_contain_text("no steel resistance, connection or Single Support qualification")
   c.get_by_role("button",name="Add selected to comparison").click()
  c.get_by_label("Source / eligibility").select_option("published")
  expect(c.locator('[data-cat=count]')).to_contain_text("7 of 98")
  c.locator('[data-cat=body] button').filter(has_text="EA 80x80x10").click()
  c.get_by_role("button",name="Add selected to comparison").click()
  comp=c.get_by_label("Section comparison");expect(comp.locator("thead th")).to_have_count(4)
  expect(comp).to_contain_text("HEA 160");expect(comp).to_contain_text("UPN 100");expect(comp).to_contain_text("EA 80x80x10")
  expect(c.get_by_role("button",name="Add selected to comparison")).to_be_disabled()
  comp.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"01-source-comparison.png"))
  comp.get_by_role("button",name=re.compile("Remove HEA 160")).click()
  expect(comp.locator("thead th")).to_have_count(3)
  c.get_by_label("Source / eligibility").select_option("locked")
  expect(c.locator('[data-cat=count]')).to_contain_text("89 of 98")
  receipt["catalogue"]={"locked":89,"published_geometry":7,"workbench_elastic_only":2,"comparison_max":3,"removal_inert":True}
  page.goto(url+"index.html");page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');nav=lambda k:page.locator(f'[data-hud="{k}"]').click()
  model=lambda:json.loads(q("json").input_value())
  q("file").set_input_files(a.site/"data/examples/T1_2Tier_Rack_BS5950.json")
  expect(q("status")).to_contain_text("Draft model loaded")
  before=model();assert len(before["members"])==36
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  page.locator('[data-ux-stage="model"]').click();nav("section-catalogue-box")
  wb=q("section-catalogue")
  european_sections=json.loads((a.site/"data/staad_european_authoring.json").read_text(encoding="utf-8"))["sections"]
  workbench_section_count=98+len(european_sections)
  expect(wb.locator('[data-cat=count]')).to_contain_text(f"{workbench_section_count} of {workbench_section_count} sections")
  wb.get_by_label("Source / eligibility").select_option("elastic")
  for key in ["HEA 160","UPN 100"]:
   wb.locator('[data-cat=body] button').filter(has_text=key).click();wb.get_by_role("button",name="Add selected to comparison").click()
  assert model()==before;expect(wb.get_by_label("Section comparison").locator("thead th")).to_have_count(3)
  # Save exact named project, then a distinct content-addressed snapshot.
  page.locator('[data-ux-stage="project"]').click();nav("local-box")
  q("save-local").click();expect(q("storage-status")).to_contain_text("transaction committed")
  rows=q("saved-list").locator(".saved-row");expect(rows).to_have_count(1)
  expect(rows.first).to_contain_text("Exact current model")
  digest=re.search(r"SHA-256 ([a-f0-9]{64})",rows.first.inner_text()).group(1)
  q("method").select_option("p_delta");edited=model();assert edited!=before
  expect(rows.first).to_contain_text("Different from current model")
  q("save-revision").click();expect(q("storage-status")).to_contain_text("transaction committed")
  expect(rows).to_have_count(2)
  revised=rows.filter(has_text="revision "+str(edited["revision"])+" ·")
  # The full key includes a digest; unique exact current marker identifies revision copy.
  revised=rows.filter(has_text="Exact current model");expect(revised).to_have_count(1)
  edited_digest=re.search(r"SHA-256 ([a-f0-9]{64})",revised.inner_text()).group(1);assert digest!=edited_digest
  with page.expect_download() as dl:revised.get_by_role("button",name="Export JSON",exact=True).click()
  dl.value.save_as(a.evidence/"02-separate-revision.json")
  assert json.loads((a.evidence/"02-separate-revision.json").read_text())==edited
  page.screenshot(path=str(a.evidence/"02-saved-revision.png"))
  # Actual browser reload and IndexedDB restore, not in-memory simulation.
  page.reload();page.get_by_role("button",name="3D Workbench",exact=True).click()
  page.locator('[data-ux-stage="project"]').click();nav("local-box")
  rows=q("saved-list").locator(".saved-row");expect(rows).to_have_count(2)
  original=rows.filter(has_text="SHA-256 "+digest);original.get_by_role("button",name="Reopen",exact=True).click()
  expect(q("storage-status")).to_contain_text("from IndexedDB");assert model()==before
  expect(original).to_contain_text("Exact current model")
  with page.expect_download() as dl:original.get_by_role("button",name="Export JSON",exact=True).click()
  dl.value.save_as(a.evidence/"03-original-project.json");assert json.loads((a.evidence/"03-original-project.json").read_text())==before
  receipt["custody"]={"original_digest":digest,"edited_digest":edited_digest,"reloaded_two_records":True,"restored_original_exact":True,"separate_export_exact":True}
  # Source-matched real worker result and full report.
  q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
  with page.expect_download() as dl:q("download-result").click()
  dl.value.save_as(a.evidence/"04-actual-analysis.json")
  payload=json.loads((a.evidence/"04-actual-analysis.json").read_text())
  result=payload["result"];fe=sum(len(v) for v in result["fe_compiled_edges"].values())
  assert all(v["status"]=="PASS" for v in result["equilibrium_by_combo"].values())
  page.locator('[data-ux-stage="review"]').click();nav("schedule-report-box")
  report=q("schedule-report")
  expect(report).to_contain_text("36 physical spans verified");expect(report).to_contain_text("4268.385 kg")
  expect(report).to_contain_text("125.6 m");expect(report).to_contain_text("Compiled FE subedges: "+str(fe))
  members=report.locator("details").filter(has_text="Member segments (36)")
  members.locator("summary").click();expect(members.locator("tbody tr")).to_have_count(24)
  members.get_by_role("button",name="Next",exact=True).click();expect(members.locator("tbody tr")).to_have_count(12)
  members.get_by_label("Search Member segments").fill(before["members"][-1]["id"])
  expect(members.locator("tbody tr")).to_have_count(1);expect(members).to_contain_text(before["members"][-1]["id"])
  members.get_by_label("Search Member segments").fill("nonexistent-revision-identifier")
  expect(members).to_contain_text("No matching records")
  members.get_by_label("Search Member segments").fill("")
  with page.expect_download() as dl:report.get_by_role("button",name="Material takeoff CSV").click()
  dl.value.save_as(a.evidence/"05-material-takeoff.csv")
  with (a.evidence/"05-material-takeoff.csv").open() as f:mto=list(csv.DictReader(f))
  assert math.isclose(sum(float(x["Total mass (kg)"]) for x in mto),4268.385,abs_tol=1e-8)
  with page.expect_download() as dl:report.get_by_role("button",name="Export printable engineering report (HTML)").click()
  dl.value.save_as(a.evidence/"06-current-report.html")
  html=(a.evidence/"06-current-report.html").read_text()
  assert payload["input_sha256"] in html and digest in html and 'href="#schedule-physicalSpans"' in html
  page.screenshot(path=str(a.evidence/"03-report-search.png"))
  q("method").select_option("p_delta");page.locator('[data-ux-stage="review"]').click();nav("schedule-report-box")
  expect(report).to_contain_text("Input schedules only");expect(report).to_contain_text("Compiled FE subedges: Not available")
  with page.expect_download() as dl:report.get_by_role("button",name="Export printable engineering report (HTML)").click()
  dl.value.save_as(a.evidence/"07-stale-report.html")
  stale=(a.evidence/"07-stale-report.html").read_text();assert "Results withheld" in stale and payload["input_sha256"] not in stale
  receipt["report"]={"physical_spans":36,"canonical_members":36,"compiled_fe_subedges":fe,"length_m":125.6,"mass_kg":4268.385,"equilibrium":len(result["equilibrium_by_combo"]),"full_csv":True,"pagination_and_search":True,"current_solver_hash":payload["input_sha256"],"stale_result_withheld":True}
  assert not errors,errors;receipt["page_errors"]=errors
  (a.evidence/"catalogue-report-receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2),flush=True)
  b.close()
finally:server.shutdown()
