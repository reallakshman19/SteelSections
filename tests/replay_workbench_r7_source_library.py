"""Portable source-library replay with real T2/T3 models and actual Chromium storage.
All six source adapters save exact authored TSVs; a fresh context imports and
reviews them without model/field changes. A deliberate point edit checks stale
revision behavior. Independent hashlib checks verify exported source bytes.
"""
import argparse,hashlib,json,math,os,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import serve,EXAMPLES
from replay_workbench_r5 import Journey
from replay_workbench_r6 import open_point,open_line

FEATURES=("physical-stub","joint-connection","foundation-reinforcement","sleeper-reinforcement","native-line-load","member-point-load")
PREFIX="steelsections-workbench-record:"
def sha(text):return hashlib.sha256(text.encode("utf-8")).hexdigest()
def storage(page):return page.evaluate("p=>Object.fromEntries(Object.entries(localStorage).filter(([k])=>k.startsWith(p)))",PREFIX)
def box_for(j,target):
    b=j.page.locator('[data-source-draft='+json.dumps(target)+']')
    expect(b).to_have_count(1)
    if not b.evaluate("e=>e.open"):b.locator(":scope > summary").click()
    return b
def library(b):
    lib=b.locator("[data-source-library]")
    if not lib.evaluate("e=>e.open"):lib.locator(":scope > summary").click()
    return lib
def status(lib):return lib.locator("[data-source-library-status]")
def tsv(target,feature,values):return "\n".join(k+"\t"+str(v) for k,v in [("target",target),("source","R7 authored T2 design schedule / "+feature),*values.items()])
def open_editor(j,m,feature):
    q=j.q
    load=next(l for l in m["interface_loads"] if l["target_type"]=="member")
    member=next(x for x in m["members"] if x["id"]==load["target_id"])
    if feature=="member-point-load":
        f=open_point(j,load);return member["id"]+"/"+load["id"],f,{"name":"R7 reviewed "+load["id"],"D_FY":-22.5}
    if feature=="native-line-load":
        f=open_line(j,member);length=math.dist([member[k+"i_m"] for k in "xyz"],[member[k+"j_m"] for k in "xyz"])*1000
        return member["id"]+"/new-line",f,{"line_id":"R7-PORTABLE-LINE","start":round(length*.15,3),"end":round(length*.7,3),"axes":"local","case_1_name":"D","case_1_start_x_kn_m":.5,"case_1_start_y_kn_m":-1.6,"case_1_start_z_kn_m":.32,"case_1_end_x_kn_m":.7,"case_1_end_y_kn_m":-2.15,"case_1_end_z_kn_m":-.56}
    if feature=="physical-stub":
        beam=next(x for x in m["members"] if x["section"].startswith(("UB ","UC ")) and x["yi_m"]==x["yj_m"] and x.get("rotation_deg",0)==0 and not x.get("rotated_90"))
        j.pick("members",beam["id"]);j.open("physical-stub-box","loads")
        return beam["id"],q("physical-stub-editor"),{"station_mm":500,"height_mm":100,"section":"UC 152x152x37","load_id":"R7-PORTABLE-STUB","exclude_self_weight":"true","case":"D","FX":2,"FY":-5,"FZ":1,"MX":.3,"MY":-.4,"MZ":.6}
    if feature=="joint-connection":
        supported={s["port_id"] for s in m["supports"]}
        beam,end=next((x,e) for x in m["members"] for e in ("i","j") if x["n"+e+"_port"] not in supported and sum(x["n"+e+"_port"] in [w["ni_port"],w["nj_port"]] for w in m["members"])>=2)
        j.pick("members",beam["id"]);j.open("joint-box","connections")
        q("joint-use-selected").click();q("joint-end").select_option(end);q("joint-type").select_option("bolt")
        return beam["id"]+"/"+end+"/bolt",q("joint-box"),{"plane":"x","offset_nuv_mm":"50,-20,10","reference":"R7 reviewed connection detail","geometry":"-80,-40;80,-40;-80,40;80,40","plate_umin_mm":-120,"plate_umax_mm":120,"plate_vmin_mm":-80,"plate_vmax_mm":80,"plate_reference":"R7 reviewed actual plate","shear_capacity_kn":100,"tension_capacity_kn":100}
    if feature=="foundation-reinforcement":
        target=m["foundations"][0]["id"];j.pick("foundations",target);j.open("foundation-rebar-box","connections")
        return target,q("foundation-rebar"),{"bar_x_mm":16,"spacing_x_mm":150,"bar_z_mm":16,"spacing_z_mm":150,"top_bar_x_mm":12,"top_spacing_x_mm":180,"top_bar_z_mm":12,"top_spacing_z_mm":180,"count":4,"diameter_mm":16,"cover_mm":40,"link_mm":8}
    target="SL_PED_RC";j.pick("sleepers",target);j.open("sleeper-box","connections")
    return target+"/reinforcement",q("sleeper-rebar"),{"bottom_bar_mm":16,"bottom_count":4,"bottom_cover_mm":40,"top_bar_mm":16,"top_count":4,"top_cover_mm":42,"side_positive_bar_mm":12,"side_positive_count":2,"side_positive_cover_mm":44,"side_negative_bar_mm":12,"side_negative_count":2,"side_negative_cover_mm":46}

