"""R8 shortest native batch route vs R9 named repeat draft, actual browser.
Nine paired real example/family journeys. Count from opening workbench through
download, including every route/selection/paste/review/confirmation/apply/solve.
One-time name/save preparation is measured separately, on a prior page in the
same persistent browser context. No review or canonical confirmation is reused.
Independent falsifier gestures and test-only exact undo/redo proofs are excluded
from both action totals. The fixtures and source witness are exactly R8's.
"""
import argparse,csv,copy,json,os,time,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from replay_workbench_r3 import serve,EXAMPLES
from replay_workbench_r5 import Journey
from replay_workbench_r4 import model_digest
from replay_workbench_r8_native_batches import make_ops,raw_schedule,assert_scope,semantic,WORKFLOWS

PREFIX="steelsections-reviewed-native-batch:"
def pick_saved(j,name):
    picker=j.q("saved-native-batch");expect(picker).to_be_visible()
    j.select(picker,name,"Choose exact saved native batch for fresh review")
    d=j.page.locator("[data-native-batch]");expect(d).to_be_visible()
    return d

def current_dialog(j,ops,raw,m,saved=False):
    d=j.page.locator("[data-native-batch]");expect(d).to_be_visible()
    status=d.locator("[data-native-batch-status]")
    expect(status).to_contain_text(f"Reviewed {len(ops)} operations",timeout=30000)
    expect(status).to_contain_text("Preview only")
    if saved:expect(status).to_contain_text("Saved record matches the current canonical model.")
    expect(d.get_by_label("Native engineering schedule JSON",exact=True)).to_have_value(raw)
    expect(d.locator("tbody tr")).to_have_count(len(ops))
    expect(d.get_by_label("Confirm native batch engineering review")).not_to_be_checked()
    assert j.raw()==m
    return d

def paste_review(j,m,ops):
    key,group,btn={"stub":("physical-stub-box","loads","review-native-stub"),"joint":("joint-box","connections","review-native-joint"),
                   "rebar":("foundation-rebar-box","connections","review-native-foundation")}[j.kind]
    j.open(key,group);j.click(j.q(btn),"Open native reviewed batch")
    d=j.page.locator("[data-native-batch]");expect(d).to_be_visible()
    raw=raw_schedule(m,ops)
    j.fill(d.get_by_label("Native engineering schedule JSON",exact=True),raw,"Paste complete reviewed native schedule")
    j.actions[-1]["type"]="paste"
    j.click(d.get_by_role("button",name="Review native batch",exact=True),"Review exact native batch")
    return current_dialog(j,ops,raw,m)

def save_native_draft(j,m,ops,name):
    """Shared R9.4 helper: save a reviewed project-local group; never Apply."""
    d=paste_review(j,m,ops)
    j.click(d.get_by_text("Save reviewed native batch for reuse",exact=True),"Open reusable native batch settings")
    j.fill(d.get_by_label("Saved native batch name",exact=True),name,"Set explicit reusable batch name")
    j.click(d.get_by_role("button",name="Save reviewed native batch",exact=True),"Save reviewed native draft only")
    expect(d.locator("[data-native-batch-status]")).to_contain_text("Saved reviewed native draft "+name,timeout=30000)
    expect(d.get_by_label("Confirm native batch engineering review")).not_to_be_checked()
    assert j.raw()==m
    j.page.screenshot(path=j.out/"saved-draft.png")
    j.click(d.get_by_role("button",name="Close",exact=True),"Close draft editor")
    expect(d).to_have_count(0);expect(j.q("saved-native-batch")).to_be_visible()
    return name

def apply_review(j,m,ops,d):
    j.page.screenshot(path=j.out/"before-apply.png")
    j.check(d.get_by_label("Confirm native batch engineering review"),"Explicit engineering review")
    j.click(d.get_by_role("button",name="Apply reviewed native batch",exact=True),"Apply one reviewed native batch")
    expect(j.q("status")).to_contain_text(f"Applied {len(ops)} reviewed native operations in one canonical revision")
    expect(d).to_have_count(0);assert j.raw()!=m

