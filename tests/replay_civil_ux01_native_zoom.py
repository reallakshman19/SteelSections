"""Actual Chrome desktop page zoom, not CSS zoom or viewport emulation.

Chrome for Testing's extension API applies and reads browser tab zoom. The
temporary extension acts only on this test's localhost tab. No user data or
external browsing is involved.
"""
import argparse
import functools
import http.server
import json
import os
import pathlib
import tempfile
import threading
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--site", type=pathlib.Path, required=True)
parser.add_argument("--evidence", type=pathlib.Path, required=True)
args = parser.parse_args()
out = args.evidence.resolve()
out.mkdir(parents=True, exist_ok=True)
site = args.site.resolve()

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
    functools.partial(Quiet, directory=site))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/web/index.html"
errors, records, joint_records, connection_records, result_records, geometry_records, foundation_records, sleeper_records, report_records, clause_records = [], [], [], [], [], [], [], [], [], []
try:
    with tempfile.TemporaryDirectory(prefix="steel-native-zoom-") as tmp:
        root = pathlib.Path(tmp)
        ext = root / "extension"
        ext.mkdir()
        (ext / "manifest.json").write_text(json.dumps({
            "manifest_version":3, "name":"Local desktop zoom test",
            "version":"1.0", "permissions":["tabs"],
            "host_permissions":["http://127.0.0.1/*"],
            "background":{"service_worker":"zoom.js"}
        }))
        (ext / "zoom.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});\n")
        with sync_playwright() as pw:
            c = pw.chromium.launch_persistent_context(
                str(root / "profile"),
                executable_path=os.environ.get("CHROMIUM_PATH", pw.chromium.executable_path),
                headless=True, no_viewport=True,
                ignore_default_args=["--disable-extensions"],
                args=["--no-sandbox", "--disable-dev-shm-usage", "--window-size=1440,987",
                      f"--disable-extensions-except={ext}", f"--load-extension={ext}"])
            workers = [w for w in c.service_workers if w.url.startswith("chrome-extension://")]
            worker = workers[0] if workers else c.wait_for_event("serviceworker",
                predicate=lambda w:w.url.startswith("chrome-extension://"), timeout=20000)
            page = c.pages[0] if c.pages else c.new_page()
            page.on("pageerror", lambda e:errors.append(str(e)))
            page.goto(url)
            page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')", timeout=120000)
            q = lambda k:page.locator(f'[data-wb="{k}"]')
            page.get_by_role("button",name="3D Workbench",exact=True).click()
            q("example").select_option("T1_2Tier_Rack_BS5950")
            page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
            model = json.loads(q("json").input_value())
            q("solve").click()
            page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Analysis returned')", timeout=180000)
            load = next(l for l in model["interface_loads"] if l["target_type"]=="member")
            page.locator('[data-ux-stage="loads"]').click()
            q("entity-kind").select_option("members")
            q("entity-id").fill(load["target_id"])
            q("find-entity").click()
            page.locator('[data-hud="member-loads-box"]').click()
            baseline = None
            for zoom in (1, 1.25, 1.5):
                actual = worker.evaluate("""async ([url,z])=>{
                    const tabs=await chrome.tabs.query({});
                    const tab=tabs.find(t=>t.url===url);
                    if(!tab)throw Error('missing local test tab');
                    await chrome.tabs.setZoom(tab.id,z);
                    return await chrome.tabs.getZoom(tab.id);
                }""", [url,zoom])
                assert abs(actual-zoom)<1e-8, (actual,zoom)
                if baseline is None:
                    baseline=page.evaluate("devicePixelRatio")
                page.wait_for_function("(expected)=>Math.abs(devicePixelRatio-expected)<0.025",arg=baseline*zoom)
                page.wait_for_timeout(200)
                if zoom>1 and q("palette-hide").is_visible():
                    q("palette-hide").click()
                dims=page.evaluate("""()=>({screen:[innerWidth,innerHeight],
                    outer:[outerWidth,outerHeight],dpr:devicePixelRatio,
                    document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],
                    canvas:document.querySelector('[data-wb=canvas]').getBoundingClientRect().toJSON(),
                    solve:document.querySelector('[data-wb=solve]').getBoundingClientRect().toJSON(),
                    cells:Array.from(document.querySelectorAll('.wb-load-table td'))
                      .map(e=>({width:e.clientWidth,scroll:e.scrollWidth}))})""")
                # Actual browser zoom must shrink CSS viewport and scale DPR;
                # a changed viewport alone is not sufficient.
                if records:
                    assert dims["screen"][0] < records[0]["screen"][0],dims
                assert dims["document"][0] <= dims["screen"][0]+1 and dims["document"][1] <= dims["screen"][1]+1,dims
                assert dims["canvas"]["width"]>240 and dims["canvas"]["height"]>100,dims
                assert 0<=dims["solve"]["y"]<dims["screen"][1],dims
                assert all(x["scroll"]<=x["width"]+2 for x in dims["cells"]),dims
                assert json.loads(q("json").input_value())==model
                if dims["screen"][0] <= 1155:
                    # R3 removes the old horizontal scroll arrows. Test the
                    # replacement access contract, not the removed UI chrome.
                    for selector in ('[data-wb="view-tools"]','.wb-hud-nav'):
                        sizes=page.locator(selector).evaluate("e=>[e.clientWidth,e.scrollWidth]")
                        assert sizes[1]<=sizes[0]+2,(selector,sizes)
                    for key in ("view","fit","load-case","show-grid","plane"):
                        assert q(key).is_visible(),key
                    prior_grid=q("show-grid").is_checked()
                    q("show-grid").set_checked(not prior_grid)
                    q("show-grid").set_checked(prior_grid)
                    search=page.get_by_role("searchbox",name="Search workbench tools")
                    search.fill("point load")
                    assert page.locator('[data-hud="member-loads-box"]').is_visible()
                    search.fill("")
                    assert json.loads(q("json").input_value())==model
                page.screenshot(path=str(out/f"actual-chrome-zoom-{round(100*zoom)}.png"))
                records.append({"requested":zoom,"browser_getZoom":actual,**dims})
                print(json.dumps(records[-1]),flush=True)
                # S04: same real Chrome zoom, actual five-ended rack port.
                page.locator('[data-ux-stage="connections"]').click()
                q("entity-kind").select_option("joint_ports")
                q("entity-id").fill("RACK1_S2__L1")
                q("find-entity").click()
                page.locator('[data-hud="joint-context-box"]').click()
                ctx=q("joint-context")
                ctx.get_by_role("button",name="Inspect RACK1_S2__BEAM_T1 i-end",exact=True).click()
                assert ctx.locator("[data-joint-end]").count()==5
                assert ctx.locator("[data-joint-end='RACK1_S2__BEAM_T1:i'] [data-release-state]").count()==6
                axes=ctx.locator("[data-joint-axes] [data-axis-value]").evaluate_all("cells=>cells.map(c=>Number(c.dataset.axisValue))")
                assert axes==[1,0,0,0,1,0,0,0,1],axes
                ctx.locator("[data-joint-end]").first.scroll_into_view_if_needed()
                joint_dims=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],
                    cells:Array.from(document.querySelectorAll('.wb-joint-topology .wb-joint-dof-grid td, [data-joint-axes] td')).map(e=>({width:e.clientWidth,scroll:e.scrollWidth}))})""")
                assert joint_dims["document"][0]<=joint_dims["screen"][0]+1 and joint_dims["document"][1]<=joint_dims["screen"][1]+1,joint_dims
                assert all(x["scroll"]<=x["width"]+2 for x in joint_dims["cells"]),joint_dims
                assert json.loads(q("json").input_value())==model
                page.screenshot(path=str(out/f"actual-chrome-joint-zoom-{round(100*zoom)}.png"))
                joint_records.append({"requested":zoom,"browser_getZoom":actual,"connected_ends":5,"six_dofs":6,"axes":axes,**joint_dims})
                # S05: actual face editor and partial declared baseplate at the same tab zoom.
                ctx.get_by_role("button",name="Open weld / bolt assessment",exact=True).click()
                q("joint-type").select_option("weld")
                q("joint-plane").select_option("x");q("joint-offset").fill("0,0,0")
                geometry=q("joint-geometry-table")
                geometry.get_by_role("button",name="Add actual weld line").click()
                for i,v in enumerate(["-30","0","30","0"]):geometry.locator("tbody tr input").nth(i).fill(v)
                assert geometry.locator("[data-weld-line]").count()==1
                assert geometry.locator("[data-geometry-handle]").count()==2
                geometry.locator("[data-face-canvas]").scroll_into_view_if_needed()
                fd=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],width:document.querySelector('[data-face-canvas]').getBoundingClientRect().width})""")
                assert fd["document"][0]<=fd["screen"][0]+1 and fd["document"][1]<=fd["screen"][1]+1 and fd["width"]>180,fd
                page.screenshot(path=str(out/f"actual-chrome-face-zoom-{round(100*zoom)}.png"))
                # Open the exact support's existing detail; missing count/edge must stay missing.
                support=model["supports"][0]
                q("entity-kind").select_option("supports");q("entity-id").fill(support["id"]);q("find-entity").click()
                page.locator('[data-hud="inspector-box"]').click()
                q("inspector").get_by_role("button",name="Open graphical baseplate detail",exact=True).click()
                bp=q("baseplate-detail");assert bp.locator("[data-baseplate-outline]").count()==1
                assert bp.locator("[data-baseplate-anchor]").count()==0
                bp.locator("[data-baseplate-svg]").scroll_into_view_if_needed()
                pd=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],width:document.querySelector('[data-baseplate-svg]').getBoundingClientRect().width})""")
                assert pd["document"][0]<=pd["screen"][0]+1 and pd["document"][1]<=pd["screen"][1]+1 and pd["width"]>180,pd
                assert json.loads(q("json").input_value())==model
                page.screenshot(path=str(out/f"actual-chrome-baseplate-zoom-{round(100*zoom)}.png"))
                connection_records.append({"requested":zoom,"browser_getZoom":actual,"draft_weld_lines":1,"draft_handles":2,"undeclared_anchors_not_drawn":True,"face":fd,"baseplate":pd})
                # S06: actual current T1 result register at the same native zoom.
                page.locator('[data-ux-stage="review"]').click()
                page.locator('[data-hud="results-box"]').click()
                ex=q("results-explorer")
                ex.get_by_label("Review scope").select_option("Steel member")
                ex.get_by_label("Review severity").select_option("review")
                assert ex.locator('[data-review-row]').count()==36
                first=ex.locator('[data-review-row]').first
                assert first.get_attribute("data-review-row")=="RACK1_S2__BEAM_T2"
                first.get_by_role("button").click()
                assert q("entity-id").input_value()=="RACK1_S2__BEAM_T2"
                assert ex.get_by_label("Member action combination").input_value()=="U1"
                ex.locator("[data-review-domain=deflection]").scroll_into_view_if_needed()
                assert ex.locator("[data-review-domain=deflection]").get_attribute("data-review-status")=="FAIL"
                rd=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],table:document.querySelector('.wb-review-table-scroll').getBoundingClientRect().toJSON(),cells:Array.from(document.querySelectorAll('.wb-review-table-scroll td,.wb-review-table-scroll th')).map(e=>({width:e.clientWidth,scroll:e.scrollWidth}))})""")
                assert rd["document"][0]<=rd["screen"][0]+1 and rd["document"][1]<=rd["screen"][1]+1,rd
                assert rd["table"]["width"]>180 and all(r["scroll"]<=r["width"]+2 for r in rd["cells"]),rd
                assert json.loads(q("json").input_value())==model
                page.screenshot(path=str(out/f"actual-chrome-results-zoom-{round(100*zoom)}.png"))
                result_records.append({"requested":zoom,"browser_getZoom":actual,"steel_review_rows":36,"top_member":"RACK1_S2__BEAM_T2","governing":"U1","deflection":"FAIL",**rd})
                # Actual clause selection keyboard route at real browser zoom.
                clause=ex.locator('[data-clause-register="true"]')
                shear=clause.locator('[data-clause-check="BS.SHEAR"][data-clause-case="U1"]')
                assert shear.count()==1
                select=shear.locator("button");select.scroll_into_view_if_needed();select.focus();select.press("Enter")
                assert shear.get_attribute("data-clause-linked")=="true"
                assert shear.locator("button").evaluate("b=>document.activeElement===b")
                assert clause.locator('[data-clause-input][data-clause-input-field="section"]').get_attribute("aria-pressed")=="true"
                assert json.loads(q("json").input_value())==model
                cd=page.evaluate("()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],width:document.querySelector('[data-clause-register]').getBoundingClientRect().width})")
                assert cd["document"][0]<=cd["screen"][0]+1 and cd["document"][1]<=cd["screen"][1]+1 and cd["width"]>180,cd
                page.screenshot(path=str(out/f"actual-chrome-clause-zoom-{round(100*zoom)}.png"))
                clause_records.append({"requested":zoom,"browser_getZoom":actual,"exact_clause":"BS.SHEAR","case":"U1","keyboard_reverse_link":True,"model_unchanged":True,**cd})
                # S07: exact staged array geometry at native Chrome zoom.
                page.locator('[data-ux-stage="model"]').click();page.locator('[data-hud="arrays-box"]').click()
                q("arr-id").fill("RACK1");q("arr-load-settings").click()
                q("arr-stations").fill("0,4.5,10,14,18");q("arr-preview").click()
                review=q("arr-review");assert review.is_visible()
                assert q("arr-apply-preview").is_enabled()
                review.get_by_label("Preview exact array station").select_option(label="RACK1_S5 · 18 m · linked")
                cross=review.locator('[data-geometry-diagram="Selected station cross-section"]')
                longitudinal=review.locator('[data-geometry-diagram="Longitudinal exact station and ties"]')
                assert cross.locator("[data-preview-member]").count()==6
                longitudinal.scroll_into_view_if_needed()
                ghost=page.locator('[data-layer="geometry-preview"]').first
                page.wait_for_function("document.querySelectorAll('[data-layer=geometry-preview] [data-ghost-change=added]').length >= 10")
                assert ghost.locator('[data-ghost-change="added"]').count()==10
                gd=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],cross:document.querySelector('[data-geometry-diagram="Selected station cross-section"]').getBoundingClientRect().width,longitudinal:document.querySelector('[data-geometry-diagram="Longitudinal exact station and ties"]').getBoundingClientRect().width})""")
                assert gd["document"][0]<=gd["screen"][0]+1 and gd["document"][1]<=gd["screen"][1]+1 and gd["cross"]>180 and gd["longitudinal"]>180,gd
                assert json.loads(q("json").input_value())==model
                page.screenshot(path=str(out/f"actual-chrome-array-preview-zoom-{round(100*zoom)}.png"))
                geometry_records.append({"requested":zoom,"browser_getZoom":actual,"ghost_additions":10,"cross_members":6,"model_unchanged":True,**gd})
                q("arr-stations").fill("0,4.5,10,14")
                # S08: exact selected combined foundation and returned contact at the same native zoom.
                q("entity-kind").select_option("foundations");q("entity-id").fill("F_COMB_0");q("find-entity").click()
                f=q("foundation-detail");assert f.is_visible()
                assert f.locator("[data-pedestal-id]").count()==2
                assert f.locator("[data-contact-polygon]").count()==1
                assert f.locator("[data-site-freshness]").get_attribute("data-site-freshness")=="CURRENT_RESULT"
                f.locator('[data-site-diagram="Foundation XZ plan"]').scroll_into_view_if_needed()
                fd=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],plan:document.querySelector('[data-site-diagram="Foundation XZ plan"]').getBoundingClientRect().width,elevation:document.querySelector('[data-site-diagram="Foundation X-Y elevation"]').getBoundingClientRect().width})""")
                assert fd["document"][0]<=fd["screen"][0]+1 and fd["document"][1]<=fd["screen"][1]+1 and fd["plan"]>180 and fd["elevation"]>180,fd
                assert json.loads(q("json").input_value())==model
                page.screenshot(path=str(out/f"actual-chrome-foundation-zoom-{round(100*zoom)}.png"))
                foundation_records.append({"requested":zoom,"browser_getZoom":actual,"pedestals":2,"contact":True,"model_unchanged":True,**fd})
                # S09: compare explicit elastic identities, then search every canonical member.
                page.locator('[data-ux-stage="model"]').click();page.locator('[data-hud="section-catalogue-box"]').click()
                cat=q("section-catalogue")
                cat.get_by_role("button",name="Clear comparison").click()
                cat.get_by_label("Source / eligibility").select_option("elastic")
                for key in ("HEA 160","UPN 100"):
                    cat.locator('[data-cat=body] button').filter(has_text=key).click()
                    cat.get_by_role("button",name="Add selected to comparison").click()
                comparison=cat.get_by_label("Section comparison")
                assert comparison.locator("thead th").count()==3
                comparison.scroll_into_view_if_needed()
                cd=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],width:document.querySelector('[data-cat=comparison]').getBoundingClientRect().width})""")
                assert cd["document"][0]<=cd["screen"][0]+1 and cd["document"][1]<=cd["screen"][1]+1 and cd["width"]>180,cd
                page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="schedule-report-box"]').click()
                report=q("schedule-report")
                assert "36 physical spans verified" in report.inner_text()
                assert "Compiled FE subedges: Not available" not in report.inner_text()
                member=report.locator("details").filter(has_text="Member segments (36)")
                member.locator("summary").click()
                member.get_by_label("Search Member segments").fill(model["members"][-1]["id"])
                assert member.locator("tbody tr").count()==1
                member.locator("tbody tr").scroll_into_view_if_needed()
                md=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],width:document.querySelector('[data-wb=schedule-report] .table-wrap').getBoundingClientRect().width})""")
                assert md["document"][0]<=md["screen"][0]+1 and md["document"][1]<=md["screen"][1]+1 and md["width"]>180,md
                assert json.loads(q("json").input_value())==model
                page.screenshot(path=str(out/f"actual-chrome-report-zoom-{round(100*zoom)}.png"))
                report_records.append({"requested":zoom,"browser_getZoom":actual,"comparison_records":2,"searched_rows":1,"model_unchanged":True,"comparison":cd,"report":md})
                # Restore original load route for the next native-zoom check.
                page.locator('[data-ux-stage="loads"]').click()
                q("entity-kind").select_option("members")
                q("entity-id").fill(load["target_id"])
                q("find-entity").click()
                page.locator('[data-hud="member-loads-box"]').click()
            # Explicit separate T2 model solve; native zoom on actual RC and steel sleeper detail.
            q("example").select_option("T2_Mixed_Sleeper_Corridor_EC3")
            page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype')")
            t2=json.loads(q("json").input_value())
            q("solve").click();page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Analysis returned')",timeout=180000)
            for zoom in (1,1.25,1.5):
                actual=worker.evaluate("""async ([url,z])=>{const tabs=await chrome.tabs.query({});const t=tabs.find(x=>x.url===url);await chrome.tabs.setZoom(t.id,z);return await chrome.tabs.getZoom(t.id);}""",[url,zoom])
                assert abs(actual-zoom)<1e-8
                page.wait_for_function("(expected)=>Math.abs(devicePixelRatio-expected)<0.025",arg=baseline*zoom)
                for sid in ("SL_PED_RC","SL_PED_STL"):
                    q("entity-kind").select_option("sleepers");q("entity-id").fill(sid);q("find-entity").click()
                    sl=q("sleeper-detail");assert sl.is_visible()
                    assert sl.locator("[data-sleeper-pedestal]").count()==2
                    assert sl.locator('[data-boundary-state="?"]').count()==6
                    assert sl.locator("[data-site-freshness]").get_attribute("data-site-freshness")=="CURRENT_RESULT"
                    sl.locator('[data-site-diagram="Sleeper longitudinal elevation"]').scroll_into_view_if_needed()
                    sd=page.evaluate("""()=>({screen:[innerWidth,innerHeight],document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],width:document.querySelector('[data-site-diagram="Sleeper longitudinal elevation"]').getBoundingClientRect().width})""")
                    assert sd["document"][0]<=sd["screen"][0]+1 and sd["document"][1]<=sd["screen"][1]+1 and sd["width"]>180,sd
                    assert json.loads(q("json").input_value())==t2
                    page.screenshot(path=str(out/f"actual-chrome-{sid}-zoom-{round(100*zoom)}.png"))
                    sleeper_records.append({"requested":zoom,"browser_getZoom":actual,"id":sid,"pedestals":2,"unspecified_symbols":6,"model_unchanged":True,**sd})
            assert not errors,errors
            (out/"actual-zoom-receipt.json").write_text(json.dumps({
                "checks":records,"joint_checks":joint_records,"connection_checks":connection_records,"result_checks":result_records,"clause_checks":clause_records,"geometry_checks":geometry_records,"foundation_checks":foundation_records,"sleeper_checks":sleeper_records,"report_checks":report_records,"model_unchanged":True,"page_errors":errors,
                "method":"chrome.tabs.setZoom/getZoom, DPR and CSS viewport verified; no CSS zoom or viewport override"
            },indent=2))
            c.close()
finally:
    server.shutdown()
