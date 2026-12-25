"""Matched desktop journeys on exact audited main and candidate builds.

Counts are scripted semantic operations, not human time or literal mouse clicks.
All actual UI locator interactions logged; harness-only exports separated.
External baseline source preparation is explicitly recorded as automated stages.
"""
import argparse, csv, functools, gzip, hashlib, http.server, io, json, math, os, re, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from matched_audit_receipts import validate_and_remove_audit_receipts

p=argparse.ArgumentParser()
p.add_argument("--baseline",type=Path,required=True);p.add_argument("--site",type=Path,required=True)
p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
fixture=Path(__file__).resolve().parent/"fixtures"
raw=gzip.decompress((fixture/"pipe-reactions/source-current.json.gz").read_bytes())
source=json.loads(raw); source_path=a.evidence/"original-pipe-receipt.json";source_path.write_bytes(raw)
fp=source["identity"]["inputFingerprint"];axes=["FX","FY","FZ","MX","MY","MZ"]
cases=["SUS","OPE1","HYD"]
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
def host(site):
 s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=site.resolve()))
 threading.Thread(target=s.serve_forever,daemon=True).start();return s
def close(x,y):return math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-8)
def compare(x,y,path="$",diffs=None):
 if diffs is None:diffs=[]
 if isinstance(x,(int,float)) and not isinstance(x,bool) and isinstance(y,(int,float)) and not isinstance(y,bool):
  assert close(x,y),(path,x,y)
  if x!=y:diffs.append((path,x,y,abs(x-y)))
 elif isinstance(x,dict):
  assert x.keys()==y.keys(),(path,x.keys()-y.keys(),y.keys()-x.keys())
  for k in x:compare(x[k],y[k],path+"."+k,diffs)
 elif isinstance(x,list):
  assert len(x)==len(y),(path,len(x),len(y))
  for i,(u,v) in enumerate(zip(x,y)):compare(u,v,path+f"[{i}]",diffs)
 else:assert x==y,(path,x,y)
 return diffs
def physical(m):
 # Exclude custody-only edit revision and original source receipt, never
 # exclude engineering geometry, grade, loads, design options or factors.
 m=json.loads(json.dumps(m));m.pop("revision",None)
 m.get("metadata",{}).pop("pipe_reaction_imports",None)
 # Explicit provenance-only E selection is independently bound to the result.
 m.get("metadata",{}).pop("elastic_modulus_basis",None)
 return m
def result_body(payload, additive_receipts=None, model=None, audit_receipt=None):
 r=json.loads(json.dumps(payload["result"]))
 r.pop("phase_timings_ms",None)
 # The exact historical baseline predates the additive UR03 view receipt.
 # Validate every new field against the actual case roster and governing
 # source BEFORE removing this one named additive field from comparison.
 if additive_receipts is not None:
  receipt=r.pop("engineering_status",None)
  assert receipt and receipt["schema"]=="steel-sections/engineering-status/v1"
  # The old absolute boolean is not a proof of physical-span coverage.
  # Independently validate every source span and preserve an observed FAIL
  # even when a different span remains held. No numerical tolerance changes.
  d=receipt["deflection"];span=r["physical_span_serviceability"]
  expected_absolute="FAIL" if r["max_defl_mm"]>r["defl_limit_mm"] else "PASS"
  expected_deflection="FAIL" if expected_absolute=="FAIL" or span["status"]=="FAIL" else "REVIEW" if span["status"]=="REVIEW" else "PASS"
  spans_complete=bool(span["spans"]) and all(s["status"] in ("PASS","FAIL") and bool(s["cases"]) and all(c["coverage"]=="CONTINUOUS" and c["status"] in ("PASS","FAIL") for c in s["cases"].values()) for s in span["spans"])
  expected_coverage=not bool(r["deflection_peak"].get("coverage")) and spans_complete
  assert d["status"]==expected_deflection and d["coverage_complete"]==expected_coverage and r["defl_ok"]=={"PASS":True,"FAIL":False}.get(expected_deflection),(d,expected_deflection,expected_coverage)
  assert d["max_mm"]==r["max_defl_mm"] and d["limit_mm"]==r["defl_limit_mm"]
  # Physical-span limits, statuses and relative values are checked against
  # the original model and SLS roster by validate_and_remove_audit_receipts.
  # Only then compare every existing baseline field without modification.
  eq=r["equilibrium_by_combo"];summary=receipt["equilibrium"]
  assert set(summary["by_combo"])==set(eq)
  assert summary["coverage_complete"] and summary["combination_count"]==len(eq)
  assert all(summary["by_combo"][k]["status"]==v["status"] for k,v in eq.items())
  assert summary["status"]==("FAIL" if any(v["status"]=="FAIL" for v in eq.values()) else "PASS")
  expected=set(r.get("combination_factors",{}).get("ULS",{}))
  for mid,member in r.get("steel_design",{}).get("members",{}).items():
   added=member.pop("case_checks",None)
   if added is None:continue
   assert set(added)==expected,(mid,set(added),expected)
   for name,check in added.items():
    assert check["Gov. Combo"]==name and check["Status"] in ("PASS","REVIEW","FAIL"),(mid,name,check)
    for k,v in check.items():
     if k.endswith(" UR") or k=="Gov. UR":assert v is None or isinstance(v,(int,float)) and math.isfinite(v) and v>=0,(mid,name,k,v)
   g=added[member["Gov. Combo"]]
   assert g["Gov. UR"]==member["Gov. UR"],(mid,g,member["Gov. UR"])
   assert (g["Status"]=="FAIL")== (member["Status"]=="FAIL"),(mid,g["Status"],member["Status"])
   additive_receipts[mid]=len(added)
  audit_receipt.update(validate_and_remove_audit_receipts(r,model))
 return r
