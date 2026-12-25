"""Actual offline Workbench control replay for explicit revolute hinges and springs.
Synthetic public engineering models only. Not a manual live-candidate session.
"""
import argparse,copy,functools,http.server,json,math,os,threading
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from test_corotational_joints_3d import propped_beam,torque_spring,SEC,E,G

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
            nav.click();q("shear-method").select_option("corotational_eb_joints_3d");q("shear-combination").select_option("C");q("shear-subdivisions").select_option(str(n))
            expect(q("shear-manual")).to_be_hidden();expect(q("shear-aisc-label")).to_be_hidden()
            expect(q("shear-area-note")).to_contain_text("one explicit rotational release per end")
            expect(q("shear-download")).to_be_disabled()
            return original,legacy
        def run(name,original,legacy):
            q("shear-run").click();expect(q("shear-status")).to_contain_text("physical equilibrium PASS",timeout=240000)
            with page.expect_download(timeout=180000) as d:q("shear-download").click()
            path=a.evidence/(name+"-result.json");d.value.save_as(path);r=json.loads(path.read_text())
            assert r["method"]=="corotational_eb_joints_3d" and r["status"]=="REVIEW_ONLY" and r["defl_ok"] is None
            assert r["engineering_status"]["deflection"]["status"]=="NOT_EVALUATED"
            assert r["engineering_status"]["equilibrium"]["status"]=="PASS"
            assert all(abs(x)<=y for x,y in zip(r["equilibrium"]["residual_fx_fy_fz_mx_my_mz"],r["equilibrium"]["tolerance_fx_fy_fz_mx_my_mz"]))
            expect(q("shear-std")).to_be_disabled();assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
            q("shear-status").scroll_into_view_if_needed();page.screenshot(path=a.evidence/(name+".png"))
            return r
        P=.08;L=4.;m=propped_beam(P,L);original,legacy=load(m,"propped-hinge")
        r=run("propped-hinge",original,legacy)
        expect(q("shear-summary")).to_contain_text("Physical released-axis moments: 1/1 PASS")
        expect(q("shear-status")).to_contain_text("max mesh translation")
        assert r["support_reactions_kn_knm"]["SA"][1]>0 and abs(r["support_reactions_kn_knm"]["SB"][5])<1e-7
        mid=next(v for v in r["convergence"]["mesh_member_stations"]["M"] if v["station_ratio"]==.5)
        exact=-7*P*L**3/(768*E*SEC.Ixx)
        assert abs(mid["translation_m"][1]/exact-1)<1e-4
        assert r["convergence"]["mesh_displacement_peak"]["max_mm"]>0
        assert max(math.hypot(*v[:3]) for v in r["node_displacements_m_rad"].values())<1e-12
        assert len(r["convergence"]["inactive_unloaded_rotation_gauges"])==1
        out["hinge"]={"midspan_mm":mid["translation_m"][1]*1000,"hand_mm":exact*1000,"mesh_peak_mm":r["convergence"]["mesh_displacement_peak"]["max_mm"],
                      "witness":r["convergence"]["hinge_witness"],"equilibrium":r["equilibrium"]}
        q("shear-method").select_option("corotational_eb_3d");expect(q("shear-download")).to_be_disabled()
        q("shear-run").click();expect(q("shear-status")).to_contain_text("member releases not qualified",timeout=120000)
        expect(q("shear-download")).to_be_disabled()
        m,T=torque_spring();original,legacy=load(m,"rotational-spring")
        r=run("rotational-spring",original,legacy)
        expect(q("shear-summary")).to_contain_text("Support springs: 1 explicit bilateral energy-law receipts")
        assert abs(r["node_displacements_m_rad"]["B"][3]-.2)<1e-8
        assert abs(r["support_reactions_kn_knm"]["SB"][3]+9.)<1e-7
        out["spring"]={"rotation_rad":r["node_displacements_m_rad"]["B"][3],"spring":r["convergence"]["support_spring_witness"],"equilibrium":r["equilibrium"]}
        m=propped_beam(P=.08,tip_spring={"RZ":20.});ld=copy.deepcopy(m["interface_loads"][0]);ld.update(id="JOINT-MZ",target_type="port",target_id="B",station_ratio=None,xyz_m=[4,0,0],actions_by_case={"D":{"MZ":2.}});m["interface_loads"].append(ld)
        original,legacy=load(m,"hinge-and-spring");r=run("hinge-and-spring",original,legacy)
        assert abs(r["node_displacements_m_rad"]["B"][5]-.1)<1e-8 and abs(r["support_reactions_kn_knm"]["SB"][5]+2.)<1e-7
        assert abs(r["convergence"]["hinge_witness"][0]["released_axis_moment_knm"])<1e-7
        assert not r["convergence"]["inactive_unloaded_rotation_gauges"]
        out["combined"]={"joint_rotation_rad":r["node_displacements_m_rad"]["B"][5],"hinge":r["convergence"]["hinge_witness"],"spring":r["convergence"]["support_spring_witness"],"equilibrium":r["equilibrium"]}
        m["members"][0]["releases_j"]=[False,False,False,False,True,True]
        original,legacy=load(m,"unsupported-multiple-rotation");q("shear-run").click()
        expect(q("shear-status")).to_contain_text("only one explicit rotational release per member end",timeout=120000)
        expect(q("shear-download")).to_be_disabled()
        assert json.loads(q("json").input_value())==original and q("method").input_value()==legacy
        assert not errors,errors
        out.update(cached_built_assets=cache_check["expected"],offline_reload=True,multi_axis_hold=True,rigid_route_release_hold=True,legacy_methods_unchanged=True,page_errors=errors)
        (a.evidence/"receipt.json").write_text(json.dumps(out,indent=2));print(json.dumps(out));b.close()
finally:s.shutdown()
