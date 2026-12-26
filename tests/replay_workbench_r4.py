"""R4 paired physical navigation, responsive area and cold/warm browser receipts.

Setup (load same repository model, optional solve, exact ID lookup) is excluded
from the navigation endpoint. Each click/wheel is an actual Playwright browser
gesture. No direct DOM event or synthetic scroll mutation is counted as a user
action. Direct visible route or a group's first route is tried before scrolling.
"""
import argparse, json, hashlib, statistics, time, traceback
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from replay_workbench_r3 import serve, EXAMPLES, SURFACES

JOURNEYS = [
 ("member physical stub",0,"members","physical-stub-box","loads"),
 ("member assembly",0,"members","assembly-library-box","model"),
 ("member attachment",0,"members","attach-box","model"),
 ("joint weld or bolt assessment",0,"joint_ports","joint-box","connections"),
 ("load register",0,"interface_loads","bulk-load-box","loads"),
 ("solved support reactions",0,"supports","results-box","review"),
 ("foundation civil handover",2,"foundations","uxml-civil-panel","review"),
 ("sleeper material report",1,"sleepers","schedule-report-box","review"),
 ("current model UXML exchange",2,None,"uxml-current-panel","review"),
]
FIRST={"project":"settings-box","model":"inspector-box","loads":"member-loads-box",
       "connections":"joint-context-box","analyze":"health-box","review":"results-box"}
LAZY={"uxml-current":"uxml/workbench-exchange-panel.mjs",
      "environmental-wind":"workbench-environmental-wind.mjs",
      "environmental-seismic":"workbench-environmental-seismic.mjs"}

