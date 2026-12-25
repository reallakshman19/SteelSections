"""Actual mixed rack tie custody, foundation blockers, reviewed new station and signed balance."""
import argparse,functools,http.server,json,math,threading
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
        def solve(name):
            q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            with page.expect_download(timeout=180000) as ev:q("download-result").click()
            path=a.evidence/(name+".json");ev.value.save_as(path);r=json.loads(path.read_text())["result"]
            assert len(r["equilibrium_by_combo"])==4 and all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values());return r
        def arrays():
            page.locator('[data-ux-stage="model"]').click();page.locator('[data-hud="arrays-box"]').click()
            q("arr-id").fill("RACK1");q("arr-load-settings").click();expect(q("arr-stations")).to_have_value("0, 4.5, 10, 14")
        q("file").set_input_files(source);expect(q("status")).to_contain_text("Draft model loaded");before=model();original=solve("before")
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
        assert not errors,errors
        receipt={"source_ties":12,"preserved_ties":12,"new_ties":added,"baseline_signed_parity":True,"equilibria":[len(x["equilibrium_by_combo"]) for x in (original,unchanged,result)],"source_foundations_preserved":True,"exact_undo_redo_reopen":True,"loaded_station_removal_held":True,"errors":errors}
        (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));b.close()
finally:srv.shutdown()
