"""One-card support planner and all-row coverage contract through Node."""
from pathlib import Path
import subprocess

def test_build_calculate_contract():
    result=subprocess.run(["node","--test","tests/test_workbench_build_calculate.mjs"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
    assert result.returncode==0,result.stdout+result.stderr
