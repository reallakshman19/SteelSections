"""Ten matched R4/R5 cold and warm starts, plus exact layout comparison.
R5 does not force the optional Canvas-first layout. Record Standard gains even
when the prior residual 960px area objective remains unmet."""
import argparse,json,os,statistics
from pathlib import Path
from playwright.sync_api import sync_playwright
from replay_workbench_r3 import serve
from replay_workbench_r4 import timings,layout

def main():
    p=argparse.ArgumentParser()
    for k in ("baseline","candidate","evidence"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw,serve(a.baseline) as b,serve(a.candidate) as c:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage"])
        old=a.evidence/"baseline";new=a.evidence/"candidate";old.mkdir(exist_ok=True);new.mkdir(exist_ok=True)
        # Alternate both variants to control runner drift; 10 measurements each.
        samples=[{"baseline":timings(browser,b,old,pairs=1)[0],"candidate":timings(browser,c,new,pairs=1)[0]} for _ in range(10)]
        layouts={"baseline":layout(browser,b,old),"candidate":layout(browser,c,new)}
        browser.close()
    medians={k:{m:statistics.median(x[k][m] for x in samples) for m in ("cold_ms","warm_ms")} for k in ("baseline","candidate")}
    narrow={k:next(x["area"] for x in v if x["viewport"][0]==960 and x["profile"]=="standard") for k,v in layouts.items()}
    receipt={"samples":samples,"medians_ms":medians,"layouts":layouts,"960_standard_area_ratio":narrow,
        "960_standard_relative_gain_pct":100*(narrow["candidate"]/narrow["baseline"]-1)}
    (a.evidence/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps({"medians_ms":medians,"960_standard_area_ratio":narrow},indent=2))
    assert all(not x["over"] for v in layouts.values() for x in v)
if __name__=="__main__":main()
