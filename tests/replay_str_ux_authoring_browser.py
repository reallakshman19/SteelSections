"""Actual desktop static/WASM authoring journeys; no server dependency beyond local static assets."""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
import json
import math
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright, expect

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
    a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=a.site.resolve()))
    Thread(target=server.serve_forever,daemon=True).start()
    checks=[];errors=[]
    close=lambda a,b:len(a)==len(b) and all(math.isclose(x,y,abs_tol=1e-10,rel_tol=1e-12) for x,y in zip(a,b))
    def save(name,data): (a.evidence/name).write_text(json.dumps(data,indent=2))
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
            page.get_by_role("button",name="3D Workbench",exact=True).click()
            q=lambda f:page.locator(f'[data-wb="{f}"]')
            model=lambda:json.loads(q("json").input_value())
            def nav(section):page.locator('[data-hud="'+section+'"]').click()
            def select(kind,id):
                q("entity-kind").select_option(kind);q("entity-id").fill(id);q("find-entity").click()
            def shown():
                b=q("canvas").bounding_box()
                assert b and b["height"]>200 and b["width"]>300
                assert b["y"]>=0 and b["y"]+b["height"]<=901
                assert page.evaluate("window.scrollY") == 0
                assert page.evaluate("document.documentElement.scrollHeight <= innerHeight+1")
            page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
            # Actual UI builds an independent beam from exact coordinates.
            nav("create-member-box")
            panel=q("create-member-editor")
            for key,v in {"i X (mm)":"4000","i Y (mm)":"0","i Z (mm)":"0","j X (mm)":"6000","j Y (mm)":"0","j Z (mm)":"0"}.items():
                panel.get_by_label(key,exact=True).fill(v)
            panel.get_by_label("Section designation").select_option("UB 203x133x25")
            panel.get_by_role("button",name="Create exact member").click()
            m=model();assert len(m["members"])==1 and m["members"][0]["xi_m"]==4 and m["members"][0]["xj_m"]==6
            beam=m["members"][0]["id"];A=m["members"][0]["ni_port"];B=m["members"][0]["nj_port"]
            # Author the hand-check boundary conditions through the visible
            # joint context and six explicit restraint DOFs, not JSON edits.
            for port,release in [(A,["RY","RZ"]),(B,["UX","RX","RY","RZ"])]:
                select("joint_ports",port);nav("joint-context-box")
                q("joint-context").get_by_role("button",name="Add fixed support at "+port).click()
                for dof in release:q("inspector").get_by_label(dof+" fixed",exact=True).uncheck()
                q("inspector").get_by_role("button",name="Apply entity edits").click()
            assert len(model()["supports"])==2
            nav("settings-box");settings=q("project-settings")
            settings.get_by_label("Include self-weight",exact=True).select_option("no")
            settings.get_by_label("Load combination basis",exact=True).select_option("explicit")
            for group,name in [("ULS","U1"),("SLS","S1")]:
                settings.get_by_role("button",name="Add combination factor").click()
                row=settings.locator("tbody tr").last
                row.get_by_label("Combination group").select_option(group)
                row.get_by_label("Combination name").fill(name)
                row.get_by_label("Combination case").fill("D")
                row.get_by_label("Combination factor",exact=True).fill("1")
            settings.get_by_role("button",name="Apply project settings").click()
            assert model()["load_combinations"]=={"ULS":{"U1":{"D":1}},"SLS":{"S1":{"D":1}}}
            assert model()["metadata"]["include_self_weight"] is False
            page.screenshot(path=str(a.evidence/"00-project-settings.png"))
            select("members",beam);nav("member-loads-box");shown()
            loads=q("member-loads")
            def add(id,label,station,component,value,offset=None,physical=None):
                loads.get_by_role("button",name="Add member load",exact=True).click()
                loads.get_by_label("Load ID",exact=True).fill(id);loads.get_by_label("Load name",exact=True).fill(label)
                loads.get_by_label("Station (mm)",exact=True).fill(str(station))
                loads.get_by_label("D "+component+" (kN)",exact=True).fill(str(value))
                if offset:
                    loads.get_by_label("Action reference",exact=True).select_option("interface")
                    for axis,v in zip("XYZ",offset):loads.get_by_label("Eccentricity "+axis+" (mm)",exact=True).fill(str(v))
                if physical:
                    loads.get_by_text("Physical flange / load point (optional)",exact=True).click()
                    for axis,v in zip("XYZ",physical):loads.get_by_label("Physical "+axis+" (mm)",exact=True).fill(str(v))
                    loads.get_by_role("button",name="Use physical action point").click()
                loads.get_by_role("button",name="Apply member load",exact=True).click()
                expect(q("status")).to_contain_text("Saved load "+id,timeout=10000)
                shown()
            add("LP","Large pipe",500,"FY",-10)
            add("SBP","Small bore",1560,"FY",-3)
            before=model();byid={l["id"]:l for l in before["interface_loads"]}
            assert close(byid["LP"]["xyz_m"],[4.5,0,0]) and close(byid["SBP"]["xyz_m"],[5.56,0,0]),byid
            expect(page.locator('[data-force-cue="LP"]')).to_have_attribute("visibility","visible")
            expect(page.locator('[data-force-cue="SBP"]')).to_have_attribute("visibility","visible")
            page.screenshot(path=str(a.evidence/"01-two-loads-hud.png"))
            # Edit one, reject invalid local station, undo/redo exact.
            loads.get_by_role("button",name="Edit load SBP").click()
            loads.get_by_label("Station (mm)",exact=True).fill("2001")
            loads.get_by_role("button",name="Apply member load",exact=True).click()
            expect(q("status")).to_contain_text("outside")
            assert model()==before
            loads.get_by_label("Station (mm)",exact=True).fill("1560")
            loads.get_by_label("D FY (kN)",exact=True).fill("-4")
            loads.get_by_role("button",name="Apply member load",exact=True).click()
            edited=model();assert edited["interface_loads"][0]==before["interface_loads"][0]
            q("undo").click();assert model()==before
            q("redo").click();assert model()==edited
            q("undo").click();assert model()==before
            with page.expect_download() as d: q("save").click()
            d.value.save_as(a.evidence/"two-loads.json")
            q("file").set_input_files(a.evidence/"two-loads.json")
            expect(q("status")).to_contain_text("Draft model loaded")
            assert model()==before
            q("file").set_input_files(a.evidence/"two-loads.json") # same-file replay
            expect(q("status")).to_contain_text("Draft model loaded")
            def solve(name):
                q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
                with page.expect_download() as item:q("download-result").click()
                item.value.save_as(a.evidence/name)
                result=json.loads((a.evidence/name).read_text())["result"]
                assert all(e["status"]=="PASS" for e in result["equilibrium_by_combo"].values())
                shown();return result
            result=solve("two-loads-result.json")
            reactions=result["reactions"]
            R1=reactions[A]["ULS_combos"]["U1"]["Fy_kn"];R2=reactions[B]["ULS_combos"]["U1"]["Fy_kn"]
            assert abs(R1-8.16)<1e-6 and abs(R2-4.84)<1e-6,(R1,R2)
            checks.append({"journey":"exact member and two independent point loads","reactions_kn":[R1,R2],"hand_kn":[8.16,4.84],"undo_redo":True,"same_file_restore":True,"no_page_scroll":True})
            # Attach angle to beam interior and then another branch to the
            # continuation with physical flange action point. No base eccentricity.
            def attach(hostid,station,h,sec):
                select("members",hostid);nav("attach-box")
                f=q("attach-editor")
                f.get_by_label("Host station (mm)",exact=True).fill(str(station))
                f.get_by_label("Stub length from analytical base (mm)",exact=True).fill(str(h))
                f.get_by_label("Section designation",exact=True).select_option(sec,timeout=15000)
                f.get_by_role("button",name="Attach member and edit loads").click()
                expect(q("status")).to_contain_text("Created ")
                shown();return model()["members"][-1]["id"]
            try:
                ang=attach(beam,1000,125,"EA 100x100x10")
            except Exception:
                print("ATTACH DEBUG",q("attach-editor").inner_text(),q("attach-editor").locator("select").all_text_contents(),q("status").inner_text(),flush=True)
                page.screenshot(path=str(a.evidence/"debug-attach.png"))
                raise
            add("ANG","Angle load at H75",75,"FX",2)
            after_angle=model()
            assert len(after_angle["members"])==3 and len(after_angle["interface_loads"])==3
            continuation=next(m["id"] for m in after_angle["members"] if m["id"] not in [beam,ang])
            uc=attach(continuation,500,150,"UC 152x152x37")
            # Measured illustrative global flange point; explicit action
            # eccentricity independent of H=100 mm above analytical base.
            add("UCFL","UC flange H100",100,"FZ",3,physical=[5577.2,100,0])
            both=model();lm={l["id"]:l for l in both["interface_loads"]}
            assert close(lm["LP"]["xyz_m"],[4.5,0,0]) and close(lm["SBP"]["xyz_m"],[5.56,0,0])
            assert close(lm["ANG"]["xyz_m"],[5,.075,0]) and close(lm["UCFL"]["xyz_m"],[5.5,.1,0])
            assert abs(lm["UCFL"]["eccentricity_xyz_m"][0]-.0772)<1e-10 and lm["UCFL"]["action_reference"]=="interface"
            page.screenshot(path=str(a.evidence/"02-custom-stubs-loads.png"))
            selected=next(m for m in both["members"] if m["id"]==uc);port=selected["ni_port"]
            select("joint_ports",port);nav("joint-context-box")
            page.screenshot(path=str(a.evidence/"03-visual-joint.png"))
            expect(q("joint-context").get_by_text("2. Design: weld or bolt-group assessment")).to_be_visible()
            # Separate weld definition sketch, no fabricated capacity saved.
            q("joint-context").get_by_role("button",name="Open weld / bolt assessment").click()
            q("joint-type").select_option("weld")
            expect(q("joint-bearing-wrap")).to_be_hidden()
            q("joint-geometry-table").get_by_role("button",name="Add actual weld line").click()
            for idx,value in enumerate(["0","0","50","0"]):q("joint-geometry-table").locator("input").nth(idx).fill(value)
            assert q("joint-geometry").input_value()=="0,0,50,0"
            assert model()==both
            page.screenshot(path=str(a.evidence/"04-weld-geometry-preview.png"))
            # Solve with unchanged explicit connection capacity. Actual
            # frame balance rather than a false weld or local flange approval.
            result2=solve("custom-stubs-result.json")
            maxforce=max(e["force_norm_kn"] for e in result2["equilibrium_by_combo"].values())
            maxmoment=max(e["moment_norm_knm"] for e in result2["equilibrium_by_combo"].values())
            assert maxforce<1e-7 and maxmoment<1e-7
            checks.append({"journey":"two explicit centreline stubs and measured flange force point","angle_load_height_mm":75,"uc_load_height_mm":100,"uc_global_x_eccentricity_mm":77.2,"same_host_load_locations":True,"max_force_residual_kn":maxforce,"max_moment_residual_knm":maxmoment,"weld_geometry_preview_not_committed":True,"local_capacity_qualification":False})
            # A larger desktop viewport retains the same dock and solve result.
            page.set_viewport_size({"width":1920,"height":1080})
            b=q("canvas").bounding_box();assert b and b["height"]>250 and b["y"]+b["height"]<=1081
            page.screenshot(path=str(a.evidence/"05-desktop-1920.png"))
            assert page.evaluate("window.scrollY")==0 and not errors,errors
            # Independent decimal-coordinate endpoint control and staged case register.
            page.set_viewport_size({"width":1440,"height":900});page.once("dialog",lambda dialog:dialog.accept());q("new-model").click()
            assert not model()["members"] and not model()["supports"]
            q("draw-section").select_option("UB 203x133x25");q("generic-shapes").get_by_label("Repository quick shape").select_option("WALL_CANTILEVER")
            panel=q("generic-shape-editor");panel.get_by_label("Length L (mm)",exact=True).fill("400");panel.get_by_label("Origin XYZ (mm)",exact=True).fill("175,0,0");panel.get_by_label("Host idealization",exact=True).select_option("fixed")
            panel.get_by_role("button",name="Create editable support").click();m=model()["members"][0];mid=m["id"];port=m["ni_port"]
            assert len(model()["supports"])==1
            nav("bulk-load-box");q("hud-wide").click();box=q("bulk-load-register")
            head="member_id\tload_id\tload_name\tfrom_end\tstation_mm\tinterface_kind\taction_reference\tecc_x_mm\tecc_y_mm\tecc_z_mm\tcase\tFX\tFY\tFZ\tMX\tMY\tMZ"
            rows=[[mid,"TIP","End load","i","400","shoe","target","0","0","0","PILOT_A","","-2","","","",""],[mid,"TIP","End load","j","0","shoe","target","0","0","0","PILOT_ZERO","","0","","","",""],[mid,"TOO_LONG","Invalid station","i","400.001","shoe","target","0","0","0","PILOT_A","","-2","","","",""]]
            box.get_by_label("Paste Excel TSV or CSV").fill(head+"\n"+"\n".join("\t".join(row) for row in rows));box.get_by_role("button",name="Preview register").click()
            expect(box.get_by_text("2 valid · 1 held",exact=True)).to_be_visible();box.get_by_role("button",name="Select all valid rows").click();box.get_by_role("button",name="Apply selected valid rows").click();q("hud-wide").click()
            before_stage=model();assert len(before_stage["interface_loads"])==1;tip=before_stage["interface_loads"][0];assert tip["station_ratio"]==1 and tip["xyz_m"]==[.575,0,0];assert tip["actions_by_case"]["PILOT_ZERO"]["FY"]==0
            nav("settings-box");settings=q("project-settings");settings.get_by_label("Include self-weight",exact=True).select_option("no");settings.get_by_label("Load combination basis",exact=True).select_option("explicit")
            settings.get_by_text("Stage separate checks from actual load cases",exact=True).click();settings.get_by_role("button",name="Select all actual cases").click();stage=settings.get_by_role("button",name="Stage selected separate combinations")
            stage.click();expect(q("combination-staging").get_by_role("status")).to_contain_text("Enter a factor");assert settings.locator("tbody tr").count()==0
            settings.get_by_label("Separate ULS factor",exact=True).fill("1");settings.get_by_label("Separate SLS factor",exact=True).fill("1");stage.click();expect(q("combination-staging").get_by_role("status")).to_contain_text("4 separate combinations staged");assert model()==before_stage
            stage.click();expect(q("combination-staging").get_by_role("status")).to_contain_text("0 separate combinations staged");assert settings.locator("tbody tr").count()==4
            settings.get_by_label("Separate ULS factor",exact=True).fill("2");stage.click();expect(q("combination-staging").get_by_role("status")).to_contain_text("already exists");assert settings.locator("tbody tr").count()==4 and model()==before_stage
            page.screenshot(path=str(a.evidence/"06-staged-combinations.png"));settings.get_by_role("button",name="Apply project settings").click();assert model()["load_combinations"]=={"ULS":{"ULS_PILOT_A":{"PILOT_A":1},"ULS_PILOT_ZERO":{"PILOT_ZERO":1}},"SLS":{"SLS_PILOT_A":{"PILOT_A":1},"SLS_PILOT_ZERO":{"PILOT_ZERO":1}}}
            r3=solve("endpoint-and-combinations-result.json");actual=r3["reactions"][port]["ULS_combos"];assert abs(actual["ULS_PILOT_A"]["Fy_kn"]-2)<1e-8 and abs(actual["ULS_PILOT_A"]["Mz_knm"]-.8)<1e-8 and abs(actual["ULS_PILOT_ZERO"]["Fy_kn"])<1e-8
            checks.append({"journey":"decimal endpoint, explicit zero and staged separate combinations","valid_endpoint_xyz":tip["xyz_m"],"true_overrun_held":True,"separate_checks":4,"no_mutation_until_apply":True,"conflict_rejected":True})
            assert not errors,errors;browser.close()
    finally:
        server.shutdown()
    save("authoring-receipt.json",{"checks":checks,"page_errors":errors})
    print(json.dumps(checks,indent=2))

if __name__=="__main__":main()