def source_preparation(member):
 """Independent source parser, no calling candidate adapter to synthesize baseline input."""
 assert source["status"]=="DONE" and source["identity"]["kind"]=="solve"
 assert source["identity"]["mode"]=="ISO_CASES" and source["units"]["force"]=="N" and source["units"]["moment"]=="N·mm"
 logs=[];records=[];eligible=[];held=[]
 def prep(label,fn):
  t=time.perf_counter();v=fn();logs.append({"stage":label,"automation_elapsed_ms":round((time.perf_counter()-t)*1000,3),"human_time_not_measured":True});return v
 def audit():
  for name,c in source["cases"].items():
   for node in set(c["nodeReactions"])|set(c.get("nodeDisplacements",{})):
    v=c["nodeReactions"].get(node)
    ok=name in {"SUS","SUS2","OPE1","OPE2","HYD"} and c["status"]=="CALCULATED" and c["ok"] is True and c["solverId"]=="piping-load-cases" and c["caseId"]==name and not c.get("from") and not c.get("to") and isinstance(v,list) and len(v)==6 and all(isinstance(n,(float,int)) and math.isfinite(n) for n in v)
    (eligible if ok else held).append([node,name])
  assert sorted(eligible)==sorted([["N1",c] for c in cases]) and len(held)==13
 prep("Inspect freshness, units, case type, exact node and six concurrent components; retain 13 held rows",audit)
 def convert():
  for name in cases:
   x,y,z,mx,my,mz=source["cases"][name]["nodeReactions"]["N1"]
   raw=[x,y,z,mx,my,mz];v=[-x/1000,-z/1000,y/1000,-mx/1e6,-mz/1e6,my/1e6]
   records.append({"case":name,"raw_support_on_pipe":raw,"load_on_steel":v})
 prep("Rotate source +X/+Z/−Y into steel axes; reverse support-on-pipe and convert N/Nmm once for three vectors",convert)
 def map_target():
  g=next(n for n in source["raw"]["readiness"]["geometry"]["nodes"] if n["id"]=="N1")
  tag=g["meta"]["isoSupport"]["tag"];assert tag=="ANCHOR"
  return [member,"PCD-"+fp+"-N1","Pipe reaction N1 · "+tag,"j","500.125","anchor","interface","100","200","300"]
 prefix=prep("Map exact N1 interface and j-end station; retain untransported raw moments at noncoincident interface",map_target)
 def format_register():
  s=io.StringIO();w=csv.writer(s,delimiter="\t",lineterminator="\n")
  w.writerow(["member_id","load_id","load_name","from_end","station_mm","interface_kind","action_reference","ecc_x_mm","ecc_y_mm","ecc_z_mm","case",*axes])
  for r in records:w.writerow([*prefix,"PCD_"+fp+"_"+r["case"],*r["load_on_steel"]])
  return s.getvalue()
 tsv=prep("Encode three explicit reviewed rows in legacy bulk TSV; no hidden load combination factors",format_register)
 return tsv,{"source_sha256":hashlib.sha256(raw).hexdigest(),"eligible":sorted(eligible),"held":sorted(held),"rows":records,"stages":logs}

