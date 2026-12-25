"""Actual desktop WASM full-model candidate solves for two industrial models."""
import argparse, functools, http.server, json, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
root=Path(__file__).resolve().parents[1];errors=[];receipts=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q("json").input_value())
        for ix,(filename,ids,variants) in enumerate([
          ("T1_2Tier_Rack_BS5950.json",["RACK1_S2__BEAM_T1","RACK1_S2__BEAM_T2"],["UB 254x146x37","UB 254x146x43"]),
          ("T3_Equipment_Combined_Footing_Plate2D_EC3.json",["BX_S","BX_N"],["UB 254x146x37","UB 305x165x40"])]):
            q("file").set_input_files(root/"data/examples"/filename);expect(q("status")).to_contain_text("Draft model loaded")
            before=model();page.locator('[data-ux-stage="analyze"]').click();page.locator('[data-hud="study-box"]').click()
            details=q("study-editor").get_by_text("3D batch section sizing",exact=True)
            if not details.locator("..").evaluate("(el)=>el.open"):details.click()
            panel=details.locator("..")
            panel.get_by_label("Batch member IDs",exact=True).fill(", ".join(ids))
            panel.get_by_label("Batch target UR",exact=True).fill("0.75")
            select=panel.get_by_label("Batch exact alternatives (select 1–3)",exact=True)
            select.locator('option[value="'+variants[0]+'"]').wait_for(state="attached",timeout=60000)
            select.select_option(variants)
            panel.get_by_role("button",name="Run batch sizing",exact=True).click()
            expect(panel.get_by_role("status")).to_contain_text("Batch sizing ended",timeout=360000)
            assert model()==before, "Study changed current model"
            with page.expect_download(timeout=60000) as ev:panel.get_by_role("button",name="Export batch sizing receipt JSON").click()
            path=a.evidence/(filename.split(".")[0]+"-receipt.json");ev.value.save_as(path);receipt=json.loads(path.read_text())
            rows=receipt["rows"];assert receipt["snapshot"]==before and len(rows)==3
            assert all(r["status"]=="SOLVED" for r in rows),[(r["id"],r["status"],r.get("error")) for r in rows]
            assert len(set(r["receipt"]["inputSha256"] for r in rows))==3
            checks=[]
            for row in rows:
                r=row["receipt"];assert r["signedEquilibriumByCombo"] and r["combinationFactors"]
                assert r["equilibrium"]["status"]=="PASS",r["signedEquilibriumByCombo"]
                assert len(r["selected"])==2
                for k in ["interface_loads","member_line_loads","load_combinations","supports","array_defs","joint_ports","analysis","foundations","sleepers"]:
                    assert row["model"].get(k)==before.get(k),(filename,k)
                checks.append({"id":row["id"],"status":r["status"],"selectedUR":r["selectedMaxUr"],"massKg":r["knownMassKg"],"equilibrium":r["equilibrium"],"deflection":r["deflection"],"inputSha":r["inputSha256"]})
            page.screenshot(path=a.evidence/(filename.split(".")[0]+".png"))
            expect(panel.get_by_role("button",name="Apply Variant 1",exact=True)).to_be_enabled()
            if ix==0:
                panel.get_by_role("button",name="Apply Variant 1",exact=True).click()
                after=model()
                assert all(m["section"]==variants[0] for m in after["members"] if m["id"] in ids)
                assert after["interface_loads"]==before["interface_loads"]
                expect(panel.get_by_role("button",name="Apply Variant 2",exact=True)).to_be_disabled()
                q("undo").click(); assert model()==before, "Undo must restore canonical snapshot"
            else:
                q("method").select_option("p_delta" if q("method").input_value()=="linear" else "linear")
                expect(panel.get_by_role("button",name="Apply Variant 1",exact=True)).to_be_disabled()
            receipts.append({"filename":filename,"ids":ids,"rows":checks,"modelUntouchedDuringStudy":True,"applyUndo":ix==0,"staleGuard":True})
        assert not errors,errors
        (a.evidence/"browser-receipt.json").write_text(json.dumps({"cases":receipts,"browserErrors":errors},indent=2))
        b.close()
finally:s.shutdown()
