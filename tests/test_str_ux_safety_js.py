"""Production JavaScript editing controls with independently sourced model checks."""
from pathlib import Path
import os, subprocess, sys

ROOT=Path(__file__).resolve().parents[1]

def test_svg_model_input_integrity_and_nonmember_editor():
    result=subprocess.run(['node','--test','tests/test_svg_p0a_input_integrity.mjs','tests/test_svg_p2a_dimensional_detail.mjs','tests/test_svg_entity_glyphs.mjs','tests/str_p2c_array_catalogue.mjs','tests/str_ux_entity_inspector.mjs','tests/str_ux_case_catalogue.mjs'],cwd=ROOT,env={**os.environ,'PYTHON':sys.executable},capture_output=True,text=True)
    assert result.returncode==0,result.stdout+result.stderr
