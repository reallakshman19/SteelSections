"""Actual desktop review register, source governing identity, current signed actions and stale guards."""
import argparse, functools, http.server, json, math, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args()
a.evidence.mkdir(parents=True,exist_ok=True)
ref=json.loads((Path(__file__).parent/"fixtures/civil-ux06-source-reference.json").read_text())
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
errors=[];receipt={"industrial":[]}
def close(v,w):return math.isclose(v,w,rel_tol=1e-7,abs_tol=1e-8)
try:
  with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
    page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
    page.get_by_role("button",name="3D Workbench",exact=True).click()
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    nav=lambda k:page.locator(f'[data-hud="{k}"]').click()
    model=lambda:json.loads(q("json").input_value())
    explorer=q("results-explorer")
    def solve(name):
      q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
      with page.expect_download() as d:q("download-result").click()
      d.value.save_as(a.evidence/name);return json.loads((a.evidence/name).read_text())["result"]
    def select(kind,id):
      q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
    files=sorted((a.site/"data/examples").glob("T[123]*.json"))
    assert len(files)==3
    page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
    for path,reference in zip(files,ref["industrial"]):
      q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded");before=model()
      result=solve(path.stem+"-analysis.json")
      for domain,actual in [("overall",result["analysis_status"]),("frame",result["frame_analysis_status"]),("steel",result["steel_design"]["status"]),("components",result["component_design"]["status"]),("deflection","PASS" if result["defl_ok"] else "FAIL")]:
        expect(explorer.locator(f'[data-review-domain="{domain}"]')).to_have_attribute("data-review-status",actual)
      expect(explorer).to_contain_text("Equilibrium: PASS (4/4 PASS; 0 FAIL; 0 incomplete)")
      expect(explorer).to_contain_text("Current result · model revision")
      assert close(result["max_defl_mm"],reference["deflection"]["max_mm"])
      explorer.get_by_label("Review scope").select_option("Steel member")
      relevant=explorer.locator('[data-review-kind="members"]')
      expected_rows=sorted(reference["members"],key=lambda x:(0 if x["status"]=="FAIL" or x["governing_UR"]>1 else 1 if x["status"]=="REVIEW" else 2,-x["governing_UR"],x["member"]))
      assert relevant.count()==len(expected_rows),(relevant.count(),len(expected_rows))
      assert relevant.first.get_attribute("data-review-row")==expected_rows[0]["member"]
      explorer.get_by_label("Review order").select_option("id")
      assert relevant.first.get_attribute("data-review-row")==min(x["member"] for x in reference["members"])
      explorer.get_by_label("Review order").select_option("ur")
      assert relevant.first.get_attribute("data-review-row")==max(reference["members"],key=lambda x:x["governing_UR"])["member"]
      explorer.get_by_label("Review order").select_option("severity")
      explorer.locator(".wb-review-register").scroll_into_view_if_needed()
      page.screenshot(path=str(a.evidence/(path.stem+"-register.png")))
      for row in reference["members"]:
        actual=result["steel_design"]["members"][row["member"]]
        assert actual["Gov. Combo"]==row["governing_combo"] and close(actual["Gov. UR"],row["governing_UR"])
      top=expected_rows[0];explorer.get_by_role("button",name="Inspect Steel member "+top["member"],exact=True).click()
      expect(q("entity-id")).to_have_value(top["member"]);expect(explorer.get_by_label("Member action combination")).to_have_value(top["governing_combo"])
      expect(explorer).to_contain_text("Governing design combination selected")
      expect(explorer).to_contain_text("No interpolation, continuous extrema")
      # Actual signed station rows, source local axes and reference resistance terms.
      station=next(t for t in explorer.locator("table").all() if "x (m)" in t.locator("thead").inner_text() and "N (+ compression)" in t.locator("thead").inner_text())
      raw=result["members"][top["member"]]["combo_forces"][top["governing_combo"]]["signed_station_actions"][0]
      expected=[raw["x_m"]]+[raw["local"][k] for k in ("N_compression_kn","Fy_kn","Fz_kn","Mx_torsion_knm","My_knm","Mz_knm")]
      values=[float(x) for x in station.locator("tbody tr").first.locator("td").all_inner_texts()]
      assert all(close(v,w) for v,w in zip(values,expected)) and len(values)==7
      explorer.get_by_text("Reported governing resistance and demand terms",exact=True).click()
      expect(explorer).to_contain_text("Pc_x (kN)")
      page.screenshot(path=str(a.evidence/(path.stem+"-governing.png")))
      # Explicit design-vs-legacy mismatch and selection from fail-only register.
      mismatches=[x for x in reference["members"] if x["governing_combo"]!=x["legacy_display_combo"]]
      for x in mismatches:
        explorer.get_by_label("Search result register").fill(x["member"])
        explorer.get_by_role("button",name="Inspect Steel member "+x["member"],exact=True).click()
        expect(explorer.get_by_label("Member action combination")).to_have_value(x["governing_combo"])
        assert result["members"][x["member"]]["gov_combo"]==x["legacy_display_combo"]
      explorer.get_by_label("Search result register").fill("")
      explorer.get_by_label("Review severity").select_option("fail")
      assert explorer.locator('[data-review-kind="members"]').count()==sum(x["status"]=="FAIL" or x["governing_UR"]>1 for x in reference["members"])
      explorer.get_by_label("Review severity").select_option("all");explorer.get_by_label("Review scope").select_option("all")
      if path.stem.startswith("T2"):
        explorer.get_by_label("Review severity").select_option("missing")
        assert explorer.locator('[data-review-category="missing"]').count()>0
        explorer.get_by_label("Review scope").select_option("Baseplate")
        row=explorer.locator('[data-review-kind="supports"]').first
        expect(row).to_contain_text("NOT_EVALUATED");expect(row).to_contain_text("Not available")
        explorer.get_by_label("Review scope").select_option("all")
        explorer.get_by_label("Review severity").select_option("all")
      # Current solved member peak from independent solver, distinct from design combo.
      explorer.get_by_role("button",name="Inspect reported displacement peak").click()
      peak=result["deflection_peak"];expect(q("entity-id")).to_have_value(peak["member"] or peak["node"])
      expect(explorer.get_by_label("Result overlay")).to_have_value("deflection")
      expect(explorer.get_by_label("Overlay combination").locator("option:checked")).to_have_text("SLS · "+peak["combo"])
      # Named support actions at exact port origin. Reverse all six signs only.
      sid=before["supports"][0]["id"];port=before["supports"][0]["port_id"]
      select("supports",sid)
      reaction=explorer.get_by_label("Support / displacement combination")
      reaction.select_option(label="ULS · U1")
      origin=result["node_coords"][port];expect(explorer).to_contain_text("Reaction origin (global XYZ m)")
      vals=[result["reactions"][port]["ULS_combos"]["U1"][k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")]
      def reaction_values(label):
        t=next(t for t in explorer.locator("table").all() if label in t.locator("thead").inner_text())
        return [float(v) for v in t.locator("tbody tr").first.locator("td").all_inner_texts()[1:]]
      assert all(close(x,y) for x,y in zip(reaction_values("Actions on structure"),vals))
      explorer.get_by_label("Reaction direction").select_option("support")
      assert all(close(x,-y) for x,y in zip(reaction_values("Actions on support"),vals))
      expect(explorer).to_contain_text("same origin")
      page.screenshot(path=str(a.evidence/(path.stem+"-reaction.png")))
      assert model()==before
      # Actual graph and solved evidence separated.
      page.locator('[data-ux-stage="analyze"]').click();nav("health-box")
      health=q("health-register");expect(health).to_contain_text("Solved evidence — separate from graph health")
      expect(health).to_contain_text("Equilibrium: PASS (4/4 PASS; 0 FAIL; 0 incomplete)")
      health.get_by_role("button",name="Review actual governing results").click()
      expect(explorer).to_contain_text("Current result")
      receipt["industrial"].append({"model":path.stem,"overall":result["analysis_status"],"frame":result["frame_analysis_status"],"steel":result["steel_design"]["status"],"component":result["component_design"]["status"],"deflection":result["max_defl_mm"],"limit":result["defl_limit_mm"],"top":top,"mismatches":mismatches,"support":port,"origin":origin,"U1":vals,"signed_station":values,"equilibrium":len(result["equilibrium_by_combo"])})
    # A draft edit clears old analysis, undo must not resurrect it.
    before=model();page.locator('[data-ux-stage="project"]').click();nav("local-box")
    if q("json-box").get_attribute("open") is None:q("json-box").locator("summary").click()
    modified=json.loads(json.dumps(before));modified["project_id"]="S06 stale edited model"
    q("json").fill(json.dumps(modified));expect(q("result-headline")).to_contain_text("STALE")
    expect(explorer.locator("[data-review-row]")).to_have_count(0);expect(q("download-result")).to_have_attribute("hidden","")
    q("render").click();q("undo").click();expect(q("result-headline")).to_contain_text("STALE")
    # Graph issue from two distinct actual canonical ports at one coordinate.
    changed=model();p0=changed["joint_ports"][0];new={**p0,"id":"S06_TEST_INDEPENDENT_PORT"};changed["joint_ports"].append(new)
    q("json").fill(json.dumps(changed));q("render").click();canonical=model()
    page.locator('[data-ux-stage="analyze"]').click();nav("health-box");health=q("health-register")
    health.get_by_label("Health severity filter").select_option("warning");health.get_by_label("Search model health").fill("S06_TEST_INDEPENDENT_PORT")
    issue=health.locator('[data-health-code="COINCIDENT_INDEPENDENT_PORTS"]');expect(issue).to_have_count(1)
    expect(issue).to_contain_text("Distinct IDs are NOT joined automatically")
    issue.get_by_role("button",name="Inspect related Joint port S06_TEST_INDEPENDENT_PORT").click()
    expect(q("entity-id")).to_have_value("S06_TEST_INDEPENDENT_PORT");assert model()==canonical
    receipt["stale_clear_and_undo"]=True;receipt["graph_drilldown_no_join"]=True
    # Actual Single Support, retained independent simple-span false-pass holdout.
    page.get_by_role("button",name="Single Support",exact=True).click()
    source=ref["failed_single_support"]
    # Existing explicit UI starter detail, solely for this synthetic fixture; no invented capacity.
    design=json.loads(page.locator("#design").input_value());assert design["code_basis"]=="BS5950_BS8110_LEGACY"
    fixture={"tag":"S06 retained failed serviceability holdout","input":source["input"],"design":design}
    f=a.evidence/"single-failed-input.json";f.write_text(json.dumps(fixture))
    page.locator("#open").set_input_files(f)
    expect(page.locator('input[name="tag"]')).to_have_value(fixture["tag"])
    page.locator("#run").click();expect(page.locator("#status")).to_contain_text("FAIL",timeout=180000)
    summary=page.locator("#single-review-summary");expect(summary).to_have_attribute("data-review-status","FAIL");expect(summary).to_contain_text("18.841 mm / 15.000 mm limit")
    expect(page.locator('#metrics [data-review-status="FAIL"]')).to_contain_text("18.841 / 15.000 · FAIL")
    summary.scroll_into_view_if_needed();page.screenshot(path=str(a.evidence/"single-failed-summary.png"))
    with page.expect_download() as d:page.locator("#export").click()
    d.value.save_as(a.evidence/"single-failed-analysis.json")
    single=json.loads((a.evidence/"single-failed-analysis.json").read_text())["result"]
    res=single["analysis"]["result"];peak=res["deflection_peak"];assert not res["defl_ok"]
    assert close(res["max_defl_mm"],source["max_deflection_mm"]);assert abs(res["max_defl_mm"]-source["hand_deflection_mm"])<.001
    sum_y=sum(r["SLS_combos"][peak["combo"]]["Fy_kn"] for r in res["reactions"].values());assert close(sum_y,15.)
    page.screenshot(path=str(a.evidence/"single-failed-serviceability.png"))
    page.locator('input[name="fy_vertical_kn"]').fill("14")
    expect(summary).to_have_attribute("data-review-status","STALE")
    receipt["single"]={"status":single["status"],"deflection_mm":res["max_defl_mm"],"limit_mm":res["defl_limit_mm"],"hand_mm":source["hand_deflection_mm"],"sls_reaction_y":sum_y,"stale_after_edit":True}
    assert not errors,errors;receipt["page_errors"]=errors
    (a.evidence/"review-receipt.json").write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2),flush=True);b.close()
finally:server.shutdown()
