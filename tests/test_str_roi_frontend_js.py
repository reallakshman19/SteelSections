"""Focused JS contracts for the ROI authoring and derived outputs."""
from pathlib import Path
import os,shutil,subprocess,sys
import pytest
def test_roi_js_contracts():
    if not shutil.which("node"):pytest.skip("Node required")
    r=subprocess.run(["node","--test","tests/str_roi_health.mjs","tests/test_workbench_bulk_load_register.mjs","tests/test_workbench_joint_templates.mjs","tests/test_workbench_assembly_library.mjs","tests/test_workbench_support_templates.mjs","tests/str_ux_h1_result_explorer.mjs"],env={**os.environ,"STR_UX_H1_NATIVE_PYTHON":sys.executable},cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
    assert r.returncode==0,r.stdout+r.stderr
