"""Analytical falsifiers; browser replay separately exercises the actual UI."""
import numpy as np
import pytest
from scipy.sparse import block_diag, csr_matrix, diags

from core import frame_stability as fs
from core.frame_solver import SupportInput
from core.template_converter import support_input_to_workbench_v2, solve_workbench_v2


def blocks(n, *blocks):
    tail = diags(np.ones(n - sum(len(b) for b in blocks)))
    k = block_diag([*(csr_matrix(b) for b in blocks), tail], format="csr")
    order = np.random.default_rng(44).permutation(n)
    return k[order, :][:, order]


# Pin the reviewer-reported challenge literally. If the positivity margin is
# deliberately changed later, reassess this test instead of moving it silently.
WEAK_SHIFT = [[1., 1. - 3.2e-10], [1. - 3.2e-10, 1.]]
NEG_PAIR = [[1., 1.5], [1.5, 1.]]
# Every 2x2 principal submatrix is positive; eigenvalues are -0.5, 1.75, 1.75.
NEG_MULTI = [[1., -.75, -.75], [-.75, 1., -.75], [-.75, -.75, 1.]]


@pytest.mark.parametrize("n", [301, 4098])
@pytest.mark.parametrize("bad", [NEG_PAIR, NEG_MULTI])
def test_shift_singular_does_not_mask_independent_negative_mode(n, bad):
    k = blocks(n, WEAK_SHIFT, bad)
    with pytest.raises(fs._StiffnessGateError, match="confirmed") as err:
        fs._largest_factor(k, k * 0.1)
    assert err.value.status == "FAIL"


def test_shift_singular_without_negative_stays_unverified():
    with pytest.raises(fs._StiffnessGateError, match="not verified") as err:
        fs._verify_stiffness(blocks(301, WEAK_SHIFT))
    assert err.value.status == "ERROR"


def test_zero_diagonal_strong_coupling_vs_isolated_zero():
    for coupling, want in [(1., "FAIL"), (0., "ERROR")]:
        with pytest.raises(fs._StiffnessGateError) as err:
            fs._checked_scale(csr_matrix([[0., coupling], [coupling, 1.]]))
        assert err.value.status == want


def test_reported_ritz_value_never_decides_stiffness(monkeypatch):
    # Falsely reports -1e3 for a positive coordinate direction.
    monkeypatch.setattr(fs, "eigsh", lambda *a, **kw: ([-1000.], np.eye(301, 1)))
    with pytest.raises(fs._StiffnessGateError) as err:
        fs._verify_stiffness(blocks(301, WEAK_SHIFT))
    assert err.value.status == "ERROR"


def test_negative_search_has_hard_budget(monkeypatch):
    calls = []
    def excessive(opt, **kw):
        assert kw["which"] == "SA"
        for i in range(1000):
            calls.append(i)
            opt.matvec(np.ones(301))
    monkeypatch.setattr(fs, "eigsh", excessive)
    with pytest.raises(fs._StiffnessGateError) as err:
        fs._verify_stiffness(blocks(301, WEAK_SHIFT))
    assert (err.value.status, len(calls)) == ("ERROR", 161)


def test_no_failure_search_in_proven_positive_path(monkeypatch):
    def forbidden(*a):
        pytest.fail("an SPD certificate must skip the fallback")
    monkeypatch.setattr(fs, "_negative_sparse_witness", forbidden)
    k = blocks(301, [[1., .5], [.5, 1.]])
    assert fs._largest_factor(k, k * .1) == pytest.approx(10.)


@pytest.mark.parametrize("fail_calls, modal, factor", [
    ((), "COMPLETE", True),
    ((1,), "INCOMPLETE", True),
    (tuple(range(1, 50)), "NOT_VERIFIED", False),
])
def test_real_goalpost_keeps_verified_stiffness_separate_from_modal_errors(monkeypatch, fail_calls, modal, factor):
    original = fs._solve_from_template
    calls = 0
    def modal_solve(*args):
        nonlocal calls
        calls += 1
        if calls in fail_calls:
            raise ValueError("forced modal nonconvergence")
        return original(*args)
    monkeypatch.setattr(fs, "_solve_from_template", modal_solve)
    inp = SupportInput("Goalpost", 2.5, 3.0, "UC 152x152x30", "UB 203x133x25", 7, .5, .4)
    r = solve_workbench_v2(support_input_to_workbench_v2(inp))
    st = r["elastic_stability"]
    assert st["stiffness_status"] == "VERIFIED_POSITIVE" and st["modal_status"] == modal
    assert (st["alpha_cr"] is not None) is factor
    assert st["coverage_complete"] == (modal == "COMPLETE")
    assert all(x["status"] == "PASS" for x in r["equilibrium_by_combo"].values())
    if fail_calls:
        assert any(x["modal_status"] == "NOT_VERIFIED" and x["alpha_cr"] is None
                   for x in st["cases"].values())
