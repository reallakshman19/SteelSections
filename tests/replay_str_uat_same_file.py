"""Desktop visible file-picker regression: same path must reopen after edits."""
import argparse, functools, http.server, json, pathlib, shutil, threading
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser()
p.add_argument("--build",type=pathlib.Path,required=True);p.add_argument("--chromium",required=True);p.add_argument("--single",type=pathlib.Path,required=True);p.add_argument("--workbench",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--expect-old-defect",action="store_true");a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=True)
single=json.loads(a.single.read_text());wb=json.loads(a.workbench.read_text());wb=wb.get("model",wb)
sf=a.out/"same-model.json";sf.write_text(json.dumps(single))
wf=a.out/"same-workbench.json";wf.write_text(json.dumps(wb))
distinct=a.out/"same-content-other-name.json";shutil.copyfile(sf,distinct)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(a.build.resolve())))
threading.Thread(target=server.serve_forever,daemon=True).start()
receipt={"build":str(a.build),"desktop":"1440x900","expected_old_defect":a.expect_old_defect}
try:
 with sync_playwright() as pp:
  b=pp.chromium.launch(executable_path=a.chromium,args=["--no-sandbox"]);c=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
  c.route("**/runtime-config.json",lambda route:route.fulfill(status=503,body="UI-only file-selection control"))
  page=c.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
  expect(page.locator("#catalogue-status")).to_contain_text("89 from locked CSV")
  expect(page.locator("#catalogue-status")).to_contain_text("6 separately selectable")
  tag=page.locator('input[name="tag"]');op=page.locator("#open")
  op.set_input_files(sf);expect(tag).to_have_value(single["tag"])
  original_input_retained=bool(op.input_value())
  tag.fill("UAT-EDITED-SINGLE");op.set_input_files(sf)
  if a.expect_old_defect:page.wait_for_timeout(400)
  expect(tag).to_have_value("UAT-EDITED-SINGLE" if a.expect_old_defect else single["tag"])
  retained=tag.input_value();receipt["single_same_file"]={"original_input_retained":original_input_retained,"expected_tag":single["tag"],"actual_tag":retained}
  page.screenshot(path=str(a.out/"single-same-file.png"))
  if a.expect_old_defect:
   op.set_input_files(distinct);expect(tag).to_have_value(single["tag"]);receipt["distinct_filename_same_content_reopens"]=True
  else:
   expect(op).to_have_value("")
   # Invalid and subsequently repaired same filename never destroy current model.
   bad=a.out/"retry-file.json";bad.write_text("{bad")
   op.set_input_files(bad);expect(page.locator("#status")).to_have_text("ERROR");expect(tag).to_have_value(single["tag"]);expect(op).to_have_value("")
   bad.write_text(json.dumps({**single,"tag":"UAT-RETRY-VALID"}));op.set_input_files(bad);expect(tag).to_have_value("UAT-RETRY-VALID");expect(op).to_have_value("")
   receipt["single_retry_valid"]=True
  page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda name:page.locator(f'[data-wb="{name}"]')
  q("file").set_input_files(wf)
  expect(q("status")).to_contain_text("Draft model loaded")
  w=json.loads(q("json").input_value());assert w==wb
  q("json").locator("xpath=..").locator("summary").click()
  changed={**w,"project_id":"UAT-EDITED-WORKBENCH"};q("json").fill(json.dumps(changed));q("render").click()
  assert json.loads(q("json").input_value())["project_id"]=="UAT-EDITED-WORKBENCH"
  q("file").set_input_files(wf)
  if a.expect_old_defect:page.wait_for_timeout(400)
  else:expect(q("status")).to_contain_text("Draft model loaded")
  actual=json.loads(q("json").input_value())
  receipt["workbench_same_file"]={"expected_project_id":wb["project_id"],"actual_project_id":actual["project_id"],"file_input_retained":bool(q("file").input_value())}
  assert actual["project_id"]==("UAT-EDITED-WORKBENCH" if a.expect_old_defect else wb["project_id"])
  if not a.expect_old_defect:
   assert actual==wb
   expect(q("file")).to_have_value("")
   bad=a.out/"retry-workbench.json";bad.write_text("{bad")
   q("file").set_input_files(bad);expect(q("file")).to_have_value("")
   assert json.loads(q("json").input_value())==wb
   patched={**wb,"project_id":"UAT-WB-RETRY-VALID"};bad.write_text(json.dumps(patched));q("file").set_input_files(bad);expect(q("file")).to_have_value("")
   assert json.loads(q("json").input_value())==patched
   receipt["workbench_retry_valid"]=True
  page.screenshot(path=str(a.out/"workbench-same-file.png"))
  assert not errors,errors
  receipt["page_errors"]=errors
  (a.out/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2),flush=True)
  b.close()
finally:server.shutdown()
