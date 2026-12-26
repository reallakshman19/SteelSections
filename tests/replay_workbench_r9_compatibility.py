"""R9 exact R8/R9 engineering/UI regression; reuses established browser checks.

No mocks, no deployment. This receipt adds the retained-control inventory and
five desktop widths x two layout profiles to the established popup, selection,
native result, recovery, repeat, keyboard and offline browser witnesses.
"""
import argparse
import json
import os
import traceback
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from replay_workbench_r3 import EXAMPLES, SURFACES, replay, serve
from replay_workbench_r4 import layout, load, route, start
from replay_workbench_r7_loads import group_tsv, make_schedule
from replay_workbench_r8_native_batches import make_ops, raw_schedule


def new_controls_offline(browser, url, out):
    """Save both engineering source types through actual UI, reflow and reopen offline."""
    out.mkdir(parents=True, exist_ok=True)
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    q = lambda key: page.locator(f'[data-wb="{key}"]')
    rows = []
    name = "R9 compatibility T1 reviewed lines"
    native_name = "R9 compatibility T1 physical stubs"
    try:
        start(page, url)
        model = load(page, 0)
        original = q("json").input_value()
        schedule = group_tsv(model, make_schedule(model, "multi-member-lines"))
        route(page, "member-loads-box", "loads", [])
        q("review-load-schedule").click()
        dialog = page.locator("[data-reviewed-load-schedule]")
        dialog.get_by_label("Reviewed load schedule TSV").fill(schedule)
        dialog.get_by_role("button", name="Review load schedule", exact=True).click()
        expect(dialog.locator("output")).to_contain_text("3 exact loads reviewed")
        dialog.get_by_text("Save reviewed schedule for reuse", exact=True).click()
        dialog.get_by_label("Saved schedule name", exact=True).fill(name)
        dialog.get_by_role("button", name="Save reviewed schedule", exact=True).click()
        expect(dialog.locator("output")).to_contain_text("Saved reviewed draft")
        dialog.get_by_role("button", name="Close", exact=True).click()
        route(page, "physical-stub-box", "loads", [])
        q("review-native-stub").click()
        native = page.locator("[data-native-batch]")
        expect(native).to_be_visible()
        ops = make_ops(model, "stub")
        native_raw = raw_schedule(model, ops)
        native.get_by_label("Native engineering schedule JSON", exact=True).fill(native_raw)
        native.get_by_role("button", name="Review native batch", exact=True).click()
        expect(native.locator("[data-native-batch-status]")).to_contain_text("Reviewed 2 operations")
        native.get_by_text("Save reviewed native batch for reuse", exact=True).click()
        native.get_by_label("Saved native batch name", exact=True).fill(native_name)
        native.get_by_role("button", name="Save reviewed native batch", exact=True).click()
        expect(native.locator("[data-native-batch-status]")).to_contain_text("Saved reviewed native draft "+native_name)
        native.get_by_role("button", name="Close", exact=True).click()
        load_picker, native_picker = q("saved-load-schedule"), q("saved-native-batch")
        expect(load_picker).to_be_visible()
        expect(native_picker).to_be_visible()
        q("overlay-toggle").click()
        for w, h in [(1920,1080),(1440,900),(1280,720),(1024,768),(960,650)]:
            page.set_viewport_size({"width":w,"height":h})
            page.wait_for_timeout(140)
            for compact in (False, True):
                if compact:
                    q("layout-profile").click()
                page.wait_for_timeout(140)
                expect(load_picker).to_be_visible()
                expect(native_picker).to_be_visible()
                row = page.evaluate("""selectors=>({
                  viewport:[innerWidth,innerHeight],
                  pickers:[...document.querySelectorAll('[data-wb="saved-load-schedule"],[data-wb="saved-native-batch"]')].map(e=>{
                    const r=e.getBoundingClientRect();
                    return {control:e.dataset.wb,width:r.width,right:r.right,left:r.left,
                      contained:r.width>0 && r.left>=-2 && r.right<=innerWidth+2};
                  }),
                  over:selectors.flatMap(s=>{
                    const e=document.querySelector(s);
                    return e?.getClientRects().length && e.scrollWidth>e.clientWidth+2?[s]:[];
                  })
                })""", SURFACES)
                row["profile"] = "canvas-first" if compact else "standard"
                rows.append(row)
                page.screenshot(path=out/f"saved-picker-{w}-{row['profile']}.png")
                if compact:
                    q("layout-profile").click()
        (out/"schedule.tsv").write_text(schedule)
        (out/"native-source.json").write_text(native_raw)
        assert q("json").input_value() == original
        page.set_viewport_size({"width":1440,"height":900})
        page.wait_for_function("!!navigator.serviceWorker.controller", timeout=180000)
        ctx.set_offline(True)
        page.reload()
        page.get_by_role("button", name="3D Workbench", exact=True).click()
        load(page, 0)
        offline_model = q("json").input_value()
        load_picker.select_option(name)
        dialog = page.locator("[data-reviewed-load-schedule]")
        expect(dialog.locator("output")).to_contain_text("3 exact loads reviewed", timeout=30000)
        assert q("json").input_value() == offline_model
        page.screenshot(path=out/"saved-review-offline.png")
        dialog.get_by_role("button", name="Close", exact=True).click()
        expect(native_picker).to_be_visible()
        native_picker.select_option(native_name)
        native = page.locator("[data-native-batch]")
        expect(native).to_be_visible()
        expect(native.locator("[data-native-batch-status]")).to_contain_text("Reviewed 2 operations", timeout=30000)
        expect(native.locator("tbody tr")).to_have_count(2)
        expect(native.get_by_label("Confirm native batch engineering review")).not_to_be_checked()
        assert native.get_by_label("Native engineering schedule JSON",exact=True).input_value()==native_raw
        assert q("json").input_value() == offline_model
        page.screenshot(path=out/"native-review-offline.png")
        # Round-trip the actual reviewed schedule offline through visible file
        # controls, not direct method calls or invented transport bytes.
        native.get_by_text("Portable native schedule files", exact=True).click()
        native.get_by_label("Portable native schedule format", exact=True).select_option("csv")
        with page.expect_download() as exported:
            native.get_by_role("button",name="Export reviewed portable schedule",exact=True).click()
        portable_path=out/"native-offline-export.csv"
        exported.value.save_as(portable_path)
        native.get_by_label("Choose portable native schedule",exact=True).set_input_files(str(portable_path.resolve()))
        native.get_by_role("button",name="Import portable schedule",exact=True).click()
        expect(native.locator("[data-native-portable-status]")).to_contain_text("Imported portable CSV")
        assert json.loads(native.get_by_label("Native engineering schedule JSON",exact=True).input_value())==json.loads(native_raw)
        assert q("json").input_value()==offline_model
        expect(native.get_by_label("Confirm native batch engineering review")).not_to_be_checked()
        native.get_by_role("button",name="Review native batch",exact=True).click()
        expect(native.locator("[data-native-batch-status]")).to_contain_text("Reviewed 2 operations")
        with page.expect_download() as original_file:
            native.get_by_role("button",name="Download original portable source",exact=True).click()
        original_path=out/"native-offline-original.csv"
        original_file.value.save_as(original_path)
        assert original_path.read_bytes()==portable_path.read_bytes()
        assert q("json").input_value()==offline_model
        page.screenshot(path=out/"portable-source-offline.png")
        native.get_by_role("button", name="Close", exact=True).click()
        assert q("json").input_value() == offline_model
        assert not errors, errors
        return {"saved_picker_layouts": rows, "offline_reused_schedule": True,
                "offline_native_dialog": True, "offline_native_source_review": True, "offline_portable_roundtrip": True,
                "page_errors": errors}
    except Exception:
        page.screenshot(path=out/"failed.png")
        (out/"partial.json").write_text(json.dumps({"layouts":rows,"page_errors":errors},indent=2))
        raise
    finally:
        ctx.close()


