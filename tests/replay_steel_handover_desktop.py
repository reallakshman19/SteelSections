"""Actual browser Steel handover: geometry, solved demand, export, stale guard."""
import argparse,csv,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start();errors=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]');steel=lambda k:page.locator(f'[data-uxml-steel="{k}"]')
        root=Path(__file__).resolve().parents[1];model=root/"data/examples/T1_2Tier_Rack_BS5950.json"
        q("file").set_input_files(model.resolve());expect(q("status")).to_contain_text("Draft model loaded")
        original=json.loads(q("json").input_value())
        def select():
            page.locator('[data-ux-stage="review"]').click();page.locator('[data-hud="uxml-steel-panel"]').click()
            expect(steel("preview")).to_be_visible()
        def export(key,name):
            dest=a.evidence/name
            with page.expect_download(timeout=120000) as ev:steel(key).click()
            ev.value.save_as(dest);return dest
        select();steel("preview").click();expect(steel("status")).to_contain_text("GEOMETRY_ONLY",timeout=60000)
        draft=json.loads(export("json","geometry-receipt.json").read_text())
        assert draft["schema"]=="steel-sections/steel-handover-v1" and len(draft["members"])==len(original["members"])
        assert not draft["endActions"] and not draft["stationActions"]
        assert draft["quantityTotals"]["knownLength"]>0
        expect(steel("plan")).to_be_visible();page.screenshot(path=a.evidence/"geometry-only.png")
        q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
        select();expect(steel("json")).to_be_disabled()
        steel("preview").click();expect(steel("status")).to_contain_text("SOURCE_BOUND_STEEL_HANDOVER_NOT_DESIGN_APPROVAL",timeout=60000)
        solved=json.loads(export("json","solved-receipt.json").read_text())
        assert len(solved["endActions"])>0 and len(solved["stationActions"])>0 and solved["resultInputSha256"]
        assert solved["quantityTotals"]["knownLength"]==draft["quantityTotals"]["knownLength"]
        for key in ("members","mto","actions","connections","svg"):
            path=export(key,"steel-"+key+(".svg" if key=="svg" else ".csv"))
            assert path.stat().st_size>30
        page.screenshot(path=a.evidence/"source-bound.png")
        assert json.loads(q("json").input_value())==original
        q("method").select_option("linear" if q("method").input_value()=="p_delta" else "p_delta");expect(steel("json")).to_be_disabled()
        # Actual benchmark icon controls: named equilibrium PASS does not make
        # the B5-03 unstable frame valid for reuse. B5-02 is the non-failed review-only control (the production frame contract deliberately never claims a qualified PASS).
        verdicts=[]
        for cid in ("B5-02","B5-03"):
            q("benchmark-icon").click()
            panel=q("project-settings").locator("[data-bentley-register]")
            expect(panel.get_by_label("Bentley benchmark").locator("option")).to_have_count(5,timeout=60000)
            panel.get_by_label("Bentley benchmark").select_option(cid)
            page.once("dialog",lambda d:d.accept())
            panel.get_by_role("button",name=f"Load {cid} benchmark",exact=True).click()
            expected_model=json.loads((root/"data"/"benchmarks"/(cid+"-public-model.json")).read_text())
            try:page.wait_for_function("(id)=>JSON.parse(document.querySelector('[data-wb=json]').value).project_id===id",arg=expected_model["project_id"],timeout=60000)
            except Exception:
                print("Benchmark load status:",panel.locator(":scope > [role=status]").inner_text(),flush=True);page.screenshot(path=a.evidence/(cid+"-load-failed.png"));raise
            q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            with page.expect_download(timeout=120000) as ev:q("download-result").click()
            full=a.evidence/(cid+"-analysis.json");ev.value.save_as(full)
            result=json.loads(full.read_text())["result"]
            assert all(v["status"]=="PASS" for v in result["equilibrium_by_combo"].values()),cid
            frame=result["frame_analysis_status"];steel_verdict=result["steel_design"]["status"]
            assert frame==("FAIL" if cid=="B5-03" else "REVIEW"),(cid,frame)
            select();steel("preview").click();expect(steel("status")).to_contain_text("SOURCE_BOUND_STEEL_HANDOVER_NOT_DESIGN_APPROVAL",timeout=60000)
            captured=json.loads(export("json",cid+"-steel.json").read_text())
            csv_path=export("actions",cid+"-actions.csv")
            with csv_path.open(encoding="utf-8",newline="") as f:rows=list(csv.DictReader(f))
            assert rows and len(rows)==len(captured["endActions"])+len(captured["stationActions"])
            disposition="DIAGNOSTIC_ONLY_FRAME_OR_EQUILIBRIUM_NOT_PASS" if frame=="FAIL" else "REVIEW_ONLY_NOT_DESIGN_APPROVAL"
            for row in rows:
                assert row["equilibrium"]=="PASS" and row["frame analysis status"]==frame and row["steel design status"]==steel_verdict and row["reuse disposition"]==disposition
                if row["kind"]=="NODAL_MEMBER_END":
                    vals=result["member_local_end_actions"][row["named combination"]][row["member"]]
                    v=vals[:6] if row["end"]=="i" else vals[6:]
                    cols=("nodal Fx kN","local Fy kN","local Fz kN","local Mx kNm","local My kNm","local Mz kNm")
                    assert all(float(row[col])==n for col,n in zip(cols,v)),(cid,row)
            verdicts.append({"case":cid,"frame":frame,"steel":steel_verdict,"equilibrium":"PASS","reuse_disposition":disposition,"action_rows":len(rows)})
            page.screenshot(path=a.evidence/(cid+"-steel-verdict.png"))
        assert not errors,errors
        (a.evidence/"browser-receipt.json").write_text(json.dumps({"model":original["project_id"],"members":len(solved["members"]),
            "end_vectors":len(solved["endActions"]),"station_samples":len(solved["stationActions"]),"connection_interfaces":len(solved["connections"]),
            "result_input_sha256":solved["resultInputSha256"],"verdict_controls":verdicts,"geometry_only":True,"stale_guard":True,"six_downloads":True,"page_errors":errors},indent=2))
        b.close()
finally:s.shutdown()
