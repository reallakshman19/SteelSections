"""Replay the three bundled examples in Chromium and the actual WASM solver."""
import functools
import http.server
import json
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

root=Path(sys.argv[1]).resolve()
expected={x["model"]:x for x in (json.loads(l) for l in Path(sys.argv[2]).read_text().splitlines())} if len(sys.argv)>2 else {}
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=root))
threading.Thread(target=server.serve_forever,daemon=True).start()
examples=("T1_2Tier_Rack_BS5950","T2_Mixed_Sleeper_Corridor_EC3","T3_Equipment_Combined_Footing_Plate2D_EC3")
try:
    with sync_playwright() as p:
        with p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),
                               args=["--no-sandbox"],headless=True) as b:
            for name, viewport in (("desktop",{"width":1440,"height":900}),):
                page=b.new_page(viewport=viewport,accept_downloads=True)
                errors=[]
                page.on("pageerror",lambda err:errors.append(str(err)))
                page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
                q=lambda field:page.locator(f'[data-wb="{field}"]')
                page.get_by_role("button",name="3D Workbench").click()
                for model in examples:
                    q("example").select_option(model)
                    page.wait_for_function(f"()=>document.querySelector('[data-wb=status]').textContent.includes('Loaded industrial prototype {model}')")
                    q("view").select_option("top")
                    assert q("canvas").locator("svg path").count()==5
                    q("view").select_option("iso")
                    q("solve").click()
                    page.wait_for_function("()=>document.querySelector('[data-wb=status]').textContent.includes('Analysis returned.')",timeout=150000)
                    payload=json.loads(q("result").inner_text())
                    r=payload.get("result",payload)
                    assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
                    if model in expected:
                        ref=expected[model]
                        assert payload["input_sha256"]==ref["canonical_sha256"]
                        assert r["analysis_status"]==ref["status"]
                        assert abs(r["max_defl_mm"]-ref["deflection_mm"])<1e-7
                    print(json.dumps({"model":model,"viewport":name,"analysis_status":r["analysis_status"],
                        "hash":payload.get("input_sha256"),"deflection_mm":r["max_defl_mm"],
                        "equilibrium_case_count":len(r["equilibrium_by_combo"]),
                        "equilibrium_force_max":max(x["force_norm_kn"] for x in r["equilibrium_by_combo"].values()),
                        "page_errors":errors}),flush=True)
                page.close()
finally:
    server.shutdown()
