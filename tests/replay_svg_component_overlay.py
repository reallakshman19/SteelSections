"""OV07 actual component receipts, separate scopes and exact member-end binding."""
import argparse, functools, http.server, json, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html");page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
  q=lambda k:page.locator(f'[data-wb="{k}"]');raw=lambda:json.loads(q("json").input_value());layer=lambda:q("canvas").locator('[data-layer="interactive-input-labels"]');labels=lambda:layer().locator('[data-overlay-field="result_component"]')
  def load(path):
   q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
  def solve(name):
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as d:q("download-result").click()
   d.value.save_as(a.evidence/name);return json.loads((a.evidence/name).read_text())["result"]
  def pick(kind,id):
   q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
  def combo(group,name):q("overlay-combo").select_option(json.dumps([group,name],separators=(",",":")))
  def select_scope(scope):
   q("overlay-settings").locator("summary").click();q("overlay-scope").select_option(scope);q("overlay-settings").locator("summary").click()
  source=q("component-source")
  def click_row(id,end=None):
   l=layer().locator(f'[data-overlay-field="result_component"][data-overlay-entity="{id}"]'+(f'[data-component-end="{end}"]' if end else ""))
   l.click();expect(source).to_be_visible();expect(source).to_have_attribute("data-component-entity",id)
   if end:expect(source).to_have_attribute("data-component-end",end)
   assert source.evaluate("(e)=>e===document.activeElement && e.classList.contains('wb-linked-input')")
   assert "wb-svg-label-active" in l.get_attribute("class")
  def val():return None if source.get_attribute("data-component-value")=="" else float(source.get_attribute("data-component-value"))
  load(a.site/"data/examples/T1_2Tier_Rack_BS5950.json");page.context.set_offline(True);orig=raw();r=solve("rack-result.json");q("overlay-toggle").click();q("overlay-preset").select_option("connection-results");expect(q("overlay-mode")).to_have_value("baseplate");select_scope("selected")
  sid=next(iter(r["component_design"]["connections"]));bp=r["component_design"]["connections"][sid]
  pick("supports",sid);click_row(sid);assert val()==bp["gov_ur"];expect(source).to_have_attribute("data-component-status",bp["status"]);page.screenshot(path=str(a.evidence/"baseplate.png"))
  q("component-metric").select_option("case");case=bp["detail"]["Gov. Combo"];combo("ULS",case);click_row(sid)
  row=bp.get("refined_by_combo",{}).get(case) or bp.get("analytical_by_combo",{}).get(case);assert val()==(row.get("ur") if row else None)
  q("overlay-mode").select_option("foundation");fid="F_COMB_0";f=r["component_design"]["foundations"][fid]
  pick("foundations",fid);click_row(fid);assert val() is None;expect(source).to_have_attribute("data-component-overall",f["status"])
  q("component-metric").select_option("bearing");combo("SLS","S1");click_row(fid);fb=f["cases"]["S1"]["bearing"];assert val()==fb["ur"];expect(source).to_have_attribute("data-component-status",fb["status"]);expect(source).to_have_attribute("data-component-overall",f["status"]);page.screenshot(path=str(a.evidence/"foundation-bearing.png"))
  source.get_by_role("button",name="Open component inputs").click();expect(q("foundation-rebar-box")).to_be_visible();assert raw()==orig
  load(a.site/"data/examples/T2_Mixed_Sleeper_Corridor_EC3.json");orig=raw();r2=solve("sleeper-result.json");q("overlay-preset").select_option("connection-results");select_scope("selected");q("overlay-mode").select_option("sleeper")
  sl="SL_PED_RC";rec=r2["component_design"]["sleepers"][sl];pick("sleepers",sl);click_row(sl);assert val() is None;expect(source).to_have_attribute("data-component-status",rec["status"])
  q("component-metric").select_option("rc-flexure");click_row(sl);assert val()==rec.get("summary_urs",{}).get("rc_flexure_ur");page.screenshot(path=str(a.evidence/"sleeper.png"))
  wink=r2["component_design"]["sleepers"]["SL_WINK"];pick("sleepers","SL_WINK");q("component-metric").select_option("sliding");click_row("SL_WINK");assert val()==wink["summary_urs"]["sliding_ur"] and val()>0
  q("component-metric").select_option("bearing");combo("SLS","S1");click_row("SL_WINK");assert val()==wink["cases"]["S1"]["bearing_ur_sls"] and val()>0;expect(source).to_have_attribute("data-component-overall",wink["status"])
  page.screenshot(path=str(a.evidence/"sleeper-bearing.png"));assert raw()==orig
  load(Path(__file__).resolve().parent/"fixtures"/"joint-s04-controlled.json");orig=raw();r3=solve("joint-result.json");q("overlay-preset").select_option("connection-results");select_scope("selected");q("overlay-mode").select_option("joint-face");q("component-metric").select_option("Fu");combo("ULS","U");pick("joint_ports","B");expect(labels()).to_have_count(2)
  check={(x["member_id"],x["end"]):x for x in r3["component_design"]["joint_connections"]["checks"]}
  values={}
  for id,end in [("M1","j"),("M2","i")]:
   pick("joint_ports","B");click_row(id,end);v=check[id,end]["cases"]["U"]["face_actions"][1];assert val()==v;expect(source).to_have_attribute("data-component-port","B");values[id+"/"+end]=v
  assert values["M1/j"]*values["M2/i"]<0
  for i,k in enumerate(["Fn","Fu","Fv","Mn","Mu","Mv"]):
   q("component-metric").select_option(k);pick("joint_ports","B");click_row("M1","j");assert val()==check["M1","j"]["cases"]["U"]["face_actions"][i]
  combo("ULS","R");pick("joint_ports","B");click_row("M2","i");assert val()==check["M2","i"]["cases"]["R"]["face_actions"][5]
  page.screenshot(path=str(a.evidence/"joint-face.png"))
  source.get_by_role("button",name="Open exact joint end").click();expect(q("joint-member")).to_have_value("M2");expect(q("joint-end")).to_have_value("i");expect(q("joint-demand").get_by_label("Face demand case")).to_have_value("R")
  assert raw()==orig
  q("overlay-mode").select_option("joint-status");pick("joint_ports","B");click_row("M1","j");assert val() is None
  q("component-metric").select_option("case-ur");combo("ULS","U");pick("joint_ports","B");click_row("M1","j");assert val()==check["M1","j"]["cases"]["U"].get("ur")
  q("json").evaluate("(e)=>{e.value=e.value+' ';e.dispatchEvent(new Event('input',{bubbles:true}));}");expect(labels()).to_have_count(0);expect(source).to_be_hidden()
  assert not errors,errors
  receipt={"baseplate":sid,"baseplate_governing_ur":bp["gov_ur"],"baseplate_status":bp["status"],"foundation":fid,"foundation_bearing_ur":fb["ur"],"foundation_bearing_status":fb["status"],"foundation_overall_status":f["status"],"sleeper":sl,"sleeper_rc_flexure":rec.get("summary_urs",{}).get("rc_flexure_ur"),"sleeper_reported_sliding_ur":wink["summary_urs"]["sliding_ur"],"sleeper_reported_bearing_ur":wink["cases"]["S1"]["bearing_ur_sls"],"joint_face_Fu_U":values,"all_six_face_components":True,"exact_named_member_end_link":True,"separate_family_status":True,"view_nonmutation":True,"stale_removed":True,"offline":True,"page_errors":errors}
  (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2));b.close()
finally:s.shutdown()
