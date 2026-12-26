"""Real Chrome tab zoom, including 200%, using a local test-only extension."""
import argparse, json, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from replay_workbench_r3 import serve, EXAMPLES, SURFACES

def run(pw,url,out):
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="r3-native-zoom-") as tmp:
        ext=Path(tmp)/"ext";ext.mkdir()
        (ext/"manifest.json").write_text(json.dumps({"manifest_version":3,"name":"R3 actual browser zoom replay","version":"1.0","permissions":["tabs"],"host_permissions":["http://127.0.0.1/*"],"background":{"service_worker":"zoom.js"}}))
        (ext/"zoom.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});")
        c=pw.chromium.launch_persistent_context(str(Path(tmp)/"profile"),executable_path=pw.chromium.executable_path,headless=True,no_viewport=True,ignore_default_args=["--disable-extensions"],args=["--no-sandbox","--disable-dev-shm-usage","--window-size=1440,987",f"--disable-extensions-except={ext}",f"--load-extension={ext}"])
        workers=[w for w in c.service_workers if w.url.startswith("chrome-extension://")]
        worker=workers[0] if workers else c.wait_for_event("serviceworker",predicate=lambda w:w.url.startswith("chrome-extension://"),timeout=20000)
        page=c.pages[0];errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(url);page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        q("example").select_option(EXAMPLES[2]);expect(q("status")).to_contain_text("Loaded industrial prototype",timeout=30000)
        original=q("json").input_value();base=page.evaluate("devicePixelRatio")
        receipts=[]
        for z in [1,1.5,2]:
            got=worker.evaluate("""async ([url,z])=>{const tab=(await chrome.tabs.query({})).find(t=>t.url===url);await chrome.tabs.setZoom(tab.id,z);return await chrome.tabs.getZoom(tab.id);}""",[url,z])
            assert abs(got-z)<1e-8
            page.wait_for_function("(d)=>Math.abs(devicePixelRatio-d)<.025",arg=base*z)
            expect(q("canvas")).to_be_visible()
            row=page.evaluate("""selectors=>({viewport:[innerWidth,innerHeight],dpr:devicePixelRatio,canvas:document.querySelector('[data-wb=canvas]').getBoundingClientRect().toJSON(),surfaces:selectors.flatMap(s=>{const e=document.querySelector(s);return e?.getClientRects().length?[{selector:s,width:e.clientWidth,scroll:e.scrollWidth}]:[]})})""",SURFACES)
            row["actual_zoom"]=got
            page.screenshot(path=out/f"native-{round(z*100)}.png")
            q("view-actions").click();expect(page.get_by_role("menu")).to_be_visible();page.keyboard.press("Escape")
            q("canvas-focus").click();expect(q("canvas")).to_be_visible();q("canvas-focus").click()
            assert q("json").input_value()==original
            receipts.append(row)
        (out/"receipt.json").write_text(json.dumps({"actual_zoom":receipts,"page_errors":errors},indent=2))
        c.close()
    return receipts, errors

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("baseline","candidate","evidence"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    with sync_playwright() as pw,serve(a.baseline) as old,serve(a.candidate) as new:
        before,old_errors=run(pw,old,a.evidence/"baseline")
        after,errors=run(pw,new,a.evidence/"candidate")
    assert not errors,errors
    assert all(s["scroll"]<=s["width"]+2 for row in after for s in row["surfaces"]),after
