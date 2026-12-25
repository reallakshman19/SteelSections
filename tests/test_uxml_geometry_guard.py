"""Independently verify the native solve gate, including a caller bypassing UI."""
import json,subprocess
from pathlib import Path
import unittest
from core.workbench_schema import ProjectModel,validate_draft,validate_solve_ready
ROOT=Path(__file__).resolve().parents[1]
def model():
    raw=subprocess.check_output(["node","--input-type=module","-e",'''import {readFileSync} from 'node:fs';import {parseStructuralXml} from './web/uxml/structural-xml.mjs';import {stageStructuralDraft} from './web/uxml/structural-draft.mjs';const d=parseStructuralXml(readFileSync('data/examples/UXML_structural_draft_nodes_v21.uxml','utf8'));console.log(JSON.stringify(stageStructuralDraft(d,{codeBasis:'EUROCODE_EN1993_EN1992',topology:'declared_nodes'}).model));'''],cwd=ROOT,text=True)
    return json.loads(raw)
class TestUxmlGeometryGuard(unittest.TestCase):
    def test_uxml_draft_is_editable_but_native_solve_held(self):
        m=ProjectModel.from_dict(model())
        assert len(m.members)==3 and len(m.joint_ports)==4 and not m.supports
        assert any("UNRESOLVED_UXML_STRUCTURAL_INTENT" in v for v in validate_draft(m))
        with self.assertRaisesRegex(ValueError,"UXML geometry draft"):validate_solve_ready(m)
    def test_port_guard_independent_of_metadata(self):
        m=model();del m["metadata"]["uxml_geometry_draft"]
        with self.assertRaisesRegex(ValueError,"UXML geometry draft"):validate_solve_ready(ProjectModel.from_dict(m))
if __name__=="__main__":unittest.main()
