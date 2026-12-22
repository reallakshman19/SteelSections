"""Real Chromium 1440×900 regression of the production Workbench panel.

Run: python tests/replay_svg_pointer.py --chrome /path/to/chrome [--evidence /path]
Requires Playwright's Python package; the harness uses actual UI/pointer events.
No solver is started or called. This isolates geometry controls from runtime
installation, and exposes the same store that the application panel uses.
"""
import argparse
import functools
import http.server
import json
from pathlib import Path
import threading
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
HARNESS = b"""<!doctype html><title>SVG pointer regression</title>
<link rel="stylesheet" href="/web/styles.css">
<main><section id="test"></section></main>
<script type="module">
import { attachWorkbenchPanel } from '/web/workbench-panel.mjs';
import { createEmptyWorkbench } from '/web/workbench-store.mjs';
let calls=0;
const unexpected=()=>{calls++;throw Error('Pointer interactions may not invoke solver');};
const p=attachWorkbenchPanel(document.querySelector('#test'),{
  getTemplate:unexpected, start:unexpected, call:unexpected
});
const store=p.getStore();
let revisions=0;
store.subscribe(()=>revisions++);
function fixture(count=3) {
  const n=createEmptyWorkbench('SVG-POINTER');
  const size=count===3?1:200;
  for (let i=0;i<count;i++) {
    const j=i%size, k=Math.floor(i/size), z=k*5;
    const a=[j*2,1+(k%3),z], b=[j*2+1,1+(k%3),z];
    const m={id:'M'+i,ni_port:'A'+i,nj_port:'B'+i,role:'beam',section:'UB 203x133x25',
      xi_m:a[0],yi_m:a[1],zi_m:a[2],xj_m:b[0],yj_m:b[1],zj_m:b[2]};
    n.joint_ports.push({id:m.ni_port,xyz_m:a},{id:m.nj_port,xyz_m:b});
    n.members.push(m);
  }
  return n;
}
window.probe={
  fixture, panel:p, store,
  status:()=>({
    revision:store.getModel().revision,revisions,calls,
    members:store.getModel().members.length,supports:store.getModel().supports.length,
    undo:store.canUndo(),redo:store.canRedo(),
    selected:[p.getView().getSelectedId(),p.getView2().getSelectedId()],
    camera:[p.getView().getCamera(),p.getView2().getCamera()],
    slices:[p.getView().getSlice(),p.getView2().getSlice()],
    segments:[p.getView().getStats().activeSliceSegments,p.getView2().getStats().activeSliceSegments],
    lastFrame:[p.getView().getStats().lastFrameMs,p.getView2().getStats().lastFrameMs],
  }),
};
const v = document.querySelector('[data-wb="canvas"] svg');
window.probe.context=[];
v.addEventListener('contextmenu', e=>window.probe.context.push(e.defaultPrevented));
store.replaceModel(fixture());
</script>
"""


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/web/_pointer_test.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(HARNESS)))
            self.end_headers()
            self.wfile.write(HARNESS)
        else:
            super().do_GET()

    def log_message(self, *_):
        pass


