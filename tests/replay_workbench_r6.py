"""Nine real, matched R5/R6 workflows; schedules explicitly authored for these
existing engineering models, never substituted for originals or solver results."""
import csv,json,math,time,traceback
from pathlib import Path
from playwright.sync_api import expect
import replay_workbench_r5 as paired
from replay_workbench_r5 import Journey,EXAMPLES,model_digest

FACES=("bottom","top","side_positive","side_negative")
def source(j,target,values,m):
    j.stage(target,values,m)
    box=j.page.locator('[data-source-draft='+json.dumps(target)+']')
    tsv=box.get_by_label("Source fields TSV").input_value()
    box.get_by_role("button",name="Save source schedule").click()
    expect(box.locator("output")).to_contain_text("Saved draft schedule")
    box.get_by_label("Source fields TSV").fill("")
    box.get_by_role("button",name="Load saved source schedule").click()
    expect(box.locator("output")).to_contain_text("matches this model snapshot")
    assert box.get_by_label("Source fields TSV").input_value()==tsv and j.raw()==m
    box.get_by_role("button",name="Populate source draft").click()
    expect(box.locator("output")).to_contain_text("Draft only")
    # Reuse tests are deliberately separate from the measured one-time authoring route.
    return tsv

def open_point(j,load):
    j.pick("members",load["target_id"]);j.open("member-loads-box","loads")
    editor=j.q("member-loads").locator("section.wb-load-editor")
    j.click(editor.get_by_label("Edit load "+load["id"],exact=True),"Edit existing named load")
    return editor.locator(".wb-load-form")

def open_line(j,member):
    j.pick("members",member["id"]);j.open("member-loads-box","loads")
    editor=j.q("member-loads").locator("[data-line-load-editor]")
    if not editor.evaluate("e=>e.open"):j.click(editor.locator("summary"),"Native line loads")
    j.click(editor.get_by_role("button",name="Add native line load"),"Add native line load")
    return editor

def author(j,m,variant):
    if j.kind=="point":
        load=next(l for l in m["interface_loads"] if l["target_type"]=="member")
        member=next(v for v in m["members"] if v["id"]==load["target_id"])
        length=math.dist([member[k+"i_m"] for k in "xyz"],[member[k+"j_m"] for k in "xyz"])*1000
        f=open_point(j,load);target=member["id"]+"/"+load["id"]
        values={"name":"R6 scheduled "+load["id"],"station_mm":round(length*.37,3),
            "action_reference":"interface","ecc_x_mm":12+variant,"ecc_y_mm":65,"ecc_z_mm":-14,
            "D_FX":1.25,"D_FY":-22.5-variant,"D_FZ":2.75,"D_MX":.35,"D_MY":-.45,"D_MZ":.65,
            "L_FX":1.5,"L_FY":-12.75,"W_FZ":1.4}
        if j.version=="candidate":tsv=source(j,target,values,m)
        else:
            for k,label in (("name","Load name"),("station_mm","Station (mm)"),("ecc_x_mm","Eccentricity X (mm)"),("ecc_y_mm","Eccentricity Y (mm)"),("ecc_z_mm","Eccentricity Z (mm)")):
                j.fill(f.get_by_label(label,exact=True),values[k],label)
            j.select(f.get_by_label("Action reference",exact=True),values["action_reference"],"Action reference")
            for k,v in values.items():
                if "_" in k and k.split("_")[0] in ("D","L","W"):
                    c,axis=k.split("_");label=c+" "+axis+(" (kN)" if axis.startswith("F") else " (kN·m)")
                    j.fill(f.get_by_label(label,exact=True),v,label)
        assert j.raw()==m
        j.page.screenshot(path=j.out/"before-apply.png")
        j.click(f.get_by_role("button",name="Apply member load",exact=True),"Apply member load")
        expect(j.q("status")).to_contain_text("Saved load "+load["id"])
        changed=j.raw();assert changed["members"]==m["members"]
        assert sum(a!=b for a,b in zip(m["interface_loads"],changed["interface_loads"]))==1
        reopen=lambda:open_point(j,load)
    elif j.kind=="line":
        load=next(l for l in m["interface_loads"] if l["target_type"]=="member")
        member=next(v for v in m["members"] if v["id"]==load["target_id"])
        length=math.dist([member[k+"i_m"] for k in "xyz"],[member[k+"j_m"] for k in "xyz"])*1000
        f=open_line(j,member);target=member["id"]+"/new-line"
        values={"line_id":"R6-LINE-"+str(variant+1),"start":round(length*.13,3),"end":round(length*.76,3),"axes":"local",
          "case_1_start_x_kn_m":.5,"case_1_start_y_kn_m":-1.6,"case_1_start_z_kn_m":.32,
          "case_1_end_x_kn_m":.7,"case_1_end_y_kn_m":-2.15,"case_1_end_z_kn_m":-.56}
        if j.version=="candidate":tsv=source(j,target,values,m)
        else:
            for k,label in (("line_id","Line load ID"),("start","Line start (mm)"),("end","Line end (mm)")):
                j.fill(f.get_by_label(label,exact=True),values[k],label)
            j.select(f.get_by_label("Line load axes"),values["axes"],"Line load axes")
            for k,v in values.items():
                if k.startswith("case_"):
                    _,_,station,axis,*_=k.split("_");label="Line "+station+" "+axis.upper()+" (kN/m)"
                    j.fill(f.get_by_label(label,exact=True),v,label)
        assert j.raw()==m
        j.page.screenshot(path=j.out/"before-apply.png")
        j.click(f.get_by_role("button",name="Apply line load"),"Apply native line load")
        expect(j.q("status")).to_contain_text("Saved line "+values["line_id"])
        changed=j.raw();assert changed["members"]==m["members"] and changed["interface_loads"]==m["interface_loads"]
        row=next(x for x in changed["member_line_loads"] if x["id"]==values["line_id"]);assert row["member_id"]==member["id"]
        reopen=lambda:open_line(j,member)
    else:
        sid=("SL_WINK","SL_PED_RC","SL_WINK")[variant]
        j.pick("sleepers",sid);j.open("sleeper-box","connections");f=j.q("sleeper-rebar");target=sid+"/reinforcement"
        values={}
        for i,face in enumerate(FACES):
            values.update({face+"_bar_mm":16 if i<2 else 12,face+"_count":4+variant if i<2 else 2+variant,face+"_cover_mm":40+i*2})
        if j.version=="candidate":tsv=source(j,target,values,m)
        else:
            for face in FACES:
                for k,label in (("bar_mm","Bar diameter (mm)"),("count","Count"),("cover_mm","Face cover (mm)")):
                    lab=sid+" "+face+" "+label;j.fill(f.get_by_label(lab,exact=True),values[face+"_"+k],lab)
        assert j.raw()==m
        j.page.screenshot(path=j.out/"before-apply.png")
        j.click(f.get_by_role("button",name="Apply RC face reinforcement"),"Apply face reinforcement")
        expect(j.q("status")).to_contain_text("RC reinforcement saved")
        changed=j.raw();assert changed["members"]==m["members"] and changed["interface_loads"]==m["interface_loads"]
        assert len(next(x for x in changed["sleepers"] if x["id"]==sid)["rebar_layout"]["faces"])==4
        def reopen():j.pick("sleepers",sid);j.open("sleeper-box","connections")
    return target,reopen

