"""Same signed force contract, PyNite 3.3 reference and conservative fallbacks."""
from itertools import product
from unittest.mock import patch

import numpy as np
import pytest
from Pynite import FEModel3D

from core.signed_actions import fast_member_local_end_forces, recover_member_local_end_forces


def loaded_frame(*, split=False, release=False, p_delta=False):
    m = FEModel3D()
    m.add_material("Steel", 205e6, 79e6, .30, 77.)
    m.add_section("Beam", .009, 5e-5, 13e-5, 6e-7)
    m.add_node("base", 0., 0., 0.)
    m.add_node("top", 1.3, 4.0, -.8)
    if split:
        m.add_node("middle", .65, 2.0, -.4)
    m.add_node("other", 3.7, 0., 2.2)
    m.def_support("base", *([True] * 6))
    m.def_support("other", *([True] * 6))
    m.add_member("inclined", "base", "top", "Steel", "Beam", rotation=31)
    m.add_member("return", "other", "top", "Steel", "Beam", rotation=-19)
    if release:
        m.def_releases("inclined", Rzi=True, Ryj=True)
    # Mixed local/global signed loads, partial distributed load, exact
    # point jumps, multiple directions and an overlapping zero coefficient.
    m.add_member_pt_load("inclined", "FZ", -7., 1.0, "G")
    m.add_member_pt_load("inclined", "Fy", 2., 1.0, "Q")
    m.add_member_pt_load("inclined", "MX", 1.8, 2.0, "G")
    m.add_member_pt_load("return", "My", -1.2, 1.5, "Q")
    m.add_member_dist_load("inclined", "FY", -0.3, -1.2, 0.2, 3.1, "G")
    m.add_member_dist_load("return", "Fz", 0.6, -1.5, 0.0, 3.0, "Q")
    m.add_node_load("top", "FY", -2., "G")
    m.add_node_load("top", "FX", 1.3, "Q")
    m.add_load_combo("__STEEL_END_FORCE_UNIT__G", {"G":-.25,"Q":1.5})
    m.add_load_combo("U2", {"Q":-1.15,"G":1.35})
    m.add_load_combo("S1", {"G":1.0,"Q":0.0})
    m.add_load_combo("S2", {"Q":0.75})
    if p_delta:
        m.analyze_PDelta(log=False, check_stability=False)
    else:
        m.analyze_linear(log=False, check_stability=True, check_statics=False)
    return m


@pytest.mark.parametrize("split,release", list(product((False, True), repeat=2)))
def test_batch_end_forces_match_pinned_library_for_real_actions(split, release):
    m = loaded_frame(split=split, release=release)
    combos = tuple(m.load_combos)
    if split:
        assert len(m.members["inclined"].sub_members) >= 2
    oracle = {n: {k:fast_member_local_end_forces(member,n,{}) for k,member in m.members.items()} for n in combos}
    before = {n: id(c) for n,c in m.load_combos.items()}
    actual = recover_member_local_end_forces(m, m.members, combos, allow_batch=True)
    assert before == {n: id(c) for n,c in m.load_combos.items()}
    assert m.solution == "Linear"
    assert tuple(actual) == combos
    for c in combos:
        assert tuple(actual[c]) == tuple(m.members)
        for k, a in actual[c].items():
            assert len(a) == 12
            np.testing.assert_allclose(a, oracle[c][k], rtol=2e-10, atol=2e-9)
    if release and not split:
        assert all(actual[c]["inclined"][5] == 0 and actual[c]["inclined"][10] == 0 for c in combos)


def test_explicit_bypass_and_pdelta_do_not_query_unit_loads():
    for use_second_order in (False,True):
        m = loaded_frame(p_delta=use_second_order)
        combos = tuple(m.load_combos)
        old = {c: {k: fast_member_local_end_forces(v,c,{}) for k,v in m.members.items()} for c in combos}
        with patch("Pynite.LoadCombo.LoadCombo", side_effect=AssertionError("batch path should not run")):
            assert recover_member_local_end_forces(m,m.members,combos,allow_batch=use_second_order) == old
        assert m.solution == ("P-Delta" if use_second_order else "Linear")


def test_inactive_submember_keeps_original_scalar_behavior():
    m = loaded_frame()
    name = "inclined"
    combo = "U2"
    sub = next(iter(m.members[name].sub_members.values()))
    sub.active[combo] = False
    old = {c:fast_member_local_end_forces(m.members[name],c,{}) for c in m.load_combos}
    new = recover_member_local_end_forces(m,[name],tuple(m.load_combos),allow_batch=True)
    assert {c:r[name] for c,r in new.items()} == old
