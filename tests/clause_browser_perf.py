"""Measure actual click-to-highlight pairs on existing native-WASM scale models."""
import json, time, statistics
from playwright.sync_api import expect

def measure(page,q,member_id,model_before):
    q("entity-kind").select_option("members");q("entity-id").fill(member_id)
    q("find-entity").click();page.locator('[data-hud="inspector-box"]').click()
    q("inspector").get_by_role("button",name="Trace section",exact=True).click()
    panel=q("results-explorer").locator('[data-clause-register="true"]')
    row=panel.locator('[data-clause-check="BS.SHEAR"][data-clause-case="U"]')
    source=panel.locator('button[data-clause-input][data-clause-input-field="Vy_kn"]')
    expect(row).to_be_visible(timeout=120000);expect(source).to_be_visible()
    timings=[]
    for i in range(30):
        start=time.perf_counter();source.click()
        expect(row).to_have_attribute("data-clause-linked","true")
        forward=(time.perf_counter()-start)*1000
        start=time.perf_counter();row.locator("button").click()
        expect(source).to_have_attribute("aria-pressed","true")
        reverse=(time.perf_counter()-start)*1000
        timings.append({"input_to_result_ms":forward,"result_to_input_ms":reverse})
    assert json.loads(q("json").input_value())==model_before
    def stats(key):
        v=sorted(r[key] for r in timings)
        return {"median_ms":statistics.median(v),"p95_ms":v[28],"max_ms":v[-1]}
    result={"source":"Actual browser Playwright click to asserted attribute update, including browser/automation transport; no inferred UI timings.","pairs":timings,"count":len(timings),"input_to_result":stats("input_to_result_ms"),"result_to_input":stats("result_to_input_ms"),"model_unchanged":True}
    result["target_p95_under_200ms"]=all(result[k]["p95_ms"]<200 for k in ("input_to_result","result_to_input"))
    # Record target status without claiming pass or weakening prior engineering
    # checks. Timing regression outside target requires optimization/re-measurement.
    return result
