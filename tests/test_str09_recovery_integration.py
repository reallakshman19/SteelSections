"""The two acceleration paths together preserve complete engineering model outputs."""
from contextlib import nullcontext
import json
import math
from pathlib import Path

import pytest

from core import workbench_solver as workbench
from core.signed_actions import fast_member_local_end_forces
from core.workbench_schema import ProjectModel


def scalar_end_table(model, names, combinations, *, allow_batch):
    cache = {}
    return {c: {name: fast_member_local_end_forces(model.members[name], c, cache) for name in names}
            for c in combinations}


def assert_close_payload(old, new, path=()):
    if isinstance(old, dict):
        assert isinstance(new, dict) and list(new) == list(old), path
        for k in old:
            if not path and k in {"phase_timings_ms", "stiffness_cache_hit"}:
                continue
            assert_close_payload(old[k], new[k], (*path, k))
    elif isinstance(old, (list, tuple)):
        assert isinstance(new, (list, tuple)) and len(old) == len(new), path
        for i, (v, w) in enumerate(zip(old, new)):
            assert_close_payload(v, w, (*path, i))
    elif isinstance(old, bool) or not (isinstance(old, (int, float)) and isinstance(new, (int, float))):
        assert old == new, path
    else:
        assert math.isfinite(old) and math.isfinite(new), path
        assert math.isclose(old, new, rel_tol=5e-8, abs_tol=2e-8), (path,old,new)


@pytest.mark.parametrize("fixture", [
    "T1_2Tier_Rack_BS5950", "T2_Mixed_Sleeper_Corridor_EC3", "T3_Equipment_Combined_Footing_Plate2D_EC3",
])
def test_full_prototype_result_carries_all_original_checks_and_six_vectors(monkeypatch, fixture):
    f = Path(__file__).resolve().parents[1] / "data/examples" / f"{fixture}.json"
    raw = json.loads(f.read_bytes())
    model = ProjectModel.from_dict(raw.get("model", raw))
    workbench.clear_linear_solve_cache()
    with monkeypatch.context() as p:
        p.setattr(workbench, "linear_member_recovery", nullcontext)
        p.setattr(workbench, "recover_member_local_end_forces", scalar_end_table)
        reference = workbench.solve_workbench_v2(model)
    workbench.clear_linear_solve_cache()
    candidate = workbench.solve_workbench_v2(model)
    assert_close_payload(reference, candidate)
    assert all(row["status"] == "PASS" for row in candidate["equilibrium_by_combo"].values())