def model_digest(m):
    return hashlib.sha256(json.dumps(m,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def start(page,url):
    page.goto(url)
    page.get_by_role("button",name="3D Workbench",exact=True).click()
    expect(page.locator('[data-wb="canvas"] svg')).to_be_visible()

def load(page,index):
    page.locator('[data-wb="example"]').select_option(EXAMPLES[index])
    expect(page.locator('[data-wb="status"]')).to_contain_text("Loaded industrial prototype "+EXAMPLES[index],timeout=30000)
    return json.loads(page.locator('[data-wb="json"]').input_value())

def select(page,kind,ident):
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    if not page.locator(".wb-lookup").evaluate("e=>e.open"):page.locator(".wb-lookup summary").click()
    q("entity-kind").select_option(kind);q("entity-id").fill(ident);q("find-entity").click()
    expect(q("selection")).to_contain_text(ident)

def in_nav(nav,button):
    a,b=nav.bounding_box(),button.bounding_box()
    return bool(a and b and b["x"]>=a["x"]-1 and b["y"]>=a["y"]-1 and
                b["x"]+b["width"]<=a["x"]+a["width"]+1 and b["y"]+b["height"]<=a["y"]+a["height"]+1)

def route(page,key,group,actions):
    nav=page.locator(".wb-hud-nav")
    button=nav.locator(f'[data-hud="{key}"]')
    destination=page.locator(f'[data-wb="{key}"]')
    def click(locator,label):
        locator.click();actions.append({"type":"click","target":label})
    if destination.is_visible():return
    if in_nav(nav,button):
        click(button,key);return
    if FIRST[group]==key:
        click(page.locator(f'[data-ux-stage="{group}"]'),group)
        if destination.is_visible():return
    if not button.is_visible():
        # Legacy quick-card mode can hide other routes. Expand it through the
        # actual visible UI, rather than using locator click's implicit scroll.
        more=page.get_by_role("button",name="All panels",exact=False)
        if more.is_visible():click(more,"All panels")
    if not button.is_visible():
        click(page.locator(f'[data-ux-stage="{group}"]'),group)
    for _ in range(4):
        if in_nav(nav,button):
            click(button,key);return
        a,b=nav.bounding_box(),button.bounding_box()
        assert a and b,(key,a,b)
        delta=nav.evaluate("e=>({horizontal:e.scrollWidth>e.clientWidth+2,vertical:e.scrollHeight>e.clientHeight+2})")
        dx=round(b["x"]+b["width"]/2-a["x"]-a["width"]/2) if delta["horizontal"] else 0
        dy=round(b["y"]+b["height"]/2-a["y"]-a["height"]/2) if delta["vertical"] else 0
        assert dx or dy,(key,a,b,delta)
        page.mouse.move(a["x"]+a["width"]/2,a["y"]+a["height"]/2)
        page.mouse.wheel(dx,dy);actions.append({"type":"wheel","dx":dx,"dy":dy})
        page.wait_for_timeout(230)
    raise AssertionError(f"Target not reached using physical directory gestures: {key}")

def witness(page,key,source,out):
    q=lambda k:page.locator(f'[data-wb="{k}"]')
    expect(q(key)).to_be_visible()
    if key=="physical-stub-box":
        expect(q("physical-stub-editor").get_by_label("Physical stub station from host i (mm)",exact=True)).to_be_visible()
    elif key=="assembly-library-box":
        expect(q("assembly-library").get_by_role("button",name="Save selected assembly")).to_be_visible()
    elif key=="attach-box":
        expect(q("attach-editor")).not_to_contain_text("Select a host member.")
        assert q("attach-editor").locator("input,select,button").count()>2
    elif key=="joint-box":
        expect(q("joint-load")).to_be_visible()
        assert q("joint-member").count()==1
    elif key=="bulk-load-box":
        expect(q("bulk-load-register").get_by_role("button",name="Preview register")).to_be_visible()
    elif key=="results-box":
        expect(q("results-explorer")).to_contain_text("Joint / support")
    elif key=="uxml-civil-panel":
        expect(q("uxml-civil").get_by_role("button",name="Preview current civil handover")).to_be_visible()
    elif key=="schedule-report-box":
        btn=q("schedule-report").get_by_role("button",name="Material takeoff CSV",exact=False)
        expect(btn).to_be_visible()
        with page.expect_download() as d:btn.click()
        d.value.save_as(out/"sleeper-mto.csv")
        return {"supplementary_action":"Download MTO CSV (excluded from navigation count)", "sha256":hashlib.sha256((out/"sleeper-mto.csv").read_bytes()).hexdigest()}
    elif key=="uxml-current-panel":
        expect(q("uxml-current").get_by_role("button",name="Preview current model UXML")).to_be_visible()
        q("uxml-current").get_by_role("button",name="Preview current model UXML").click()
        expect(page.locator('[data-uxml-current="status"]')).to_contain_text("NOT_RUN_OR_STALE",timeout=60000)
        with page.expect_download() as d:page.locator('[data-uxml-current="receipt"]').click()
        d.value.save_as(out/"current-uxml-receipt.json")
        return {"supplementary_action":"Preview and download current UXML receipt (excluded from navigation count)"}
    return {}

def journeys(browser,url,out):
    rows=[]
    ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    try:
      for index,(name,example,kind,key,group) in enumerate(JOURNEYS):
        page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        actions=[];row={"journey":name,"example":EXAMPLES[example],"route":key,"actions":actions}
        try:
          start(page,url);source=load(page,example)
          if key=="results-box":
            page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
            page.locator('[data-wb="solve"]').click()
            expect(page.locator('[data-wb="status"]')).to_contain_text("Analysis returned",timeout=240000)
          if kind:
            entity=source[kind][0]
            if kind=="joint_ports":
                entity=next(p for p in source[kind] if sum(p["id"] in [m["ni_port"],m["nj_port"]] for m in source["members"])>=2)
            select(page,kind,entity["id"]);row["selected_entity"]=entity["id"]
          row["start_panel"]=page.locator('[data-hud][aria-pressed="true"]').get_attribute("data-hud")
          row["setup_actions_excluded"]="Same example and exact entity lookup; solve where necessary"
          t=time.monotonic();route(page,key,group,actions);expect(page.locator(f'[data-wb="{key}"]')).to_be_visible()
          row["navigation_ms"]=round((time.monotonic()-t)*1000)
          row["navigation_count"]=len(actions)
          page.screenshot(path=out/f"{index+1:02d}-{key}.png")
          row.update(witness(page,key,source,out))
          row["model_sha256"]=model_digest(source)
          assert model_digest(json.loads(page.locator('[data-wb="json"]').input_value()))==row["model_sha256"]
          if kind:expect(page.locator('[data-wb="selection"]')).to_contain_text(row["selected_entity"])
          assert not errors,errors
          row["pass"]=True
        except Exception as e:
          row.update({"pass":False,"error":str(e),"trace":traceback.format_exc()})
          try:page.screenshot(path=out/f"failed-{index+1}.png")
          except Exception:pass
        finally:
          row["page_errors"]=errors;rows.append(row);page.close()
          print(out.name,name,row.get("navigation_count"),row["pass"],row.get("error",""),flush=True)
    finally:ctx.close()
    return rows

def layout(browser,url,out):
    ctx=browser.new_context(viewport={"width":1440,"height":900});page=ctx.new_page()
    rows=[]
    try:
      start(page,url);source=load(page,2);q=lambda k:page.locator(f'[data-wb="{k}"]')
      q("overlay-toggle").click()
      for width,height in [(1920,1080),(1440,900),(1280,720),(1024,768),(960,650)]:
        page.set_viewport_size({"width":width,"height":height});page.wait_for_timeout(140)
        for compact in (False,True):
          if compact:q("layout-profile").click()
          r=page.evaluate("""ss=>{let c=document.querySelector('[data-wb=canvas]').getBoundingClientRect(),w=document.querySelector('#workbench-panel').getBoundingClientRect();return {canvas:[c.width,c.height],area:c.width*c.height/(w.width*w.height),over:ss.flatMap(s=>{const e=document.querySelector(s);if(!e||!e.getClientRects().length)return [];return e.scrollWidth>e.clientWidth+2?[s]:[]})}}""",SURFACES)
          r.update({"viewport":[width,height],"profile":"canvas-first" if compact else "standard"})
          rows.append(r);page.screenshot(path=out/f"layout-{width}-{r['profile']}.png")
          if compact:q("layout-profile").click()
      assert json.loads(q("json").input_value())==source
      # All moved display controls remain reachable at narrow width.
      options=page.get_by_text("Display options",exact=True)
      if options.is_visible():
        options.click()
        for k in ("heat-svg","heat-png","slice-axis","slice-station"):expect(q(k)).to_be_visible()
        options.click()
      project=page.get_by_text("Project tools",exact=True)
      if project.is_visible():
        project.click()
        for k in ("convert","staad-open"):expect(q(k)).to_be_visible()
        project.click()
        page.set_viewport_size({"width":1440,"height":900})
        expect(q("convert")).to_be_visible();expect(q("staad-open")).to_be_visible()
        assert json.loads(q("json").input_value())==source
      return rows
    finally:ctx.close()

def timings(browser,url,out,pairs=10):
    data=[]
    for i in range(pairs):
      ctx=browser.new_context(viewport={"width":1440,"height":900});page=ctx.new_page();requests=[]
      page.on("request",lambda r:requests.append(r.url))
      try:
        t=time.monotonic();start(page,url);cold=round((time.monotonic()-t)*1000)
        initial={k:any(u.endswith(v) for u in requests) for k,v in LAZY.items()}
        page.wait_for_function("!!navigator.serviceWorker.controller",timeout=180000)
        requests.clear();t=time.monotonic();start(page,url);warm=round((time.monotonic()-t)*1000)
        data.append({"sample":i+1,"cold_ms":cold,"warm_ms":warm,"initial_page_module_requests":initial})
      finally:ctx.close()
    return data

def offline(browser,url,out):
    ctx=browser.new_context(viewport={"width":1440,"height":900});page=ctx.new_page()
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    try:
      start(page,url);source=load(page,0);q=lambda k:page.locator(f'[data-wb="{k}"]')
      for k in LAZY:expect(q(k)).to_have_attribute("data-lazy-state","idle")
      page.wait_for_function("!!navigator.serviceWorker.controller",timeout=180000);ctx.set_offline(True)
      route(page,"environmental-loads-box","loads",[])
      for key,label in [("wind","Preview signed wind resultants"),("seismic","Preview mass and signed inertia")]:
        q("env-"+key+"-tab").click()
        host=q("environmental-"+key)
        expect(host).to_have_attribute("data-lazy-state","ready",timeout=30000)
        expect(host.get_by_role("button",name=label)).to_be_visible()
        page.screenshot(path=out/f"offline-{key}.png")
      route(page,"uxml-current-panel","review",[])
      expect(q("uxml-current")).to_have_attribute("data-lazy-state","ready",timeout=30000)
      expect(q("uxml-current").get_by_role("button",name="Preview current model UXML")).to_be_visible()
      assert source==json.loads(q("json").input_value()) and not errors
      return {"first_open_offline":list(LAZY),"model_unchanged":True,"page_errors":errors}
    finally:ctx.close()

def main():
    p=argparse.ArgumentParser()
    for key in ("baseline","r3","candidate","evidence"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    result={}
    with sync_playwright() as pw,serve(a.baseline) as baseline,serve(a.r3) as r3,serve(a.candidate) as candidate:
      b=pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"])
      for version,url in [("baseline",baseline),("r3",r3),("candidate",candidate)]:
        dest=a.evidence/version;dest.mkdir(exist_ok=True)
        data={"journeys":journeys(b,url,dest)};result[version]=data
        if version!="baseline":
          try:data["layouts"]=layout(b,url,dest)
          except Exception as e:data["layout_error"]=str(e)
          try:data["timings"]=timings(b,url,dest)
          except Exception as e:data["timing_error"]=str(e)
        if version=="candidate":
          try:data["offline"]=offline(b,url,dest)
          except Exception as e:data["offline_error"]=str(e)
        (dest/"receipt.json").write_text(json.dumps(data,indent=2))
      b.close()
    counts={}
    for version,data in result.items():
      rows=data["journeys"];counts[version]=sum(x["navigation_count"] for x in rows) if all(x["pass"] for x in rows) else None
    parity=all(len({result[v]["journeys"][i].get("model_sha256") for v in result})==1 and all(result[v]["journeys"][i]["pass"] for v in result) for i in range(len(JOURNEYS)))
    summary={"counts":counts,"same_canonical_models":parity,"reductions":{v:100*(counts[v]-counts["candidate"])/counts[v] if counts[v] and counts["candidate"] is not None else None for v in ("baseline","r3")},"layout_regain":[]}
    for prior,current in zip(result["r3"].get("layouts",[]),result["candidate"].get("layouts",[])):
      summary["layout_regain"].append({"viewport":current["viewport"],"profile":current["profile"],"r3_ratio":prior["area"],"candidate_ratio":current["area"],"relative_gain_pct":100*(current["area"]/prior["area"]-1),"overflow":current["over"]})
    for v in ("r3","candidate"):
      times=result[v].get("timings",[])
      if times:summary[v+"_timing"]={k:{"median":statistics.median(x[k] for x in times),"samples":len(times)} for k in ("cold_ms","warm_ms")}
    (a.evidence/"comparison.json").write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
    assert parity and all(counts[v] is not None for v in result),summary
    assert all("layout_error" not in result[v] and "timing_error" not in result[v] for v in ("r3","candidate"))
    assert all(not r["over"] for r in result["candidate"]["layouts"])
    assert "offline" in result["candidate"],result["candidate"].get("offline_error")
if __name__=="__main__":main()
