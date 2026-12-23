"""Run desktop authoring's pure JS contract, signed load cue, and exact port controls."""
import subprocess
from pathlib import Path
import shutil
import pytest

def test_desktop_authoring_js_contract():
    if not shutil.which("node"): pytest.skip("Node required")
    root=Path(__file__).resolve().parents[1]
    r=subprocess.run(["node","--test","tests/test_workbench_load_editor.mjs","tests/test_workbench_combination_register.mjs","tests/test_workbench_phase2_actions.mjs","tests/test_workbench_phase3_authoring.mjs","tests/test_workbench_spatial_phase1.mjs","tests/str_ux03_joint_editor.mjs","tests/str_ux_authoring_ui.mjs"],cwd=root,capture_output=True,text=True)
    assert r.returncode==0,r.stdout+r.stderr
