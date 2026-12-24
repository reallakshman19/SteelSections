"""Differential safeguards for scoped linear member-result acceleration (STR-09)."""
from contextlib import nullcontext
import json
import math

import pytest
from Pynite import FEModel3D

from core.signed_actions import (
    fast_member_combo_actions,
    fast_member_diagrams,
    linear_member_recovery,
    physical_axial_segments,
)

_OVERRIDE_NAMES = {"L", "T", "_ke_unc", "ke", "d", "_fer_unc"}


def physical_fixture(*, split=False, released=False, pdelta=False, rotation=0.0):
    fe = FEModel3D()
    fe.add_node("A", 0, 0, 0)
    fe.add_node("B", 4, 0, 0)
    if split:
        fe.add_node("S", 2, 0, 0)
    fe.add_material("steel", 205e6, 78e6, 0.3, 77.0)
    fe.add_section("asymmetric_i", 0.015, 6.2e-5, 2.05e-4, 2.7e-6)
    fe.add_member("beam", "A", "B", "steel", "asymmetric_i", rotation=rotation)
    fe.def_support("A", True, True, True, True, True, True)
    if released:
        fe.def_support("B", False, False, False, False, True, True)
        fe.def_releases("beam", Ryj=True, Rzj=True)
    fe.add_member_pt_load("beam", "Fx", -19.0, 1.0, case="D")
    fe.add_member_pt_load("beam", "Fy", -14.2, 2.0, case="T")
    fe.add_member_pt_load("beam", "Fz", 6.3, 3.0, case="X")
    fe.add_member_pt_load("beam", "MX", 3.0, 3.2, case="X")
    fe.add_member_dist_load("beam", "FY", -3.0, -5.0, 0.6, 2.6, case="D")
    fe.add_member_dist_load("beam", "Fz", 0.3, 1.8, 0.2, 3.3, case="X")
    fe.add_node_load("B", "FX", -27.0, case="D")
    fe.add_load_combo("A1", {"D": 1.2, "T": 1.4, "X": 1.1})
    fe.add_load_combo("B2", {"D": 1.05, "T": -0.6, "X": 0.7})
    fe.add_load_combo("C3", {"D": 0.8, "T": 0.1, "X": -1.4})
    if pdelta:
        fe.analyze_PDelta(log=False, check_stability=True, sparse=True)
    else:
        fe.analyze_linear(log=False, check_stability=True, sparse=True)
    m = fe.members["beam"]
    assert len(m.sub_members) == (2 if split else 1)
    return m


def collect(member, rotation, enabled, should_override):
    for sub in member.sub_members.values():
        sub._solved_combo = None
    member._solved_combo = None
    bucket = []
    native = next(iter(member.sub_members.values()))
    assert _OVERRIDE_NAMES.isdisjoint(vars(native))
    with linear_member_recovery(member) if enabled else nullcontext():
        assert _OVERRIDE_NAMES.issubset(vars(native)) == should_override
        # Repeat a prior combination after intervening combos and a diagram,
        # not merely cache hits of one identical request.
        for c in ("A1", "B2", "C3", "A1"):
            env, q, station = fast_member_combo_actions(member, c, rotation)
            bulk = physical_axial_segments(member, c)
            bucket.append((c, env, q, station, bulk))
        diagram = fast_member_diagrams(member, "B2", rotation)
    assert _OVERRIDE_NAMES.isdisjoint(vars(native))
    return bucket, diagram


@pytest.mark.parametrize("kwargs,overrides", [
    ({}, True),
    ({"rotation":90.0}, True),
    ({"rotation":90.0, "released":True}, True),
    ({"split":True, "rotation":90.0}, False),
    ({"pdelta":True, "rotation":90.0}, False),
])
def test_exact_cut_force_axial_and_diagram_parity(kwargs, overrides):
    m = physical_fixture(**kwargs)
    base = collect(m, bool(kwargs.get("rotation")), False, False)
    fast = collect(m, bool(kwargs.get("rotation")), True, overrides)
    assert json.dumps(fast, allow_nan=False) == json.dumps(base, allow_nan=False)
    rows, diagram = fast
    assert len(diagram["x_m"]) == 11
    a1 = rows[0]
    assert a1[1]["F_comp_kn"] > 0 and a1[1]["T_knm"] > 0
    assert len(a1[3]) == 5
    # Split and unsplit cases expose both one-sided values at an axial load.
    interval = a1[4]
    assert any(math.isclose(left[1], right[0], abs_tol=1e-12)
               and abs(left[3] - right[2]) > 10
               for left, right in zip(interval, interval[1:]))
    assert rows[0] == rows[-1]


def test_inactive_and_pushover_dispatch_are_not_overridden():
    m = physical_fixture()
    sub = next(iter(m.sub_members.values()))
    sub.active["A1"] = False
    with linear_member_recovery(m):
        assert _OVERRIDE_NAMES.isdisjoint(vars(sub))
    sub.active["A1"] = True
    m.model.solution = "Pushover"
    with linear_member_recovery(m):
        assert _OVERRIDE_NAMES.isdisjoint(vars(sub))


def test_lexical_cleanup_on_error_and_no_double_override():
    m = physical_fixture()
    sub = next(iter(m.sub_members.values()))
    with pytest.raises(RuntimeError, match="raised inside evidence control"):
        with linear_member_recovery(m):
            outer = tuple(getattr(sub,name) for name in sorted(_OVERRIDE_NAMES))
            with linear_member_recovery(m):
                assert tuple(getattr(sub,name) for name in sorted(_OVERRIDE_NAMES)) == outer
            raise RuntimeError("raised inside evidence control")
    assert _OVERRIDE_NAMES.isdisjoint(vars(sub))



@pytest.mark.parametrize("split,rotation", [(False,0.),(True,90.)])
def test_h1_native_boundary_actions_are_concurrent_and_one_sided(split,rotation):
    from core.signed_actions import h1_concurrent_sample_actions
    m=physical_fixture(split=split,rotation=rotation)
    _,_,quarter=fast_member_combo_actions(m,"A1",bool(rotation))
    rows=h1_concurrent_sample_actions(m,"A1",bool(rotation),quarter)
    assert [r["x_m"] for r in rows if r["sample_side"]=="native_quarter"] == [0,1,2,3,4]
    # Physical 19 kN axial point load at 1 m factored 1.2; separate
    # 14.2 kN transverse point load at 2 m factored 1.4; split at 2 m.
    for x,key,jump in [(1.,"N_compression_kn",19*1.2),(2.,"Fy_kn",14.2*1.4)]:
        pair={r["sample_side"]:r["local"] for r in rows if math.isclose(r["x_m"],x,abs_tol=1e-10)}
        assert math.isclose(abs(pair["left"][key]-pair["right"][key]),jump,abs_tol=1e-7)
    # Distributed interval endpoints, non-quarter torsion load: both sides.
    for x in (.2,.6,2.6,3.2,3.3):
        sides={r["sample_side"] for r in rows if math.isclose(r["x_m"],x,abs_tol=1e-10)}
        assert {"left","right"} <= sides