def falsifiers(j,m,applied,ops,name,checks):
    """Run against the actual stored record after scored solve/undo/redo."""
    p=j.page;raw=raw_schedule(m,ops);key=PREFIX+json.dumps([m["project_id"],name],separators=(",",":"),ensure_ascii=False)
    original=p.evaluate("(key)=>localStorage.getItem(key)",key);assert original
    saved=json.loads(original)
    assert saved["name"]==name and saved["raw"]==raw and saved["status"]=="reviewed-draft-only"
    assert saved["model_revision"]==m["revision"] and len(saved["targets"])==len(ops)
    def close(d):d.get_by_role("button",name="Close",exact=True).click();expect(d).to_have_count(0)
    def saved_open():
        picker=j.q("saved-native-batch");picker.select_option(name)
        d=p.locator("[data-native-batch]");expect(d).to_be_visible()
        return d
    def apply(d):d.get_by_role("button",name="Apply reviewed native batch",exact=True).click()
    # A saved batch remains a draft after Apply. Reopening on current model must
    # expose staleness; new stub ID collision must not become a replacement.
    d=saved_open();status=d.locator("[data-native-batch-status]")
    expect(status).to_contain_text("stale",timeout=30000)
    expect(d.get_by_label("Confirm native batch engineering review")).not_to_be_checked()
    apply(d);expect(status).to_contain_text("REVIEW");assert j.raw()==applied
    p.screenshot(path=j.out/"stale-draft.png");checks.append("critical: stale saved model; no auto Apply or stub remap")
    close(d);j.q("undo").click();assert j.raw()==m
    # Hash tampering: storage key remains present, but no stale preview or Apply.
    damaged=copy.deepcopy(saved);damaged["source_sha256"]="0"*64
    p.evaluate("([key,v])=>localStorage.setItem(key,v)",[key,json.dumps(damaged,ensure_ascii=False)])
    try:
        d=saved_open();status=d.locator("[data-native-batch-status]")
        expect(status).to_contain_text("SHA-256 integrity check failed",timeout=30000)
        apply(d);expect(status).to_contain_text("no changes applied");assert j.raw()==m
        close(d);checks.append("critical: corrupted stored source cannot preview/apply")
    finally:p.evaluate("([key,v])=>localStorage.setItem(key,v)",[key,original])
    # Actual named record integrity and explicit confirmation independently.
    d=saved_open();current_dialog(j,ops,raw,m,saved=True)
    status=d.locator("[data-native-batch-status]")
    apply(d);expect(status).to_contain_text("Confirm");assert j.raw()==m
    checks.append("critical: reopening never restores Apply confirmation")
    # Replacing/removing stored object between preview and Apply cannot commit.
    p.evaluate("([key,v])=>localStorage.setItem(key,v)",[key,original+" "])
    try:
        d.get_by_label("Confirm native batch engineering review").check()
        apply(d);expect(status).to_contain_text("Saved native record changed since preview");assert j.raw()==m
        checks.append("critical: saved record changed during review")
    finally:p.evaluate("([key,v])=>localStorage.setItem(key,v)",[key,original])
    # A changed source is a separate explicit draft, not an overwrite/fallback.
    field=d.get_by_label("Native engineering schedule JSON",exact=True);field.fill(raw+" ")
    expect(status).to_contain_text("detached separate draft");apply(d)
    expect(status).to_contain_text("no changes applied");assert j.raw()==m
    d.get_by_role("button",name="Review native batch",exact=True).click()
    expect(status).to_contain_text("Separate detached draft reviewed",timeout=30000)
    d.get_by_text("Save reviewed native batch for reuse",exact=True).click()
    d.get_by_label("Saved native batch name",exact=True).fill(name)
    d.get_by_role("button",name="Save reviewed native batch",exact=True).click()
    expect(status).to_contain_text("That exact name already exists",timeout=30000)
    assert p.evaluate("(key)=>localStorage.getItem(key)",key)==original and j.raw()==m
    checks.append("critical: edited text requires review and exact name cannot overwrite")
    close(d)
    # Original schedule download remains byte-identical after named reuse.
    d=saved_open();current_dialog(j,ops,raw,m,saved=True)
    with p.expect_download() as dl:d.get_by_role("button",name="Download reviewed source JSON",exact=True).click()
    dest=j.out/"downloaded-exact-saved-source.json";dl.value.save_as(dest)
    assert dest.read_bytes()==raw.encode("utf-8");close(d)
    checks.append("general: exact saved authored source bytes retained")
    # Same browser storage, different real project; no cross-project picker item.
    other=(j.index+1)%len(EXAMPLES[:3]);j.q("example").select_option(EXAMPLES[other])
    expect(j.q("status")).to_contain_text("Loaded industrial prototype "+EXAMPLES[other],timeout=30000)
    assert j.raw()["project_id"]!=m["project_id"]
    assert j.q("saved-native-batch").locator("option").evaluate_all("(rows)=>rows.every(o=>o.value!=="+json.dumps(name)+")")
    j.q("example").select_option(EXAMPLES[j.index]);expect(j.q("status")).to_contain_text("Loaded industrial prototype "+EXAMPLES[j.index],timeout=30000)
    assert j.raw()==m
    checks.append("critical: exact name isolated to its project")
    (j.out/"saved-record.json").write_text(original)
    return checks

