"""Desktop ROI authoring, visual result and reporting replay on an actual static/WASM build."""
import argparse,csv,io,json,math,os
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect

def main():
    p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--base-model",type=Path,required=True)
    a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=a.site.resolve()));Thread(target=server.serve_forever,daemon=True).start()
    checks=[];errors=[]
    model0=json.loads(a.base_model.read_text()); model0["interface_loads"]=[]
    beam=model0["members"][0]; mid=beam["id"];A=beam["ni_port"];B=beam["nj_port"]
    close=lambda x,y: len(x)==len(y) and all(math.isclose(a,b,abs_tol=1e-8,rel_tol=1e-10) for a,b in zip(x,y))
    try:
      with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True);page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda f:page.locator(f'[data-wb="{f}"]')
        model=lambda:json.loads(q("json").input_value())
        def nav(k):page.locator('[data-hud="'+k+'"]').click()
        def select(k,i):q("entity-kind").select_option(k);q("entity-id").fill(i);q("find-entity").click()
        def upload(m,label="roi.json"):
            q("file").set_input_files({"name":label,"mimeType":"application/json","buffer":json.dumps(m).encode()})
            expect(q("status")).to_contain_text("Draft model loaded",timeout=30000)
        def solve(name):
            q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
            with page.expect_download() as d:q("download-result").click()
            d.value.save_as(a.evidence/name);r=json.loads((a.evidence/name).read_text())["result"]
            assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
            return r
        upload(model0);nav("bulk-load-box");q("hud-wide").click();box=q("bulk-load-register")
        headers=["member_id","load_id","load_name","from_end","station_mm","interface_kind","action_reference","ecc_x_mm","ecc_y_mm","ecc_z_mm","case","FX","FY","FZ","MX","MY","MZ"]
        rows=[[mid,"P1","Large pipe","i","500","shoe","target","0","0","0","D","","-10","","","",""],[mid,"P1","Large pipe","i","500","shoe","target","0","0","0","T","","0","","","",""],[mid,"P2","Small bore","i","1560","shoe","target","0","0","0","D","","-3","","","",""],[mid,"P3","Far end invalid","i","2100","shoe","target","0","0","0","D","","-1","","","",""]]
        paste=io.StringIO();w=csv.writer(paste,delimiter="\t",lineterminator="\n");w.writerow(headers);w.writerows(rows)
        box.get_by_label("Paste Excel TSV or CSV").fill(paste.getvalue());box.get_by_role("button",name="Preview register").click()
        expect(box.get_by_text("3 valid · 1 held",exact=True)).to_be_visible()
        box.get_by_label("Apply register line 2",exact=True).check()
        expect(box.get_by_label("Apply register line 3",exact=True)).to_be_checked()
        expect(box.get_by_text("2 rows / 1 named loads selected",exact=True)).to_be_visible()
        box.get_by_label("Apply register line 3",exact=True).uncheck()
        expect(box.get_by_label("Apply register line 2",exact=True)).not_to_be_checked()
        box.get_by_role("button",name="Select all valid rows").click();page.screenshot(path=str(a.evidence/"01-pipe-register.png"))
        box.get_by_role("button",name="Apply selected valid rows").click()
        expect(box.get_by_text("0 valid · 1 held",exact=True)).to_be_visible()
        assert len(model()["interface_loads"])==2
        assert set(model()["interface_loads"][0]["actions_by_case"])=={"D","T"}
        original=model();assert close(original["interface_loads"][0]["xyz_m"],[4.5,0,0]) and close(original["interface_loads"][1]["xyz_m"],[5.56,0,0])
        checks.append({"H2":"two named loads applied with all cases, invalid held row retained","load_positions_mm":[500,1560]});q("hud-wide").click()
        # Visual preflight must flag intentionally independent coincident ports.
        nav("create-member-box");f=q("create-member-editor")
        for key,value in {"i X (mm)":"4000","i Y (mm)":"0","i Z (mm)":"0","j X (mm)":"4000","j Y (mm)":"0","j Z (mm)":"1000"}.items():f.get_by_label(key,exact=True).fill(value)
        f.get_by_label("Section designation",exact=True).select_option("UB 203x133x25");f.get_by_role("button",name="Create exact member").click()
        nav("health-box");health=q("health-register")
        expect(health.get_by_text("WARNING · COINCIDENT INDEPENDENT PORTS",exact=True)).to_be_visible()
        expect(health.get_by_text("WARNING · UNRESTRAINED COMPONENT",exact=True)).to_be_visible()
        page.screenshot(path=str(a.evidence/"02-model-health.png"))
        health.get_by_role("button",name="Inspect "+A,exact=True).first.click()
        expect(q("selection")).to_contain_text(A)
        q("undo").click();assert model()==original
        checks.append({"H3":"coincident independent ports and unsupported disconnected component flagged; click selected exact ID; undo restored"})
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        r=solve("03-two-loads-result.json")
        assert close([r["reactions"][A]["ULS_combos"]["U1"]["Fy_kn"],r["reactions"][B]["ULS_combos"]["U1"]["Fy_kn"]],[8.16,4.84])
        select("members",mid);nav("results-box");ex=q("results-explorer")
        ex.get_by_label("Result overlay").select_option("utilization")
        expect(page.locator('[data-layer="result-overlay"]').first.locator('[data-result-kind="pass"]')).to_have_count(1)
        expect(ex.get_by_label("Diagram component")).to_be_visible();ex.get_by_label("Diagram component").select_option("5")
        page.screenshot(path=str(a.evidence/"03-result-explorer.png"))
        ex.get_by_label("Result overlay").select_option("deflection");page.screenshot(path=str(a.evidence/"04-deflection-overlay.png"))
        ex.get_by_label("Result overlay").select_option("reactions");select("supports",original["supports"][0]["id"])
        expect(ex.get_by_text("Joint / support "+A,exact=True)).to_be_visible()
        page.screenshot(path=str(a.evidence/"05-reaction-overlay.png"))
        checks.append({"H1":"actual ULS signed stations, utilization, displaced nodal chords, signed support reactions","reactions_kn":[8.16,4.84]})
        # Reusable assembly, explicit independent placement, schedule report.
        select("members",mid);nav("assembly-library-box");lib=q("assembly-library")
        lib.get_by_label("Name",exact=True).fill("Two-load beam")
        lib.get_by_label("Member IDs (comma separated)",exact=True).fill(mid)
        lib.get_by_label("Include internal loads",exact=True).check();lib.get_by_label("Include uncoupled support restraints",exact=True).check()
        lib.get_by_role("button",name="Save selected assembly").click()
        lib.get_by_label("Anchor XYZ (m)").fill("10,0,0");lib.get_by_label("Copies",exact=True).fill("2");lib.get_by_label("Repeat step XYZ (m)").fill("4,0,0")
        lib.get_by_label("Mirror",exact=True).select_option("X")
        lib.get_by_role("button",name="Place saved assembly").click()
        expect(q("status")).to_contain_text("Placed 2 members",timeout=15000)
        copied=model();assert len(copied["members"])==3 and len(copied["interface_loads"])==6
        page.screenshot(path=str(a.evidence/"06-assembly-repeat.png"))
        nav("results-box");expect(q("results-explorer").get_by_text("No current frame result",exact=False)).to_be_visible()
        nav("schedule-report-box");report=q("schedule-report")
        expect(report.get_by_text("3 physical spans",exact=False).first).to_be_visible()
        with page.expect_download() as d:report.get_by_role("button",name="Material takeoff CSV",exact=False).click()
        d.value.save_as(a.evidence/"07-material.csv")
        with page.expect_download() as d:report.get_by_role("button",name="Export printable engineering report (HTML)").click()
        d.value.save_as(a.evidence/"08-stale-report.html");assert "Results withheld" in (a.evidence/"08-stale-report.html").read_text()
        rcopy=solve("09-copied-result.json");nav("schedule-report-box")
        with page.expect_download() as d:report.get_by_role("button",name="Export printable engineering report (HTML)").click()
        d.value.save_as(a.evidence/"10-current-report.html")
        assert "Verified solver input hash" in (a.evidence/"10-current-report.html").read_text() and "Results withheld" not in (a.evidence/"10-current-report.html").read_text()
        checks.append({"M1/M3":"saved reusable assembly, two mirrored copies, independent IDs/actions and actual equilibrium","M2/M4":"MTO CSV, current/stale HTML reports"})
        # Section-aware geometry stage on actual existing internal joint.
        q("example").select_option("T1_2Tier_Rack_BS5950");expect(q("status")).to_contain_text("Loaded industrial prototype")
        t=model();supported={s["port_id"] for s in t["supports"]}
        internal=next((m,e) for m in t["members"] for e in ["i","j"] if m["section"].startswith(("UC ","UB ")) and m["n"+e+"_port"] not in supported and sum(w["ni_port"]==m["n"+e+"_port"] or w["nj_port"]==m["n"+e+"_port"] for w in t["members"])>=2)
        m,e=internal;nav("joint-box");q("joint-member").fill(m["id"]);q("joint-end").select_option(e);q("joint-load").click()
        q("joint-plane").select_option("x");q("joint-offset").fill("0,0,0");q("joint-reference").click()
        q("joint-type").select_option("weld")
        q("joint-templates").get_by_role("button",name="Stage nominal flange / web guides").click()
        assert len(q("joint-geometry").input_value().splitlines())==3 and model()==t
        expect(q("joint-template-confirm")).not_to_be_checked()
        page.screenshot(path=str(a.evidence/"11-joint-candidate.png"))
        checks.append({"H4":"three nominal UC/UB weld guides staged from exact section; reviewed actual geometry not committed"})
        # Separately benchmark bounded physical-offset stubs; no FE member inserted.
        upload(original,"physical-control.json");select("members",mid);nav("physical-stub-box")
        def stub(id,station,height,section,force=None):
            f=q("physical-stub-editor")
            f.get_by_label("Physical stub station from host i (mm)",exact=True).fill(str(station))
            f.get_by_label("Physical base-to-tip height (mm)",exact=True).fill(str(height))
            f.get_by_label("Section designation",exact=True).select_option(section)
            f.get_by_label("Equivalent load ID",exact=True).fill(id)
            f.get_by_label("Explicitly exclude stub self-weight",exact=False).check()
            for name,value in [("FX (kN)","2"),("FY (kN)","-5"),("FZ (kN)","1"),("MX (kN·m)","0.3"),("MY (kN·m)","-0.4"),("MZ (kN·m)","0.6")]:
                f.get_by_label(name,exact=True).fill(value)
            if force:
                f.get_by_label("Actual force point",exact=True).select_option("measured")
                for axis,value in zip("XYZ",force):f.get_by_label("Measured force "+axis+" (mm)",exact=True).fill(str(value))
            f.get_by_role("button",name="Preview physical stub").click()
            expect(f.get_by_text("Preview only.",exact=False)).to_be_visible()
            f.get_by_role("button",name="Apply physical stub equivalent load").click()
            expect(q("status")).to_contain_text("Applied "+id)
        stub("H5EA",1000,75,"EA 100x100x10")
        stub("H5UC",1200,100,"UC 152x152x37",[5200,201.6,20])
        physical=model();assert len(physical["members"])==len(original["members"]) and len(physical["metadata"]["physical_stubs"])==2
        assert len(physical["interface_loads"])==4
        expect(page.locator('[data-physical-stub="H5EA"]')).to_be_visible()
        page.screenshot(path=str(a.evidence/"12-physical-offsets.png"))
        final=solve("13-physical-stubs-result.json")
        for id,record in physical["metadata"]["physical_stubs"].items():
            result=final["physical_stubs"][id];assert result["status"]=="REVIEW" and result["connection_status"]=="NOT_EVALUATED"
            f=[2,-5,1];m=[.3,-.4,.6];delta=[a-b for a,b in zip(record["force_xyz_m"],record["host_xyz_m"])]
            expected=[m[0]+delta[1]*f[2]-delta[2]*f[1],m[1]+delta[2]*f[0]-delta[0]*f[2],m[2]+delta[0]*f[1]-delta[1]*f[0]]
            assert close(result["by_case"]["D"]["host_moment_global_knm"],expected),(id,result,expected)
        checks.append({"H5":"actual physical top face + separate force datum, signed r×F once; no stiffness member added, raw-case local response only","max_force_residual_kn":max(x["force_norm_kn"] for x in final["equilibrium_by_combo"].values()),"max_moment_residual_knm":max(x["moment_norm_knm"] for x in final["equilibrium_by_combo"].values())})
        assert not errors,errors;assert page.evaluate("window.scrollY")==0;browser.close()
    finally:server.shutdown()
    (a.evidence/"roi-receipt.json").write_text(json.dumps({"checks":checks,"page_errors":errors},indent=2));print(json.dumps(checks,indent=2),flush=True)

if __name__=="__main__":main()
