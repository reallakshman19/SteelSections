"""Actual offline Workbench control replay for explicit biaxial and spherical pins.
Synthetic public engineering models only. Not a manual live-candidate session.
"""
import argparse,copy,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from test_corotational_pins_3d import biax_beam,ball_spring,SEC,E,BIAX,BALL

p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);p.add_argument("--evidence",type=Path,required=True)
a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=a.site.resolve()))
threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[];failed=[];out={}
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx=b.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.on("requestfailed",lambda q:failed.append({"url":q.url,"failure":q.failure}))
        page.goto(f"http://127.0.0.1:{s.server_port}/web/index.html")
        engine="document.querySelector('#engine').textContent.includes('PyNite ready')"
        page.wait_for_function(engine,timeout=180000);page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=60000)
        cache_check=page.evaluate(r"""async()=>{let c=await (await fetch('runtime-config.json')).json(),m=await (await fetch('../build-manifest.json')).json();
          let urls=[new URL(c.bundleURL,location.href).href,...Object.keys(m).filter(n=>/^(runtime|wheels|web|data)\//.test(n)&&n!=='web/sw.js').map(n=>new URL('../'+n,location.href).href)];
          let absent=[];for(const u of urls)if(!(await caches.match(u)))absent.push(u);return {expected:urls.length,absent};}""")
        (a.evidence/"cache-inventory.json").write_text(json.dumps(cache_check,indent=2));assert not cache_check["absent"],cache_check
        ctx.set_offline(True);page.reload(wait_until="domcontentloaded")
        try:page.wait_for_function(engine,timeout=120000)
        except Exception:
            (a.evidence/"offline-error.json").write_text(json.dumps({"page":page.locator("body").inner_text(),"request_failed":failed,"page_errors":errors},indent=2));page.screenshot(path=a.evidence/"offline-error.png");raise
        page.get_by_role("button",name="3D Workbench",exact=True).click();q=lambda k:page.locator(f'[data-wb="{k}"]')
        def load(m,name,n=4):
            path=a.evidence/(name+"-model.json");path.write_text(json.dumps(m,indent=2))
            q("file").set_input_files(path.resolve());expect(q("status")).to_contain_text("Draft model loaded")
            original=json.loads(q("json").input_value());legacy=q("method").input_value()
            page.locator('[data-ux-stage="analyze"]').click();nav=page.locator('[data-hud="shear-panel"]')
            if not nav.is_visible():page.get_by_text("All panels ▸",exact=True).click()
            nav.click();q("shear-method").select_option("corotational_eb_pins_3d");q("shear-combination").select_option("C");q("shear-subdivisions").select_option(str(n))
            expect(q("shear-manual")).to_be_hidden();expect(q("shear-aisc-label")).to_be_hidden()
            expect(q("shear-area-note")).to_contain_text("local MY then MZ ordered finite rotations")
            expect(q("shear-method").locator("option:checked")).to_have_text("3D EB · biaxial / spherical pins")
            expect(q("shear-download")).to_be_disabled()
            return original,legacy
        def run(name,original,legacy):
            q("shear-run").click();expect(q("shear-status")).to_contain_text("physical equilibrium PASS",timeout=240000)
            with page.expect_download(timeout=180000) as d:q("shear-download").click()
            path=a.evidence/(name+"-result.json");d.value.save_as(path);r=json.loads(path.read_text())
            assert r["method"]=="corotational_eb_pins_3d" and r["status"]=="REVIEW_ONLY" and r["defl_ok"] is None
            assert r["engineering_status"]["deflection"]["status"]=="NOT_EVALUATED"
            assert r["engineering_status"]["equilibrium"]["status"]=="PASS"
            assert all(abs(x)<=y for x,y in zip(r["equilibrium"]["residual_fx_fy_fz_mx_my_mz"],r["equilibrium"]["tolerance_fx_fy_fz_mx_my_mz"]))
            expect(q("shear-std")).to_be_disabled();assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
            q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/(name+".png"))
            return r

        # Exact small-force hand references for both bending planes.
        P=.08;Q=.03;L=4.
        m=biax_beam(P,Q);original,legacy=load(m,"biaxial-propped")
        r=run("biaxial-propped",original,legacy)
        expect(q("shear-summary")).to_contain_text("Physical released-axis moments: 2/2 PASS")
        expect(q("shear-summary")).to_contain_text("ORDERED_MY_THEN_MZ")
        mid=next(v for v in r["convergence"]["mesh_member_stations"]["M"] if v["station_ratio"]==.5)
        exact=-7*P*L**3/(768*E*SEC.Ixx)
        assert abs(mid["translation_m"][1]/exact-1)<3e-4
        out["biaxial"]={"midspan_mm":1000*mid["translation_m"][1],"hand_mm":1000*exact,"witness":r["convergence"]["hinge_witness"],"equilibrium":r["equilibrium"]}
        q("shear-method").select_option("corotational_eb_joints_3d");expect(q("shear-download")).to_be_disabled()
        q("shear-run").click();expect(q("shear-status")).to_contain_text("only one explicit rotational release",timeout=120000)
        expect(q("shear-download")).to_be_disabled()
        m=biax_beam(P,Q,legacy=True);original,legacy=load(m,"legacy-pin")
        r=run("legacy-pin",original,legacy)
        expect(q("shear-summary")).to_contain_text("Physical released-axis moments: 5/5 PASS")
        expect(q("shear-summary")).to_contain_text("not an axial-only truss")
        expect(q("shear-summary")).to_contain_text("SPHERICAL_INDEPENDENT")
        q("shear-node").select_option("A")
        expect(q("shear-node-result")).to_contain_text("Joint rotation chart only")
        q("shear-node-result").scroll_into_view_if_needed();page.screenshot(path=a.evidence/"legacy-pin-chart-status.png")
        mid=next(v for v in r["convergence"]["mesh_member_stations"]["M"] if v["station_ratio"]==.5)
        exact=-P*L**3/(48*E*SEC.Ixx)
        assert abs(mid["translation_m"][1]/exact-1)<3e-4
        assert r["section_properties"]["M"]["release_start"]==BALL and r["section_properties"]["M"]["release_end"]==BIAX
        out["legacy_pin"]={"midspan_mm":1000*mid["translation_m"][1],"hand_mm":1000*exact,"witness":r["convergence"]["hinge_witness"],"equilibrium":r["equilibrium"]}
        m=ball_spring();original,legacy=load(m,"ball-spring")
        r=run("ball-spring",original,legacy)
        expect(q("shear-summary")).to_contain_text("Physical released-axis moments: 3/3 PASS")
        assert abs(r["node_displacements_m_rad"]["B"][3]-.2)<1e-8
        assert abs(r["support_reactions_kn_knm"]["SB"][3]+6.)<1e-7
        out["sphere"]={"rotation_rad":r["node_displacements_m_rad"]["B"][3],"witness":r["convergence"]["hinge_witness"],"spring":r["convergence"]["support_spring_witness"],"equilibrium":r["equilibrium"]}
        m=biax_beam(legacy=True);m["supports"][1]["restraint_6dof"]=[True,True,True,False,False,False]
        original,legacy=load(m,"unrestrained-member-roll")
        q("shear-run").click();expect(q("shear-status")).to_contain_text("STIFFNESS",timeout=120000)
        expect(q("shear-download")).to_be_disabled()
        assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
        assert not errors,errors
        out.update(cached_built_assets=cache_check["expected"],offline_reload=True,unsupported_roll_hold=True,prior_route_multi_axis_hold=True,legacy_methods_unchanged=True,page_errors=errors)
        (a.evidence/"receipt.json").write_text(json.dumps(out,indent=2));print(json.dumps(out));b.close()
finally:s.shutdown()
