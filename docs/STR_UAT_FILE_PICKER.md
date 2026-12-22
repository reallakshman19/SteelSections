# STR-UAT — same-file reopen defect and corrective scope

The final desktop acceptance of merged main 2bbf3beb reproduced a real UI defect in **both** Single Support's Open model input and 3D Workbench's file input. Open saved JSON, edit the tag/project ID, select the exact same file path again: the browser retains the input value and does not dispatch a new change, so edited model remains. Selecting a byte-identical file under a different filename restores the saved model; IndexedDB reopen also works. This is a model-state safety/usability problem, not a numerical solver discrepancy.

The narrow fix captures the selected file and clears the input in finally after a successful or failed import. Workbench example selection is cleared only after loading successfully. New service-worker shell version prevents retaining the obsolete handler. No solver, data, catalogue defaults, model schema, or logic change.

Actual Chromium 145 desktop 1440×900 before/after:
- Single Support: first open UAT-02, edit tag, reselect same path. Old remains UAT-EDITED-SINGLE; corrected restores UAT-02.
- Workbench: first open T1-2TIER-RACK-BS5950, edit project ID, reselect same path. Old remains UAT-EDITED-WORKBENCH; corrected restores complete original JSON.
- Corrected both: malformed JSON does not replace current model; repaired same filename reopens successfully; input clears on each attempt. Zero page exceptions.
- Replay harness `tests/replay_str_uat_same_file.py` consumes actual saved Single Support and Workbench model files, using real UI file input; solver deliberately unavailable for this isolated picker check. Separate full merged-main desktop numerical acceptance already used exact original solver bundle. Corrected static build retains that bundle byte-for-byte. No deployment.