def run(chrome, evidence):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=ROOT))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{server.server_port}/web/_pointer_test.html")
            page.wait_for_function("window.probe != null")
            q = lambda name: page.locator(f'[data-wb="{name}"]')
            a = q("canvas").locator("svg")
            b = q("canvas2").locator("svg")
            stats = lambda: page.evaluate("probe.status()")
            frame = lambda: page.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            html_bounds = lambda svg: svg.bounding_box()
            tool = lambda name: q("tool").select_option(name)
            # Convert viewBox test coordinates / current painted member paths to CSS pixels.
            def at(svg, x, y):
                return svg.evaluate("""(s,[x,y])=>{const p=s.createSVGPoint();
                    p.x=x;p.y=y;const q=p.matrixTransform(s.getScreenCTM());return [q.x,q.y];}""", [x, y])

            def mid(svg):
                return svg.evaluate("""s=>{const p=s.createSVGPoint(), path=s.querySelector('[data-layer="viewport"] path:nth-child(3)'),
                    n=path.getAttribute('d').match(/^M(-?[0-9.]+),(-?[0-9.]+)L(-?[0-9.]+),(-?[0-9.]+)/).slice(1).map(Number);
                    p.x=(n[0]+n[2])/2;p.y=(n[1]+n[3])/2;const q=p.matrixTransform(path.getScreenCTM());return [q.x,q.y];}""")

            def unchanged(before):
                after = stats()
                for k in ["revision", "revisions", "calls", "members", "supports", "undo", "redo", "selected"]:
                    assert before[k] == after[k], (k, before, after)

            q("dual-toggle").click()
            q("view").select_option("front")
            q("view2").select_option("front")
            q("slice-axis").select_option("Z")
            q("slice-station").select_option("0")
            frame()
            assert stats()["segments"] == [1, 1]
            assert stats()["slices"] == [{"axis": "Z", "station": 0, "tol": .05}] * 2
            assert html_bounds(a) and html_bounds(b)

            page.mouse.click(*mid(b))
            frame()
            assert stats()["selected"] == ["M0", "M0"]
            assert all(v.locator('[data-layer="viewport"] path:nth-child(5)').get_attribute("d") for v in (a, b))
            q("slice-station").select_option("5")
            frame()
            assert "outside shared slice" in q("selection").inner_text()
            assert all(not v.locator('[data-layer="viewport"] path:nth-child(5)').get_attribute("d") for v in (a, b))
            page.mouse.click(*mid(a))
            assert stats()["selected"] == ["M1", "M1"]
            q("dual-toggle").click()
            q("slice-station").select_option("0")
            q("dual-toggle").click()
            frame()
            assert stats()["segments"] == [1, 1] and stats()["slices"][1]["station"] == 0
            assert stats()["selected"] == ["M1", "M1"]
            page.mouse.click(*mid(b))
            assert stats()["selected"] == ["M0", "M0"]

            # Native right clicks and drag never change geometry, selected ID, or camera.
            before = stats()
            x, y = at(a, 300, 130)
            page.mouse.click(x, y, button="right")
            page.mouse.move(x, y)
            page.mouse.down(button="right")
            page.mouse.move(x + 28, y + 10, steps=3)
            page.mouse.up(button="right")
            unchanged(before)
            assert stats()["camera"] == before["camera"]
            assert page.evaluate("probe.context.length > 0 && probe.context.every(x=>!x)")

            # Middle click never clears selection. Middle drag only pans the source view.
            before = stats()
            page.mouse.click(x, y, button="middle")
            unchanged(before)
            page.mouse.move(x, y)
            page.mouse.down(button="middle")
            page.mouse.move(x + 45, y + 18, steps=5)
            page.mouse.up(button="middle")
            unchanged(before)
            camera = stats()["camera"]
            assert camera[0]["pan"] != before["camera"][0]["pan"]
            for k in ["yaw", "pitch", "zoom"]:
                assert camera[0][k] == before["camera"][0][k]
            assert camera[1] == before["camera"][1]
            page.wait_for_timeout(110)
            page.mouse.click(*mid(a))
            assert stats()["selected"] == ["M0", "M0"]

            # Real add mode: non-left buttons don't create starts, complete
            # pending edits, clear selection, or write history.
            q("plane").select_option("XY")
            tool("add-member")
            frame()
            before = stats()
            point1 = at(a, 255, 170)
            point2 = at(b, 220, 190)
            for button in ("right", "middle"):
                page.mouse.click(*point1, button=button)
                unchanged(before)
                assert "Start point set" not in q("status").inner_text()
            page.mouse.click(*point1)
            assert "Start point set" in q("status").inner_text()
            unchanged(before)
            pending = lambda v: v.locator('[data-layer="overlay"] circle').first.get_attribute("visibility")
            assert pending(a) == pending(b) == "visible"
            for button in ("right", "middle"):
                page.mouse.click(*point2, button=button)
                unchanged(before)
                assert pending(a) == pending(b) == "visible"
            page.keyboard.down("Shift")
            page.mouse.click(*point2)
            page.keyboard.up("Shift")
            unchanged(before)
            assert pending(a) == pending(b) == "visible"

            # Trigger a cancellation during a real press. Also show a left
            # drag just beyond the 3px navigation boundary cannot commit.
            page.mouse.move(*point2)
            page.mouse.down()
            pid = b.evaluate("""s=>{for(let i=1;i<20;i++)if(s.hasPointerCapture(i))return i;return 1;}""")
            b.dispatch_event("pointercancel", {"pointerId": pid, "button": 0, "buttons": 0})
            page.mouse.up()
            unchanged(before)
            assert pending(a) == pending(b) == "visible"
            page.mouse.move(*point2)
            page.mouse.down()
            page.mouse.move(point2[0] + 4, point2[1])
            page.mouse.up()
            unchanged(before)
            assert pending(a) == pending(b) == "visible"
            q("view2").select_option("front")
            page.mouse.click(*point2)
            after = stats()
            assert after["members"] == before["members"] + 1 and after["revisions"] == before["revisions"] + 1
            assert after["selected"][0] == after["selected"][1] and after["selected"][0] != "M0"
            assert pending(a) == pending(b) == "hidden" and after["undo"]
            q("undo").click()
            assert stats()["members"] == before["members"] and stats()["redo"]

            tool("add-support")
            frame()
            before = stats()
            point3 = at(a, 180, 180)
            for button in ("right", "middle"):
                page.mouse.click(*point3, button=button)
                unchanged(before)
            page.mouse.click(*point3)
            assert stats()["supports"] == before["supports"] + 1
            assert stats()["revisions"] == before["revisions"] + 1 and stats()["calls"] == 0
            q("undo").click()
            assert stats()["supports"] == before["supports"]
            if evidence:
                page.screenshot(path=evidence / "pointer-dual-view.png", full_page=False)

            # Large geometry: no rerender/model notifications on ignored
            # right events; visible slices are bounded even in split view.
            tool("select")
            q("slice-axis").select_option("all")
            load = page.evaluate("""()=>{const t=performance.now();
                probe.store.replaceModel(probe.fixture(50000)); return performance.now()-t;}""")
            frame()
            s50 = stats()
            assert s50["segments"] == [50000,50000]
            assert [v.locator('[data-layer="viewport"] path').count() for v in (a,b)] == [5,5]
            q("slice-axis").select_option("Z")
            frame()
            assert q("slice-station").locator("option").count() <= 160
            assert stats()["segments"] == [200,200]
            before = stats()
            t = time.perf_counter()
            p4 = at(a,300,150)
            for _ in range(8):
                page.mouse.click(*p4, button="right")
            ignore_ms = (time.perf_counter()-t)*1000
            frame()
            unchanged(before)
            assert stats()["lastFrame"] == before["lastFrame"], (stats(),before)
            assert stats()["camera"] == before["camera"]
            assert not errors, errors
            result = {"browser": browser.version, "viewport": [1440,900],
                      "cases": "selection both directions, slice/close/open, right click/drag, middle pan only, left construction, Shift drag mode, canceled press, 4px drag, Undo/Redo, no solve",
                      "full50k_dual_draw_ms": s50["lastFrame"], "full50k_store_and_pack_ms": load,
                      "slice50k_both_active_members": stats()["segments"],
                      "slice_render_ms_each": before["lastFrame"], "ignored_right_round_trip_ms_8": ignore_ms,
                      "right_click_queued_no_svg_draw": True, "solver_calls": stats()["calls"], "page_errors":errors}
            print(json.dumps(result, indent=2))
            browser.close()
            return result
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--chrome", required=True)
    p.add_argument("--evidence", type=Path)
    args = p.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=True)
    result = run(args.chrome, args.evidence)
    if args.evidence:
        (args.evidence / "pointer-receipt.json").write_text(json.dumps(result, indent=2) + "\n")
