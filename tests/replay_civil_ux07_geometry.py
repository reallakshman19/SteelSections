"""Actual desktop array/assembly/quick shape previews, custody, exact apply, undo and roundtrip."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[];receipt={}
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
  page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept())
  page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
  page.get_by_role("button",name="3D Workbench",exact=True).click()
  q=lambda key:page.locator(f'[data-wb="{key}"]')
  nav=lambda key:page.locator(f'[data-hud="{key}"]').click()
  model=lambda:json.loads(q("json").input_value())
  ghost=page.locator('[data-layer="geometry-preview"]').first
  def load(name):
   q("file").set_input_files(a.site/"data/examples"/name);expect(q("status")).to_contain_text("Draft model loaded");return model()
  def save(name):
   with page.expect_download() as d:q("save").click()
   d.value.save_as(a.evidence/name)
  def solve(name):
   q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
   with page.expect_download() as d:q("download-result").click()
   d.value.save_as(a.evidence/name);return json.loads((a.evidence/name).read_text())["result"]
  def ghost_ids():return ghost.locator("[data-ghost-member]").evaluate_all("nodes=>nodes.map(x=>x.dataset.ghostMember)")
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  before=load("T1_2Tier_Rack_BS5950.json");page.locator('[data-ux-stage="model"]').click();nav("arrays-box")
  q("arr-id").fill("RACK1");q("arr-load-settings").click()
  expect(q("arr-stations")).to_have_value("0, 4.5, 10, 14")
  q("arr-stations").fill("0,4.5,14");q("arr-preview").click()
  review=q("arr-review");expect(review).to_be_visible()
  for id in ("PL_RACK1_S3__BEAM_T1","PL_RACK1_S3__BEAM_T2","F_ISO_2_0","F_ISO_2_1"):
   expect(review.locator("[data-array-block]").filter(has_text=id)).to_have_count(1)
  expect(q("arr-apply-preview")).to_be_disabled();assert model()==before
  expect(ghost).to_have_attribute("visibility","visible")
  assert len(ghost.locator('[data-ghost-change="removed"]').all())==14
  page.screenshot(path=str(a.evidence/"01-removed-loaded-station-blocked.png"))
  q("arr-build").click();expect(q("status")).to_contain_text("BLOCKED");assert model()==before
  # Add viable exact station and inspect actual cross-section, retained detached station and ghost.
  q("arr-stations").fill("0,4.5,10,14,18");expect(q("arr-apply-preview")).to_be_hidden()
  q("arr-preview").click();expect(q("arr-apply-preview")).to_be_enabled()
  expect(review).to_contain_text("5 stations · 10 new")
  expect(review).to_contain_text("RACK1_S1 · 0, 0, 0 m · DETACHED")
  review.get_by_label("Preview exact array station").select_option(label="RACK1_S5 · 18 m · linked")
  cross=review.locator('[data-geometry-diagram="Selected station cross-section"]')
  assert cross.locator("[data-preview-member]").count()==6
  expect(review).to_contain_text("bay 4 m")
  expect(ghost.locator('[data-ghost-change="added"]')).to_have_count(10)
  added=ghost_ids();assert len(set(added))==10
  # Exact source note, canonical graph remains unchanged until Apply.
  expect(review).to_contain_text("Post section:");expect(review).to_contain_text("Catalogue:")
  assert model()==before
  review.locator('[data-geometry-diagram="Longitudinal exact station and ties"]').scroll_into_view_if_needed()
  page.screenshot(path=str(a.evidence/"02-array-exact-safe-preview.png"))
  q("arr-apply-preview").click();expect(q("status")).to_contain_text("Built Section Array RACK1")
  extended=model();assert len(extended["members"])==46 and len(extended["joint_ports"])==30 and len(extended["supports"])==10
  assert extended["interface_loads"]==before["interface_loads"];assert extended["foundations"]==before["foundations"]
  assert set(added)==set(x["id"] for x in extended["members"])-set(x["id"] for x in before["members"])
  assert next(x for x in extended["array_instances"] if x["id"]=="RACK1_S1")["detached"]
  expect(ghost).to_have_attribute("visibility","hidden");q("undo").click();assert model()==before
  q("redo").click();assert model()==extended
  save("array-reviewed-model.json");q("file").set_input_files(a.evidence/"array-reviewed-model.json");expect(q("status")).to_contain_text("Draft model loaded");assert model()==extended
  result=solve("array-reviewed-analysis.json");assert len(result["equilibrium_by_combo"])==4 and all(x["status"]=="PASS" for x in result["equilibrium_by_combo"].values())
  receipt["array"]={"blocked_loads":["PL_RACK1_S3__BEAM_T1","PL_RACK1_S3__BEAM_T2"],"blocked_foundations":["F_ISO_2_0","F_ISO_2_1"],"added_ids":added,"members":len(extended["members"]),"ports":len(extended["joint_ports"]),"supports":len(extended["supports"]),"all_original_loads_and_foundations_preserved":True,"detached_preserved":True,"undo_redo_reopen":True,"equilibrium":len(result["equilibrium_by_combo"]),"overall":result["analysis_status"]}
  # Explicit coincident independent array: no implicit join and direct Build cannot bypass review.
  page.locator('[data-ux-stage="model"]').click();nav("arrays-box");q("arr-id").fill("RACK2")
  q("arr-stations").fill("0,4.5");q("arr-build").click()
  expect(review).to_contain_text("COINCIDENT_INDEPENDENT_PORTS");expect(q("arr-apply-preview")).to_be_enabled();assert model()==extended
  q("arr-apply-preview").click();overlap=model()
  p1=next(x for x in overlap["joint_ports"] if x["id"]=="RACK1_S1__L0")
  p2=next(x for x in overlap["joint_ports"] if x["id"]=="RACK2_S1__L0")
  assert p1["xyz_m"]==p2["xyz_m"] and p1["id"]!=p2["id"]
  assert any(m["ni_port"]==p2["id"] or m["nj_port"]==p2["id"] for m in overlap["members"])
  q("undo").click();assert model()==extended
  receipt["array"]["explicit_coincident_independent_ids"]=[p1["id"],p2["id"]]
  # Explicit independent T2 gantry assembly, two repeats, signed load vectors and spans exact.
  t2=load("T2_Mixed_Sleeper_Corridor_EC3.json");page.locator('[data-ux-stage="model"]').click();nav("assembly-library-box");lib=q("assembly-library")
  lib.get_by_label("Name",exact=True).fill("S07 independent actual gantry")
  lib.get_by_label("Member IDs (comma separated)",exact=True).fill(",".join(x["id"] for x in t2["members"]))
  lib.get_by_label("Include internal loads",exact=True).check()
  lib.get_by_role("button",name="Save selected assembly",exact=True).click()
  lib.get_by_label("Anchor XYZ (m)",exact=True).fill("30,0,0");lib.get_by_label("Copies",exact=True).fill("2");lib.get_by_label("Repeat step XYZ (m)",exact=True).fill("0,0,6");lib.get_by_label("Place saved supports",exact=True).uncheck()
  lib.get_by_role("button",name="Preview saved assembly",exact=True).click()
  expect(lib).to_contain_text("6 independent members");expect(ghost.locator("[data-ghost-member]")).to_have_count(6)
  ghost_members=ghost_ids();assert model()==t2
  # Changing input invalidates the prior proposal.
  lib.get_by_label("Copies",exact=True).fill("1");expect(ghost).to_have_attribute("visibility","hidden")
  lib.get_by_label("Copies",exact=True).fill("2");lib.get_by_role("button",name="Preview saved assembly",exact=True).click()
  expect(ghost.locator("[data-ghost-member]")).to_have_count(6)
  lib.locator('[data-geometry-diagram="Assembly plan XZ"]').scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"03-independent-assembly-repeat-preview.png"))
  lib.get_by_role("button",name="Apply reviewed assembly preview").click();expect(q("status")).to_contain_text("Placed 6 members")
  copied=model();assert len(copied["members"])==9 and len(copied["interface_loads"])==len(t2["interface_loads"])+2
  assert set(ghost_members)==set(x["id"] for x in copied["members"])-set(x["id"] for x in t2["members"])
  orig=next(x for x in t2["interface_loads"] if x["id"]=="L_GANTRY")
  loads=[x for x in copied["interface_loads"] if x["id"] not in {l["id"] for l in t2["interface_loads"]}]
  assert all(x["actions_by_case"]==orig["actions_by_case"] and x["eccentricity_xyz_m"]==orig["eccentricity_xyz_m"] for x in loads)
  mids={x["id"]:x for x in copied["members"]};assert all(x["target_id"] in mids for x in loads)
  assert len({mids[x["target_id"]]["physical_span_id"] for x in loads})==2
  assert copied["supports"]==t2["supports"] and copied["foundations"]==t2["foundations"]
  q("undo").click();assert model()==t2;q("redo").click();assert model()==copied
  save("assembly-reviewed-model.json");q("file").set_input_files(a.evidence/"assembly-reviewed-model.json");expect(q("status")).to_contain_text("Draft model loaded");assert model()==copied
  receipt["assembly"]={"members_added":ghost_members,"loads":loads,"distinct_spans":True,"source_load_actions_preserved":True,"original_supports_and_foundations_unchanged":True,"undo_redo_reopen":True,"intentionally_independent_geometry_without_copied_restraints":True}
  # Quick shape first: real R02 source plus optional signed FY; preview never inserts ports.
  q("new-model").click();blank=model();assert not blank["members"];q("draw-section").select_option("UB 203x133x25")
  q("generic-shapes").get_by_label("Repository quick shape").select_option("TWO_HOST_SPAN");f=q("generic-shape-editor")
  f.get_by_label("Length L (mm)",exact=True).fill("1800")
  f.get_by_label("Host idealization",exact=True).select_option("fixed")
  row=f.locator(".wb-quick-shape-load-row").first
  row.get_by_label("Station from i (mm)",exact=True).fill("100");row.get_by_label("FY (kN)",exact=True).fill("-2")
  f.get_by_role("button",name="Preview exact quick shape",exact=True).click()
  expect(f.locator('[data-geometry-stage="quick-shape"]')).to_contain_text("locked_catalogue")
  expect(ghost.locator("[data-ghost-member]")).to_have_count(1)
  expect(ghost.locator("[data-ghost-point]")).to_have_count(5) # two ports, two fixed hosts, one actual load
  quick_id=ghost_ids()[0];assert model()==blank
  f.locator('[data-geometry-diagram="Exact quick shape geometry"]').scroll_into_view_if_needed()
  page.screenshot(path=str(a.evidence/"04-quick-shape-source-preview.png"))
  f.get_by_role("button",name="Create editable support",exact=True).click();expect(q("status")).to_contain_text("Created 1 connected members")
  shape=model();assert len(shape["members"])==1 and shape["members"][0]["id"]==quick_id
  assert len(shape["supports"])==2 and len(shape["interface_loads"])==1
  l=shape["interface_loads"][0];assert l["target_id"]==quick_id and l["actions_by_case"]=={"D":{"FY":-2}}
  assert shape["members"][0]["provenance"]["section_identity"]["identity"]=="locked_catalogue"
  r=solve("quick-shape-analysis.json");assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
  receipt["quick_shape"]={"member":quick_id,"load":l,"source":shape["members"][0]["provenance"]["section_identity"],"preview_model_unchanged":True,"equilibrium":len(r["equilibrium_by_combo"])}
  assert not errors,errors;receipt["page_errors"]=errors
  (a.evidence/"geometry-preview-receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2),flush=True);b.close()
finally:server.shutdown()