def dynamic(j,m,feature,target,form,b,out):
    options={"physical-stub":("Add raw case","Remove raw case",2,"case","FX"),
        "member-point-load":("Add custom load case","Remove case",1,"name","FX"),
        "native-line-load":("Add line case","Remove line case",2,"name","start_x_kn_m")}
    if feature not in options:return []
    add,remove,index,name,component=options[feature];key=f"case_{index}_{name}";nextkey=f"case_{index+1}_{name}"
    helpbox=b.get_by_text("Exact field keys / units in the form",exact=True);helpbox.click()
    template=b.locator("pre.wb-source-schema").first
    expect(template).not_to_contain_text(key+"\t")
    form.get_by_role("button",name=add,exact=True).click();expect(template).to_contain_text(key)
    control=b.get_by_label("Source fields TSV");populate=b.get_by_role("button",name="Populate source draft")
    control.fill(tsv(target,feature,{key:"R7_RAW",f"case_{index}_{component}":2.75}))
    populate.click();expect(b.locator("output")).to_contain_text("2 explicit fields populated");assert j.raw()==m
    j.page.screenshot(path=out/(feature+"-dynamic-field.png"))
    form.get_by_role("button",name=remove,exact=True).last.click();expect(template).not_to_contain_text(key)
    populate.click();expect(b.locator("output")).to_contain_text("Unknown source field");assert j.raw()==m
    form.get_by_role("button",name=add,exact=True).click();expect(template).to_contain_text(nextkey);expect(template).not_to_contain_text(key)
    form.get_by_role("button",name=remove,exact=True).last.click()
    helpbox.click()
    return ["live schema adds actual row","removed row rejects old key","later row does not reuse removed key","no canonical data changed"]

def save(j,m,feature,target,values,b,out):
    text=tsv(target,feature,values);control=b.get_by_label("Source fields TSV")
    control.fill(text);b.get_by_role("button",name="Save source schedule").click()
    expect(b.locator("output")).to_contain_text("Saved draft schedule");assert j.raw()==m
    (out/(feature+".tsv")).write_bytes(text.encode("utf-8"))
    return text
def make_j(ctx,url,out,index,kind,errors):
    p=ctx.new_page();p.on("pageerror",lambda e:errors.append(str(e)))
    j=Journey(p,url,out,"candidate",index,kind);return j,j.go()
def read_file(lib,path):
    lib.get_by_label("Choose source library JSON").set_input_files(str(path));expect(status(lib)).to_contain_text("Review complete",timeout=20000)
def click_import(lib):
    lib.get_by_role("button",name="Import reviewed schedules").click();expect(status(lib)).to_contain_text("Imported",timeout=20000)
