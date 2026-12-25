"""Actual browser native line loads, selected-case visual samples and lossless split."""
import argparse,functools,hashlib,http.server,json,math,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=srv.serve_forever,daemon=True).start()
errors=[];receipts=[]
try:
    raw=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    raw["interface_loads"]=[];raw["load_combinations"]={};raw["metadata"]["include_self_weight"]=False
    path=a.evidence/"initial.json";path.write_text(json.dumps(raw))
    with sync_playwright() as pw:
        b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"])
        page=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{srv.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
        q("entity-kind").select_option("members");q("entity-id").fill("M");q("find-entity").click()
        page.locator('[data-hud="member-loads-box"]').click()
        box=q("member-loads").locator("[data-line-load-editor]")
        box.locator("summary").click()
        specs=[("L",0,2000,-4,-4),("P",500,1500,-4,-4),("TRAP",500,1500,-2,-6),("ZERO",0,2000,-4,4)]
        for case,start,end,w0,w1 in specs:
            box.get_by_role("button",name="Add native line load").click()
            box.get_by_label("Line start (mm)",exact=True).fill(str(start));box.get_by_label("Line end (mm)",exact=True).fill(str(end))
            box.get_by_label("Line case",exact=True).fill(case)
            box.get_by_label("Line start Y (kN/m)",exact=True).fill(str(w0));box.get_by_label("Line end Y (kN/m)",exact=True).fill(str(w1))
            box.get_by_role("button",name="Apply line load",exact=True).click();expect(q("status")).to_contain_text("Saved line")
        raw=json.loads(q("json").input_value());assert len(raw["member_line_loads"])==4 and not raw["interface_loads"]
        ids={next(iter(l["actions_by_case"])):l["id"] for l in raw["member_line_loads"]}
        raw["load_combinations"]={g:{g+"_"+case:{case:1} for case,*_ in specs} for g in ("ULS","SLS")}
        path=a.evidence/"explicit-line-model.json";path.write_text(json.dumps(raw))
        q("file").set_input_files(path);expect(q("status")).to_contain_text("Draft model loaded")
        q("load-case").select_option("TRAP");page.locator('[data-native-line-load="'+ids["TRAP"]+'"]').first.wait_for(state="visible")
        assert page.locator('[data-layer="native-line-loads"]').first.get_attribute("data-case-count")=="1"
        page.screenshot(path=a.evidence/"native-trapezoid-overlay.png",full_page=True)
        def solve(stage):
            q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
            with page.expect_download(timeout=180000) as download:q("download-result").click()
            path=a.evidence/(stage+"-result.json");download.value.save_as(path);res=json.loads(path.read_text())["result"]
            for case,x0,x1,w0,w1 in specs:
                x0,x1=x0/1000,x1/1000;mid=(x0+x1)/2;wm=(w0+w1)/2
                F=(x1-x0)*(w0+4*wm+w1)/6;M=(x1-x0)*(x0*w0+4*mid*wm+x1*w1)/6
                for group,typ in (("ULS","ULS_combos"),("SLS","SLS_combos")):
                    name=group+"_"+case;reaction=res["reactions"]["A"][typ][name]
                    assert math.isclose(reaction["Fy_kn"],-F,abs_tol=1e-8)
                    assert math.isclose(reaction["Mz_knm"],-M,abs_tol=1e-8)
                    assert res["equilibrium_by_combo"][name]["status"]=="PASS"
            assert res["load_case_coverage"]["status"]=="PASS"
            receipts.append({"stage":stage,"cases":res["load_case_coverage"],"reactions":res["reactions"],"equilibrium":res["equilibrium_by_combo"]})
            return res
        first=solve("unsplit")
        q("staad-open").click();q("staad-preview").click();expect(q("staad-status")).to_contain_text("Preview ready",timeout=180000)
        expect(q("staad-download")).to_be_disabled();q("staad-ack").check()
        for button,file in (("staad-download","native-line.std"),("staad-map","native-line-map.json")):
            with page.expect_download(timeout=180000) as event:q(button).click()
            event.value.save_as(a.evidence/file)
        mapping=json.loads((a.evidence/"native-line-map.json").read_text());std=(a.evidence/"native-line.std").read_bytes()
        assert hashlib.sha256(std).hexdigest()==mapping["std_sha256"]
        assert mapping["source_input_sha256"]==json.loads((a.evidence/"unsplit-result.json").read_text())["input_sha256"]
        assert len(mapping["member_line_loads"])==4 and b" UNI GY " in std and b" TRAP GY " in std and b" CON " not in std

        # Exact canvas split carries each line interval; result remains identical.
        q("entity-kind").select_option("members");q("entity-id").fill("M");q("find-entity").click()
        q("tool").select_option("select");bar=q("mini-toolbar");bar.get_by_role("button",name="Split ▾",exact=True).click();bar.get_by_role("button",name="Midspan",exact=True).click();expect(q("status")).to_contain_text("Split M")
        split=json.loads(q("json").input_value());assert len(split["member_line_loads"])==8 and not split["interface_loads"]
        (a.evidence/"split-model.json").write_text(json.dumps(split))
        second=solve("split")
        assert not errors,errors
        (a.evidence/"receipt.json").write_text(json.dumps({"cases":receipts,"errors":errors},indent=2))
        print(json.dumps({"cases":receipts,"errors":errors}));b.close()
finally:srv.shutdown()
