"""Real browser falsifiers for R7 selection-independent DOM/cache reuse.

Exercises canonical T1 and T3 models, then verifies replacement with T2.
Application operations use actual UI controls; page evaluation only observes
DOM identity, inventory and coordinates, never dispatches application actions.
"""
import argparse,json,math,os,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import serve
from replay_workbench_r4 import start,load,select,route


def replay(page,url,out,report):
    q=lambda key:page.locator(f'[data-wb="{key}"]')
    raw=lambda:json.loads(q("json").input_value())
    go=lambda key,group:route(page,key,group,[])
    pick=lambda m:select(page,"members",m["id"])
    quick=q("mini-toolbar").get_by_label("Quick assign section")
    ghost=q("canvas").locator('[data-layer="ghost-load"]')
    headings=q("member-loads").locator("section.wb-load-editor > h4")
    def passed(name):report["passed"].append(name)
    def checked_model(expected):assert raw()==expected
    def all_options(picker):return picker.locator("option").evaluate_all("nodes=>nodes.map(n=>n.value)")

    start(page,url)
    t1=load(page,0)
    # All asynchronous repository sources must finish before identity checks.
    expect(page.get_by_text("US manufacturer W-shape elastic references",exact=False)).to_have_count(1,timeout=60000)
    a=t1["members"][0]
    b=next(m for m in t1["members"] if m["section"]!=a["section"])
    pick(a);expect(quick).to_have_value(a["section"])
    names=all_options(quick);assert len(names)>70 and names[0]==a["section"]
    quick.evaluate("e=>{window.r7Quick=e;window.r7Options=Array.from(e.options)}")
    q("edit-sec").evaluate("e=>{window.r7InspectorInput=e;window.r7InspectorOptions=e.list}")
    port=q("canvas").locator(f'[data-entity-kind="joint_ports"][data-entity-id={json.dumps(a["ni_port"])}]')
    port.evaluate("e=>window.r7Glyph=e")
    pick(b);expect(quick).to_have_value(b["section"])
    assert quick.evaluate("e=>e===window.r7Quick&&Array.from(e.options).every(o=>window.r7Options.includes(o))")
    assert set(all_options(quick))==set(names) and all_options(quick)[0]==b["section"]
    assert quick.evaluate("e=>Array.from(e.options).slice(1).every((o,i,a)=>!i||a[i-1].value.localeCompare(o.value)<=0)")
    assert port.evaluate("e=>e===window.r7Glyph")
    assert q("edit-sec").evaluate("e=>e===window.r7InspectorInput&&e.list===window.r7InspectorOptions")
    expect(q("overlay-member-id")).to_have_value(b["id"])
    checked_model(t1);passed("C1 retained option and glyph identities; exact current-first inventory")

    # Native assignment must target the current selection, not a previous
    # member captured by a reused select's change callback.
    quick.select_option(a["section"]);expect(q("status")).to_contain_text("Assigned "+a["section"])
    changed=raw();span=b.get("physical_span_id") or b["id"]
    expected={m["id"] for m in t1["members"] if (m.get("physical_span_id") or m["id"])==span}
    assert {m["id"] for m,n in zip(t1["members"],changed["members"]) if m["section"]!=n["section"]}==expected
    for key in ("joint_ports","supports","interface_loads","load_combinations"):assert changed[key]==t1[key]
    q("undo").click();checked_model(t1);passed("C2 reused section menu retargets exact span and Undo restores model")
    pick(a);pick(b);rotation=(b.get("rotation_deg",0)+15)%360
    q("edit-rot").fill(str(rotation));q("apply-edit").click();expect(q("status")).to_contain_text("Updated member "+b["id"])
    changed=raw();assert {m["id"] for m,n in zip(t1["members"],changed["members"]) if m!=n}=={b["id"]}
    assert next(m for m in changed["members"] if m["id"]==b["id"])["rotation_deg"]==rotation
    q("undo").click();checked_model(t1);passed("C2b reused inspector applies only the newly selected exact member")

    # A load register not mounted during the pick catches up on route entry;
    # a draft ghost cannot remain when navigating to a different member.
    original_load=next(l for l in t1["interface_loads"] if l["target_type"]=="member")
    loaded=next(m for m in t1["members"] if m["id"]==original_load["target_id"])
    other=next(m for m in t1["members"] if m["id"]!=loaded["id"])
    go("inspector-box","model");pick(loaded);go("member-loads-box","loads")
    expect(headings).to_have_text("Member loads · "+loaded["id"])
    q("member-loads").get_by_label("Edit load "+original_load["id"],exact=True).click()
    station=q("member-loads").get_by_label("Station (mm)",exact=True)
    station.fill(str(float(station.input_value())+1))
    expect(ghost).to_have_attribute("visibility","visible")
    go("inspector-box","model");pick(other);expect(ghost).to_have_attribute("visibility","hidden")
    go("member-loads-box","loads");expect(headings).to_have_text("Member loads · "+other["id"])
    expect(ghost).to_have_attribute("visibility","hidden");checked_model(t1)
    passed("C3 hidden load editor catches up; draft ghost clears without canonical edits")

    # Explicit lock remains scoped while hidden; reopening and following the
    # selection refresh the target. A floating editor remains visible/live.
    page.get_by_role("button",name="Lock load target",exact=True).click()
    go("inspector-box","model");pick(loaded);go("member-loads-box","loads")
    expect(headings).to_have_text("Member loads · "+other["id"])
    page.get_by_role("button",name="Follow selection",exact=True).click()
    expect(headings).to_have_text("Member loads · "+loaded["id"])
    q("dock-toggle").click();popup=page.locator(".wb-floating-panel").filter(has=q("member-loads-box"));expect(popup).to_be_visible()
    head=popup.locator(".wb-floating-head").bounding_box()
    page.mouse.move(head["x"]+25,head["y"]+15);page.mouse.down();page.mouse.move(35,360,steps=8);page.mouse.up()
    go("inspector-box","model");pick(other);expect(headings).to_have_text("Member loads · "+other["id"])
    page.screenshot(path=out/"floating-current-selection.png")
    popup.get_by_role("button",name="Return to inspector").click();checked_model(t1)
    passed("C4 lock/follow persists through hidden routes; floating selection context stays live")

    # Exact joint lookup can be re-entered after another panel was active.
    go("inspector-box","model");pick(b);go("joint-context-box","connections")
    expect(q("joint-context").locator('[data-joint-port]')).to_have_attribute("data-joint-port",b["ni_port"])
    go("inspector-box","model");pick(a);go("joint-context-box","connections")
    expect(q("joint-context").locator('[data-joint-port]')).to_have_attribute("data-joint-port",a["ni_port"])
    checked_model(t1);passed("C5 deferred joint context reflects selected exact shared ports")

    # T3's independent beam gives an unambiguous real geometry attachment
    # pick. Obtain actual screen points from rendered port glyphs, not a mock.
    t3=load(page,2);beam=next(m for m in t3["members"] if m["id"]=="BX_S")
    q("view").select_option("iso");q("fit").click();q("tool").select_option("attach-member")
    canvas=q("canvas").locator("svg");expect(canvas).to_be_visible();canvas.scroll_into_view_if_needed()
    def point(port_id):
        node=canvas.locator(f'[data-entity-kind="joint_ports"][data-entity-id={json.dumps(port_id)}] > circle')
        expect(node).to_be_visible();bb=node.bounding_box();return bb["x"]+bb["width"]/2,bb["y"]+bb["height"]/2
    i,j=point(beam["ni_port"]),point(beam["nj_port"]);fraction=.37
    page.mouse.click(i[0]+fraction*(j[0]-i[0]),i[1]+fraction*(j[1]-i[1]))
    expect(q("attach-box")).to_be_visible()
    expect(q("attach-editor")).to_contain_text("Host "+beam["id"])
    distance=math.dist([beam[f"{k}i_m"] for k in "xyz"],[beam[f"{k}j_m"] for k in "xyz"])*1000
    staged=float(q("attach-editor").get_by_label("Host station (mm)").input_value())
    assert abs(staged-distance*fraction)<max(15,distance*.02),(staged,distance)
    page.screenshot(path=out/"exact-station-staged.png");checked_model(t3)
    passed("C6 trusted canvas attachment pick retains actual station after hidden-route activation")

    # Stable exact authoring controls preserve a typed draft across picks,
    # while fresh model replacement updates the port inventory completely.
    q("tool").select_option("select");go("create-member-box","model")
    editor=q("create-member-editor");entry=editor.get_by_label("i existing port ID (blank = new XYZ)",exact=True)
    entry.fill(beam["ni_port"]);go("inspector-box","model");pick(t3["members"][0]);go("create-member-box","model")
    expect(entry).to_have_value(beam["ni_port"]);checked_model(t3)
    t2=load(page,1);go("create-member-box","model")
    expect(entry).to_have_value("")
    assert set(editor.locator("#wb-exact-port-i option").evaluate_all("n=>n.map(x=>x.value)"))=={p["id"] for p in t2["joint_ports"][:200]}
    checked_model(t2);passed("G1 exact draft retained across selection; replacement model invalidates old port inventory")
    page.screenshot(path=out/"exact-new-model-ports.png")


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--site",type=Path,required=True);ap.add_argument("--evidence",type=Path,required=True);a=ap.parse_args()
    a.evidence.mkdir(parents=True,exist_ok=True);report={"passed":[],"page_errors":[]}
    try:
        with sync_playwright() as pw,serve(a.site) as url:
            b=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
            report["browser"]=b.version;p=b.new_page(viewport={"width":1440,"height":900})
            p.on("pageerror",lambda e:report["page_errors"].append(str(e)))
            try:
                replay(p,url,a.evidence,report)
                assert not report["page_errors"],report["page_errors"]
                report["passed"].append("G2 no browser runtime errors")
            except Exception:
                p.screenshot(path=a.evidence/"failed.png",full_page=True);raise
            finally:b.close()
    except Exception:
        report["failure"]=traceback.format_exc();raise
    finally:(a.evidence/"selection-cache-falsifiers.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":main()
