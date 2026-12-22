from pathlib import Path
import subprocess

def test_member_edit_delta_history_and_large_model_sharing():
    root = Path(__file__).resolve().parents[1]
    r = subprocess.run(["node", str(root / "tests/str09_member_history.mjs")], cwd=root,
                       capture_output=True, text=True, check=True)
    assert "structural sharing" in r.stdout
