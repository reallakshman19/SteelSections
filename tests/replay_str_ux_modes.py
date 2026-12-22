"""Actual desktop mode-isolation and canonical export replay. Source-only, no WASM solve."""
import argparse,json,mimetypes
from pathlib import Path
from urllib.parse import urlparse,unquote
from playwright.sync_api import sync_playwright,expect

p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--chromium',required=True);p.add_argument('--out',required=True);args=p.parse_args()
root=Path(args.root).resolve();out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox']);ctx=b.new_context(viewport={'width':1440,'height':900},accept_downloads=True,service_workers='block');page=ctx.new_page();page.set_default_timeout(90000);errs=[];page.on('pageerror',lambda e:errs.append(str(e)))
 def serve(route):
  path=(root/unquote(urlparse(route.request.url).path).lstrip('/')).resolve()
  if path.name=='runtime-config.json':return route.fulfill(status=503,content_type='text/plain',body='Deliberate solver offline; source-only replay')
  if not path.is_relative_to(root) or not path.is_file():return route.fulfill(status=404,body='Not found')
  mime='application/javascript' if path.suffix=='.mjs' else mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
  route.fulfill(status=200,content_type=mime,body=path.read_bytes())
 page.route('https://steelsections.invalid/**',serve);page.goto('https://steelsections.invalid/web/index.html',timeout=120000)
 expect(page.locator('#catalogue-status')).to_contain_text('89 from locked CSV');expect(page.locator('#engine')).to_contain_text('Solver unavailable')
 expect(page.locator('#single-inspector')).to_be_visible();expect(page.locator('#single-results')).to_be_visible();expect(page.locator('#workbench-panel')).to_be_hidden()
 canvas=page.locator('#svg-stage').bounding_box();insp=page.locator('#single-inspector').bounding_box();assert canvas['x']<insp['x'] and canvas['width']>600,(canvas,insp)
 def export(selector,path):
  with page.expect_download(timeout=90000) as pending: page.locator(selector).click()
  d=pending.value;d.save_as(str(out/path));return json.loads((out/path).read_text())
 before=export('#save','single-before.json');page.screenshot(path=str(out/'single-support.png'))
 page.get_by_role('button',name='3D Workbench',exact=True).click();expect(page.locator('#single-inspector')).to_be_hidden();expect(page.locator('#single-results')).to_be_hidden();expect(page.locator('#workbench-panel')).to_be_visible();assert page.locator('#workbench-panel').bounding_box()['width']>1000
 page.locator('[data-wb=example]').select_option('T1_2Tier_Rack_BS5950');expect(page.locator('[data-wb=status]')).to_contain_text('Loaded industrial prototype');wb=export('[data-wb=save]','workbench-before.json');page.screenshot(path=str(out/'workbench.png'))
 page.get_by_role('button',name='Single Support',exact=True).click();expect(page.locator('#single-inspector')).to_be_visible();expect(page.locator('#workbench-panel')).to_be_hidden();assert export('#save','single-restored.json')==before
 page.locator('input[name=fy_vertical_kn]').fill('40');changed=export('#save','single-changed.json');assert changed['input']['fy_vertical_kn']==40 and before['input']['fy_vertical_kn']==35
 page.get_by_role('button',name='3D Workbench',exact=True).click();assert export('[data-wb=save]','workbench-restored.json')==wb
 page.get_by_role('button',name='Single Support',exact=True).click();page.get_by_role('button',name='Audit JSON',exact=True).click();expect(page.locator('#detail')).to_be_visible();expect(page.locator('#svg-stage')).to_be_hidden();page.get_by_role('button',name='Structure SVG & Summary',exact=True).click();expect(page.locator('#svg-stage')).to_be_visible();expect(page.locator('#detail')).to_be_hidden()
 assert not errs,errs
 receipt={'viewport':'1440x900','chrome':b.version,'execution':'source-only, deliberately unavailable solver','checks':['catalogue independent of engine','single mode canvas left + inspector right','workbench full width/exclusive mode','single→workbench→single exact canonical snapshot','single Fy change does not change workbench model','raw audit optional/toggle'],'page_errors':errs,'canvas':canvas,'inspector':insp}
 (out/'receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));b.close()
