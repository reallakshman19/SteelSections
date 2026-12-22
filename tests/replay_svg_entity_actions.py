"""Desktop Chromium replay of SVG glyph/context actions and canonical editing."""
import argparse
import hashlib
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from replay_svg_pointer import fulfill_harness


def run(chrome, evidence=None, numeric_only=False):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.route("http://workbench.test/**",fulfill_harness)
        page.goto("http://workbench.test/web/_pointer_test.html",timeout=25000)
        page.wait_for_function("Boolean(window.probe)")
        page.set_default_timeout(90000)
        q = lambda n: page.locator(f'[data-wb="{n}"]')
        svg = q("canvas").locator("svg")
        all_svg = [svg,q("canvas2").locator("svg")]
        stats = lambda: page.evaluate("probe.status()")
        page.evaluate("""()=>{const m=probe.fixture();
          m.supports=[{id:'S0',port_id:'A0',xyz_m:[0,1,0],orientation:'floor_post',
            foundation_id:'F0',restraint_6dof:[true,true,true,false,false,false],baseplate:{plate_B_mm:350}}];
          m.foundations=[{id:'F0',support_ids:['S0'],foundation_type:'isolated_pad',
            center_xz_m:[0,0],B_m:1,L_m:1,h_m:.20,pedestal_m:.30,pedestal_h_m:.25,q_allow_kpa:180}];
          m.sleepers=[{id:'SL0',sleeper_type:'pedestal_steel',p1_xyz_m:[0,2,0],p2_xyz_m:[1,2,0],width_m:.30,depth_m:.20}];
          m.interface_loads=[{id:'L0',label:'Declared load',target_type:'member',target_id:'M0',xyz_m:[.5,1,0],
            station_ratio:.5,action_reference:'target',eccentricity_xyz_m:[0,0,0],actions_by_case:{D:{FY:-20}}}];
          probe.store.replaceModel(m);
        }""")
        q("view").select_option("front")
        q("dual-toggle").click()
        q("view2").select_option("front")
        q("slice-axis").select_option("Z")
        q("slice-station").select_option("0")

        def snapshot():
            with page.expect_download() as d:
                q("save").click()
            raw=Path(d.value.path()).read_bytes()
            return raw,json.loads(raw)

        def choose(kind,id):
            q("entity-kind").select_option(kind)
            q("entity-id").fill(id)
            q("entity-id").press("Enter")
            assert q("inspector-box").get_attribute("open") is not None
            assert id in q("inspector").inner_text(),q("inspector").inner_text()

        before,original=snapshot()
        if evidence and not numeric_only:
            (evidence/"entity-canonical-original.json").write_bytes(before)
        s=stats()
        choose("foundations","F0")
        field = q("inspector").get_by_label("Site allowable bearing (kPa)", exact=True)
        apply = q("inspector").get_by_role("button",name="Apply entity edits")
        for partial in ("-", "1e"):
            field.focus()
            field.press("Control+A")
            field.press_sequentially(partial)
            assert field.evaluate("e=>e.validity.badInput && e.value === ''"), partial
            apply.click()
            assert "not an explicit blank" in q("status").inner_text()
            assert snapshot()[0] == before and stats()["revision"] == s["revision"]
        choose("foundations","F0")
        field.fill("")
        assert field.evaluate("e=>!e.validity.badInput && e.value === ''")
        apply.click()
        assert snapshot()[1]["foundations"][0]["q_allow_kpa"] is None
        q("undo").click()
        assert snapshot()[0] == before
        if numeric_only:
            result = {"browser":browser.version,"viewport":[1440,900],"badInput_partials":["-","1e"],
                      "malformed_export_unchanged":True,"explicit_blank_clears_optional_bearing":True,
                      "undo_restores_original_bytes":True,"page_errors":errors}
            assert not errors, errors
            if evidence:
                (evidence/"numeric-input-receipt.json").write_text(json.dumps(result,indent=2)+"\n")
            print(json.dumps(result,indent=2))
            browser.close()
            return
        q("entity-id").fill("M0")
        q("entity-kind").select_option("members")
        q("find-entity").click()
        s=stats()
        support=svg.locator('[data-entity-kind="supports"][data-entity-id="S0"] polygon')
        support.click(button="right")
        menu=page.get_by_role("menu",name="Support S0")
        assert menu.is_visible()
        assert stats()["selected"] == s["selected"] and stats()["revision"]==s["revision"]
        assert stats()["revisions"]==s["revisions"] and not stats()["undo"]
        page.keyboard.press("Escape")
        assert not menu.is_visible() and stats()["selected"] == s["selected"]
        support.click(button="right")
        menu.get_by_role("menuitem",name="Select and inspect").click()
        assert stats()["selected"]==["S0","S0"] and stats()["revisions"]==s["revisions"]
        assert "Support / baseplate: S0" in q("inspector").inner_text()
        assert snapshot()[0]==before
        for v in all_svg:
            assert v.locator('[data-entity-kind="supports"][data-entity-id="S0"] polygon').get_attribute("stroke")=="#dc2626"

        q("inspector").get_by_label("Plate width B (mm)",exact=True).fill("400")
        q("inspector").get_by_role("button",name="Apply entity edits").click()
        edited,changed=snapshot()
        if evidence:
            (evidence/"entity-canonical-support-edit.json").write_bytes(edited)
        assert changed["supports"][0]["baseplate"]["plate_B_mm"]==400
        assert changed["members"]==original["members"] and changed["foundations"]==original["foundations"]
        assert stats()["revisions"]==s["revisions"]+1
        q("undo").click()
        assert snapshot()[0]==before

        choose("foundations","F0")
        q("inspector").get_by_label("Pad / strip width B (m)",exact=True).fill("1.25")
        q("inspector").get_by_role("button",name="Apply entity edits").click()
        assert snapshot()[1]["foundations"][0]["B_m"]==1.25
        q("undo").click()
        choose("sleepers","SL0")
        q("inspector").get_by_label("Sleeper width (m)",exact=True).fill(".42")
        q("inspector").get_by_role("button",name="Apply entity edits").click()
        assert snapshot()[1]["sleepers"][0]["width_m"]==.42
        q("undo").click()

        all_svg[1].locator('[data-entity-kind="interface_loads"][data-entity-id="L0"] polygon').click()
        assert stats()["selected"]==["L0","L0"]
        q("inspector").get_by_label("FY (kN)",exact=True).fill("-24")
        q("inspector").get_by_role("button",name="Apply entity edits").click()
        load=snapshot()[1]["interface_loads"][0]
        assert load["actions_by_case"]["D"]["FY"]==-24 and load["action_reference"]=="target"
        assert load["xyz_m"]==[.5,1,0]
        q("undo").click()

        choose("joint_ports","A0")
        assert "Open connection checks" in q("inspector").inner_text()
        q("inspector").get_by_role("button",name="Open connection checks").click()
        q("joint-use-selected").click()
        assert "Select a member before opening" in q("status").inner_text()
        q("view-actions").click(button="right")
        toolbar_menu=page.get_by_role("menu",name="Workbench view actions")
        assert toolbar_menu.is_visible()
        toolbar_menu.get_by_role("menuitem",name="Add fixed support tool").click()
        assert q("tool").input_value()=="add-support"
        assert snapshot()[0]==before and stats()["calls"]==0

        if evidence:
            page.screenshot(path=evidence/"entity-actions-small-model.png")
        # The two-view unfiltered graphic stress is characterized by the P0
        # test. Here exercise exact-ID lookup across the complete large model
        # while both cameras maintain an explicit, practical station slice.
        page.evaluate("probe.store.replaceModel(probe.fixture(50000))")
        assert stats()["segments"] == [200,200]
        choose("joint_ports","A49999")
        assert stats()["selected"]==["A49999","A49999"]
        assert "outside shared slice" in q("selection").inner_text()
        choose("joint_ports","A199")
        assert stats()["selected"]==["A199","A199"]
        assert all(v.locator('[data-layer="entity-glyphs"] > g').count()==1 for v in all_svg)
        assert q("entity-kind").locator("option").count()==7
        assert not stats()["undo"] and stats()["calls"]==0
        assert not errors, errors

        result={"browser":browser.version,"viewport":[1440,900],"export_restore_sha256":hashlib.sha256(before).hexdigest(),
                "verified":["support glyph/context open without mutation","Esc no mutation","explicit select mirrored","support/foundation/sleeper/load edits exported","Undo restores bytes","joint exact-ID related controls","toolbar action mode only","50k stored and 200 rendered each, exact ID inside/outside slice, one selected glyph cap"],
                "page_errors":errors,"solver_calls":stats()["calls"]}
        if evidence:
            (evidence/"entity-action-receipt.json").write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result,indent=2))
        browser.close()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--chrome",required=True)
    p.add_argument("--evidence",type=Path)
    p.add_argument("--numeric-only",action="store_true")
    args=p.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True,exist_ok=True)
    run(args.chrome,args.evidence,args.numeric_only)
