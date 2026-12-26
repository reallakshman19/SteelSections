"""Pinned R7 versus R8 native grouped engineering authoring in actual Chromium.

Nine matched journeys (T1/T2/T3 x stub, connection, reinforcement). Each uses
two explicit operations; T2 reinforcement also covers its actual RC sleeper.
The R7 comparison uses existing individual source adapters and native Apply,
not a recreated planner. R8 reads the same authored source witness as a group.
Preparation and independent falsifier gestures are excluded equally.
"""
import argparse,csv,json,os,time,traceback,copy
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import serve,EXAMPLES
from replay_workbench_r5 import Journey
from replay_workbench_r4 import model_digest

WORKFLOWS=("stub","joint","rebar")
SOURCE="R8 matched authored engineering schedule (test witness; no field certification)"
def semantic(m):return {k:v for k,v in m.items() if k!="revision"}
def make_ops(m,kind):
    if kind=="stub":
        members=[x for x in m["members"] if x["section"].startswith(("UB ","UC ")) and x["yi_m"]==x["yj_m"] and x.get("rotation_deg",0)==0 and not x.get("rotated_90")]
        return [{"family":"physical-stub","host_member_id":members[i%len(members)]["id"],"load_id":"R8-STUB-"+str(i+1),
                 "station_mm":500+i*215,"face_mode":"top_flange_center","axis":"+Y","major_axis":"+X","height_mm":100+i*25,
                 "section":"UC 152x152x37","force_mode":"tip","exclude_self_weight":True,
                 "actions_by_case":{"D":{"FX":2+i,"FY":-5-i,"FZ":1,"MX":.3,"MY":-.4,"MZ":.6}}} for i in range(2)]
    if kind=="joint":
        supported={s["port_id"] for s in m["supports"]}
        ends=[(x,e) for x in m["members"] for e in ("i","j") if x["n"+e+"_port"] not in supported and sum(x["n"+e+"_port"] in [w["ni_port"],w["nj_port"]] for w in m["members"])>=2]
        ops=[]
        for i,(member,end) in enumerate(ends[:2]):
            is_weld=i==0
            params=({"throat_mm":5,**({"allowable_mpa":120} if m["code_basis"]=="BS5950_BS8110_LEGACY" else {"fu_mpa":430,"beta_w":.85,"gamma_m2":1.25})}
                    if is_weld else {"shear_capacity_kn":100,"tension_capacity_kn":110})
            op={"family":"joint-connection","member_id":member["id"],"end":end,"type":"weld" if is_weld else "bolt","plane":"x",
                "reference":SOURCE+" / joint "+str(i+1),"offset_nuv_mm":[50,-20,10],
                "geometry_uv_mm":[[-80,-40,80,-40],[-80,40,80,40]] if is_weld else [[-80,-40],[80,-40],[-80,40],[80,40]],
                "plate_bounds_uv_mm":[-120,120,-80,80],"plate_reference":SOURCE+" / plate "+str(i+1),"parameters":params}
            if not is_weld:op["bearing_rows"]=[["Ply A",100,None,110,120]]
            ops.append(op)
        assert len(ops)==2
        return ops
    ops=[{"family":"foundation-reinforcement","target_id":f["id"],
          "groups":{"bottom":{"bar_x_mm":16,"spacing_x_mm":150+i*10,"bar_z_mm":16,"spacing_z_mm":150},
                    "top":{"top_bar_x_mm":12,"top_spacing_x_mm":180,"top_bar_z_mm":12,"top_spacing_z_mm":180},
                    "starter":{"count":4,"diameter_mm":16,"cover_mm":40,"link_mm":8}}} for i,f in enumerate(m["foundations"][:2])]
    if m["sleepers"]:
        sleeper=next(x for x in m["sleepers"] if x["sleeper_type"]=="pedestal_rc")
        ops.append({"family":"sleeper-reinforcement","target_id":sleeper["id"],"faces":{
          "bottom":{"bar_mm":16,"count":4,"cover_mm":40},"top":{"bar_mm":16,"count":4,"cover_mm":42},
          "side_positive":{"bar_mm":12,"count":2,"cover_mm":44},"side_negative":{"bar_mm":12,"count":2,"cover_mm":46}}})
    return ops
