"""Actual selected foundation/sleeper review, source pressure/stale and named cases."""
import argparse,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
ref=json.loads((Path(__file__).parent/"fixtures/site-detail-reference.json").read_text())
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[];receipt={}
def close(x,y):return math.isclose(x,y,rel_tol=1e-7,abs_tol=1e-8)
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept())
  page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda k:page.locator(f'[data-wb="{k}"]');nav=lambda k:page.locator(f'[data-hud="{k}"]').click();model=lambda:json.loads(q("json").input_value())
  def load(name):
   q("file").set_input_files(a.site/"data/examples"/name);expect(q("status")).to_contain_text("Draft model loaded");return model()
  def select(kind,id):
   q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
  def solve(name):
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as d:q("download-result").click()
   d.value.save_as(a.evidence/name);return json.loads((a.evidence/name).read_text())["result"]
  def save(name):
   with page.expect_download() as d:q("save").click()
   d.value.save_as(a.evidence/name)
  def val(host,label):
   cell=host.locator("tr").filter(has_text=label).locator("td").last
   return cell.inner_text()
  def equal_val(host,label,n):assert close(float(val(host,label)),n),(label,val(host,label),n)
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  before=load("T1_2Tier_Rack_BS5950.json");r=solve("T1-original-analysis.json");select("foundations","F_COMB_0")
  f=q("foundation-detail");expect(f).to_be_visible();expect(f.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","CURRENT_RESULT")
  expect(f.locator("[data-site-status]")).to_have_attribute("data-site-status","NOT_EVALUATED")
  expect(f.locator("[data-pedestal-id]")).to_have_count(2);expect(f.locator("[data-contact-polygon]")).to_have_count(1)
  expect(f.locator("[data-starter-centre]")).to_have_count(0)
  expect(f.get_by_label("Named foundation combination")).to_have_value("S1")
  c=r["component_design"]["foundations"]["F_COMB_0"]["cases"]["S1"];equal_val(f,"Peak pressure (kPa)",c["soil_contact"]["q_max"]);equal_val(f,"SLS allowable bearing UR",c["bearing_ur_sls"])
  f.locator('[data-site-diagram="Foundation XZ plan"]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"01-combined-actual-contact.png"))
  f.get_by_label("Named foundation combination").select_option("U1");expect(f).to_contain_text("ULS pressure is equilibrium output only")
  assert val(f,"SLS allowable bearing UR")=="Not reported";equal_val(f,"Peak pressure (kPa)",r["component_design"]["foundations"]["F_COMB_0"]["cases"]["U1"]["soil_contact"]["q_max"])
  q("foundation-selector").get_by_label("Selected foundation").select_option("F_ISO_2_0")
  expect(q("entity-id")).to_have_value("F_ISO_2_0");expect(f.locator("[data-pedestal-id]")).to_have_count(1)
  expect(f.locator("[data-site-status]")).to_have_attribute("data-site-status","REVIEW")
  original=r["component_design"]["foundations"]["F_ISO_2_0"]["cases"]["S1"]
  equal_val(f,"Peak pressure (kPa)",original["soil_contact"]["q_max"])
  # Soil input draft must withhold solved data, and current model stays untouched.
  q("foundation-site-inputs").locator("xpath=..").locator("summary").click()
  soil=q("foundation-site-inputs");soil.get_by_label("Site allowable bearing (kPa)").fill("190")
  expect(f.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","DRAFT_UNEVALUATED")
  expect(f.locator("[data-contact-polygon]")).to_have_count(0);assert model()==before
  soil.get_by_role("button",name="Apply entity edits").click()
  expect(f.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","STALE")
  after_soil=model();assert next(x for x in after_soil["foundations"] if x["id"]=="F_ISO_2_0")["q_allow_kpa"]==190
  assert {x["id"]:x for x in before["foundations"] if x["id"]!="F_ISO_2_0"}=={x["id"]:x for x in after_soil["foundations"] if x["id"]!="F_ISO_2_0"}
  # Explicit geometry only: bottom/top nominal spacing and 4 starter centres; no bars inferred before draft.
  rebar=q("foundation-rebar")
  for label,value in [("X bar",16),("X spacing",150),("Z bar",16),("Z spacing",150),("Top X bar",12),("Top X spacing",180),("Top Z bar",12),("Top Z spacing",180),("Bar count (4/8/12)",4),("Bar diameter",16),("Cover",40),("Link diameter",8)]:
   rebar.get_by_label("F_ISO_2_0 "+label,exact=True).fill(str(value))
  expect(f.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","DRAFT_UNEVALUATED")
  expect(f.locator("[data-starter-centre]")).to_have_count(4);assert model()==after_soil
  centres=f.locator("[data-starter-centre]").evaluate_all("nodes=>nodes.map(x=>[Number(x.dataset.starterXMm),Number(x.dataset.starterZMm)])")
  pedestal=next(x for x in after_soil["foundations"] if x["id"]=="F_ISO_2_0")["pedestal_m"]
  expected_starter=next(x for x in ref["starter_geometry"] if x["pedestal_m"]==pedestal and x["spec"]["count"]==4)
  assert centres==expected_starter["bar_centres_mm"],centres
  f.locator('[data-site-diagram="Foundation XZ plan"]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"02-isolated-draft-starter-layout.png"))
  rebar.get_by_role("button",name="Apply reinforcement").click();expect(f.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","STALE")
  changed=model();g=next(x for x in changed["foundations"] if x["id"]=="F_ISO_2_0")
  assert g["rebar_layout"]["starter_layout"]=={"count":4,"diameter_mm":16,"cover_mm":40,"link_mm":8}
  assert g["rebar_layout"]["top_bar_x_mm"]==12 and g["q_allow_kpa"]==190
  assert changed["members"]==before["members"] and changed["supports"]==before["supports"] and changed["interface_loads"]==before["interface_loads"]
  q("undo").click();assert model()==after_soil;q("redo").click();assert model()==changed
  save("T1-reviewed-foundation-model.json");q("file").set_input_files(a.evidence/"T1-reviewed-foundation-model.json");expect(q("status")).to_contain_text("Draft model loaded");assert model()==changed
  r2=solve("T1-reviewed-foundation-analysis.json");assert all(x["status"]=="PASS" for x in r2["equilibrium_by_combo"].values());assert r2["reactions"]==r["reactions"]
  select("foundations","F_ISO_2_0");expect(f.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","CURRENT_RESULT")
  c2=r2["component_design"]["foundations"]["F_ISO_2_0"]["cases"]["S1"];equal_val(f,"SLS allowable bearing UR",c2["soil_contact"]["q_max"]/190)
  assert close(c2["soil_contact"]["q_max"],original["soil_contact"]["q_max"])
  receipt["foundation"]={"combined_qmax":c["soil_contact"]["q_max"],"combined_sls_ur":c["bearing_ur_sls"],"isolated_qmax":original["soil_contact"]["q_max"],"new_sls_ur":c2["bearing_ur_sls"],"starter_centres":centres,"draft_no_mutation":True,"unchanged_frame_reactions":True,"undo_redo_reopen":True,"equilibrium":len(r2["equilibrium_by_combo"]),"component_status":r2["component_design"]["foundations"]["F_ISO_2_0"]["status"]}
  # Actual partial/no-equilibrium cases from existing native kernel, changed public T2 width only.
  t2=load("T2_Mixed_Sleeper_Corridor_EC3.json")
  for width in (1.,.5):
   draft=json.loads(json.dumps(t2));next(x for x in draft["foundations"] if x["id"]=="F_GL")["B_m"]=width
   path=a.evidence/f"T2-B{width}-input.json";path.write_text(json.dumps(draft));q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
   res=solve(f"T2-B{width}-analysis.json");select("foundations","F_GL")
   case=res["component_design"]["foundations"]["F_GL"]["cases"]["S1"];contact=case["soil_contact"]
   expect(f.get_by_label("Named foundation combination")).to_have_value("S1")
   if width==1.:
    assert 0<contact["area_pct"]<100;expect(f.locator("[data-contact-polygon]")).to_have_count(1);equal_val(f,"Active area (%)",contact["area_pct"]);equal_val(f,"Peak pressure (kPa)",contact["q_max"]);receipt["partial"]={"actual_q_max":contact["q_max"],"actual_area_pct":contact["area_pct"]}
   else:
    assert contact["status"]=="NO_EQUILIBRIUM" and contact["q_max"]==9999;expect(f.locator("[data-contact-polygon]")).to_have_count(0);assert val(f,"Peak pressure (kPa)")=="Not reported";expect(f).not_to_contain_text("9999");receipt["no_equilibrium_sentinel_hidden"]=True
   f.locator('[data-site-diagram="Foundation XZ plan"]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/f"03-contact-width-{width}.png"))
  # actual T2 independent sleeper domains and local restraints
  t2=load("T2_Mixed_Sleeper_Corridor_EC3.json");r3=solve("T2-original-analysis.json");select("sleepers","SL_WINK")
  sl=q("sleeper-detail");expect(sl).to_be_visible();expect(sl.locator("[data-site-status]")).to_have_attribute("data-site-status","NOT_EVALUATED")
  expect(sl.locator("[data-sleeper-ground]")).to_have_count(1);expect(sl.locator("[data-sleeper-pedestal]")).to_have_count(0);expect(sl.locator("[data-boundary-axis]")).to_have_count(0)
  w=r3["component_design"]["sleepers"]["SL_WINK"]["cases"]["S1"];equal_val(sl,"Winkler max pressure (kPa)",w["max_pressure_kpa"]);equal_val(sl,"Peak displacement (mm)",w["max_displacement_m"]*1000);assert val(sl,"P1 vertical reaction (kN)")=="Not reported"
  sl.get_by_label("Named sleeper combination").select_option("U1");assert val(sl,"SLS allowable bearing UR")=="Not reported"
  sl.locator('[data-site-diagram="Sleeper longitudinal elevation"]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"04-winkler-actual-pressure.png"))
  q("sleeper-selector").get_by_label("Selected sleeper").select_option("SL_PED_RC")
  expect(sl.locator("[data-sleeper-pedestal]")).to_have_count(2);expect(sl.locator('[data-boundary-state="?"]')).to_have_count(6)
  pcase=r3["component_design"]["sleepers"]["SL_PED_RC"]["cases"]["S1"];equal_val(sl,"P1 vertical reaction (kN)",pcase["left_reaction_kn"]);equal_val(sl,"P2 vertical reaction (kN)",pcase["right_reaction_kn"]);assert val(sl,"Winkler max pressure (kPa)")=="Not reported"
  restr=q("sleeper-restraints")
  for axis,value in [("axial","left"),("transverse","both"),("torsion","none")]:restr.get_by_label("SL_PED_RC "+axis,exact=True).select_option(value)
  expect(sl.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","DRAFT_UNEVALUATED")
  expect(sl.locator('[data-boundary-end="left"][data-boundary-axis="axial"]')).to_have_attribute("data-boundary-state","FIX")
  expect(sl.locator('[data-boundary-end="right"][data-boundary-axis="axial"]')).to_have_attribute("data-boundary-state","NONE")
  expect(sl.locator('[data-boundary-axis="transverse"][data-boundary-state="PIN"]')).to_have_count(2)
  expect(sl.locator('[data-boundary-axis="torsion"][data-boundary-state="NONE"]')).to_have_count(2)
  assert model()==t2
  sl.locator('[data-site-diagram="Sleeper longitudinal elevation"]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"05-pedestal-RC-draft-boundary.png"))
  restr.get_by_role("button",name="Apply restraints").click();expect(sl.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","STALE")
  restraint_model=model();assert next(x for x in restraint_model["sleepers"] if x["id"]=="SL_PED_RC")["pedestal_restraints"]=={"axial":"left","transverse":"both","torsion":"none"}
  rc=q("sleeper-rebar")
  for label,value in [("bottom Bar diameter (mm)",16),("bottom Count",3),("bottom Face cover (mm)",40),("side_positive Bar diameter (mm)",12),("side_positive Count",0)]:
   rc.get_by_label("SL_PED_RC "+label,exact=True).fill(str(value))
  expect(sl.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","DRAFT_UNEVALUATED");assert model()==restraint_model
  rc.get_by_role("button",name="Apply RC face reinforcement").click();expect(sl.locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","STALE")
  reviewed=model();s=next(x for x in reviewed["sleepers"] if x["id"]=="SL_PED_RC");assert s["rebar_layout"]["faces"]=={"bottom":{"bar_mm":16,"count":3,"cover_mm":40},"side_positive":{"bar_mm":12,"count":0}}
  q("undo").click();assert model()==restraint_model;q("redo").click();assert model()==reviewed
  save("T2-reviewed-sleeper-model.json");q("file").set_input_files(a.evidence/"T2-reviewed-sleeper-model.json");expect(q("status")).to_contain_text("Draft model loaded");assert model()==reviewed
  r4=solve("T2-reviewed-sleeper-analysis.json");assert r4["reactions"]==r3["reactions"];assert all(x["status"]=="PASS" for x in r4["equilibrium_by_combo"].values())
  select("sleepers","SL_PED_STL");expect(sl.locator("[data-site-status]")).to_have_attribute("data-site-status","NOT_EVALUATED")
  expect(q("sleeper-rebar")).to_be_empty();steel=r4["component_design"]["sleepers"]["SL_PED_STL"]["cases"]["S1"];equal_val(sl,"P1 vertical reaction (kN)",steel["left_reaction_kn"]);equal_val(sl,"P2 vertical reaction (kN)",steel["right_reaction_kn"]);assert val(sl,"Winkler max pressure (kPa)")=="Not reported"
  expect(sl.locator('[data-boundary-state="?"]')).to_have_count(6)
  sl.locator('[data-site-diagram="Sleeper longitudinal elevation"]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"06-steel-sleeper-incomplete-coverage.png"))
  receipt["sleepers"]={"winkler_S1_pressure":w["max_pressure_kpa"],"winkler_S1_mm":w["max_displacement_m"]*1000,"RC_S1_reactions":[pcase["left_reaction_kn"],pcase["right_reaction_kn"]],"steel_S1_reactions":[steel["left_reaction_kn"],steel["right_reaction_kn"]],"RC_explicit_restraints":s["pedestal_restraints"],"RC_faces":s["rebar_layout"]["faces"],"steel_not_evaluated":True,"stale_draft":True,"equilibrium":len(r4["equilibrium_by_combo"]),"frame_reactions_unchanged":True,"undo_redo_reopen":True}
  # Real converted wall and overhead orientation, no fictitious footing.
  cases=[]
  for typ,expected in [("Cantilever","wall_bracket"),("Inverted Goalpost","overhead_hanger")]:
   page.get_by_role("button",name="Single Support",exact=True).click();page.locator('select[name="support_type"]').select_option(typ)
   page.get_by_role("button",name="3D Workbench",exact=True).click();q("convert").click();expect(q("status")).to_contain_text("Draft model loaded",timeout=180000)
   mm=model();sp=next(x for x in mm["supports"] if x["orientation"]==expected);assert not mm["foundations"]
   select("supports",sp["id"]);page.locator('[data-ux-stage="connections"]').click();nav("foundation-rebar-box")
   expect(f).to_contain_text(expected);expect(f).to_contain_text("no unique explicitly linked floor foundation");expect(f.locator("[data-contact-polygon]")).to_have_count(0);cases.append({"type":typ,"support":sp["id"],"orientation":expected,"no_floor_foundation":True})
  receipt["nonfloor"]=cases
  assert not errors,errors;receipt["page_errors"]=errors
  (a.evidence/"site-detail-receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2),flush=True);b.close()
finally:server.shutdown()
