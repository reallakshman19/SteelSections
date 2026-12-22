"""Streamed workbench export preserves the original full engineering envelope."""
import hashlib
import json
from pathlib import Path
import pytest

from core.solve_api import solve_json, write_workbench_result


def test_verified_blocks_reassemble_to_complete_original_export(tmp_path):
    fixture=Path(__file__).resolve().parents[1]/"data/examples/T1_2Tier_Rack_BS5950.json"
    model=json.loads(fixture.read_bytes())
    model=model.get("model",model)
    request=json.dumps({"command":"workbench_solve","workbench":model})
    target=tmp_path/"complete.json"
    meta=json.loads(write_workbench_result(request,str(target),4096))
    raw=target.read_bytes()
    assert meta["size"]==len(raw)
    assert meta["sha256"]==hashlib.sha256(raw).hexdigest()
    assert meta["digests"]==[hashlib.sha256(raw[i:i+4096]).hexdigest() for i in range(0,len(raw),4096)]
    exported=json.loads(raw)
    reference=json.loads(solve_json(json.dumps(model)))
    for k in ("schema","input_sha256","hashes","solver"):
        assert exported[k]==reference[k]==meta["summary"][k]
    a,b=exported["result"],reference["result"]
    assert a.keys()==b.keys()
    for k in ("members","member_local_end_actions","diagrams","combination_factors","equilibrium_by_combo","component_design"):
        assert a[k]==b[k], k
    assert a["elastic_stability"]["alpha_cr"]==pytest.approx(b["elastic_stability"]["alpha_cr"],rel=1e-8)
    assert meta["summary"]["result"]["member_count"]==len(a["members"])
    assert sum(meta["summary"]["result"]["component_counts"]["foundations"].values())==len(a["component_design"]["foundations"])
    assert "members" not in meta["summary"]["result"]
    with pytest.raises(ValueError,match="block size"):
        write_workbench_result(request,str(target),0)
