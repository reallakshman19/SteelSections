"""Actual existing face/anchor transforms against public signed source fixtures."""
import hashlib, inspect, json
from pathlib import Path
import pytest
from core.workbench_joint_connections import face_actions
from core.anchor_group import bolt_coordinates
from core.bs5950_baseplate import _map_anchor_forces

REF=json.loads((Path(__file__).resolve().parent/"fixtures/connection-detail-reference.json").read_text())
def test_exact_existing_source():
    assert hashlib.sha256(inspect.getsource(face_actions).encode()).hexdigest()==REF["face_source_sha256"]
    assert hashlib.sha256(inspect.getsource(bolt_coordinates).encode()).hexdigest()==REF["anchor_coordinates_source_sha256"]

@pytest.mark.parametrize("f",REF["face_reference_cases"],ids=lambda f:f["member"]+"-"+f["end"]+"-"+f["case"]+"-"+f["plane_normal"]+"-"+str(f["offset_nuv_mm"]))
def test_exact_actual_signed_face_demand(f):
    actual=face_actions(f["local_nodal_member_actions"],f["end"],f["plane_normal"],f["offset_nuv_mm"])
    assert actual==pytest.approx(f["signed_member_on_face_kN_kNm"],abs=1e-12)

@pytest.mark.parametrize("f",REF["existing_anchor_layouts"],ids=lambda f:str(f["explicit_test_count"])+"-"+str(f["explicit_test_edge_mm"]))
def test_existing_anchor_centres(f):
    edge=f["explicit_test_edge_mm"]
    actual=bolt_coordinates((f["B_mm"]-2*edge)/1000,(f["L_mm"]-2*edge)/1000,f["explicit_test_count"])
    for point,expected in zip(actual,f["actual_existing_solver_anchor_centres_mm"]):
        assert [x*1000 for x in point]==pytest.approx(expected,abs=1e-12)

@pytest.mark.parametrize("f",REF["existing_plate_basis_fixtures"],ids=lambda f:f["orientation"]+"-"+str(f["rotation_deg"]))
def test_existing_signed_plate_basis(f):
    actual=_map_anchor_forces(REF["rack_support_on_structure_reaction"],f["orientation"],False,f["rotation_deg"])
    assert actual==pytest.approx(f["actual_existing_mapping"],abs=1e-12)
