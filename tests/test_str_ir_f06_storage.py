"""Run deterministic JS storage lifecycle falsifiers in the hosted regression."""
from pathlib import Path
import subprocess


def test_str_ir_f06_storage_commit_fallback_and_recovery():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(['node', '--test', 'tests/str_ir_f06_storage.mjs'], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