class Run:
 def __init__(self,page,site,server,variant):
  self.p=page;self.site=site.resolve();self.variant=variant;self.candidate=variant=="candidate";self.root=a.evidence/variant;self.root.mkdir()
  self.receipts={};self.errors=[];page.on("pageerror",lambda e:self.errors.append(str(e)))
  def dialog(d):
   # All scratch fixture models exported before this explicit user action.
   assert d.type=="confirm" and d.message.startswith("Start a blank model?"),d.message
   d.accept();self.trace.append({"kind":"confirm","description":"Confirm new blank fixture; prior model already exported","category":"workflow","automation_elapsed_ms":0})
  page.on("dialog",dialog)
  t=time.perf_counter()
  page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
  page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
  self.cold_ready_ms=round((time.perf_counter()-t)*1000,3)
 def q(self,k):return self.p.locator(f'[data-wb="{k}"]')
 def model(self):return json.loads(self.q("json").input_value())
 def begin(self,name):
  self.name=name;self.trace=[];self.prep=[];self.waits=[];self.info={};self.snapshot=None
  print(self.variant,name,"START",flush=True)
 def op(self,kind,label,fn,category="workflow"):
  start=time.perf_counter();fn();self.trace.append({"kind":kind,"description":label,"category":category,"automation_elapsed_ms":round((time.perf_counter()-start)*1000,3)})
 def click(self,l,label,category="workflow"):self.op("click",label,l.click,category)
 def choose(self,l,v,label,category="workflow"):self.op("select",label,lambda:l.select_option(v),category)
 def fill(self,l,v,label,category="workflow"): self.op("fill",label,lambda:l.fill(str(v)),category)
 def check(self,l,label):self.op("check",label,l.check)
 def upload(self,l,path,label):self.op("file chooser",label,lambda:l.set_input_files(path))
 def nav(self,k):
  # The same explicit inspector control exists in both builds. Playwright
  # scrollIntoView is automatic layout handling, not a clicked navigation.
  b=self.p.locator(f'[data-hud="{k}"]')
  if not b.is_visible() and self.candidate:
   self.click(self.p.get_by_role("button",name="All panels",exact=False),"Show all inspector panels")
  self.click(b,"Open "+k)
 def workbench(self):
  b=self.p.get_by_role("button",name="3D Workbench",exact=True)
  if not self.q("canvas").is_visible():self.click(b,"Open 3D Workbench")
 def select(self,kind,id):
  if not self.q("entity-kind").is_visible():self.click(self.p.get_by_text("Find entity by ID",exact=True),"Open collapsed entity finder")
  self.choose(self.q("entity-kind"),kind,"Entity category "+kind)
  self.fill(self.q("entity-id"),id,"Exact entity ID "+id)
  self.click(self.q("find-entity"),"Select exact entity")
 def load(self,path):
  self.workbench();self.upload(self.q("file"),path,"Open public exact model "+Path(path).name)
  expect(self.q("status")).to_contain_text("Draft model loaded",timeout=60000)
 def download(self,button,name,category="evidence"):
  with self.p.expect_download() as d:self.click(button,"Download "+name,category)
  path=self.root/(self.name+"-"+name);d.value.save_as(path);return path
 def solve(self,analysis_category="evidence"):
  self.click(self.q("solve"),"Solve workbench")
  t=time.perf_counter();expect(self.q("status")).to_contain_text("Analysis returned",timeout=180000);self.waits.append(round((time.perf_counter()-t)*1000,3))
  self.snapshot=self.model()
  # Export model through real UI. A harness-only export is not workflow effort.
  mfile=self.download(self.q("save"),"model.json")
  assert json.loads(mfile.read_text())==self.snapshot
  result_file=self.download(self.q("download-result"),"analysis.json",analysis_category)
  ans=json.loads(result_file.read_text());r=ans["result"]
  assert r["equilibrium_by_combo"] and all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values()),(self.variant,self.name,r["equilibrium_by_combo"])
  self.info["equilibrium"]=len(r["equilibrium_by_combo"]);self.info["overall"]=r["analysis_status"];self.info["solver_input_sha256"]=ans["input_sha256"]
  return ans
 def finish(self,ans,screen=True):
  assert self.model()==self.snapshot,"Review changed canonical model"
  if screen:self.p.screenshot(path=str(self.root/(self.name+".png")))
  count=lambda cat:sum(x["category"]==cat for x in self.trace)
  receipt={"actions":count("workflow"),"harness_only_actions":count("evidence"),"external_preparation_stages":self.prep,"trace":self.trace,"solver_wait_ms":self.waits,"observed":self.info,"page_errors":list(self.errors)}
  self.receipts[self.name]=receipt
  (self.root/(self.name+"-trace.json")).write_text(json.dumps(receipt,indent=2))
  print(self.variant,self.name,"DONE",receipt["actions"],self.info,flush=True)
  return self.snapshot,ans
 def converted(self,kind):
  self.begin({"T-Post":"t-post","Cantilever":"wall-bracket","Inverted Goalpost":"overhead-bracket"}[kind])
  self.click(self.p.get_by_role("button",name="Single Support",exact=True),"Open Single Support")
  self.choose(self.p.locator('select[name="support_type"]'),kind,"Select "+kind)
  self.workbench();self.click(self.q("convert"),"Convert current template")
  expect(self.q("status")).to_contain_text("Draft model loaded",timeout=120000)
  m=self.model();expected={"T-Post":"floor_t_post","Cantilever":"wall_cantilever","Inverted Goalpost":"overhead_goalpost"}[kind]
  assert m["array_defs"][0]["template_id"]==expected
  if kind!="T-Post":assert not m["foundations"]
  else:assert m["foundations"]
  self.info["support_orientations"]=[s["orientation"] for s in m["supports"]]
  ans=self.solve()
  return self.finish(ans)
 def rack(self):
  self.begin("multi-pipe-rack")
  self.load(self.site/"data/examples/T1_2Tier_Rack_BS5950.json")
  # Same actual existing rack and actions. User wants maximum utilization
  # and the authoritative governing named combination, not a legacy plot.
  ans=self.solve("evidence" if self.candidate else "workflow")
  r=ans["result"];members=r["steel_design"]["members"]
  target=max(members,key=lambda k:members[k]["Gov. UR"])
  combo=members[target]["Gov. Combo"];ur=members[target]["Gov. UR"]
  self.nav("results-box");ex=self.q("results-explorer")
  if self.candidate:
   self.choose(ex.get_by_label("Review scope"),"Steel member","Filter steel members")
   self.choose(ex.get_by_label("Review order"),"ur","Sort by actual governing UR")
   first=ex.locator('[data-review-kind="members"]').first
   assert first.get_attribute("data-review-row")==target
   self.click(first.get_by_role("button"),"Inspect highest-UR steel member")
   assert ex.get_by_label("Member action combination").input_value()==combo
  else:
   # Source extraction needed to identify true maximum and its case; no
   # manual time estimate; browser actions still same input and result.
   self.prep.append({"stage":"Extract maximum reported Gov. UR and authoritative combo from actual downloaded analysis JSON","human_time_not_measured":True})
   self.fill(ex.get_by_label("Find exact member, support, or joint ID",exact=False),target,"Find exact maximum member from source")
   self.click(ex.get_by_role("button",name="Select ID"),"Select exact maximum member")
   if not ex.is_visible():self.nav("results-box")
   if ex.get_by_label("Member action combination").input_value()!=combo:self.choose(ex.get_by_label("Member action combination"),combo,"Select authoritative governing combination")
  expect(ex).to_contain_text(target)
  self.info.update({"maximum_member":target,"governing":combo,"UR":ur,"loads":len(self.snapshot["interface_loads"])})
  return self.finish(ans)
 def connection(self):
  self.begin("connection-group")
  self.load(fixture/"joint-s04-controlled.json");original=self.model()
  if self.candidate:
   glyph=self.q("canvas").locator('[data-entity-kind="joint_ports"][data-entity-id="B"]')
   if glyph.count() and glyph.is_visible():
    self.click(glyph,"Pick exact joint B on canvas")
   if self.q("entity-id").input_value()!="B" or self.q("entity-kind").input_value()!="joint_ports":self.select("joint_ports","B")
   if self.p.locator('[data-hud="joint-context-box"]').get_attribute("aria-pressed")!="true":self.nav("joint-context-box")
   ctx=self.q("joint-context")
   direct=ctx.get_by_role("button",name="Assess weld or bolt M1 j-end",exact=True)
   if direct.count():self.click(direct,"Open assessment directly at exact M1 j-end")
   else:
    self.click(ctx.get_by_role("button",name="Inspect M1 j-end",exact=True),"Inspect exact member end")
    self.click(ctx.get_by_role("button",name="Open weld / bolt assessment",exact=True),"Open its connection assessment")
   self.fill(self.q("joint-geometry-table").locator("tbody tr").first.locator("input").first,"-119.75","Edit exact weld row u1 in graphical editor")
   self.check(self.q("joint-template-confirm"),"Confirm actual effective geometry and datum")
  else:
   self.nav("joint-box")
   self.fill(self.q("joint-member"),"M1","Member ID M1")
   self.choose(self.q("joint-end"),"j","Member j-end")
   self.click(self.q("joint-load"),"Load connection")
   old=self.q("joint-geometry").input_value()
   assert old.startswith("-100,-50,")
   self.click(self.q("joint-geometry").locator("xpath=../..").locator("summary"),"Open advanced coordinate text") if not self.q("joint-geometry").is_visible() else None
   self.fill(self.q("joint-geometry"),old.replace("-100,-50,","-119.75,-50,",1),"Edit first coordinate in complete weld text")
  self.click(self.q("joint-apply"),"Apply / reconfirm connection")
  expect(self.q("status")).to_contain_text("Connection saved.")
  m=self.model();c=next(c for c in m["design_opts"]["joint_connection_checks"] if c["member_id"]=="M1")
  assert c["segments_uv_mm"][0][0]==-119.75 and all(m[k]==original[k] for k in ["members","joint_ports","interface_loads","supports"])
  ans=self.solve();r=ans["result"]
  check=next(c for c in r["component_design"]["joint_connections"]["checks"] if c["member_id"]=="M1")
  self.info.update({"source_end":"M1 / j","effective_lines":c["segments_uv_mm"],"component_status":check["status"]})
  return self.finish(ans)
 def foundation(self):
  self.begin("combined-foundation")
  self.load(self.site/"data/examples/T1_2Tier_Rack_BS5950.json")
  ans=self.solve("evidence" if self.candidate else "workflow")
  c=ans["result"]["component_design"]["foundations"]["F_COMB_0"]["cases"]["S1"]
  if self.candidate:
   self.nav("foundation-rebar-box")
   selector=self.q("foundation-selector").get_by_label("Selected foundation")
   if selector.input_value()!="F_COMB_0":self.choose(selector,"F_COMB_0","Select exact combined foundation")
   f=self.q("foundation-detail")
   expect(f).to_be_visible()
   if f.get_by_label("Named foundation combination").input_value()!="S1":self.choose(f.get_by_label("Named foundation combination"),"S1","Select named SLS S1")
   assert close(float(f.locator("tr").filter(has_text="Peak pressure (kPa)").locator("td").last.inner_text()),c["soil_contact"]["q_max"])
   expect(f.locator("[data-contact-polygon]")).to_have_count(1)
  else:
   self.nav("results-box")
   summary=self.q("coverage-summary").locator("xpath=..").locator("summary")
   if not self.q("coverage-summary").is_visible():self.click(summary,"Open full engineering coverage")
   expect(self.q("coverage-summary")).to_contain_text("F_COMB_0")
   self.prep.append({"stage":"Read exact F_COMB_0/S1 pressure and contact source fields from downloaded analysis JSON; no selected graphical panel in baseline","human_time_not_measured":True})
  self.info.update({"foundation":"F_COMB_0","case":"S1","q_max_kpa":c["soil_contact"]["q_max"],"bearing_ur":c["bearing_ur_sls"],"component_status":ans["result"]["component_design"]["foundations"]["F_COMB_0"]["status"]})
  return self.finish(ans)
 def sleepers(self):
  self.begin("rc-and-steel-sleepers")
  self.load(self.site/"data/examples/T2_Mixed_Sleeper_Corridor_EC3.json")
  ans=self.solve("evidence" if self.candidate else "workflow");r=ans["result"]
  if not self.candidate:
   self.nav("results-box")
   if not self.q("coverage-summary").is_visible():self.click(self.q("coverage-summary").locator("xpath=..").locator("summary"),"Open full engineering coverage")
  else:self.nav("sleeper-box")
  for id in ["SL_PED_RC","SL_PED_STL"]:
   c=r["component_design"]["sleepers"][id]["cases"]["S1"]
   if self.candidate:
    selector=self.q("sleeper-selector").get_by_label("Selected sleeper")
    if selector.input_value()!=id:self.choose(selector,id,"Select exact "+id)
    f=self.q("sleeper-detail")
    expect(f).to_be_visible()
    if f.get_by_label("Named sleeper combination").input_value()!="S1":self.choose(f.get_by_label("Named sleeper combination"),"S1","Select SLS S1")
    for label,key in [("P1 vertical reaction (kN)","left_reaction_kn"),("P2 vertical reaction (kN)","right_reaction_kn")]:
     assert close(float(f.locator("tr").filter(has_text=label).locator("td").last.inner_text()),c[key])
    expect(f.locator('[data-boundary-state="?"]')).to_have_count(6)
   else:
    expect(self.q("coverage-summary")).to_contain_text(id)
    self.prep.append({"stage":"Extract "+id+"/S1 exact vertical reactions from actual result JSON; no graphical local boundary editor/result review in baseline","human_time_not_measured":True})
   self.info[id]={"left_kn":c["left_reaction_kn"],"right_kn":c["right_reaction_kn"],"status":r["component_design"]["sleepers"][id]["status"]}
   self.p.screenshot(path=str(self.root/(self.name+"-"+id+".png")))
  return self.finish(ans,False)
 def point_load(self):
  self.begin("point-load-authoring")
  self.workbench();self.click(self.q("new-model"),"Create blank fixture")
  self.q("draw-section").locator('option[value="UB 203x133x25"]').wait_for(state="attached",timeout=60000)
  self.choose(self.q("draw-section"),"UB 203x133x25","Select locked UB 203x133x25")
  self.choose(self.q("generic-shapes").get_by_label("Repository quick shape"),"WALL_CANTILEVER","Choose wall cantilever")
  f=self.q("generic-shape-editor")
  self.fill(f.get_by_label("Length L (mm)",exact=True),"2000","Exact 2000 mm span")
  self.choose(f.get_by_label("Host idealization"),"fixed","Fixed host")
  self.click(f.get_by_role("button",name="Create editable support"),"Build editable support")
  original=self.model();assert len(original["members"])==1 and not original["interface_loads"]
  loads=self.q("member-loads")
  if self.candidate:
   self.choose(self.q("view"),"front","Front view for physical point pick")
   self.click(self.q("fit"),"Fit model")
   self.choose(self.q("tool"),"add-load","Choose graphical add load tool")
   markers=self.q("canvas").locator('[data-layer="author-dimensions"] rect')
   expect(markers).to_have_count(2)
   u,v=markers.nth(0).bounding_box(),markers.nth(1).bounding_box()
   x=(u["x"]+u["width"]/2+v["x"]+v["width"]/2)/2;y=(u["y"]+u["height"]/2+v["y"]+v["height"]/2)/2
   self.op("click","SVG pick along actual beam",lambda:self.p.mouse.click(x,y))
   expect(loads.get_by_text("Point load at selected station",exact=True)).to_be_visible()
  else:
   self.nav("member-loads-box")
   self.click(loads.get_by_role("button",name="Add member load",exact=True),"Add exact member load")
  self.fill(loads.get_by_label("Station (mm)",exact=True),"1250.125","Exact station from i (mm)")
  self.fill(loads.get_by_label("Load name",exact=True),"S10 signed point","Identical named load")
  self.choose(loads.get_by_label("Action reference",exact=False),"interface","Interface reference; transport once")
  values={"FX":10,"FY":-20,"FZ":30,"MX":-1,"MY":2,"MZ":0}
  if self.candidate and loads.get_by_label("Paste nine signed point load values").count():
   self.fill(loads.get_by_label("Paste nine signed point load values"),"100,200,300,10,-20,30,-1,2,0","Paste explicit signed offset/action tuple")
   self.click(loads.get_by_role("button",name="Populate reviewed load draft"),"Populate and review exact signed draft")
  else:
   for ax,v in zip("XYZ",[100,200,300]):self.fill(loads.get_by_label("Eccentricity "+ax+" (mm)",exact=True),v,"Exact offset "+ax)
   for k,v in values.items():
    label=k+(" (kN)" if k.startswith("F") else " (kN·m)")
    if not self.candidate:label="D "+label
    self.fill(loads.get_by_label(label,exact=True),v,"Signed "+k)
  assert self.model()==original
  self.click(loads.get_by_role("button",name="Apply member load",exact=True),"Apply actual point load")
  expect(self.q("status")).to_contain_text("Saved load")
  ld=self.model()["interface_loads"][0]
  assert ld["station_ratio"]==1250.125/2000 and ld["actions_by_case"]=={"D":values} and ld["eccentricity_xyz_m"]==[.1,.2,.3] and ld["action_reference"]=="interface"
  ans=self.solve()
  self.info.update({"station_mm_from_i":1250.125,"six_signed_actions":values,"offset_m":ld["eccentricity_xyz_m"],"graphical_pick":self.candidate})
  return self.finish(ans)
 def source_report(self):
  self.begin("source-to-report")
  self.workbench();self.click(self.q("new-model"),"Create blank model")
  self.q("draw-section").locator('option[value="UB 203x133x25"]').wait_for(state="attached",timeout=60000)
  self.choose(self.q("draw-section"),"UB 203x133x25","Select locked UB 203x133x25")
  self.choose(self.q("generic-shapes").get_by_label("Repository quick shape"),"WALL_CANTILEVER","Choose wall cantilever")
  f=self.q("generic-shape-editor")
  self.fill(f.get_by_label("Length L (mm)",exact=True),"2000","Exact 2000 mm span")
  self.choose(f.get_by_label("Host idealization"),"fixed","Fixed host")
  self.click(f.get_by_role("button",name="Create editable support"),"Build editable support")
  original=self.model();m=original["members"][0];assert len(original["members"])==1 and not original["interface_loads"]
  self.nav("bulk-load-box")
  if self.candidate:
   imp=self.q("pipe-reaction-import")
   self.click(imp.get_by_text("Import PipeComponentData support reactions",exact=True),"Open direct original reaction import")
   self.upload(imp.get_by_label("Original PipeComponentData result file",exact=True),source_path,"Choose exact original JSON")
   expect(imp).to_contain_text("3 eligible / 13 held")
   self.choose(imp.get_by_label("Source axes rotation"),"zup-x","Explicit proper axis rotation")
   self.click(imp.get_by_role("button",name="Select all listed absolute cases"),"Explicitly select all three listed absolute cases")
   assert all(imp.get_by_label("Import source case "+c,exact=True).is_checked() for c in cases)
   if imp.get_by_label("Source node",exact=True).input_value()!="N1":self.choose(imp.get_by_label("Source node",exact=True),"N1","Map exact source node")
   if imp.get_by_label("Target steel member",exact=True).input_value()!=m["id"]:self.click(imp.get_by_role("button",name="Use selected canvas member"),"Map to selected exact steel member")
   self.choose(imp.get_by_label("Measure station from",exact=True),"j","Station datum j")
   self.fill(imp.get_by_label("Station (mm)",exact=True),"500.125","Exact station")
   self.choose(imp.get_by_label("Physical interface type",exact=True),"anchor","Physical anchor")
   self.choose(imp.get_by_label("Reaction datum",exact=True),"interface","Raw force/moment at interface")
   if imp.get_by_label("Paste three signed offsets (mm)").count():
    self.fill(imp.get_by_label("Paste three signed offsets (mm)"),"100,200,300","Paste explicit signed XYZ offsets")
    self.click(imp.get_by_role("button",name="Populate reviewed offsets"),"Populate reviewed offset draft")
   else:
    for ax,v in zip("XYZ",[100,200,300]):self.fill(imp.get_by_label("Offset "+ax+" (mm)",exact=True),v,"Explicit offset "+ax)
   self.check(imp.get_by_label("Confirm engineering review of source basis"),"Confirm source basis")
   self.click(imp.get_by_role("button",name="Preview signed reactions"),"Review signed preview")
   expect(imp.get_by_role("status")).to_contain_text("Signed preview ready")
   assert self.model()==original
   if imp.get_by_role("button",name="Apply and review explicit combinations").count():
    self.click(imp.get_by_role("button",name="Apply and review explicit combinations"),"Apply complete reviewed source and open combinations")
    expect(self.q("status")).to_contain_text("explicit combination review opened")
   else:
    self.click(imp.get_by_role("button",name="Apply reviewed pipe reactions"),"Apply complete reviewed source")
    expect(imp.get_by_role("status")).to_contain_text("Imported 3 complete case vector")
  else:
   tsv,prep=source_preparation(m["id"]);self.prep=prep["stages"]
   (self.root/"source-preparation.json").write_text(json.dumps(prep,indent=2));(self.root/"reviewed-source-register.tsv").write_text(tsv)
   box=self.q("bulk-load-register");self.fill(box.get_by_label("Paste Excel TSV or CSV"),tsv,"Paste externally prepared reviewed TSV")
   self.click(box.get_by_role("button",name="Preview register"),"Preview three explicit rows")
   self.click(box.get_by_role("button",name="Select all valid rows"),"Select complete named load")
   self.click(box.get_by_role("button",name="Apply selected valid rows"),"Apply complete reviewed register")
  assert len(self.model()["interface_loads"])==1
  if self.p.locator('[data-hud="settings-box"]').get_attribute("aria-pressed")!="true":self.nav("settings-box")
  s=self.q("project-settings")
  self.choose(s.get_by_label("Include self-weight",exact=True),"no","Explicit synthetic no steel self-weight")
  if s.get_by_label("Load combination basis",exact=True).input_value()!="explicit":self.choose(s.get_by_label("Load combination basis",exact=True),"explicit","Require explicit named factors")
  summary=s.get_by_text("Stage separate checks from actual load cases",exact=True)
  if summary.locator("xpath=..").get_attribute("open") is None:self.click(summary,"Open separate action-case staging")
  if not self.candidate:self.click(s.get_by_role("button",name="Select all actual cases"),"Choose all actual cases")
  for group in ["ULS","SLS"]:self.fill(s.get_by_label("Separate "+group+" factor",exact=True),"1","Enter test-only separate "+group+" factor 1")
  self.click(s.get_by_role("button",name="Stage imported absolute cases separately" if self.candidate else "Stage selected separate combinations"),"Stage six separate named combinations")
  self.click(s.get_by_role("button",name="Apply project settings"),"Apply reviewed factors")
  expect(self.q("status")).to_contain_text("Project settings applied")
  m=self.model();assert len(m["load_combinations"]["ULS"])==len(m["load_combinations"]["SLS"])==3
  assert all(list(f.values())==[1] for group in m["load_combinations"].values() for f in group.values())
  ans=self.solve();self.nav("schedule-report-box")
  report=self.q("schedule-report")
  mto=self.download(report.get_by_role("button",name="Material takeoff CSV"),"mto.csv","workflow")
  html=self.download(report.get_by_role("button",name="Export printable engineering report (HTML)"),"report.html","workflow")
  assert ans["input_sha256"] in html.read_text() and "Results withheld" not in html.read_text()
  self.info.update({"source_cases":cases,"source_sha256":hashlib.sha256(raw).hexdigest(),"model_loads":len(m["interface_loads"]),"direct_source_custody":self.candidate,"report_bound":True})
  self.info["mto_rows"]=len(list(csv.DictReader(mto.open())))
  return self.finish(ans)

