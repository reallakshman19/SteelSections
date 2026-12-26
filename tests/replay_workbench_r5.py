"""End-to-end paired R4/R5 manual authoring replay on the same real T1/T2/T3
models. Count logical user operations (click/selection/field-entry/paste/
explicit wheel). Both routes use the same advance-prepared source schedule.
Automatic Playwright scrolling and time to prepare that schedule are excluded;
all editor navigation, preview/review, Apply, Solve and Download are included.
"""
import argparse,csv,json,math,os,time,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import serve,EXAMPLES
from replay_workbench_r4 import route,model_digest

class Journey:
    def __init__(self,page,url,out,version,index,kind):
        self.page=page;self.url=url;self.out=out;self.version=version;self.index=index;self.kind=kind;self.actions=[]
        self.q=lambda k:page.locator(f'[data-wb="{k}"]')
    def click(self,loc,name):
        loc.click();self.actions.append({"type":"click","target":name})
    def fill(self,loc,value,name):
        value=str(value)
        if loc.input_value()!=value:loc.fill(value);self.actions.append({"type":"field entry","target":name})
    def select(self,loc,value,name):
        if loc.input_value()!=value:loc.select_option(value);self.actions.append({"type":"select","target":name})
    def check(self,loc,name):
        if not loc.is_checked():loc.check();self.actions.append({"type":"check","target":name})
    def raw(self):return json.loads(self.q("json").input_value())
    def go(self):
        self.page.goto(self.url)
        self.click(self.page.get_by_role("button",name="3D Workbench",exact=True),"Open workbench")
        expect(self.q("canvas").locator("svg")).to_be_visible()
        self.select(self.q("example"),EXAMPLES[self.index],"Load real example")
        expect(self.q("status")).to_contain_text("Loaded industrial prototype "+EXAMPLES[self.index],timeout=30000)
        return self.raw()
    def pick(self,kind,id):
        lookup=self.page.locator(".wb-lookup")
        if not lookup.evaluate("e=>e.open"):self.click(lookup.locator(":scope > summary"),"Open exact lookup")
        self.select(self.q("entity-kind"),kind,"Entity type")
        self.fill(self.q("entity-id"),id,"Exact entity ID")
        self.click(self.q("find-entity"),"Select and inspect")
        expect(self.q("selection")).to_contain_text(id)
    def open(self,key,group):route(self.page,key,group,self.actions)
    def stage(self,target,values,original):
        # Match the exact bound data-target rather than locator order.
        source=self.page.locator('[data-source-draft='+json.dumps(target)+']')
        expect(source).to_have_count(1)
        self.click(source.locator("summary").first,"Paste source fields")
        lines=[("target",target),("source","R5 paired authored engineering schedule")]+list(values.items())
        tsv="\n".join(k+"\t"+str(v) for k,v in lines)
        (self.out/"source.tsv").write_text(tsv)
        self.fill(source.get_by_label("Source fields TSV"),tsv,"Paste complete source schedule")
        self.actions[-1]["type"]="paste"
        self.click(source.get_by_role("button",name="Populate source draft"),"Populate source draft")
        expect(source.locator("output")).to_contain_text(str(len(values))+" explicit fields populated")
        assert self.raw()==original
        self.page.screenshot(path=self.out/"source-populated.png")
        # Separate falsifier exercises do not inflate or reduce benchmark count.
        if self.index==0:
            control=source.get_by_label("Source fields TSV");button=source.get_by_role("button",name="Populate source draft")
            corrupt=[("wrong target",tsv.replace("target\t"+target,"target\tWRONG",1)),
                     ("unknown field",tsv+"\nUNKNOWN\t1"),
                     ("duplicate field",tsv+"\n"+list(values)[0]+"\t1"),
                     ("malformed row",tsv+"\nbad\ttoo\tmany")]
            for label,bad in corrupt:
                control.fill(bad);button.click();expect(source.locator("output")).to_contain_text("REVIEW")
                assert self.raw()==original
            control.fill(tsv);button.click();expect(source.locator("output")).to_contain_text("Draft only")
            (self.out/"source-falsifiers.json").write_text(json.dumps([x[0] for x in corrupt]+["current source repeat"],indent=2))
    def solve(self):
        self.page.wait_for_function("document.querySelector('#engine').textContent.includes('PyNite ready')",timeout=180000)
        self.click(self.q("solve"),"Solve current engineering model")
        expect(self.q("status")).to_contain_text("Analysis returned",timeout=240000)
        with self.page.expect_download(timeout=120000) as d:self.click(self.q("download-result"),"Download result")
        d.value.save_as(self.out/"result.json")
        payload=json.loads((self.out/"result.json").read_text())
        r=payload["result"];assert r["equilibrium_by_combo"],r.keys()
        return payload