def main():
    parser = argparse.ArgumentParser()
    for key in ("baseline", "candidate", "evidence"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, serve(args.baseline) as old, serve(args.candidate) as new:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_PATH"),
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        try:
            before = replay(browser, old, args.evidence, "baseline")
            after = replay(browser, new, args.evidence, "candidate")
            (args.evidence / "baseline-layouts").mkdir(exist_ok=True)
            (args.evidence / "candidate-layouts").mkdir(exist_ok=True)
            layouts_before = layout(browser, old, args.evidence / "baseline-layouts")
            layouts_after = layout(browser, new, args.evidence / "candidate-layouts")
            try:
                offline = new_controls_offline(browser, new, args.evidence/"r9-controls-offline")
            except Exception:
                partial = args.evidence/"r9-controls-offline"/"partial.json"
                data = json.loads(partial.read_text()) if partial.exists() else {}
                offline = {"failure": traceback.format_exc(), "saved_picker_layouts":data.get("layouts",[]),
                           "offline_reused_schedule": False, "offline_native_dialog": False, "offline_native_source_review":False,"offline_portable_roundtrip":False,
                           "page_errors":data.get("page_errors",[])}
        finally:
            browser.close()
    old_controls = set(before.get("control_ids", []))
    new_controls = set(after.get("control_ids", []))
    result = {
        "baseline_control_count": len(old_controls),
        "candidate_control_count": len(new_controls),
        "retained_control_count": len(old_controls & new_controls),
        "removed_controls": sorted(old_controls - new_controls),
        "new_controls": sorted(new_controls - old_controls),
        "baseline_routes": sorted(before.get("routes", [])),
        "candidate_routes": sorted(after.get("routes", [])),
        "popup_routes_tested": after.get("route_popup_count", 0),
        "baseline_examples": sorted(before.get("chooser", [])),
        "candidate_examples": sorted(after.get("chooser", [])),
        "candidate_contexts": after.get("contexts", []),
        "baseline_layouts": layouts_before,
        "candidate_layouts": layouts_after,
        "r9_offline": offline,
        "engineering": {},
        "baseline_failures": before.get("failures", []),
        "candidate_failures": after.get("failures", []),
        "page_errors": {"baseline": before.get("page_errors", []), "candidate": after.get("page_errors", [])},
    }
    for name in EXAMPLES:
        a = before["solutions"].get(name, {})
        b = after["solutions"].get(name, {})
        result["engineering"][name] = bool(a and b and all(
            a[k] == b.get(k) for k in a if k != "solve_ms"
        ))
    falsifiers = {
        "critical_retained_control_ids": len(old_controls) == 362 and not result["removed_controls"],
        "critical_popup_route_custody": len(result["baseline_routes"]) == 28
            and result["baseline_routes"] == result["candidate_routes"]
            and result["popup_routes_tested"] == 28,
        "critical_examples": len(result["baseline_examples"]) == 20
            and result["baseline_examples"] == result["candidate_examples"],
        "critical_contexts": len(result["candidate_contexts"]) == 8,
        "critical_numerical_parity": all(result["engineering"].values()),
        "critical_ten_horizontal_command_layouts": len(layouts_after) == 10
            and all(not row["over"] for row in layouts_after),
        "general_keyboard_repeat_model_recovery_and_offline": not result["candidate_failures"],
        "general_browser_errors": not any(result["page_errors"].values()),
        "general_baseline_valid": not result["baseline_failures"],
        "critical_both_saved_pickers_responsive": len(offline["saved_picker_layouts"])==10 and all(
            not row["over"] and len(row["pickers"])==2 and all(p["contained"] for p in row["pickers"])
            for row in offline["saved_picker_layouts"]),
        "critical_native_picker_reachable": "saved-native-batch" in new_controls,
        "general_new_workflows_offline": offline["offline_reused_schedule"] and offline["offline_native_dialog"]
            and offline["offline_native_source_review"] and offline["offline_portable_roundtrip"] and not offline["page_errors"],
    }
    result["falsifiers"] = falsifiers
    (args.evidence / "comparison.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({
        "counts": [len(old_controls), len(new_controls)],
        "removed_controls": result["removed_controls"],
        "engineering": result["engineering"],
        "falsifiers": falsifiers,
    }, indent=2), flush=True)
    assert all(falsifiers.values()), falsifiers


if __name__ == "__main__":
    main()
