"""Actual offline Workbench controls: spatial EB, torque arm, spatial frame.
Automated browser evidence, not a manual live-candidate acceptance run.
"""
import argparse,copy,functools,http.server,json,math,os,re,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from scipy.optimize import brentq
from b5_public_benchmark import public_b5_model
from spatial_eb_external import cases
from test_workbench_shear_3d import SEC,G,setup

p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[];out={};failed_requests=[];console_errors=[]
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.on("requestfailed",lambda rq:failed_requests.append({"url":rq.url,"failure":rq.failure}))
        page.on("console",lambda msg:console_errors.append(msg.text) if msg.type=="error" else None)
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        engine="document.querySelector('#engine').textContent.includes('PyNite ready')"
        page.wait_for_function(engine,timeout=180000);page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
        # The service-worker controller proves activation, not completeness.
        # Verify every built shell/data/runtime asset in Cache Storage,
        # not the browser HTTP cache or only the engineering ZIP.
        cache_check=page.evaluate(r"""async()=>{let c=await (await fetch('runtime-config.json')).json(),m=await (await fetch('../build-manifest.json')).json();
          let urls=[new URL(c.bundleURL,location.href).href,...Object.keys(m).filter(n=>/^(runtime|wheels|web|data)\//.test(n)&&n!=='web/sw.js').map(n=>new URL('../'+n,location.href).href)];
          let absent=[];for(const u of urls)if(!(await caches.match(u)))absent.push(u);return {expected:urls.length,absent};}""")
        (a.evidence/"cache-inventory.json").write_text(json.dumps(cache_check,indent=2))
        assert not cache_check["absent"],cache_check
        ctx.set_offline(True);page.reload(wait_until="domcontentloaded")
        try:page.wait_for_function(engine,timeout=120000)
        except Exception:
            (a.evidence/"offline-startup-diagnostic.json").write_text(json.dumps({"page":page.locator("body").inner_text(),"failed_requests":failed_requests,"console_errors":console_errors,"page_errors":errors},indent=2))
            page.screenshot(path=a.evidence/"offline-startup-failed.png");raise
        page.get_by_role("button",name="3D Workbench",exact=True).click()
        q=lambda k:page.locator(f'[data-wb="{k}"]')
        def load(model,name,combination,mesh):
            file=a.evidence/(name+"-model.json");file.write_text(json.dumps(model,indent=2))
            q("file").set_input_files(file.resolve());expect(q("status")).to_contain_text("Draft model loaded")
            original=json.loads(q("json").input_value());legacy=q("method").input_value()
            page.locator('[data-ux-stage="analyze"]').click();nav=page.locator('[data-hud="shear-panel"]')
            if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
            nav.click();q("shear-method").select_option("corotational_eb_3d")
            q("shear-combination").select_option(combination);q("shear-subdivisions").select_option(str(mesh))
            expect(q("shear-manual")).to_be_hidden();expect(q("shear-aisc-label")).to_be_hidden()
            expect(q("shear-area-note")).to_contain_text("Spatial Euler–Bernoulli")
            expect(q("shear-download")).to_be_disabled()
            return original,legacy
        def run(name,original,legacy):
            q("shear-run").click();expect(q("shear-status")).to_contain_text("physical equilibrium PASS",timeout=240000)
            with page.expect_download(timeout=180000) as d:q("shear-download").click()
            dest=a.evidence/(name+"-result.json");d.value.save_as(dest);r=json.loads(dest.read_text())
            assert r["method"]=="corotational_eb_3d" and r["status"]=="REVIEW_ONLY"
            assert r["defl_ok"] is None and r["engineering_status"]["deflection"]["status"]=="NOT_EVALUATED"
            assert r["engineering_status"]["equilibrium"]["status"]=="PASS"
            assert r["equilibrium"]["status"]=="PASS" and all(abs(x)<=y for x,y in zip(r["equilibrium"]["residual_fx_fy_fz_mx_my_mz"],r["equilibrium"]["tolerance_fx_fy_fz_mx_my_mz"]))
            assert all(v["Ay_m2"] is None and v["Az_m2"] is None for v in r["section_properties"].values())
            assert all(len(v["global_end_actions_current"])==12 for v in r["member_actions"].values())
            assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
            expect(q("shear-std")).to_be_disabled();q("shear-status").scroll_into_view_if_needed()
            page.screenshot(path=a.evidence/(name+".png"))
            return r
        m=public_b5_model();original,legacy=load(m,"b5-spatial", "B5-01",16)
        r=run("b5-spatial",original,legacy)
        x=r["node_displacements_m_rad"]["P2"][0];mz=r["support_reactions_kn_knm"]["SUP1"][5]
        assert abs(x/(1.14538*.0254)-1)<.01 and abs(mz/(61.36*.0254*4.4482216152605)-1)<.005
        out["B5"]={"x_mm":x*1000,"mz_knm":mz,"physical":r["equilibrium"]}
        q("shear-method").select_option("corotational_3d");expect(q("shear-subdivisions")).to_have_value("8")
        assert q("shear-subdivisions").locator("option").filter(has_text=re.compile(r"^16$")).evaluate("(o)=>o.disabled&&o.hidden")
        expect(q("shear-download")).to_be_disabled()
        L=2.;arm=.2;amplitude=.18;force=amplitude*G*SEC.J/(L*arm)
        m=json.loads(json.dumps(setup((L,0,0),load=(0,0,force,0,0,0))))
        ld=m["interface_loads"][0];ld["action_reference"]="interface";ld["eccentricity_xyz_m"]=[0,arm,0]
        m["interface_loads"].append({**copy.deepcopy(ld),"id":"COUNTER","action_reference":"target","eccentricity_xyz_m":[0,0,0],"actions_by_case":{"D":{"FZ":-force}}})
        original,legacy=load(m,"eccentric-torque","C",4);r=run("eccentric-torque",original,legacy)
        theta=brentq(lambda t:t-amplitude*math.cos(t),0,amplitude)
        assert abs(r["node_displacements_m_rad"]["B"][3]-theta)<2e-8
        assert abs(r["support_reactions_kn_knm"]["SA"][3]+force*arm*math.cos(theta))<1e-7
        out["eccentric"]={"rotation_rad":r["node_displacements_m_rad"]["B"][3],"expected_rad":theta,"physical":r["equilibrium"]}
        name,m,_,_,combo=next(row for row in cases() if row[0].endswith("PLATFORM"))
        original,legacy=load(m,"equipment-platform","C",2);r=run("equipment-platform",original,legacy)
        assert len(r["member_actions"])==12 and "SPRING-J" in r["support_reactions_kn_knm"]
        assert r["convergence"]["mesh_elements"]==25
        assert r["combination_factors"]=={"D":1.2,"W":1.0,"E":.8}
        out["platform"]={"elements":r["convergence"]["mesh_elements"],"physical":r["equilibrium"],"spring":r["support_reactions_kn_knm"]["SPRING-J"]}
        m=copy.deepcopy(m);m["members"][0]["releases_j"]=[False,False,False,False,False,True]
        original,legacy=load(m,"unsupported-released-frame","C",2)
        q("shear-run").click();expect(q("shear-status")).to_contain_text("member releases not qualified",timeout=120000)
        expect(q("shear-download")).to_be_disabled()
        assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
        # Actual production P-Delta example with released brace fields:
        # force statics are independently balanced; displaced moments are
        # diagnostic and not evaluated, even when diagnostic norm is large.
        q("file").set_input_files((a.site/"data/examples/T3_Equipment_Combined_Footing_Plate2D_EC3.json").resolve())
        expect(q("status")).to_contain_text("Draft model loaded");q("method").select_option("p_delta")
        q("solve").click();expect(q("status")).to_contain_text("Analysis returned",timeout=180000)
        page.locator('[data-ux-stage="review"]').click()
        nav=page.locator('[data-hud="results-box"]')
        if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
        nav.click();ex=q("results-explorer")
        expect(ex.locator('[data-review-domain="frame"]')).to_have_attribute("data-review-status","NOT_EVALUATED")
        expect(ex.locator('[data-review-domain="deflection"]')).to_have_attribute("data-review-status","REVIEW")
        expect(ex).to_contain_text("Equilibrium: NOT_EVALUATED (0/4 PASS; 0 FAIL; 4 incomplete)")
        summary=q("coverage-summary")
        if not summary.is_visible():summary.locator("xpath=..").locator("summary").click()
        expect(summary).to_contain_text("Displaced Frame Equilibrium: NOT_EVALUATED")
        expect(summary).to_contain_text("|dM|=not evaluated")
        with page.expect_download(timeout=180000) as d:q("download-result").click()
        file=a.evidence/"released-t3-actual-result.json";d.value.save_as(file)
        status=json.loads(file.read_text())["result"]
        assert status["defl_ok"] is None and status["engineering_status"]["deflection"]["status"]=="REVIEW"
        assert status["engineering_status"]["equilibrium"]["status"]=="NOT_EVALUATED"
        assert status["engineering_status"]["equilibrium"]["max_evaluated_moment_norm_knm"] is None
        assert all(v["force_status"]=="PASS" and v["moment_status"]=="NOT_EVALUATED" and v["diagnostic_moment_exceeds_tolerance"] for v in status["equilibrium_by_combo"].values())
        summary.scroll_into_view_if_needed();page.screenshot(path=a.evidence/"released-t3-coverage.png")
        report_nav=page.locator('[data-hud="schedule-report-box"]')
        if not report_nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
        report_nav.click()
        report=q("schedule-report")
        with page.expect_download(timeout=180000) as d:report.get_by_role("button",name="Export printable engineering report (HTML)").click()
        report_file=a.evidence/"released-t3-engineering-report.html";d.value.save_as(report_file)
        html=report_file.read_text()
        assert "Deflection status" in html and "NODAL_ONLY_FOR_RELEASED_MEMBERS" in html and "Equilibrium status" in html and "diagnostic only" in html
        out["released_t3_status"]=status["engineering_status"]
        assert not errors,errors
        out.update(offline_reload=True,cached_built_assets=cache_check["expected"],legacy_methods_unchanged=True,released_frame_held=True,page_errors=errors)
        (a.evidence/"receipt.json").write_text(json.dumps(out,indent=2));print(json.dumps(out));b.close()
finally:s.shutdown()