def source_and_author(j,m):
    q=j.q;p=j.page;index=j.index
    if j.kind=="stub":
        beam=next(x for x in m["members"] if x["section"].startswith(("UB ","UC ")) and x["yi_m"]==x["yj_m"] and x.get("rotation_deg",0)==0 and not x.get("rotated_90"))
        target=beam["id"];j.pick("members",target);j.open("physical-stub-box","loads")
        f=q("physical-stub-editor")
        values={"station_mm":500+100*index,"height_mm":75+25*index,"section":"EA 100x100x10" if index==0 else "UC 152x152x37",
            "load_id":"R5-STUB-"+str(index+1),"exclude_self_weight":"true","FX":2+index,"FY":-5-index,"FZ":1,"MX":.3,"MY":-.4,"MZ":.6}
        if j.version=="candidate":j.stage(target,values,m)
        else:
            for key,label in [("station_mm","Physical stub station from host i (mm)"),("height_mm","Physical base-to-tip height (mm)")]:
                j.fill(f.get_by_label(label,exact=True),values[key],label)
            j.select(f.get_by_label("Section designation",exact=True),values["section"],"Section designation")
            j.fill(f.get_by_label("Equivalent load ID",exact=True),values["load_id"],"Equivalent load ID")
            j.check(f.get_by_label("Explicitly exclude stub self-weight",exact=False),"Exclude stub self-weight")
            for k in ("FX","FY","FZ","MX","MY","MZ"):
                label=k+(" (kN)" if k[0]=="F" else " (kN·m)")
                j.fill(f.get_by_label(label,exact=True),values[k],label)
        j.click(f.get_by_role("button",name="Preview physical stub"),"Preview physical stub")
        expect(f.get_by_text("Preview only.",exact=False)).to_be_visible()
        assert j.raw()==m
        p.screenshot(path=j.out/"before-apply.png")
        j.click(f.get_by_role("button",name="Apply physical stub equivalent load"),"Apply physical stub equivalent load")
        expect(q("status")).to_contain_text("Applied "+values["load_id"])
        changed=j.raw();assert changed["members"]==m["members"]
        r=changed["metadata"]["physical_stubs"][values["load_id"]]
        assert r["host_id"]==target and r["height_mm"]==values["height_mm"] and r["host_station_mm"]==values["station_mm"]
    elif j.kind=="joint":
        supported={s["port_id"] for s in m["supports"]}
        beam,end=next((x,e) for x in m["members"] for e in ("i","j") if x["n"+e+"_port"] not in supported and sum(x["n"+e+"_port"] in [w["ni_port"],w["nj_port"]] for w in m["members"])>=2)
        target=beam["id"];j.pick("members",target);j.open("joint-box","connections")
        # The baseline and candidate both use the existing selected-member route.
        j.click(q("joint-use-selected"),"Use selected member")
        j.select(q("joint-end"),end,"Member end")
        typ="bolt" if index==1 else "weld";j.select(q("joint-type"),typ,"Connection type")
        values={"plane":"x","offset_nuv_mm":"50,-20,10","reference":"R5 paired connection detail "+str(index+1),
           "geometry":"-80,-40,80,-40;-80,40,80,40" if typ=="weld" else "-80,-40;80,-40;-80,40;80,40",
           "plate_umin_mm":-120,"plate_umax_mm":120,"plate_vmin_mm":-80,"plate_vmax_mm":80,"plate_reference":"R5 explicit plate detail"}
        if typ=="bolt":values.update(shear_capacity_kn=100,tension_capacity_kn=100)
        elif index==0:values.update(throat_mm=5,allowable_mpa=120)
        else:values.update(throat_mm=5,fu_mpa=430,beta_w=.85,gamma_m2=1.25)
        if j.version=="candidate":j.stage(target+"/"+end+"/"+typ,values,m)
        else:
            j.select(q("joint-plane"),values["plane"],"Plane normal")
            j.fill(q("joint-offset"),values["offset_nuv_mm"],"Offset n,u,v")
            j.fill(q("joint-reference"),values["reference"],"Resistance reference")
            j.click(q("joint-plate-outline").locator("summary"),"Open actual plate outline")
            for k,d in [("plate_umin_mm","umin"),("plate_umax_mm","umax"),("plate_vmin_mm","vmin"),("plate_vmax_mm","vmax"),("plate_reference","reference")]:
                j.fill(q("joint-plate-"+d),values[k],k)
            j.click(q("joint-geometry").locator("xpath=ancestor::details[1]").locator("summary"),"Open advanced coordinate text")
            j.fill(q("joint-geometry"),values["geometry"].replace(";","\n"),"Effective geometry rows")
            for k,v in values.items():
                if k in ("plane","offset_nuv_mm","reference","geometry","plate_umin_mm","plate_umax_mm","plate_vmin_mm","plate_vmax_mm","plate_reference"):continue
                j.fill(p.locator('[data-joint-param="'+k+'"]'),v,k)
        expect(q("joint-template-confirm")).to_be_visible();assert j.raw()==m
        j.check(q("joint-template-confirm"),"Review actual geometry, datum, resistance")
        p.screenshot(path=j.out/"before-apply.png")
        j.click(q("joint-apply"),"Apply / reconfirm connection")
        expect(q("status")).to_contain_text("Connection saved")
        change=j.raw()
        r=next(x for x in change["design_opts"]["joint_connection_checks"] if x["member_id"]==target and x["end"]==end)
        assert r["offset_nuv_mm"]==[50,-20,10] and r["detail_plate_bounds_uv_mm"]==[-120,120,-80,80]
        assert change["members"]==m["members"] and change["interface_loads"]==m["interface_loads"]
    else:
        f=next(x for x in m["foundations"] if len(x["support_ids"])==1) if index==0 else m["foundations"][0]
        target=f["id"];j.pick("foundations",target);j.open("foundation-rebar-box","connections")
        box=q("foundation-rebar")
        values=dict(bar_x_mm=16,spacing_x_mm=150,bar_z_mm=16,spacing_z_mm=150,top_bar_x_mm=12,top_spacing_x_mm=180,
            top_bar_z_mm=12,top_spacing_z_mm=180,count=4,diameter_mm=16,cover_mm=40,link_mm=8)
        labels=["X bar","X spacing","Z bar","Z spacing","Top X bar","Top X spacing","Top Z bar","Top Z spacing","Bar count (4/8/12)","Bar diameter","Cover","Link diameter"]
        if j.version=="candidate":j.stage(target,values,m)
        else:
            for (k,v),label in zip(values.items(),labels):j.fill(box.get_by_label(target+" "+label,exact=True),v,label)
        expect(q("foundation-detail").locator("[data-site-freshness]")).to_have_attribute("data-site-freshness","DRAFT_UNEVALUATED")
        assert j.raw()==m
        p.screenshot(path=j.out/"before-apply.png")
        j.click(box.get_by_role("button",name="Apply reinforcement"),"Apply reinforcement")
        expect(q("status")).to_contain_text("Reinforcement updated")
        changed=j.raw();rec=next(x for x in changed["foundations"] if x["id"]==target)["rebar_layout"]
        assert rec["starter_layout"]=={"count":4,"diameter_mm":16,"cover_mm":40,"link_mm":8}
        assert changed["members"]==m["members"] and changed["interface_loads"]==m["interface_loads"]
    return target

