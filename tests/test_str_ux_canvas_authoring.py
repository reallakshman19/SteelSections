"""Run canvas authoring intent/graph transaction tests in engineering regression."""
from pathlib import Path
import subprocess

def test_canvas_authoring_and_geometry():
    result=subprocess.run(["node","--test","tests/test_workbench_canvas_authoring.mjs","tests/test_workbench_canvas_geometry.mjs"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
    assert result.returncode==0,result.stdout+result.stderr