def replay(browser,url,out,version):
    rows=[];ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    try:
      for variant in range(3):
        for kind in ("point","line","sleeper"):
          idx=variant if kind!="sleeper" else 1
          name=EXAMPLES[idx]+("-variation-"+str(variant+1) if kind=="sleeper" else "")
          dest=out/(name+"-"+kind);dest.mkdir(parents=True,exist_ok=True)
          page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
          j=Journey(page,url,dest,version,idx,kind);t=time.monotonic()
          row={"model":name,"kind":kind,"version":version,"actions":j.actions}
          try:
            m=j.go();target,reopen=author(j,m,variant);applied=j.raw();assert applied!=m
            (dest/"applied-model.json").write_text(json.dumps(applied,indent=2))
            payload=j.solve();page.screenshot(path=dest/"after-solve.png")
            count=len(j.actions)
            if version=="candidate":
                reopen();box=page.locator('[data-source-draft='+json.dumps(target)+']')
                expect(box).to_have_count(1)
                if not box.evaluate("e=>e.open"):box.locator("summary").first.click()
                box.get_by_role("button",name="Load saved source schedule").click()
                expect(box.locator("output")).to_contain_text("different model snapshot")
                assert j.raw()==applied
                page.screenshot(path=dest/"stale-source-warning.png")
                row.update(current_saved_source=True,stale_source_draft_only=True)
            j.actions[count:]=[]
            j.q("undo").click();assert j.raw()==m
            assert not errors,errors
            row.update(target=target,source_digest=model_digest(m),applied_digest=model_digest(applied),input_sha256=payload["input_sha256"],count=count,seconds=time.monotonic()-t,equilibrium={k:v["status"] for k,v in payload["result"]["equilibrium_by_combo"].items()},passed=True)
          except Exception as e:
            row.update(passed=False,error=str(e),trace=traceback.format_exc(),count=len(j.actions));page.screenshot(path=dest/"failed.png")
          row["page_errors"]=errors;(dest/"receipt.json").write_text(json.dumps(row,indent=2));rows.append(row);page.close()
          print(version,name,kind,row["passed"],row["count"],row.get("error",""),flush=True)
    finally:ctx.close()
    return rows
if __name__=="__main__":
    paired.replay=replay
    paired.main()