def replay(browser,url,out,version):
    rows=[];ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    try:
      for i in range(3):
        for kind in ("stub","joint","rebar"):
          dest=out/(EXAMPLES[i]+"-"+kind);dest.mkdir(parents=True,exist_ok=True)
          page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
          j=Journey(page,url,dest,version,i,kind);t=time.monotonic()
          row={"model":EXAMPLES[i],"kind":kind,"version":version,"actions":j.actions}
          try:
            m=j.go();target=source_and_author(j,m);applied=j.raw();assert applied!=m
            (dest/"applied-model.json").write_text(json.dumps(applied,indent=2))
            payload=j.solve()
            j.page.screenshot(path=dest/"after-solve.png")
            # Exact Undo restoration is a validation operation, not authoring.
            j.q("undo").click();assert j.raw()==m
            assert not errors,errors
            row.update(target=target,source_digest=model_digest(m),applied_digest=model_digest(applied),input_sha256=payload["input_sha256"],count=len(j.actions),seconds=time.monotonic()-t,equilibrium={k:v["status"] for k,v in payload["result"]["equilibrium_by_combo"].items()},passed=True)
          except Exception as e:
            row.update(passed=False,error=str(e),trace=traceback.format_exc(),count=len(j.actions));page.screenshot(path=dest/"failed.png")
          row["page_errors"]=errors;(dest/"receipt.json").write_text(json.dumps(row,indent=2));rows.append(row);page.close()
          print(version,EXAMPLES[i],kind,row["passed"],row["count"],row.get("error",""),flush=True)
    finally:ctx.close()
    return rows

