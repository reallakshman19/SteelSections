"""Exact-package Chromium/WASM replay for array identity, export, and canonical edit/solve."""
import functools
import http.server
import json
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
OUT.mkdir(exist_ok=True,parents=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox"])
        page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
        page.set_default_timeout(20000)
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
        page.get_by_role("button",name="3D Workbench").click()
        q=lambda name:page.locator(f'[data-wb="{name}"]')
        q("arrays-box").locator("summary").click()
        q("arr-id").fill("A")
        q("arr-stations").fill("0,5,10")
        q("arr-brace").check()
        q("arr-ties").uncheck()
        q("arr-build").click()
        # Detach the first instance and apply the real column-override control.
        page.locator('[data-wb-inst-member="A_S2"]').select_option("A_S2__COL_L1_SEG1")
        page.locator('[data-wb-inst-override="A_S2"]').click()
        q("edit-sec").fill("UC 203x203x46")
        q("apply-edit").click()
        page.locator('[data-wb-inst-detach="A_S1"]').click()
        q("arr-stations").fill("0,2,5,10")
        q("arr-height").fill("4")
        q("arr-build").click()
        q("arr-height").fill("5")
        q("arr-build").click()
        q("json").locator("xpath=..").locator("summary").click()
        m=json.loads(q("json").input_value())
        instances={i["id"]:i for i in m["array_instances"]}
        assert instances["A_S1"]["detached"]
        assert instances["A_S2"]["station_xyz_m"][2]==5
        assert instances["A_S4"]["station_xyz_m"][2]==2
        assert next(x for x in m["members"] if x["id"]=="A_S1__COL_L1_SEG1")["yj_m"]==2.55
        override=next(x for x in m["members"] if x["section"]=="UC 203x203x46")
        assert override["zi_m"]==5
        primary={p for x in m["members"] if x["role"]!="brace" for p in (x["ni_port"],x["nj_port"])}
        assert all({x["ni_port"],x["nj_port"]}<=primary for x in m["members"] if x["role"]=="brace")
        q("undo").click()
        assert next(x for x in json.loads(q("json").input_value())["members"] if x["id"]=="A_S4__COL_L1_SEG2")["yj_m"]==4
        q("redo").click()
        assert json.loads(q("json").input_value())==m

        # Edit canonical JSON without clicking Render; save and solve must consume that edit.
        m["project_id"]="STR06-BROWSER"
        a=next(p for p in m["joint_ports"] if p["id"]=="A_S2__L1")
        m["interface_loads"]=[{"id":"BROWSER-L","tag":"Browser replay","target_type":"port","target_id":a["id"],
          "xyz_m":a["xyz_m"],"action_reference":"target","actions_by_case":{"D":{"FY":-27.}}}]
        m["metadata"]={**m.get("metadata",{}),"include_self_weight":False}
        m["load_combinations"]={"ULS":{"__UNIT_CASE__D":{"D":1.}},"SLS":{"S1":{"D":1.}}}
        q("json").fill(json.dumps(m))
        with page.expect_download() as dl:
            q("save").click()
        dl.value.save_as(OUT/"array-export.json")
        exported=json.loads((OUT/"array-export.json").read_text())
        assert exported["project_id"]=="STR06-BROWSER"
        q("file").set_input_files(str(OUT/"array-export.json"))
        assert json.loads(q("json").input_value())["interface_loads"][0]["actions_by_case"]["D"]["FY"]==-27
        q("solve").click()
        page.wait_for_function("()=>/Analysis returned/.test(document.querySelector('[data-wb=status]').textContent) || /error|failed|mechanism|invalid/i.test(document.querySelector('[data-wb=status]').textContent)",timeout=120000)
        status=q("status").inner_text()
        assert "Analysis returned" in status,status
        result=json.loads(q("result").inner_text())
        # Depending on API wrapper, results are returned directly or in .result.
        result=result.get("result",result)
        net=sum(rx["ULS_combos"]["__UNIT_CASE__D"]["Fy_kn"] for rx in result["reactions"].values())
        assert abs(net-27)<1e-7,net
        assert result["equilibrium_by_combo"]["__UNIT_CASE__D"]["status"]=="PASS"
        assert not errors,errors
        page.get_by_role("button",name="3D Workbench").click()
        q("method").select_option("p_delta")
        assert q("result").inner_text()==""
        assert "No analysis run" in q("coverage-summary").inner_text()
        page.screenshot(path=str(OUT/"str06-workbench.png"))
        print(json.dumps({"array_insert_detach_undo_redo":True,"explicit_brace_edges":True,"export_reopen":True,
                          "pynite_wasm_vertical_reaction_kn":net,"stale_coverage_cleared":True,"page_errors":errors}))
        browser.close()
finally:
    server.shutdown()
