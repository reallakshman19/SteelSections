"""Cross-check the desktop catalogue UI and Python section database."""
from pathlib import Path
import os
import subprocess
import sys


def test_browser_catalogue_resources_and_native_parity():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        ['node', '--test', 'tests/str_ux_catalog.mjs'],
        cwd=root,
        env={**os.environ, 'PYTHON': sys.executable},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
