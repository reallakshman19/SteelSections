import json
import pytest
from core.solve_api import solve_json
from ir05_connected_racks import connected_rack,verify
@pytest.mark.parametrize("frames",[17,50,167])
def test_connected_multi_tier_rack_signed_named_case_resultants(frames):
    raw=connected_rack(frames)
    result=json.loads(solve_json(json.dumps(raw)))["result"]
    receipt=verify(raw,result)
    assert receipt["connected_graphs"]==1 and receipt["nodes"]==frames*6
    assert len(receipt["checks"])==4
    assert receipt["status"] in ("FAIL","REVIEW","NOT_EVALUATED") # synthetic case isn't a project-approved design

def test_connected_two_segment_closed_form_axial_reference():
    from ir05_connected_racks import connected_axial_reference,verify_axial_reference
    raw=connected_axial_reference()
    result=json.loads(solve_json(json.dumps(raw)))["result"]
    receipt=verify_axial_reference(raw,result)
    assert receipt["nodes"]==3 and len(receipt["closed_form_axial"])==4
