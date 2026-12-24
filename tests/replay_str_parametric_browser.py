"""Desktop-only actual static WASM study; each plotted row is a real solve."""
import argparse, json, os, csv, math
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--site",type=Path,required=True)
    parser.add_argument("--evidence",type=Path,required=True)
    args=parser.parse_args(); args.evidence.mkdir(parents=True,exist_ok=True)
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*args): pass
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=args.site))
    Thread(target=server.serve_forever,daemon=True).start()
    errors=[]; receipt={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox"])
        ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        q=lambda id:page.locator(f'[data-wb="{id}"]')
        model=lambda:json.loads(q("json").input_value())
        try:
            page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
            page.get_by_role("button",name="3D Workbench",exact=True).click()
            q("new-model").click()
            q("draw-section").locator('option[value="PFC 150x75x18"]').wait_for(state="attached",timeout=60000)
            q("draw-section").select_option("PFC 150x75x18")
            q("generic-shapes").get_by_label("Repository quick shape").select_option("FLOOR_L")
            quick=q("generic-shape-editor")
            quick.get_by_label("Height H (mm)",exact=True).fill("500")
            quick.get_by_label("Length L (mm)",exact=True).fill("1000")
            quick.get_by_label("Host idealization").select_option("fixed")
            quick.get_by_label("Station from i (mm)",exact=True).fill("250")
            quick.get_by_label("FY (kN)",exact=True).fill("-2")
            quick.get_by_text("Applicability & local checks (optional)",exact=True).click()
            quick.get_by_text("Quick-shape dimensional limit",exact=True).click()
            quick.get_by_label("Quick-shape dimension",exact=True).select_option("H_mm")
            quick.get_by_label("Criterion direction",exact=True).select_option("maximum")
            quick.get_by_label("Project-specific limit (mm)",exact=True).fill("550")
            quick.get_by_label("Source and criterion reference",exact=True).first.fill("Illustrative test-only project limit; not code")
            quick.get_by_text("Local flange / plate strip bending",exact=True).click()
            strip=quick.get_by_text("Local flange / plate strip bending",exact=True).locator("..")
            strip.get_by_label("Thickness from exact section role (optional)",exact=True).select_option("beam")
            strip.get_by_label("Section thickness property",exact=True).select_option("T")
            strip.get_by_label("Manual signed strip-normal force (kN)",exact=True).fill("-2")
            strip.get_by_label("Effective strip width (mm)",exact=True).fill("100")
            strip.get_by_label("Load lever from support face (mm)",exact=True).fill("50")
            strip.get_by_label("Applicable allowable bending stress (MPa)",exact=True).fill("90")
            strip.get_by_label("Source and criterion reference",exact=True).fill("Synthetic explicit strip test limit")
            expect(strip.get_by_role("status")).to_contain_text("Stress: 60 MPa")
            quick.get_by_role("button",name="Create & study H/L",exact=True).click()
            p=q("study-editor")
            expect(p.get_by_role("button",name="Run study")).to_be_visible()
            before=model()
            rec=before["metadata"]["parametric_recipes"][0]
            assert rec["params"]=={"H_mm":500,"L_mm":1000}
            assert rec["applicability"]["shape_dimension"]["limit_mm"]==550
            assert rec["loadDatumById"]=={"PL-1":"member-i"}
            assert rec["applicability"]["plate_strip"]["thickness_role"]=="beam"
            p.get_by_text("Applicability & local checks (optional)",exact=True).click()
            p.get_by_text("Local flange / plate strip bending",exact=True).click()
            local=p.get_by_text("Local flange / plate strip bending",exact=True).locator("..")
            key=json.dumps(["PL-1","D","FY"],separators=(",",":"))
            local.get_by_label("Force from actual case/load component (optional)",exact=True).select_option(key)
            expect(local.get_by_role("status")).to_contain_text("Stress: 60 MPa")
            expect(local.get_by_label("Manual signed strip-normal force (kN)")).to_be_disabled()
            page.screenshot(path=str(args.evidence/"00-mapped-local-strip.png"))
            p.get_by_text("Applicability & local checks (optional)",exact=True).click()
            # Three explicit H and L values x two exact beam choices.
            p.get_by_label("Height H values (mm)",exact=True).fill("400,500,600")
            p.get_by_label("Length L values (mm)",exact=True).fill("800,1000,1200")
            p.get_by_text("Optional section sizing",exact=True).click()
            p.get_by_label("Vary section role",exact=True).select_option("beam")
            p.get_by_label("Exact catalogue alternative",exact=True).select_option("UB 203x133x25")
            p.get_by_role("button",name="Add section alternative").click()
            page.screenshot(path=str(args.evidence/"01-study-input.png"))
            p.get_by_role("button",name="Run study",exact=True).click()
            expect(p.get_by_text("18/18 solved",exact=False)).to_be_visible(timeout=240000)
            assert model()==before
            assert p.get_by_role("button",name="Apply Study-9",exact=True).is_disabled() # H500 L1000 baseline
            rows=p.locator("tbody tr")
            assert rows.count()==18
            for i in range(18):assert "PASS (4)" in rows.nth(i).inner_text()
            assert "ABOVE_ENTERED_MAXIMUM" in rows.nth(12).inner_text()
            assert "MEETS_ENTERED_LIMIT" in rows.nth(0).inner_text()
            assert "MEETS_ENTERED_LIMIT UR 0.666667" in rows.nth(0).inner_text()
            assert "ABOVE_ENTERED_MAXIMUM UR 1.09577" in rows.nth(1).inner_text()
            study_table_y=p.locator(".wb-study-scroll").bounding_box()["y"]
            assert study_table_y<650,study_table_y
            page.screenshot(path=str(args.evidence/"02-study-initial-layout.png"))
            coverage=[row.locator("td").nth(2).inner_text() for row in rows.all()]
            assert any("Failed screen / criterion" in x for x in coverage)
            assert any("Incomplete / not evaluated" in x for x in coverage)
            p.get_by_label("Candidate coverage filter").select_option("2")
            assert rows.count()==coverage.count("Failed screen / criterion")
            assert all("Failed screen / criterion" in row.inner_text() for row in rows.all())
            p.get_by_label("Candidate coverage filter").select_option("all")
            p.get_by_label("Compare rows by").select_option("mass")
            ordered=[row.locator("td").nth(2).inner_text() for row in rows.all()]
            ranks={"Screen reviewed — not approval":0,"Incomplete / not evaluated":1,"Failed screen / criterion":2,"Not solved / held":3}
            assert [ranks[x] for x in ordered]==sorted(ranks[x] for x in ordered)
            p.get_by_label("Compare rows by").select_option("grid")
            assert model()==before
            page.screenshot(path=str(args.evidence/"02-study-results.png"))
            with page.expect_download() as dl:p.get_by_role("button",name="Export study summary CSV").click()
            dl.value.save_as(args.evidence/"study.csv")
            with (args.evidence/"study.csv").open() as f:record=list(csv.DictReader(f))
            assert len(record)==18
            assert all(row["Status"]=="SOLVED" and row["Equilibrium"]=="PASS" for row in record)
            # Apply first candidate; station still 250 mm from member i, not scaled.
            p.get_by_role("button",name="Apply Study-1",exact=True).click()
            after=model(); r=after["metadata"]["parametric_recipes"][0]
            assert r["params"]=={"H_mm":400,"L_mm":800}
            assert r["applicability"]["plate_strip"]["force_ref"]==key
            load=after["interface_loads"][0]
            assert math.isclose(load["station_ratio"]*800,250,abs_tol=1e-7)
            assert load["actions_by_case"]==before["interface_loads"][0]["actions_by_case"]
            assert [m["id"] for m in after["members"]]==[m["id"] for m in before["members"]]
            q("undo").click(); assert model()==before
            q("redo").click(); assert model()==after
            # Saved source/criteria survives actual export/reopen.
            with page.expect_download() as dl:q("save").click()
            dl.value.save_as(args.evidence/"candidate.json")
            q("file").set_input_files(args.evidence/"candidate.json")
            expect(q("status")).to_contain_text("Draft model loaded")
            assert model()==after
            page.locator('[data-hud="study-box"]').click()
            expect(p.get_by_label("Height H values (mm)")).to_have_value("400")
            p.get_by_text("Applicability & local checks (optional)",exact=True).click()
            p.get_by_text("Quick-shape dimensional limit",exact=True).click()
            expect(p.get_by_label("Project-specific limit (mm)")).to_have_value("550")
            # Shortening below the actual load station is held, not clamped.
            # Use explicit manual strip inputs to challenge the previous misleading
            # result on an unbuilt candidate. Keep the mapped thickness; manually
            # enter the same raw force. Both input records must survive export.
            p.get_by_text("Local flange / plate strip bending",exact=True).click()
            held_strip=p.get_by_text("Local flange / plate strip bending",exact=True).locator("..")
            held_strip.get_by_label("Force from actual case/load component (optional)",exact=True).select_option("")
            held_strip.get_by_label("Manual signed strip-normal force (kN)",exact=True).fill("-2")
            expect(held_strip.get_by_role("status")).to_contain_text("Stress: 60 MPa")
            p.get_by_label("Length L values (mm)").fill("100,800")
            p.get_by_role("button",name="Run study",exact=True).click()
            expect(p.get_by_text("1/2 solved",exact=False)).to_be_visible(timeout=180000)
            expect(p.locator("tbody tr").first).to_contain_text("outside the candidate span")
            held=p.locator("tbody tr").first
            expect(held).to_contain_text("NOT EVALUATED — candidate not built")
            assert "MEETS_ENTERED_LIMIT" not in held.inner_text()
            assert p.get_by_role("button",name="Apply Study-1",exact=True).is_disabled()
            expect(p.locator("tbody tr").nth(1)).to_contain_text("MEETS_ENTERED_LIMIT UR 0.666667")
            with page.expect_download() as dl:p.get_by_role("button",name="Export study summary CSV").click()
            dl.value.save_as(args.evidence/"held-row.csv")
            with (args.evidence/"held-row.csv").open() as f:held_records=list(csv.DictReader(f))
            assert held_records[0]["Status"]=="HELD"
            assert held_records[0]["Local criteria"]=="NOT EVALUATED — candidate not built"
            assert json.loads(held_records[0]["Local calculation receipts"])=={}
            assert json.loads(held_records[0]["Criteria inputs / source"])["plate_strip"]["strip_force_kn"]==-2
            assert json.loads(held_records[1]["Local calculation receipts"])["plate_strip"]["ur"]>0
            page.screenshot(path=str(args.evidence/"03-held-row-no-receipt.png"))
            assert model()==after
            # A cold worker cancellation stops unsolved rows and never mutates the project.
            q("cancel").click()
            p.get_by_text("Study inputs & optional criteria",exact=True).click()
            p.get_by_label("Height H values (mm)").fill("400,500,600")
            p.get_by_label("Length L values (mm)").fill("800,900,1000,1100,1200,1300")
            p.get_by_role("button",name="Run study",exact=True).click()
            p.get_by_role("button",name="Cancel study",exact=True).click()
            expect(p.get_by_text("Study cancelled.",exact=True)).to_be_visible(timeout=180000)
            assert model()==after
            assert p.locator("tbody tr").count()==18
            assert p.locator("tbody tr").filter(has_text="NOT_RUN").count()>0
            # A canonical edit invalidates the study and prevents apply.
            q("method").select_option("p_delta")
            expect(p.get_by_text("STALE",exact=False)).to_be_visible()
            assert p.get_by_role("button",name="Apply Study-2",exact=True).is_disabled()
            # Undo restores previous method but the old study is still stale.
            q("undo").click();assert model()==after
            assert p.get_by_role("button",name="Apply Study-2",exact=True).is_disabled()
            assert not errors,errors
            receipt={"18_real_worker_solves":18,"coverage_classification":coverage,"coverage_ranked":True,"study_table_y_px":study_table_y,"equilibrium_combinations":72,"baseline_not_applied":True,"candidate_station_mm":250,"source_criterion_rechecked":True,"mapped_strip_recalculated_for_section_alternative":True,"undo_redo_exact":True,"restore_exact":True,"held_shortening":True,"held_manual_criteria_input_preserved_no_receipt":True,"cancelled_without_mutation":True,"stale_apply_disabled":True,"page_errors":errors}
        except Exception:
            page.screenshot(path=str(args.evidence/"failure.png"))
            print("STATUS",q("status").text_content(),"STUDY",q("study-editor").inner_text(),"ERRORS",errors,flush=True)
            raise
        finally:browser.close()
    server.shutdown()
    (args.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))
if __name__=="__main__": main()
