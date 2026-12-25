"""Regression: culled members re-enter view on the *first* wheel frame; SVG text is CAD-only."""
import argparse,functools,http.server,json,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        page=b.new_page(viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        q("example").select_option("T1_2Tier_Rack_BS5950");expect(q("status")).to_contain_text("Loaded industrial prototype")
        original=q("json").input_value()
        # Actual served renderer, independent small geometry with known viewport
        # crossings: center remains; two parallel members re-enter on zoom out.
        receipt=page.evaluate("""async()=>{
          const {createSpatialView}=await import('./workbench-spatial.mjs');
          const host=document.createElement('div');host.style.cssText='position:fixed;inset:0;width:900px;height:520px;z-index:9999;background:white';document.body.append(host);
          const view=createSpatialView(host,{width:900,height:520});
          const members=[-5,0,5].map((x,i)=>({id:'M'+i,xi_m:x,yi_m:0,zi_m:0,xj_m:x,yj_m:2,zj_m:0,role:'beam'}));
          view.setModel({members,joint_ports:[],supports:[],loads:[],foundations:[],sleepers:[]});
          view.view('front');view.setCamera({zoom:1.5});
          const svg=host.querySelector('svg'),path=svg.querySelector('[data-layer=viewport]>path:nth-child(3)');
          const count=()=> (path.getAttribute('d').match(/M/g)||[]).length;
          const before=count();const r=svg.getBoundingClientRect();
          svg.dispatchEvent(new WheelEvent('wheel',{deltaY:Math.log(1.5)*1000,clientX:r.x+r.width/2,clientY:r.y+r.height/2,bubbles:true,cancelable:true}));
          await new Promise(resolve=>requestAnimationFrame(()=>resolve()));
          const wheel=count();const transform=svg.querySelector('[data-layer=viewport]').getAttribute('transform');
          await new Promise(resolve=>setTimeout(resolve,160));const settled=count();
          host.remove();return {before,wheel,settled,transform};
        }""")
        assert receipt["before"]==1 and receipt["wheel"]==3 and receipt["settled"]==3,receipt
        svg=q("canvas").locator("svg");assert svg.evaluate("e=>getComputedStyle(e).userSelect")== "none"
        label=svg.locator("text").filter(has_text="visible case cues").first
        if label.is_visible():
            r=label.bounding_box();page.mouse.move(r["x"]+2,r["y"]+r["height"]/2);page.mouse.down();page.mouse.move(r["x"]+min(100,r["width"]-2),r["y"]+r["height"]/2,steps=6);page.mouse.up()
        else:
            r=svg.bounding_box();page.mouse.move(r["x"]+30,r["y"]+30);page.mouse.down();page.mouse.move(r["x"]+230,r["y"]+70,steps=6);page.mouse.up()
        assert page.evaluate("getSelection().toString()")== ""
        assert q("json").input_value()==original and not errors,errors
        receipt.update(native_svg_text_selection=False,model_unchanged=True,page_errors=errors)
        page.screenshot(path=a.evidence/"rack-no-native-selection.png")
        (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));b.close()
finally:server.shutdown()
