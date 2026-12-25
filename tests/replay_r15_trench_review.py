"""Actual desktop trench geometry/analytical wall review; no frame solver coupling."""
import argparse, functools, http.server, json, math, os, threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--evidence',type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=a.site.resolve()));threading.Thread(target=s.serve_forever,daemon=True).start();errors=[]
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':900},accept_downloads=True);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(f'http://127.0.0.1:{s.server_port}/web/index.html');page.get_by_role('button',name='3D Workbench',exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]');model=lambda:json.loads(q('json').input_value());q('file').set_input_files(a.site/'data/examples/T1_2Tier_Rack_BS5950.json');expect(q('status')).to_contain_text('Draft model loaded');before=model();page.locator('[data-ux-stage="connections"]').click();page.locator('[data-hud="foundation-rebar-box"]').click();box=q('trench-review');box.locator('summary').click();review=box.get_by_role('button',name='Preview trench geometry and wall strips');review.click();expect(box.get_by_role('status')).to_contain_text('positive explicit');box.get_by_role('button',name='Load explicit synthetic benchmark').click();review.click();expect(box.get_by_role('status')).to_contain_text('REVIEW_ONLY_ANALYTICAL_WALL_STRIPS');expect(box).to_contain_text('Gross concrete geometry 6.040');expect(box).to_contain_text('left: V 30.000 kN/m | M 20.000 kNm/m | tip 0.4096 mm');expect(box).to_contain_text('right: V 25.000 kN/m | M 20.000 kNm/m | tip 0.4608 mm');page.wait_for_function('document.querySelector("[data-trench-review] img").naturalWidth>0');page.screenshot(path=a.evidence/'trench-panel.png');assert model()==before
  for label,name in [('Download trench GA SVG','ga.svg'),('Download trench review JSON','review.json')]:
   with page.expect_download() as dl:box.get_by_role('button',name=label).click()
   dl.value.save_as(a.evidence/name)
  r=json.loads((a.evidence/'review.json').read_text());assert r['status']=='REVIEW_ONLY_ANALYTICAL_WALL_STRIPS' and len(r['holds'])==4;assert math.isclose(r['geometry']['gross_concrete_volume_m3'],6.04)
  box.get_by_label('Left top pressure (kPa)').fill('2');expect(box.get_by_role('button',name='Save reviewed trench metadata')).to_be_disabled();review.click();box.get_by_role('button',name='Save reviewed trench metadata').click();expect(q('status')).to_contain_text('Trench review metadata saved');after=model();assert after['metadata']['trench_review']['left_top_kpa']==2
  for key in set(before)|set(after):
   if key not in ('revision','metadata'):assert before.get(key)==after.get(key),key
  q('undo').click();assert model()==before;assert not errors,errors
  (a.evidence/'browser-receipt.json').write_text(json.dumps({'mechanics_unchanged':True,'explicit_missing_held':True,'preview_and_download':True,'stale_input_guard':True,'save_undo_exact':True,'page_errors':errors},indent=2));b.close()
finally:s.shutdown()
