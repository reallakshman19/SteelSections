"""Reference existing PyNiteFEA local directions, no new numerical methods."""
import hashlib
import importlib.metadata
import inspect
import json
from pathlib import Path
import numpy as np
import pytest
from Pynite.FEModel3D import FEModel3D
from Pynite.Member3D import Member3D

ROOT=Path(__file__).resolve().parents[1]
REF=json.loads((ROOT/"tests/fixtures/joint-local-axes-reference.json").read_text())
def actual_axes(i,j,rotation):
    fe=FEModel3D()
    fe.add_node("i",*i);fe.add_node("j",*j)
    fe.add_material("steel",2e8,7.6923e7,.3,77)
    fe.add_section("section",.0032,3.08e-6,2.34e-5,5.96e-8)
    fe.add_member("member","i","j","steel","section",rotation=rotation)
    return fe.members["member"].T()[:3,:3]

def test_pinned_source_and_exact_rack_identity():
    assert importlib.metadata.version("PyniteFEA")==REF["solver_version"]=="3.3.0"
    assert hashlib.sha256(inspect.getsource(Member3D.T).encode()).hexdigest()==REF["Member3D_T_source_sha256"]
    assert hashlib.sha256((ROOT/"data/examples/T1_2Tier_Rack_BS5950.json").read_bytes()).hexdigest()==REF["five_end_fixture_sha256"]

@pytest.mark.parametrize("row",REF["orientation_fixtures"]+REF["actual_connected_ends"],ids=lambda x:(x.get("name") or x.get("member"))+"-"+str(x["rotation_deg"]))
def test_actual_existing_solver_axes_reference(row):
    a=actual_axes(row["i"],row["j"],row["rotation_deg"])
    assert a==pytest.approx(np.array(row["local_to_global_unit_axes"]),abs=1e-12)
    assert a@a.T==pytest.approx(np.eye(3),abs=1e-12)
    assert np.linalg.det(a)==pytest.approx(1,abs=1e-12)