def replay(browser,url,out):
    ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    fresh=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    errors=[];checks=[];schedules={};report={"passed":False}
    try:
      for feature in FEATURES:
        j,m=make_j(ctx,url,out,1,feature,errors);target,form,values=open_editor(j,m,feature);b=box_for(j,target)
        checks.extend(feature+": "+s for s in dynamic(j,m,feature,target,form,b,out))
        text=save(j,m,feature,target,values,b,out);schedules[feature]=(target,text)
        assert len(storage(j.page))==len(schedules)
        checks.append(feature+": draft-only saved schedule")
        if feature!=FEATURES[-1]:j.page.close()
      lib=library(b);expect(lib.locator("[data-source-library-saved]")).to_contain_text("6 schedules")
      with j.page.expect_download() as d:lib.get_by_role("button",name="Export project source library").click()
      exported=out/"portable-project-source-library.json";d.value.save_as(exported)
      payload=json.loads(exported.read_text());assert payload["project"]==m["project_id"]
      assert set(x["feature"] for x in payload["records"])==set(FEATURES)
      for record in payload["records"]:
        at,text=schedules[record["feature"]];assert record["target"]==at and record["tsv"]==text
        assert record["source_sha256"]==sha(text) and record["status"]=="draft-only"
      envelope={k:v for k,v in payload.items() if k!="library_sha256"}
      assert payload["library_sha256"]==sha(json.dumps(envelope,sort_keys=True,ensure_ascii=False,separators=(",",":")))
      expect(status(lib)).to_contain_text("Exported 6");j.page.screenshot(path=out/"portable-library-exported.png");checks.append("export exact six-record bundle and independent SHA-256")
      j.page.close()
      # Fresh browser storage: import does not write until explicit action, and
      # neither review nor import populates any form or changes the model.
      j,m=make_j(fresh,url,out,1,"member-point-load",errors)
      target,form,_=open_editor(j,m,"member-point-load");b=box_for(j,target);lib=library(b)
      input_name=form.get_by_label("Load name",exact=True);old_name=input_name.input_value()
      read_file(lib,exported);assert storage(j.page)=={} and j.raw()==m and input_name.input_value()==old_name
      expect(lib.locator("[data-source-library-review]")).to_contain_text("CURRENT")
      j.page.screenshot(path=out/"portable-library-reviewed.png");checks.append("fresh context import preview is read-only")
      click_import(lib);assert len(storage(j.page))==6 and j.raw()==m and input_name.input_value()==old_name
      checks.append("explicit import stores six drafts only")
      # Reject corrupt bytes without replacing existing saved records.
      before=storage(j.page);bad=json.loads(exported.read_text());bad["records"][0]["tsv"]+="\nUNKNOWN\t42"
      corrupt=out/"corrupt-source-library.json";corrupt.write_text(json.dumps(bad))
      lib.get_by_label("Choose source library JSON").set_input_files(str(corrupt))
      expect(status(lib)).to_contain_text("integrity check failed");assert storage(j.page)==before and j.raw()==m
      checks.append("corrupt source SHA rejected without storage/model change")
      # Local same-target conflicts are retained unless explicitly replaced.
      control=b.get_by_label("Source fields TSV");control.fill(schedules["member-point-load"][1].replace("R7 authored","Locally authored"))
      b.get_by_role("button",name="Save source schedule").click();expect(b.locator("output")).to_contain_text("Saved draft schedule")
      local=storage(j.page);assert local!=before
      read_file(lib,exported);expect(lib.locator("[data-source-library-review]")).to_contain_text("keep local")
      click_import(lib);assert storage(j.page)==local
      read_file(lib,exported);lib.get_by_label("Replace existing exact-target schedules").check()
      expect(lib.locator("[data-source-library-review]")).to_contain_text("replace exact target")
      click_import(lib);assert storage(j.page)==before and j.raw()==m
      checks.append("same-target local conflict retention and explicit replacement")
      j.page.close()
      # Reopen all six original editors from clean pages and use the exact
      # saved target. Portable import never changes any form implicitly.
      for feature in FEATURES:
        j,m=make_j(fresh,url,out,1,feature,errors);target,form,_=open_editor(j,m,feature);b=box_for(j,target)
        b.get_by_role("button",name="Load saved source schedule").click()
        expect(b.locator("output")).to_contain_text("matches this model snapshot")
        assert b.get_by_label("Source fields TSV").input_value()==schedules[feature][1] and j.raw()==m
        if feature!="member-point-load":
          b.get_by_role("button",name="Populate source draft").click()
          expect(b.locator("output")).to_contain_text("Draft only")
          assert j.raw()==m;j.page.close()
        checks.append(feature+": exact portable schedule loaded and original editor accessible")
      # Point draft: explicit Populate changes the form; normal existing
      # Apply changes only target canonical load. Stale source cannot apply itself.
      old_name=form.get_by_label("Load name",exact=True).input_value()
      b.get_by_role("button",name="Populate source draft").click();expect(b.locator("output")).to_contain_text("Draft only")
      assert j.raw()==m and form.get_by_label("Load name",exact=True).input_value()!=old_name
      form.get_by_role("button",name="Apply member load",exact=True).click()
      load=next(l for l in m["interface_loads"] if l["target_type"]=="member")
      expect(j.q("status")).to_contain_text("Saved load "+load["id"]);changed=j.raw()
      assert changed!=m and changed["members"]==m["members"]
      assert sum(a!=c for a,c in zip(m["interface_loads"],changed["interface_loads"]))==1
      target,form,_=open_editor(j,changed,"member-point-load");b=box_for(j,target)
      b.get_by_role("button",name="Load saved source schedule").click();expect(b.locator("output")).to_contain_text("different model snapshot")
      assert j.raw()==changed;j.page.screenshot(path=out/"portable-stale-source.png")
      j.q("undo").click();assert j.raw()==m
      checks.append("explicit point Apply, stale revision warning and exact Undo")
      j.page.close()
      # A second real project cannot read/import T2 library even in same origin.
      j,m3=make_j(fresh,url,out,2,"member-point-load",errors);target,form,_=open_editor(j,m3,"member-point-load");b=box_for(j,target);lib=library(b)
      before=storage(j.page);lib.get_by_label("Choose source library JSON").set_input_files(str(exported))
      expect(status(lib)).to_contain_text("does not match this project");assert storage(j.page)==before and j.raw()==m3
      checks.append("real T3 project scope isolation");j.page.screenshot(path=out/"portable-cross-project-rejected.png")
      assert not errors,errors
      report.update(passed=True,adapter_count=len(FEATURES),records=payload["records"],library_sha256=payload["library_sha256"])
    except Exception as e:
      report.update(error=str(e),trace=traceback.format_exc())
      try:j.page.screenshot(path=out/"portable-source-failure.png")
      except Exception:pass
    finally:
      report.update(checks=checks,page_errors=errors)
      ctx.close();fresh.close()
      (out/"receipt.json").write_text(json.dumps(report,indent=2))
    return report
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--site",type=Path,required=True);ap.add_argument("--evidence",type=Path,required=True)
    a=ap.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw,serve(a.site) as url:
      browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
      report=replay(browser,url,a.evidence);browser.close()
    print(json.dumps({k:v for k,v in report.items() if k!="records"},indent=2),flush=True)
    assert report["passed"],report.get("error")
if __name__=="__main__":main()