def execute(run):
 return {name:fn() for name,fn in [
  ("source-to-report",run.source_report),("point-load-authoring",run.point_load),("t-post",lambda:run.converted("T-Post")),("wall-bracket",lambda:run.converted("Cantilever")),("overhead-bracket",lambda:run.converted("Inverted Goalpost")),
  ("multi-pipe-rack",run.rack),("connection-group",run.connection),("combined-foundation",run.foundation),("rc-and-steel-sleepers",run.sleepers)]}

servers=[host(a.baseline),host(a.site)]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
  runs=[];outputs=[]
  for variant,site,s in zip(["baseline","candidate"],[a.baseline,a.site],servers):
   ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
   run=Run(ctx.new_page(),site,s,variant)
   try:out=execute(run)
   except Exception:
    run.p.screenshot(path=str(run.root/(run.name+"-FAIL.png")))
    print(variant,run.name,run.q("status").text_content(),"trace",run.trace,flush=True);raise
   assert not run.errors,run.errors
   runs.append(run);outputs.append(out);ctx.close()
  browser.close()
 paired=[]
 for name,(bm,br) in outputs[0].items():
  cm,cr=outputs[1][name]
  extra_checks={};audit_receipt={}
  result_diffs=compare(result_body(br),result_body(cr,extra_checks,cm,audit_receipt),name+".result")
  model_diffs=compare(physical(bm),physical(cm),name+".physical")
  for key in ("geometry_sha256","stiffness_sha256","load_sha256"):assert br["hashes"][key]==cr["hashes"][key],(name,key,br["hashes"],cr["hashes"])
  for payload in (br,cr):assert payload["hashes"]["canonical_sha256"]==payload["input_sha256"]
  bz,cz=[r.receipts[name] for r in runs]
  paired.append({"journey":name,"baseline_actions":bz["actions"],"candidate_actions":cz["actions"],"baseline_source_preparation_stages":len(bz["external_preparation_stages"]),"candidate_source_preparation_stages":len(cz["external_preparation_stages"]),
    "baseline_harness_actions":bz["harness_only_actions"],"candidate_harness_actions":cz["harness_only_actions"],"baseline_eq":bz["observed"]["equilibrium"],"candidate_eq":cz["observed"]["equilibrium"],"baseline_status":bz["observed"]["overall"],"candidate_status":cz["observed"]["overall"],"physical_match":True,"engineering_result_match":True,"validated_audit_receipts":audit_receipt,"new_case_receipt_members":len(extra_checks),"new_case_receipt_rows":sum(extra_checks.values()),"exact_solver_input_hash_match":br["input_sha256"]==cr["input_sha256"],"geometry_stiffness_load_hashes_match":True,"physical_float_variations":len(model_diffs),"result_float_variations":len(result_diffs),"max_result_absolute_drift":max([x[3] for x in result_diffs],default=0)})
  print("PAIRED",paired[-1],flush=True)
 receipt={"method":"Scripted semantic UI operations, one per explicit click/select/fill/check/file chooser; evidence-only exports and automated source prep separately; no human time or pointer click count, no manufactured savings. 1440×900 desktop. Compare complete physical model apart from revision and new source custody; compare complete pre-existing engineering result minus runtime timings with 1e-8 tolerance; validate additive UR03 case_checks and A1/A2 audit receipts against actual physical spans, limits, signed vector norms and named case factors, plus R19 additive pad geometry independently integrated from its same-case affine pressure polygon, signed compression and both first moments, before comparing all original engineering fields.",
 "baseline_manifest_sha256":hashlib.sha256((a.baseline/"build-manifest.json").read_bytes()).hexdigest(),"candidate_manifest_sha256":hashlib.sha256((a.site/"build-manifest.json").read_bytes()).hexdigest(),"paired":paired,"startup_single_cold_sample_ms":{"baseline":runs[0].cold_ready_ms,"candidate":runs[1].cold_ready_ms,"note":"One automated initial engine-ready sample per fresh browser context; not a speed benchmark."},
 "totals":{"baseline_actions":sum(x["baseline_actions"] for x in paired),"candidate_actions":sum(x["candidate_actions"] for x in paired),"baseline_prep_stages":sum(x["baseline_source_preparation_stages"] for x in paired),"candidate_prep_stages":sum(x["candidate_source_preparation_stages"] for x in paired),"equilibrium_each":sum(x["baseline_eq"] for x in paired)},"human_trial":False,"engineering_qualification":False}
 (a.evidence/"matched-receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2),flush=True)
finally:
 for s in servers:s.shutdown()