def raw_schedule(m,ops):return json.dumps({"project":m["project_id"],"source":SOURCE,"operations":ops},indent=2,ensure_ascii=False)
def populate(j,target,values,original,index):
    box=j.page.locator("[data-source-draft="+json.dumps(target)+"]")
    expect(box).to_have_count(1)
    if not box.evaluate("e=>e.open"):j.click(box.locator(":scope > summary"),"Open exact source draft")
    tsv="\n".join(k+"\t"+str(v) for k,v in [("target",target),("source",SOURCE),*values.items()])
    (j.out/f"single-source-{index}.tsv").write_text(tsv)
    j.fill(box.get_by_label("Source fields TSV"),tsv,"Paste individual source schedule")
    j.actions[-1]["type"]="paste"
    j.click(box.get_by_role("button",name="Populate source draft"),"Populate exact native draft")
    expect(box.locator("output")).to_contain_text("Draft only")
    assert j.raw()==original
def baseline(j,m,ops):
    q=j.q
    for i,o in enumerate(ops):
        before=j.raw()
        if o["family"]=="physical-stub":
            target=o["host_member_id"];j.pick("members",target);j.open("physical-stub-box","loads")
            form=q("physical-stub-editor")
            values={k:o[k] for k in ("station_mm","height_mm","section","load_id","face_mode","axis","major_axis","force_mode")}
            values.update(exclude_self_weight="true",case="D",**o["actions_by_case"]["D"])
            populate(j,target,values,before,i)
            j.click(form.get_by_role("button",name="Preview physical stub"),"Preview actual stub")
            expect(form.get_by_text("Preview only.",exact=False)).to_be_visible();assert j.raw()==before
            j.page.screenshot(path=j.out/f"before-apply-{i}.png")
            j.click(form.get_by_role("button",name="Apply physical stub equivalent load"),"Apply physical stub equivalent load")
            expect(q("status")).to_contain_text("Applied "+o["load_id"])
        elif o["family"]=="joint-connection":
            target=o["member_id"];j.pick("members",target);j.open("joint-box","connections")
            j.click(q("joint-use-selected"),"Use selected member")
            j.select(q("joint-end"),o["end"],"Exact member end")
            j.select(q("joint-type"),o["type"],"Connection type")
            values={"plane":o["plane"],"offset_nuv_mm":",".join(map(str,o["offset_nuv_mm"])),"reference":o["reference"],
                    "geometry":";".join(",".join(map(str,r)) for r in o["geometry_uv_mm"]),
                    **dict(zip(("plate_umin_mm","plate_umax_mm","plate_vmin_mm","plate_vmax_mm"),o["plate_bounds_uv_mm"])),
                    "plate_reference":o["plate_reference"],**o["parameters"]}
            if "bearing_rows" in o:values["bearing"]=";".join(",".join("" if x is None else str(x) for x in r) for r in o["bearing_rows"])
            populate(j,target+"/"+o["end"]+"/"+o["type"],values,before,i)
            expect(q("joint-template-confirm")).to_be_visible()
            j.check(q("joint-template-confirm"),"Confirm actual geometry and resistance")
            j.page.screenshot(path=j.out/f"before-apply-{i}.png")
            j.click(q("joint-apply"),"Apply native connection")
            expect(q("status")).to_contain_text("Connection saved")
        elif o["family"]=="foundation-reinforcement":
            target=o["target_id"];j.pick("foundations",target);j.open("foundation-rebar-box","connections")
            values={k:v for d in o["groups"].values() for k,v in d.items()}
            populate(j,target,values,before,i)
            expect(q("foundation-detail").locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","DRAFT_UNEVALUATED")
            j.page.screenshot(path=j.out/f"before-apply-{i}.png")
            j.click(q("foundation-rebar").get_by_role("button",name="Apply reinforcement"),"Apply foundation reinforcement")
            expect(q("status")).to_contain_text("Reinforcement updated")
        else:
            target=o["target_id"];j.pick("sleepers",target);j.open("sleeper-box","connections")
            values={face+"_"+k:v for face,d in o["faces"].items() for k,v in d.items()}
            populate(j,target+"/reinforcement",values,before,i)
            j.page.screenshot(path=j.out/f"before-apply-{i}.png")
            j.click(q("sleeper-rebar").get_by_role("button",name="Apply RC face reinforcement"),"Apply RC face reinforcement")
            expect(q("status")).to_contain_text("RC reinforcement saved")
        assert j.raw()!=before
    return len(ops),[]
def candidate(j,m,ops):
    q=j.q;raw=raw_schedule(m,ops)
    key,group,btn={"stub":("physical-stub-box","loads","review-native-stub"),"joint":("joint-box","connections","review-native-joint"),
                   "rebar":("foundation-rebar-box","connections","review-native-foundation")}[j.kind]
    j.open(key,group);j.click(q(btn),"Open native reviewed batch")
    d=j.page.locator("[data-native-batch]");expect(d).to_be_visible()
    field=d.get_by_label("Native engineering schedule JSON",exact=True);status=d.locator("[data-native-batch-status]")
    review=d.get_by_role("button",name="Review native batch",exact=True);apply=d.get_by_role("button",name="Apply reviewed native batch",exact=True)
    checks=[]
    if j.index==0:
        corrupt=copy.deepcopy(ops)
        target={"stub":"host_member_id","joint":"member_id","rebar":"target_id"}[j.kind]
        corrupt[1][target]="WRONG-EXACT-ID"
        checks_raw=[("cross-project",raw.replace(m["project_id"],"WRONG-PROJECT",1)),
            ("duplicate JSON source field",raw.replace('"operations":','"source":"Second reference","operations":',1)),
            ("late invalid exact target",raw_schedule(m,corrupt))]
        for label,bad in checks_raw:
            field.fill(bad);review.click();expect(status).to_contain_text("REVIEW");assert j.raw()==m
            apply.click();expect(status).to_contain_text("no changes applied");assert j.raw()==m;checks.append(label)
        field.fill(raw);review.click();expect(status).to_contain_text("Preview only")
        assert j.raw()==m
        apply.click();expect(status).to_contain_text("Confirm");assert j.raw()==m;checks.append("explicit confirmation")
        field.fill(raw+" ");apply.click();expect(status).to_contain_text("no changes applied");assert j.raw()==m;checks.append("changed text invalidates preview")
    j.fill(field,raw,"Paste complete reviewed native schedule");j.actions[-1]["type"]="paste"
    j.click(review,"Review exact native batch")
    expect(status).to_contain_text(f"Reviewed {len(ops)} operations")
    expect(d.locator("tbody tr")).to_have_count(len(ops))
    assert j.raw()==m
    if j.index==0:
        with j.page.expect_download() as dl:d.get_by_role("button",name="Download reviewed source JSON").click()
        path=j.out/"downloaded-source.json";dl.value.save_as(path)
        assert path.read_bytes()==raw.encode("utf-8");checks.append("exact native source download")
    j.page.screenshot(path=j.out/"before-apply.png")
    j.check(d.get_by_label("Confirm native batch engineering review"),"Explicit engineering review")
    j.click(apply,"Apply one reviewed native batch")
    expect(q("status")).to_contain_text(f"Applied {len(ops)} reviewed native operations in one canonical revision")
    expect(d).to_have_count(0);assert j.raw()!=m
    return 1,checks
def assert_scope(before,after,ops):
    for k in ("members","supports","joint_ports","load_combinations"):assert after[k]==before[k],k
    for o in ops:
        if o["family"]=="physical-stub":
            r=after["metadata"]["physical_stubs"][o["load_id"]]
            assert r["host_id"]==o["host_member_id"] and r["host_station_mm"]==o["station_mm"] and r["height_mm"]==o["height_mm"]
            assert r["raw_actions_by_case"]==o["actions_by_case"]
            prior=before["interface_loads"];assert after["interface_loads"][:len(prior)]==prior
        elif o["family"]=="joint-connection":
            r=next(x for x in after["design_opts"]["joint_connection_checks"] if x["member_id"]==o["member_id"] and x["end"]==o["end"])
            assert r["offset_nuv_mm"]==o["offset_nuv_mm"] and r["detail_plate_bounds_uv_mm"]==o["plate_bounds_uv_mm"]
            assert r["segments_uv_mm" if o["type"]=="weld" else "bolts_uv_mm"]==o["geometry_uv_mm"]
            assert all(r[k]==v for k,v in o["parameters"].items())
            assert after["interface_loads"]==before["interface_loads"]
        elif o["family"]=="foundation-reinforcement":
            f=next(x for x in after["foundations"] if x["id"]==o["target_id"]);r=f["rebar_layout"]
            assert all(r[k]==v for g in ("bottom","top") for k,v in o["groups"][g].items())
            assert r["starter_layout"]==o["groups"]["starter"]
            assert after["interface_loads"]==before["interface_loads"]
        else:
            r=next(x for x in after["sleepers"] if x["id"]==o["target_id"])["rebar_layout"]["faces"]
            assert all(r[k]==v for k,v in o["faces"].items())
def replay(browser,url,out,version):
    rows=[];ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    try:
        for i,example in enumerate(EXAMPLES[:3]):
            for kind in WORKFLOWS:
                dest=out/(example+"-"+kind);dest.mkdir(parents=True,exist_ok=True)
                page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                j=Journey(page,url,dest,version,i,kind);t=time.monotonic()
                row={"model":example,"kind":kind,"version":version,"actions":j.actions}
                try:
                    m=j.go();ops=make_ops(m,kind);raw=raw_schedule(m,ops)
                    (dest/"source.json").write_bytes(raw.encode("utf-8"))
                    (dest/"original-model.json").write_text(json.dumps(m,indent=2))
                    steps,checks=(baseline if version=="baseline" else candidate)(j,m,ops)
                    applied=j.raw();assert_scope(m,applied,ops)
                    (dest/"applied-model.json").write_text(json.dumps(applied,indent=2))
                    payload=j.solve();page.screenshot(path=dest/"after-solve.png")
                    count=len(j.actions)
                    for _ in range(steps):j.q("undo").click()
                    assert j.raw()==m
                    for _ in range(steps):j.q("redo").click()
                    assert j.raw()==applied
                    assert not errors,errors
                    row.update(passed=True,targets=len(ops),checks=checks,count=count,source_digest=model_digest(m),
                               applied_digest=model_digest(semantic(applied)),input_sha256=payload["input_sha256"],
                               revisions_added=applied["revision"]-m["revision"],seconds=time.monotonic()-t,
                               equilibrium={k:v["status"] for k,v in payload["result"]["equilibrium_by_combo"].items()})
                except Exception as e:
                    row.update(passed=False,error=str(e),trace=traceback.format_exc(),count=len(j.actions))
                    try:page.screenshot(path=dest/"failed.png")
                    except Exception:pass
                row["page_errors"]=errors;(dest/"receipt.json").write_text(json.dumps(row,indent=2));rows.append(row);page.close()
                print(version,example,kind,row["passed"],row["count"],row.get("error",""),flush=True)
    finally:ctx.close()
    return rows
def main():
    p=argparse.ArgumentParser()
    for k in ("baseline","candidate","evidence"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw,serve(a.baseline) as b,serve(a.candidate) as c:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        old=replay(browser,b,a.evidence/"baseline","baseline");new=replay(browser,c,a.evidence/"candidate","candidate");browser.close()
    comparisons=[]
    for x,y in zip(old,new):
        row={"model":x["model"],"kind":x["kind"],"baseline_actions":x["count"],"candidate_actions":y["count"],"pass":False}
        if x["passed"] and y["passed"]:
            folder=x["model"]+"-"+x["kind"]
            br=json.loads((a.evidence/"baseline"/folder/"result.json").read_text())
            cr=json.loads((a.evidence/"candidate"/folder/"result.json").read_text())
            keys=["members","reactions","node_displacements_all","steel_design","component_design","physical_stubs","equilibrium_by_combo"]
            parity={k:br["result"].get(k)==cr["result"].get(k) for k in keys}
            row.update(parity=parity,baseline_revisions=x["revisions_added"],candidate_revisions=y["revisions_added"],targets=x["targets"])
            row["pass"]=x["source_digest"]==y["source_digest"] and x["applied_digest"]==y["applied_digest"] and x["input_sha256"]==y["input_sha256"] and br["hashes"]==cr["hashes"] and all(parity.values()) and x["revisions_added"]==x["targets"] and y["revisions_added"]==1
        comparisons.append(row)
    btotal=sum(x["count"] for x in old);ctotal=sum(x["count"] for x in new)
    receipt={"baseline":old,"candidate":new,"comparisons":comparisons,"baseline_actions":btotal,"candidate_actions":ctotal,
             "reduction_pct":100*(btotal-ctotal)/btotal if btotal else None,"passed":len(comparisons)==9 and all(x["pass"] for x in comparisons)}
    (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2))
    with (a.evidence/"action-benchmark.csv").open("w") as f:
        w=csv.writer(f);w.writerow(["model","workflow","baseline_actions","candidate_actions","canonical_solver_parity"])
        for x in comparisons:w.writerow([x["model"],x["kind"],x["baseline_actions"],x["candidate_actions"],x["pass"]])
        w.writerow(["TOTAL","",btotal,ctotal,receipt["passed"]])
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("baseline","candidate")},indent=2),flush=True)
    assert receipt["passed"],"Native grouped browser parity not attained"
if __name__=="__main__":main()