def replay(browser,url,out,version):
    rows=[];ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
    try:
        for i,example in enumerate(EXAMPLES[:3]):
            for kind in WORKFLOWS:
                dest=out/(example+"-"+kind);dest.mkdir(parents=True,exist_ok=True)
                name="R9 reviewed "+example+" "+kind
                page=None;errors=[];j=None;prep=None;t=time.monotonic()
                row={"model":example,"kind":kind,"version":version,"actions":[],"preparation_actions":[],"count":None,"falsifiers_passed":None}
                try:
                    if version=="candidate":
                        prep_dir=dest/"preparation";prep_dir.mkdir()
                        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
                        prep=Journey(page,url,prep_dir,version,i,kind);prior=prep.go();ops=make_ops(prior,kind)
                        save_native_draft(prep,prior,ops,name)
                        row["preparation_actions"]=prep.actions
                        (prep_dir/"preparation-actions.json").write_text(json.dumps(prep.actions,indent=2))
                        page.close();page=None
                    page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
                    j=Journey(page,url,dest,version,i,kind);row["actions"]=j.actions
                    m=j.go();ops=make_ops(m,kind);raw=raw_schedule(m,ops)
                    if prep is not None:assert prior==m
                    (dest/"source.json").write_bytes(raw.encode("utf-8"));(dest/"original-model.json").write_text(json.dumps(m,indent=2))
                    if version=="baseline":d=paste_review(j,m,ops)
                    else:
                        pick_saved(j,name);d=current_dialog(j,ops,raw,m,saved=True)
                    apply_review(j,m,ops,d)
                    applied=j.raw();assert_scope(m,applied,ops)
                    (dest/"applied-model.json").write_text(json.dumps(applied,indent=2))
                    payload=j.solve();page.screenshot(path=dest/"after-solve.png")
                    count=len(j.actions)
                    j.q("undo").click();assert j.raw()==m
                    j.q("redo").click();assert j.raw()==applied
                    checks=["general: one atomic undo/redo exact"]
                    assert not errors,errors
                    row.update(passed=True,targets=len(ops),checks=checks,count=count,source_digest=model_digest(m),
                               applied_digest=model_digest(semantic(applied)),input_sha256=payload["input_sha256"],
                               revisions_added=applied["revision"]-m["revision"],seconds=time.monotonic()-t,
                               equilibrium={k:v["status"] for k,v in payload["result"]["equilibrium_by_combo"].items()})
                    if version=="candidate" and i==0:
                        # Preserve completed measured journey independently of
                        # later falsifier failure; partial checks are evidence.
                        (dest/"measured-receipt.json").write_text(json.dumps(row,indent=2))
                        additional=[]
                        try:
                            falsifiers(j,m,applied,ops,name,additional);assert not errors,errors
                            row["falsifiers_passed"]=True
                        except Exception as exc:
                            row.update(falsifiers_passed=False,falsifier_error=str(exc),falsifier_trace=traceback.format_exc())
                            try:page.screenshot(path=dest/"failed-falsifier.png")
                            except Exception:pass
                        checks.extend(additional)
                        (dest/"falsifiers.json").write_text(json.dumps({"pass":row["falsifiers_passed"],"completed_checks":additional,"error":row.get("falsifier_error"),"trace":row.get("falsifier_trace")},indent=2))
                except Exception as e:
                    row.update(passed=False,error=str(e),trace=traceback.format_exc(),count=None)
                    if prep is not None:row["preparation_actions"]=prep.actions
                    try:
                        if page:page.screenshot(path=dest/"failed.png")
                    except Exception:pass
                row["preparation_count"]=len(row["preparation_actions"])
                row["incremental_save_count"]=sum(a.get("target") in ("Open reusable native batch settings","Set explicit reusable batch name","Save reviewed native draft only") for a in row["preparation_actions"])
                row["page_errors"]=errors
                (dest/"receipt.json").write_text(json.dumps(row,indent=2));rows.append(row)
                if page:page.close()
                print(version,example,kind,row["passed"],row["count"],"prep",row["preparation_count"],row.get("error",""),row.get("falsifier_error",""),flush=True)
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
        row={"model":x["model"],"kind":x["kind"],"baseline_actions":x["count"],"candidate_actions":y["count"],"one_time_candidate_prep":y["preparation_count"],"incremental_save_actions":y["incremental_save_count"],"pass":False}
        if x["passed"] and y["passed"]:
            folder=x["model"]+"-"+x["kind"]
            br=json.loads((a.evidence/"baseline"/folder/"result.json").read_text())
            cr=json.loads((a.evidence/"candidate"/folder/"result.json").read_text())
            keys=["members","reactions","node_displacements_all","steel_design","component_design","physical_stubs","equilibrium_by_combo"]
            parity={k:br["result"].get(k)==cr["result"].get(k) for k in keys}
            row.update(parity=parity,baseline_revisions=x["revisions_added"],candidate_revisions=y["revisions_added"],targets=x["targets"],
                       canonical_parity=x["applied_digest"]==y["applied_digest"],input_sha256_parity=x["input_sha256"]==y["input_sha256"],solver_hash_parity=br["hashes"]==cr["hashes"])
            row["pass"]=x["source_digest"]==y["source_digest"] and row["canonical_parity"] and row["input_sha256_parity"] and row["solver_hash_parity"] and all(parity.values()) and x["revisions_added"]==y["revisions_added"]==1
        comparisons.append(row)
    paired=[x for x in comparisons if x["baseline_actions"] is not None and x["candidate_actions"] is not None]
    complete=len(comparisons)==len(paired)==9
    pair_b=sum(x["baseline_actions"] for x in paired);pair_c=sum(x["candidate_actions"] for x in paired)
    btotal=pair_b if complete else None;ctotal=pair_c if complete else None
    prep_total=sum(x["preparation_count"] for x in new);incremental_total=sum(x["incremental_save_count"] for x in new)
    checks=sorted(set(check for row in new for check in row.get("checks",[])))
    receipt={"baseline":old,"candidate":new,"comparisons":comparisons,"baseline_actions":btotal,"candidate_actions":ctotal,
             "complete_measured_pairs":len(paired),"measured_subset_baseline_actions":pair_b,"measured_subset_candidate_actions":pair_c,
             "one_time_candidate_preparation_actions":prep_total,"incremental_candidate_save_actions":incremental_total,
             "reduction_pct":100*(btotal-ctotal)/btotal if complete and btotal else None,"falsifiers":checks,
             "passed":complete and all(x["pass"] for x in comparisons) and btotal==99 and ctotal<=79 and all(x["falsifiers_passed"] is True for x in new if x["model"]==EXAMPLES[0]) and sum(s.startswith("critical:") for s in checks)>=5 and sum(s.startswith("general:") for s in checks)>=2}
    (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2))
    with (a.evidence/"action-benchmark.csv").open("w") as f:
        w=csv.writer(f);w.writerow(["model","workflow","baseline_actions","candidate_actions","one_time_candidate_prep","incremental_save_actions","canonical_solver_parity"])
        for x in comparisons:w.writerow([x["model"],x["kind"],x["baseline_actions"],x["candidate_actions"],x["one_time_candidate_prep"],x["incremental_save_actions"],x["pass"]])
        w.writerow(["PAIRED MEASURED SUBSET","",pair_b,pair_c,"","",complete])
        w.writerow(["TOTAL","",btotal,ctotal,prep_total,incremental_total,receipt["passed"]])
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("baseline","candidate")},indent=2),flush=True)
    assert receipt["passed"],"R9 named native repeat engineering parity/action target/falsifiers not attained"
if __name__=="__main__":main()
