"""Hosted Chromium replay for actual WASM template conversion and safe station movement.

Usage: CHROMIUM_PATH=/usr/bin/chromium python tests/replay_str_ir2_converted_arrays_browser.py <assembled-static-root>
"""
import functools
import http.server
import json
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

root=Path(sys.argv[1]).resolve()
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=root))
threading.Thread(target=server.serve_forever,daemon=True).start()
fixtures={
    "Cantilever":("wall_cantilever",False), "L-Type":("floor_l_frame",True), "T-Post":("floor_t_post",True),
    "Goalpost":("floor_goalpost",True), "Inverted Goalpost":("overhead_goalpost",False),
}

def check_moved(before, after):
    assert [x["id"] for x in after["members"]]==[x["id"] for x in before["members"]]
    assert [x["id"] for x in after["joint_ports"]]==[x["id"] for x in before["joint_ports"]]
    assert all(x["xyz_m"][2]==4.125 for x in after["joint_ports"])
    assert all(m["zi_m"]==m["zj_m"]==4.125 for m in after["members"])
    for a,b in zip(before["interface_loads"],after["interface_loads"]):
        assert b=={**a,"xyz_m":[*a["xyz_m"][:2],4.125]}
    assert after["metadata"]==before["metadata"]

def legacy(original, kind):
    m=json.loads(json.dumps(original))
    definition=m["array_defs"][0]
    definition["template_id"]=kind
    definition["parameters"]={k:v for k,v in definition["parameters"].items() if not k.startswith("_source_")}
    for p in m["joint_ports"]:
        for k in ("array_def_id","array_instance_id"): p["provenance"].pop(k)
    for member in m["members"]:
        for k in ("array_def_id","template_member"): member["provenance"].pop(k)
    return m

try:
    with sync_playwright() as p, p.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox"],headless=True) as browser:
        page=browser.new_page(viewport={"width":1440,"height":900})
        errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
        page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
        q=lambda field:page.locator(f'[data-wb="{field}"]')
        def model(): return json.loads(q("json").input_value())
        for kind,(identity,footing) in fixtures.items():
            page.get_by_role("button",name="Single Support").click()
            page.locator('select[name="support_type"]').select_option(kind)
            page.get_by_role("button",name="3D Workbench").click()
            q("convert").click()
            page.wait_for_function("document.querySelector('[data-wb=status]').textContent.includes('Draft model loaded')",timeout=120000)
            if not q("json").locator("xpath=..").evaluate("(el)=>el.open"):
                q("json").locator("xpath=..").locator("summary").click()
            if not q("arrays-box").evaluate("(el)=>el.open"):
                q("arrays-box").locator("summary").click()
            fresh=model()
            assert fresh["array_defs"][0]["template_id"]==identity
            assert fresh["array_defs"][0]["parameters"]["_source_kind"]=="parametric_snapshot"
            assert all(p["provenance"]["array_instance_id"]=="ARR-01" for p in fresh["joint_ports"])
            for historical in (False,True):
                if historical:
                    payload=json.dumps(legacy(fresh,kind)).encode()
                    q("file").set_input_files({"name":"legacy-converted.json","mimeType":"application/json","buffer":payload})
                    page.wait_for_function(
                        """kind=>{try{return JSON.parse(document.querySelector('[data-wb=json]').value)
                                      .array_defs[0].template_id===kind;}catch{return false;}}""", arg=kind)
                before=model()
                assert before["array_defs"][0]["template_id"]==(kind if historical else identity)
                q("arr-id").fill("ADEF-01")
                q("arr-load-settings").click()
                assert q("arr-template").input_value()==identity
                q("arr-build").click()
                assert "create a separate array with a new ID" in q("status").text_content()
                assert model()==before
                page.locator('[data-wb-inst-station="ARR-01"]').fill("4.125")
                if footing: page.get_by_label("Foundation datum for ARR-01").select_option("move")
                page.locator('[data-wb-inst-move="ARR-01"]').click()
                after=model()
                check_moved(before,after)
                q("undo").click()
                assert model()==before
                q("redo").click()
                assert model()==after
                print(json.dumps({"template":kind,"topology":identity,"historical":historical,"ports":len(after["joint_ports"]),
                                  "members":len(after["members"]),"retained_actions":len(after["interface_loads"]),
                                  "move_m":4.125,"generic_rebuild_atomically_rejected":True,"undo_redo_exact":True}),flush=True)
        assert not errors,errors
finally:
    server.shutdown()
