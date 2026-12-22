from pathlib import Path
import subprocess


def test_repository_section_catalogue_readers():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(["node", "tests/str_catalogue_autoload.mjs"], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
