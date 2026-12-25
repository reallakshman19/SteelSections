"""Cross-code mechanical invariance on 3 industrial repository models x 3 profiles.

Explicitly identical project-declared actions/combinations; NOT a qualification of
code-specific factors, material grades or component capacity equivalence.
Supports native and real static-browser runs with separate retained receipts.
"""
import argparse,json,os
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread

PROFILES=("BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992","AISC360_ASCE7_ACI318")
ROOT=Path(__file__).resolve().parents[1]
KEYS=("reactions","members","node_displacements_all","equilibrium_by_combo")

def cases():
    for path in sorted((ROOT/"data/examples").glob("T[123]*.json")):
        data=json.loads(path.read_text())
        for profile in PROFILES:
            m=json.loads(json.dumps(data))
            m["code_basis"]=profile
            m["grade"]="PROJECT_UNVERIFIED" if profile.startswith("AISC") else "S275"
            if profile.startswith("AISC"):
                m.setdefault("design_opts",{})["us_code_basis"]={
                    "aisc":"360-22","asce":"7-22","aci":"318-19","method":"LRFD",
                    "jurisdiction":"TEST ONLY", "combination_reference":"Exact project-declared actions and combinations; not ASCE qualification."}
            yield path.stem,profile,m

def assess(name,profile,out,baseline,rows):
    r=out["result"]
    assert all(v["status"]=="PASS" for v in r["equilibrium_by_combo"].values())
    assert out["clause_registry"]["input_sha256"]==out["input_sha256"]
    assert out["clause_registry"]["coverage_complete"] is False
    if profile.startswith("AISC"):
        assert r["steel_design"]["status"]=="NOT_EVALUATED"
        assert r["component_design"]["status"]=="NOT_EVALUATED"
        assert r["steel_design"]["max_ur"] is None
    if profile==PROFILES[0]:baseline[name]=r
    else:
        assert name in baseline
        for key in KEYS:assert baseline[name][key]==r[key],(name,profile,key)
    rows.append({"model":name,"profile":profile,"equilibrium":len(r["equilibrium_by_combo"]),"steel_status":r["steel_design"]["status"],"component_status":r["component_design"]["status"],"exact_paired_fields":list(KEYS) if profile!=PROFILES[0] else []})

def native(evidence):
    from core.solve_api import solve_json
    baseline={};rows=[]
    for name,profile,m in cases():
        out=json.loads(solve_json(json.dumps(m)))
        assess(name,profile,out,baseline,rows)
        (evidence/(name+"-"+profile+".json")).write_text(json.dumps({"model":m,"envelope":out},indent=2))
    return rows,[]

def desktop(site,evidence):
    from playwright.sync_api import sync_playwright,expect
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=str(site.resolve())))
    Thread(target=server.serve_forever,daemon=True).start()
    baseline={};rows=[];errors=[]
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
            p=b.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
            p.on("pageerror",lambda e:errors.append(str(e)));p.on("dialog",lambda d:d.accept())
            p.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
            p.get_by_role("button",name="3D Workbench",exact=True).click()
            p.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=120000)
            q=lambda k:p.locator(f'[data-wb="{k}"]')
            for name,profile,m in cases():
                fixture=evidence/(name+"-"+profile+"-model.json");fixture.write_text(json.dumps(m))
                q("file").set_input_files(fixture);expect(q("status")).to_contain_text("Draft model loaded")
                q("solve").click();expect(q("download-result")).to_be_visible(timeout=180000)
                with p.expect_download() as d:q("download-result").click()
                out_path=evidence/(name+"-"+profile+"-result.json");d.value.save_as(out_path);out=json.loads(out_path.read_text())
                assess(name,profile,out,baseline,rows)
                p.screenshot(path=str(evidence/(name+"-"+profile+".png")))
            assert not errors,errors
            b.close()
    finally:server.shutdown()
    return rows,errors
def main():
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);p.add_argument("--site",type=Path);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    rows,errors=desktop(a.site,a.evidence) if a.site else native(a.evidence)
    assert len(rows)==9 and sum(r["equilibrium"] for r in rows)==36
    (a.evidence/"receipt.json").write_text(json.dumps({"mode":"desktop" if a.site else "native","rows":rows,"all_36_equilibrium":True,"six_same_action_mechanics_pairs":True,"page_errors":errors,"engineering_qualification":False},indent=2))
if __name__=="__main__":main()
