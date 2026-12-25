"""Actual mixed rack tie custody, foundation blockers, reviewed new station and signed balance."""
import argparse,functools,http.server,json,math,threading,copy
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[]
def close(u,v):
    if isinstance(u,(int,float)) and not isinstance(u,bool):assert math.isclose(u,v,rel_tol=1e-8,abs_tol=1e-8),(u,v)
    elif isinstance(u,dict):
        assert set(u)==set(v)
        for k in u:close(u[k],v[k])
    elif isinstance(u,list):
        assert len(u)==len(v)
        for x,y in zip(u,v):close(x,y)
    else:assert u==v
try:
    m=json.loads((a.site/"data/examples/T1_2Tier_Rack_BS5950.json").read_text())
    # Mixed existing source, intentionally no override-ownership metadata on
    # the edited tie: this is the historical failure mode on an imported rack.
    t=next(x for x in m["members"] if x["role"]=="tie" and x["provenance"]["array_instance_id"]=="RACK1_S2")
    t.update(section="UB 254x146x31",rotation_deg=15,pinned=False,releases_i=[False]*6,releases_j=[False]*6,Le_x_m=8,Le_y_m=6,L_ltb_m=5)
    source=a.evidence/"mixed-rack-source.json";source.write_text(json.dumps(m))
    with sync_playwright() as pw:
        b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
        page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
        page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        model=lambda:json.loads(q("json").input_value())
        def solve(name,expected=4):
            q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            with page.expect_download(timeout=180000) as ev:q("download-result").click()
            path=a.evidence/(name+".json");ev.value.save_as(path);r=json.loads(path.read_text())["result"]
            assert len(r["equilibrium_by_combo"])==expected and all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values());return r
        def arrays():
            page.locator('[data-ux-stage="model"]').click();page.locator('[data-hud="arrays-box"]').click()
            q("arr-id").fill("RACK1");q("arr-load-settings").click();expect(q("arr-stations")).to_have_value("0, 4.5, 10, 14")
        q("file").set_input_files(source);expect(q("status")).to_contain_text("Draft model loaded");before=model()
        q("entity-kind").select_option("members");q("entity-id").fill(t["id"]);q("find-entity").click();q("tool").select_option("select")
        bar=q("mini-toolbar");bar.get_by_label("Quick assign section").select_option("UB 127x76x13");expect(q("status")).to_contain_text("instance overrides")
        changed=model();assert next(x for x in changed["members"] if x["id"]==t["id"])["section"]=="UB 127x76x13"
        assert next(i for i in changed["array_instances"] if i["id"]=="RACK1_S2")["override_ownership"][t["id"]]=="instance_override"
        bar.get_by_role("button",name="Rot 90°",exact=True).click();expect(q("status")).to_contain_text("Rotated")
        bar.get_by_role("button",name="Pin both",exact=True).click();expect(q("status")).to_contain_text("Applied pin-both")
        edited=next(x for x in model()["members"] if x["id"]==t["id"]);assert edited["rotation_deg"]==105 and not edited["pinned"] and all(edited["releases_i"][4:]+edited["releases_j"][4:])
        page.screenshot(path=a.evidence/"linked-tie-quick-properties.png")
        for _ in range(3):q("undo").click()
        assert model()==before
        original=solve("before")
        arrays();expect(q("arr-tie-section")).to_have_value("");expect(q("arr-tie-mode")).to_have_value("auto")
        expect(q("arr-tie-basis")).to_contain_text("UB 254x146x31")
        q("arr-preview").click();expect(q("arr-apply-preview")).to_be_enabled()
        panel=q("arr-review").locator("[data-tie-custody]");panel.locator("summary").click()
        expect(panel).to_contain_text("Tie custody · retained 12 / new 0")
        expect(panel.locator('[data-tie-custody-id="'+t["id"]+'"]')).to_contain_text("UB 254x146x31 · roll 15°")
        assert model()==before
        panel.scroll_into_view_if_needed();page.screenshot(path=a.evidence/"mixed-existing-preserved.png")
        q("arr-apply-preview").click();expect(q("status")).to_contain_text("Built Section Array")
        same=model();assert all(next(y for y in same["members"] if y["id"]==x["id"])==x for x in before["members"] if x["role"]=="tie")
        assert same["foundations"]==before["foundations"] and same["interface_loads"]==before["interface_loads"]
        unchanged=solve("same-stations")
        for key in ("reactions","member_local_end_actions","node_displacements_all","steel_design","component_design"):close(original[key],unchanged[key])
        arrays()
        q("arr-stations").fill("0, 4.5, 10, 14, 18");q("arr-preview").click();expect(q("status")).to_contain_text("requires an explicit section and conventional end policy")
        assert model()==same and not q("arr-apply-preview").is_visible()
        q("arr-tie-section").fill("UB 127x76x13");q("arr-tie-mode").select_option("rigid")
        q("arr-preview").click();expect(q("arr-apply-preview")).to_be_enabled()
        panel=q("arr-review").locator("[data-tie-custody]");panel.locator("summary").click();expect(panel).to_contain_text("retained 12 / new 4")
        panel.scroll_into_view_if_needed();page.screenshot(path=a.evidence/"explicit-new-ties.png")
        assert model()==same;q("arr-apply-preview").click();expect(q("status")).to_contain_text("Built Section Array")
        more=model();oldids={x["id"] for x in same["members"]};added=[x for x in more["members"] if x["role"]=="tie" and x["id"] not in oldids]
        assert len(added)==4 and all(x["section"]=="UB 127x76x13" and not x["pinned"] and not any(x["releases_i"]+x["releases_j"]) for x in added)
        assert all(next(y for y in more["members"] if y["id"]==x["id"])==x for x in before["members"] if x["role"]=="tie")
        assert more["foundations"]==same["foundations"] and more["interface_loads"]==same["interface_loads"]
        q("undo").click();assert model()==same;q("redo").click();assert model()==more
        result=solve("extended-mixed-rack")
        with page.expect_download() as ev:q("save").click()
        ev.value.save_as(a.evidence/"mixed-rack-extended.json")
        q("file").set_input_files(a.evidence/"mixed-rack-extended.json");expect(q("status")).to_contain_text("Draft model loaded");assert model()==more
        page.locator('[data-ux-stage="model"]').click();page.locator('[data-hud="arrays-box"]').click()
        q("arr-id").fill("RACK1");q("arr-load-settings").click();q("arr-tie-section").fill("UB 127x76x13");q("arr-tie-mode").select_option("rigid");q("arr-stations").fill("0,4.5,14,18");q("arr-preview").click()
        expect(q("arr-apply-preview")).to_be_disabled()
        for key in ("PL_RACK1_S3__BEAM_T1","F_ISO_2_0"):expect(q("arr-review")).to_contain_text(key)
        assert model()==more
        page.screenshot(path=a.evidence/"loaded-foundation-removal-held.png")
        # Create a real linked isolated pad from the explicit existing support,
        # retain original frame reactions, then create a geometry-only sleeper.
        q("file").set_input_files(Path(__file__).parent/"fixtures/shear-frame-cantilever.json");expect(q("status")).to_contain_text("Draft model loaded")
        seed=model();seed_result=solve("site-before",2)
        def support_panel(key):
            q("entity-kind").select_option("supports");q("entity-id").fill("SA");q("find-entity").click()
            page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="'+key+'"]').click()
        support_panel("foundation-rebar-box");box=q("foundation-create");box.locator("summary").click()
        for label,value in [("Pad width X (mm)","1500"),("Pad length Z (mm)","1500"),("Pad thickness (mm)","400"),("Square pedestal width (mm)","400"),("Pedestal height (mm)","400"),("Overburden (mm)","0"),("Soil unit weight (kN/m³)","18"),("Concrete strength fcu (MPa)","35"),("Rebar grade fy (MPa)","460"),("Concrete cover (mm)","50"),("Allowable bearing q (kPa), optional","150")]:
            box.get_by_label(label,exact=True).fill(value)
        box.get_by_label("Project geometry/material reference",exact=True).fill("Independent synthetic source")
        box.get_by_role("button",name="Preview exact pads").click();expect(box.get_by_role("button",name="Apply reviewed site geometry")).to_be_enabled();assert model()==seed
        box.get_by_role("button",name="Apply reviewed site geometry").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"actual-pad-preview.png")
        box.get_by_role("button",name="Apply reviewed site geometry").click();expect(q("status")).to_contain_text("Created 1 explicit site")
        pad=model();fid=pad["foundations"][-1]["id"];assert pad["supports"][0]=={**seed["supports"][0],"foundation_id":fid}
        pad_result=solve("site-pad",2);close(seed_result["reactions"],pad_result["reactions"]);assert pad_result["component_design"]["foundations"][fid]["status"]!="PASS"
        q("undo").click();assert model()==seed
        support_panel("sleeper-box");box=q("sleeper-create");box.locator("summary").click()
        for label,value in [("Sleeper length (mm)","2000"),("Sleeper width (mm)","400"),("Sleeper depth (mm)","350"),("Centreline below support (mm)","175"),("Concrete strength fcu (MPa)","35"),("Rebar grade fy (MPa)","460"),("Concrete cover (mm)","40")]:
            box.get_by_label(label,exact=True).fill(value)
        box.get_by_label("Sleeper axis",exact=True).select_option("X");box.get_by_label("Project geometry/material reference",exact=True).fill("Independent synthetic source")
        box.get_by_role("button",name="Preview linked sleeper").click();expect(box.get_by_role("button",name="Apply reviewed site geometry")).to_be_enabled();assert model()==seed
        expect(box).to_contain_text("NOT_EVALUATED");page.screenshot(path=a.evidence/"linked-sleeper-preview.png")
        box.get_by_role("button",name="Apply reviewed site geometry").click();expect(q("status")).to_contain_text("Created 1 explicit site")
        sl=model();sid=sl["sleepers"][-1]["id"];assert sl["supports"][0]=={**seed["supports"][0],"sleeper_id":sid};assert sl["interface_loads"]==seed["interface_loads"]
        sl_result=solve("site-linked-sleeper",2);close(seed_result["reactions"],sl_result["reactions"]);assert sl_result["component_design"]["sleepers"][sid]["status"]=="NOT_EVALUATED"
        # Actual preview/apply/save/reopen/solve of a conflicting pair and
        # a third clear control. Independent frame and clear pad still solve.
        triple=copy.deepcopy(seed)
        for suffix,z in [('2',1.),('3',5.)]:
            for port in seed["joint_ports"]:
                p=copy.deepcopy(port);p["id"]+=suffix;p["xyz_m"][2]+=z;triple["joint_ports"].append(p)
            for member in seed["members"]:
                p=copy.deepcopy(member)
                for k in ("id","ni_port","nj_port"):p[k]+=suffix
                p["zi_m"]+=z;p["zj_m"]+=z;triple["members"].append(p)
            for support in seed["supports"]:
                p=copy.deepcopy(support);p["id"]+=suffix;p["port_id"]+=suffix;p["xyz_m"][2]+=z;triple["supports"].append(p)
            for load in seed["interface_loads"]:
                p=copy.deepcopy(load);p["id"]+=suffix;p["target_id"]+=suffix;p["xyz_m"][2]+=z;triple["interface_loads"].append(p)
        triplepath=a.evidence/"three-pad-source.json";triplepath.write_text(json.dumps(triple));q("file").set_input_files(triplepath);expect(q("status")).to_contain_text("Draft model loaded")
        triple_before=model();triple_result=solve("three-pad-frame-before",2)
        support_panel("foundation-rebar-box");box=q("foundation-create");box.locator("summary").click();box.get_by_role("button",name="Select all eligible floor supports").click()
        for label,value in [("Pad width X (mm)","1500"),("Pad length Z (mm)","1500"),("Pad thickness (mm)","400"),("Square pedestal width (mm)","400"),("Pedestal height (mm)","400"),("Overburden (mm)","0"),("Soil unit weight (kN/m³)","18"),("Concrete strength fcu (MPa)","35"),("Rebar grade fy (MPa)","460"),("Concrete cover (mm)","50"),("Allowable bearing q (kPa), optional","150")]:box.get_by_label(label,exact=True).fill(value)
        box.get_by_label("Project geometry/material reference",exact=True).fill("Independent paired pad source")
        box.get_by_role("button",name="Preview exact pads").click();expect(box).to_contain_text("0.75 m²");expect(box).to_contain_text("Independent foundation bearing/resistance NOT_EVALUATED");assert model()==triple_before
        box.get_by_role("button",name="Apply reviewed site geometry").click();expect(q("status")).to_contain_text("Created 3 explicit site")
        staged=model();withheld=[f["id"] for f in staged["foundations"][:2]];clear=staged["foundations"][2]["id"]
        with page.expect_download() as ev:q("save").click()
        ev.value.save_as(a.evidence/"three-pad-reopen.json");q("file").set_input_files(a.evidence/"three-pad-reopen.json");expect(q("status")).to_contain_text("Draft model loaded");assert model()==staged
        clash=solve("three-pad-reopened-solve",2);close(triple_result["reactions"],clash["reactions"])
        rows=clash["component_design"]["foundations"]
        for conflict_fid,other in [(withheld[0],withheld[1]),(withheld[1],withheld[0])]:
            row=rows[conflict_fid];assert row["status"]=="NOT_EVALUATED" and row["geometry_status"]=="CONFLICT" and not row["cases"]
            record=row["foundation_footprint_conflicts"][0];assert record["other_foundation_id"]==other and math.isclose(record["plan_overlap_m2"],.75) and math.isclose(record["vertical_overlap_m"],.4)
        assert rows[clear]["cases"] and "foundation_footprint_conflicts" not in rows[clear]
        q("entity-kind").select_option("foundations");q("entity-id").fill(withheld[0]);q("find-entity").click();expect(q("foundation-detail")).to_contain_text("0.75 m²");expect(q("foundation-detail")).to_contain_text("Independent foundation bearing and resistance withheld")
        q("foundation-detail").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"three-pad-reopened-conflict.png")
        assert not errors,errors
        receipt={"paired_foundation_conflicts":{k:rows[k] for k in withheld},"clear_foundation_has_cases":True,"paired_frame_reactions_unchanged":True,"quick_property_override":True,"pad_status":pad_result["component_design"]["foundations"][fid]["status"],"linked_sleeper_status":sl_result["component_design"]["sleepers"][sid]["status"],"site_equal_frame_reactions":True,"source_ties":12,"preserved_ties":12,"new_ties":added,"baseline_signed_parity":True,"equilibria":[len(x["equilibrium_by_combo"]) for x in (original,unchanged,result)],"source_foundations_preserved":True,"exact_undo_redo_reopen":True,"loaded_station_removal_held":True,"errors":errors}
        (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));b.close()
finally:srv.shutdown()
