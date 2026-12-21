"""STR-02A reconciliation: core.spatial_axes vs pinned PyniteFEA 3.3.0 local axes and 5-template parity."""
import math
import numpy as np
import pytest
from Pynite import FEModel3D

from core.frame_solver import build_and_solve
from core.frame_topology import SUPPORT_TYPES, SupportInput
from core.spatial_axes import member_axes
from core.template_converter import support_input_to_workbench_v2
from core.workbench_solver import solve_workbench_v2


@pytest.mark.parametrize(
    "p1,p2,rot",
    [
        ((0.0, 0.0, 0.0), (4.0, 0.0, 0.0), 0.0),
        ((4.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.0),
        ((0.0, 0.0, 0.0), (0.0, 4.0, 0.0), 0.0),
        ((0.0, 4.0, 0.0), (0.0, 0.0, 0.0), 0.0),
        ((0.0, 0.0, 0.0), (0.0, 0.0, 4.0), 0.0),
        ((0.0, 0.0, 4.0), (0.0, 0.0, 0.0), 0.0),
        ((0.0, 0.0, 0.0), (1e-8, 5.0, 0.0), 0.0),
        ((0.0, 0.0, 0.0), (3.0, 4.0, 2.0), 0.0),
        ((0.0, 0.0, 0.0), (3.0, 4.0, 2.0), 30.0),
        ((0.0, 0.0, 0.0), (3.0, 4.0, 2.0), -45.0),
        ((0.0, 0.0, 0.0), (3.0, 4.0, 2.0), 90.0),
        ((0.0, 0.0, 0.0), (0.0, 5.0, 0.0), 45.0),
        ((0.0, 0.0, 0.0), (0.0, 5.0, 0.0), 90.0),
        ((0.0, 0.0, 0.0), (4.0, 0.0, 0.0), 90.0),
        ((1.2, -0.5, 3.4), (-2.1, 2.8, 0.7), 180.0),
    ],
)
def test_str02a_spatial_axes_matches_pynite_3_3_0_T(p1, p2, rot):
    """Right-handed orthonormal spatial_axes.member_axes matches PyniteFEA 3.3.0 Member3D.T()[:3, :3]."""
    fe = FEModel3D()
    fe.add_material("S", 205e6, 79e6, 0.3, 78.5)
    fe.add_section("Sec", 1e-2, 1e-4, 2e-4, 1e-5)
    fe.add_node("A", *p1)
    fe.add_node("B", *p2)
    fe.add_member("M", "A", "B", "S", "Sec", rotation=rot)

    t_py = fe.members["M"].T()[:3, :3]
    t_sa = member_axes(p1, p2, rot)

    np.testing.assert_allclose(t_sa @ t_sa.T, np.eye(3), atol=1e-12)
    assert math.isclose(float(np.linalg.det(t_sa)), 1.0, abs_tol=1e-12)
    np.testing.assert_allclose(t_sa, t_py, atol=1e-12)


@pytest.mark.parametrize("support_type", SUPPORT_TYPES)
def test_str02a_five_template_direct_solve_parity_within_1e7(support_type):
    """Legacy solve_frame and solve_workbench_v2 agree within <= 1e-7 across all 5 templates."""
    inp = SupportInput(
        support_type,
        2.5,
        1.8,
        "UC 152x152x30",
        "UB 203x133x25",
        35.0,
        10.5,
        8.0,
        45.0,
        4.0,
        use_knee_brace=(support_type != "Cantilever"),
    )
    design = {"code_basis": "BS5950_BS8110_LEGACY", "grade": "S275", "weld_leg_mm": 8}

    legacy_res = build_and_solve(inp)
    pm = support_input_to_workbench_v2(inp, design)
    wb_res = solve_workbench_v2(pm)

    assert abs(wb_res["max_defl_mm"] - legacy_res["max_defl_mm"]) <= 1e-7
    assert wb_res["elastic_stability"]["status"] == legacy_res["elastic_stability"]["status"]
    if wb_res["elastic_stability"]["alpha_cr"] is not None:
        assert abs(wb_res["elastic_stability"]["alpha_cr"] - legacy_res["elastic_stability"]["alpha_cr"]) <= 1e-7

    for m_id, m_legacy in legacy_res["members"].items():
        m_wb = wb_res["members"][m_id]
        for key in ("Mx_knm", "My_knm", "Vy_kn", "Vz_kn", "F_comp_kn", "F_tens_kn", "T_knm"):
            assert abs(m_wb[key] - m_legacy[key]) <= 1e-7

    for sup_id, r_legacy in legacy_res["reactions"].items():
        r_wb = wb_res["reactions"][sup_id]
        for env_key in ("ULS", "SLS"):
            for comp, val in r_legacy[env_key].items():
                assert abs(r_wb[env_key][comp] - val) <= 1e-7
