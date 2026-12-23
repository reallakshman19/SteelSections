"""Run deterministic repository-template conformance and CPython import checks."""
import os
from pathlib import Path
import subprocess
import sys


def test_repository_generic_support_shapes():
    test = subprocess.run(
        ["node", "--test", "tests/str_ux_generic_support_shapes.mjs", "tests/test_generic_support_shapes_r02.mjs"],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "PYTHON": sys.executable},
        capture_output=True, text=True,
    )
    assert test.returncode == 0, test.stdout + test.stderr