def main():
    ap=argparse.ArgumentParser()
    for key in ("baseline","candidate","evidence"):ap.add_argument("--"+key,type=Path,required=True)
    a=ap.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw,serve(a.baseline) as b,serve(a.candidate) as c:
      browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
      old=replay(browser,b,a.evidence/"baseline","baseline");new=replay(browser,c,a.evidence/"candidate","candidate");browser.close()
    comparisons=[]
    for x,y in zip(old,new):
      row={"model":x["model"],"kind":x["kind"],"baseline":x["count"],"candidate":y["count"],"pass":False}
      if x["passed"] and y["passed"]:
        folder=x["model"]+"-"+x["kind"]
        p1=json.loads((a.evidence/"baseline"/folder/"result.json").read_text())
        p2=json.loads((a.evidence/"candidate"/folder/"result.json").read_text())
        keys=["members","reactions","node_displacements_all","steel_design","component_design","physical_stubs","equilibrium_by_combo"]
        parity={k:p1["result"].get(k)==p2["result"].get(k) for k in keys}
        row.update(parity=parity,pass_=all(parity.values()))
        row["pass"]=x["source_digest"]==y["source_digest"] and x["applied_digest"]==y["applied_digest"] and x["input_sha256"]==y["input_sha256"] and all(parity.values())
      comparisons.append(row)
    btotal=sum(x["count"] for x in old);ctotal=sum(x["count"] for x in new)
    reduction=100*(btotal-ctotal)/btotal
    receipt={"baseline":old,"candidate":new,"comparisons":comparisons,"baseline_actions":btotal,"candidate_actions":ctotal,"reduction_pct":reduction,"passed":all(x["pass"] for x in comparisons) and reduction>=20}
    (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2))
    with (a.evidence/"action-benchmark.csv").open("w") as f:
      w=csv.writer(f);w.writerow(["model","workflow","baseline_actions","candidate_actions","reduction_pct","canonical_and_result_parity"])
      for x in comparisons:w.writerow([x["model"],x["kind"],x["baseline"],x["candidate"],100*(x["baseline"]-x["candidate"])/x["baseline"],x["pass"]])
      w.writerow(["TOTAL","",btotal,ctotal,reduction,receipt["passed"]])
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("baseline","candidate")},indent=2),flush=True)
    assert receipt["passed"],"End-to-end or exact engineering parity target not attained"
if __name__=="__main__":main()
