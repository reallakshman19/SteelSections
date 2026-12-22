"""Run the independent Node schedule/report and CPython catalogue checks."""
import os
from pathlib import Path
import subprocess
import sys


def test_workbench_report_schedule_custody():
    p=subprocess.run(["node","--test","tests/str_ux_report_schedule.mjs"],
                     cwd=Path(__file__).resolve().parents[1],
                     env={**os.environ,"PYTHON":sys.executable},
                     capture_output=True,text=True)
    assert p.returncode==0, p.stdout+p.stderr
