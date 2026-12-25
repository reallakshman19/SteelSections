"""Actual loadable benchmark; native curve rendering and exact clause-link identities."""
import argparse,functools,http.server,json,math,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[];records=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"]);page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
        page.on("pageerror",lambda e:errors.append(str(e)));page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
        page.get_by_role("button",name="3D Workbench",exact=True).click();page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        def solve(name):
            q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            with page.expect_download(timeout=180000) as ev:q("download-result").click()
            path=a.evidence/(name+".json");ev.value.save_as(path);return json.loads(path.read_text())
        def select(mid):
            q("entity-kind").select_option("members");q("entity-id").fill(mid);q("find-entity").click();page.locator('[data-hud="results-box"]').click()
        q("example").select_option("AUDIT_A5_native_member_diagrams");expect(q("status")).to_contain_text("Loaded engineering benchmark")
        original=json.loads(q("json").input_value())
        envelope=solve("source-native-field");r=envelope["result"];assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
        select("M");q("hud-wide").click()
        box=q("results-explorer")
        f=box.locator('svg[data-native-field="f"]');d=box.locator('svg[data-native-field="d"]')
        EI=205e6*4.73e-6;L=2.;a0=.75
        expected={"POINT":-8*a0*a0*(3*L-a0)/(6*EI)*1000,"UDL":-4*L**4/(8*EI)*1000,"TRAP":(-2*L**4/8-22*L**5/120)/EI*1000}
        for case,degree in [("POINT",3),("UDL",4),("TRAP",5)]:
            box.get_by_label("Member action combination",exact=True).select_option("ULS_"+case)
            box.get_by_label("Exact section action",exact=True).select_option("1")
            expect(f).to_have_attribute("data-native-combo","ULS_"+case)
            if case=="POINT":
                expect(f.locator('[data-native-jump="0.75"]')).to_have_count(1)
                expect(f.locator('[data-exact-interval]')).to_have_count(2)
                f.scroll_into_view_if_needed();page.screenshot(path=a.evidence/"point-shear-jump.png")
            else:expect(f.locator("[data-native-jump]")).to_have_count(0)
            box.get_by_label("Exact section action",exact=True).select_option("4")
            assert f.locator('[data-rendering="exact-bezier"]').count()==2
            f.scroll_into_view_if_needed();page.screenshot(path=a.evidence/(case.lower()+"-bending.png"))
            box.get_by_label("Exact displacement combination",exact=True).select_option("SLS_"+case)
            box.get_by_label("Exact displacement component",exact=True).select_option("1")
            expect(d.locator(f'[data-polynomial-degree="{degree}"]').first).to_be_visible()
            fields=r["member_diagram_fields"]["members"]["M"]["SLS_"+case]["segments"]
            actual=sum(fields[-1]["d"][1])
            assert math.isclose(actual,expected[case],rel_tol=1e-8,abs_tol=1e-9)
            d.scroll_into_view_if_needed();page.screenshot(path=a.evidence/(case.lower()+"-displacement.png"))
            records.append({"case":case,"degree":degree,"expected_tip_mm":expected[case],"actual_tip_mm":actual})
        # Actual global canvas recovery and explicit display amplification.
        q("overlay-toggle").click();q("overlay-mode").select_option("deflection")
        q("overlay-combo").select_option(json.dumps(["SLS","SLS_POINT"],separators=(",",":")))
        q("overlay-scale").select_option("25")
        layer=q("canvas").locator('[data-layer="result-overlay"]')
        expect(layer).to_have_attribute("data-recovered-count","1")
        expect(layer).to_have_attribute("data-nodal-fallback-count","0")
        curve=layer.locator('[data-result-kind="deflection_curve"]')
        page.wait_for_function("document.querySelector('[data-wb=canvas] [data-result-kind=deflection_curve]').getAttribute('d').includes('C')")
        page.screenshot(path=a.evidence/"point-actual-canvas-25x.png")
        q("overlay-combo").select_option(json.dumps(["SLS","SLS_TRAP"],separators=(",",":")))
        expect(layer).to_have_attribute("data-recovered-count","1")
        page.wait_for_function("document.querySelector('[data-wb=canvas] [data-result-kind=deflection_curve]').getAttribute('d').includes('L')")
        page.screenshot(path=a.evidence/"trapezoid-actual-canvas-25x.png")
        assert json.loads(q("json").input_value())==original
        # Existing US source-bound weld model. Exact link must open the same
        # clause receipt identity, never a matching text label alone.
        q("example").select_option("US_J2_longitudinal_fillet");expect(q("status")).to_contain_text("Loaded US source benchmark")
        weld=solve("us-weld-source");cr=weld["result"]["component_design"]["joint_connections"]["checks"][0]
        select(cr["member_id"])
        box.get_by_label("Review scope",exact=True).select_option("Internal joint")
        row=box.locator('[data-review-row="'+cr["member_id"]+' / '+cr["end"]+'"]')
        expect(row).to_contain_text("G2-ULS");expect(row).to_contain_text("0.97239915")
        links=box.locator("[data-governing-receipt]")
        ids={r["receipt_id"]:r for r in weld["clause_registry"]["receipts"]}
        choices=[(i,ids.get(links.nth(i).get_attribute("data-governing-receipt"))) for i in range(links.count())]
        link=next((item for item in choices if item[1] and item[1]["entity_kind"]=="member_end"),None)
        assert link is not None,choices
        i,receipt=link;links.nth(i).click()
        # Receipt IDs are JSON arrays with quotes and punctuation. Escape the
        # exact identity as a CSS token rather than interpolating raw JSON.
        escaped=page.evaluate("id=>CSS.escape(id)",receipt["receipt_id"])
        target=box.locator("[data-clause-receipt="+escaped+"]")
        expect(target).to_have_attribute("data-clause-receipt",receipt["receipt_id"])
        expect(target).to_have_attribute("data-clause-linked","true")
        page.screenshot(path=a.evidence/"source-weld-clause.png")
        assert not errors,errors
        (a.evidence/"receipt.json").write_text(json.dumps({"cases":records,"weld_receipt":receipt,"actual_curve_scale":25,"weld_register_ratio":cr["cases"]["G2-ULS"]["ur"],"errors":errors},indent=2));print(json.dumps(records));b.close()
finally:srv.shutdown()
