"""Hosted desktop WASM replay for the actual Stage-2 engineering examples."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
from playwright.sync_api import sync_playwright, expect


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--site",required=True,type=Path)
    p.add_argument("--evidence",required=True,type=Path)
    a=p.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True)
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*args): pass
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=a.site.resolve()))
    Thread(target=server.serve_forever,daemon=True).start()
    receipt=[]
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(args=["--no-sandbox"])
            context=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
            page.get_by_role("button",name="3D Workbench",exact=True).click()
            names=["T1_2Tier_Rack_BS5950","T2_Mixed_Sleeper_Corridor_EC3","T3_Equipment_Combined_Footing_Plate2D_EC3"]
            for name in names:
                prefix=name[:2]
                page.get_by_role("combobox",name="Examples").select_option(name)
                expect(page.locator('[data-wb="status"]')).to_contain_text("Loaded industrial prototype "+name,timeout=30000)
                page.get_by_role("button",name="Solve workbench",exact=True).click()
                expect(page.get_by_role("button",name="Download full analysis JSON")).to_be_visible(timeout=180000)
                with page.expect_download() as d:
                    page.get_by_role("button",name="Download full analysis JSON").click()
                path=a.evidence/(prefix+"-actual-browser-result.json")
                d.value.save_as(path)
                r=json.loads(path.read_text())["result"]
                comp=r["component_design"]
                eq=r["equilibrium_by_combo"]
                assert eq and all(v["status"]=="PASS" for v in eq.values())
                summary={"example":name,"analysis_status":r.get("analysis_status"),"component_status":comp["status"],
                         "steel_status":r["steel_design"]["status"],"deflection_mm":r["max_defl_mm"],
                         "equilibrium_count":len(eq),"max_force_residual_kn":max(v["force_norm_kn"] for v in eq.values()),
                         "max_moment_residual_knm":max(v["moment_norm_knm"] for v in eq.values())}
                if prefix=="T2":
                    rows=comp["sleepers"]["SL_PED_STL"]["cases"]
                    missing={k:v for k,v in rows.items() if "unrestrained_lateral_reference" in v}
                    assert missing and all(v["lateral_moment_knm"] is None and "steel_screen" not in v for v in missing.values())
                    summary["unassessed_transverse_cases"]=list(missing)
                else:
                    strips={k:f["structural_design"] for k,f in comp["foundations"].items()
                            if "strip_force_residual_kn" in f.get("structural_design",{})}
                    assert strips and all(v["strip_moment_residual_knm"]<1e-7 for v in strips.values())
                    assert all(c["status"]=="PASS" for v in strips.values() for c in v["strip_equilibrium_by_combo"].values())
                    summary["strip_moment_max_knm"]=max(v["strip_moment_residual_knm"] for v in strips.values())
                    summary["strip_force_max_kn"]=max(v["strip_force_residual_kn"] for v in strips.values())
                page.screenshot(path=str(a.evidence/(prefix+"-desktop.png")))
                receipt.append(summary)
                print(json.dumps(summary),flush=True)
            assert not errors, errors
            browser.close()
        (a.evidence/"industrial-browser-receipt.json").write_text(json.dumps({"examples":receipt,"page_errors":errors},indent=2))
    finally:
        server.shutdown()


if __name__=="__main__":
    main()
