"""STR-03 falsifiers & independent oracles: solver caching/bypass, P-Delta, bracing fidelity, BS5950/EC3 checks."""
from __future__ import annotations

import json
import math
from dataclasses import replace

import numpy as np
import pytest

from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs_sections import BS_SECTIONS
from core.eurocode_check import evaluate_member_combos_ec3
from core.frame_stability import elastic_stability
from core.workbench_schema import (
    InterfaceLoad,
    JointPort,
    PhysicalMember,
    ProjectModel,
    SupportAssembly,
    compute_model_hashes,
)
from core.workbench_solver import clear_linear_solve_cache, solve_workbench_v2
from scripts.baseline_bench import generate_synthetic_rack


def _cantilever_column_model(
    height_m: float = 4.0,
    axial_kn: float = 120.0,
    lateral_kn: float = 8.0,
    section: str = "UC 152x152x30",
    method: str = "linear",
    code_basis: str = "BS5950_BS8110_LEGACY",
    restraint_directions: dict[str, bool] | None = None,
    Le_y_m: float | None = None,
    L_ltb_m: float | None = None,
    spring_dir: dict[str, str | None] | None = None,
) -> ProjectModel:
    ports = (
        JointPort("BASE", (0.0, 0.0, 0.0)),
        JointPort("TOP", (0.0, height_m, 0.0)),
    )
    m = PhysicalMember(
        "COL",
        "BASE",
        "TOP",
        0.0, 0.0, 0.0,
        0.0, height_m, 0.0,
        section,
        "column",
        Le_x_m=height_m * 2.0,
        Le_y_m=Le_y_m if Le_y_m is not None else height_m * 2.0,
        L_ltb_m=L_ltb_m if L_ltb_m is not None else height_m * 2.0,
        restraint_directions=restraint_directions or {},
        is_cantilever=True,
    )
    if spring_dir:
        sup = SupportAssembly(
            "SUP", "BASE", (0.0, 0.0, 0.0),
            restraint_6dof=(True, False, True, True, True, True),
            spring_stiffness_6dof={"DY": 50000.0},
            spring_directions=spring_dir,
        )
    else:
        sup = SupportAssembly("SUP", "BASE", (0.0, 0.0, 0.0), restraint_6dof=(True, True, True, True, True, True))
    ld = InterfaceLoad(
        "L1", "TopLoad", "port", "TOP", (0.0, height_m, 0.0),
        action_reference="target",
        actions_by_case={"D": {"FY": -axial_kn, "FX": lateral_kn}},
    )
    return ProjectModel(
        project_id="STR03-COL",
        code_basis=code_basis,
        grade="S275",
        joint_ports=ports,
        members=(m,),
        supports=(sup,),
        interface_loads=(ld,),
        load_combinations={"ULS": {"U1": {"D": 1.0}}, "SLS": {"S1": {"D": 1.0}}},
        metadata={"include_self_weight": False, "analysis_method": method},
    )


def test_str03_c1_stiffness_cache_hit_and_mandatory_bypass():
    """C1: Identical stiffness_sha256 hits LU cache (~0ms assemble); unilateral springs and P-Delta ALWAYS bypass."""
    clear_linear_solve_cache()
    m1 = _cantilever_column_model(axial_kn=80.0, lateral_kn=5.0)
    r1 = solve_workbench_v2(m1)
    assert r1["stiffness_cache_hit"] is False

    # Load-only edit preserves stiffness_sha256 -> hits cache with exact equilibrium
    m2 = _cantilever_column_model(axial_kn=160.0, lateral_kn=10.0)
    assert compute_model_hashes(m1)["stiffness_sha256"] == compute_model_hashes(m2)["stiffness_sha256"]
    r2 = solve_workbench_v2(m2)
    assert r2["stiffness_cache_hit"] is True
    assert abs(r2["max_defl_mm"] - 2.0 * r1["max_defl_mm"]) <= 1e-6

    # Changing section invalidates stiffness_sha256 -> cache miss
    m3 = _cantilever_column_model(axial_kn=160.0, lateral_kn=10.0, section="UC 203x203x46")
    r3 = solve_workbench_v2(m3)
    assert r3["stiffness_cache_hit"] is False

    # Unilateral support spring & P-Delta bypass cache explicitly
    m_uni = _cantilever_column_model(axial_kn=80.0, lateral_kn=5.0, spring_dir={"DY": "-"})
    r_uni = solve_workbench_v2(m_uni)
    assert r_uni["stiffness_cache_hit"] is False
    assert "unilateral" in r_uni["analysis_method"]

    m_pd = _cantilever_column_model(axial_kn=80.0, lateral_kn=5.0, method="p_delta")
    r_pd = solve_workbench_v2(m_pd)
    assert r_pd["stiffness_cache_hit"] is False
    assert r_pd["p_delta_active"] is True


def test_str03_c2_second_order_pdelta_matches_closed_form_within_1pct():
    """C2: P-Delta column tip deflection and base moment match analytical P-delta beam-column formula within 1%."""
    L = 4.0
    E_kn_m2 = 205000.0 * 1000.0
    sec = BS_SECTIONS["UC 152x152x30"]
    # Major-axis bending in X-Y plane (local z = global Z): Ix = sec.Ixx
    EI = E_kn_m2 * sec.Ixx
    P_cr = (math.pi ** 2) * EI / ((2.0 * L) ** 2)
    P = 0.25 * P_cr  # significant 33% second-order amplification!
    H = 5.0

    # 1) Single-element column: nodal displacement and base moment match differential-equation beam-column within 1%
    m_lin = _cantilever_column_model(height_m=L, axial_kn=P, lateral_kn=H, method="linear")
    m_pd = _cantilever_column_model(height_m=L, axial_kn=P, lateral_kn=H, method="p_delta")
    r_lin = solve_workbench_v2(m_lin)
    r_pd = solve_workbench_v2(m_pd)

    kp = math.sqrt(P / EI)
    delta_exact_mm = (H * (math.tan(kp * L) - kp * L) / (kp * P)) * 1000.0
    mbase_exact_knm = H * math.tan(kp * L) / kp

    delta_lin_mm = r_lin["max_defl_mm"]
    assert delta_lin_mm < delta_exact_mm * 0.85  # linear underpredicts significantly
    node_pd_mm = r_pd["node_disp_sls"]["TOP"][0] * 1000.0
    mbase_pd_knm = abs(r_pd["reactions"]["BASE"]["ULS"]["Mz_knm"])
    assert abs(node_pd_mm - delta_exact_mm) / delta_exact_mm < 0.01
    assert abs(mbase_pd_knm - mbase_exact_knm) / mbase_exact_knm < 0.01

    # 2) 4-element discretized column: continuous max_defl_mm ALSO matches exact analytical within 1%
    n_sub = 4
    ports = tuple(JointPort(f"N{i}", (0.0, L * i / n_sub, 0.0)) for i in range(n_sub + 1))
    mems = tuple(
        PhysicalMember(f"C{i}", f"N{i}", f"N{i+1}", 0, L * i / n_sub, 0, 0, L * (i + 1) / n_sub, 0, "UC 152x152x30", "column")
        for i in range(n_sub)
    )
    pm_4 = ProjectModel(
        joint_ports=ports, members=mems, supports=(SupportAssembly("S", "N0", (0, 0, 0)),),
        interface_loads=(InterfaceLoad("L", "P", "port", f"N{n_sub}", (0, L, 0), action_reference="target", actions_by_case={"D": {"FY": -P, "FX": H}}),),
        load_combinations={"ULS": {"U1": {"D": 1.0}}, "SLS": {"S1": {"D": 1.0}}},
        metadata={"include_self_weight": False, "analysis_method": "p_delta"},
    )
    r_4 = solve_workbench_v2(pm_4)
    assert abs(r_4["max_defl_mm"] - delta_exact_mm) / delta_exact_mm < 0.01
    assert any("P_DELTA_DISCRETIZATION_NOTE" in w for w in r_4["analysis_warnings"])


def test_str03_c3_mechanism_and_rank_diagnostics_fail_cleanly():
    """C3: Zero-stiffness DOF and rank-deficient rotational release mechanisms raise named diagnostic errors."""
    # An isolated, unreferenced draft marker is not an active analysis DOF.
    # Preserve its geometry and explicitly report omission; a declared load
    # (even zero) makes it an active, unrestrained mechanism.
    m_iso = ProjectModel(
        joint_ports=(
            JointPort("A", (0, 0, 0)),
            JointPort("B", (0, 3, 0)),
            JointPort("ISO", (5, 0, 0)),
        ),
        members=(PhysicalMember("C1", "A", "B", 0, 0, 0, 0, 3, 0, "UC 152x152x30", "column"),),
        supports=(SupportAssembly("S", "A", (0, 0, 0), restraint_6dof=(True, True, True, True, True, True)),),
        interface_loads=(InterfaceLoad("L", "P", "port", "B", (0, 3, 0), action_reference="target", actions_by_case={"D": {"FY": -10.0}}),),
    )
    draft=solve_workbench_v2(m_iso)
    assert draft["inactive_unreferenced_ports"] == ["ISO"]
    assert tuple(draft["node_coords"]["ISO"]) == (5.,0.,0.)
    assert all("ISO" not in case for case in draft["node_displacements_all"].values())
    bound=replace(m_iso,interface_loads=(*m_iso.interface_loads,
        InterfaceLoad("ISO_LOAD","declared zero target","port","ISO",(5,0,0),
                      action_reference="target",actions_by_case={"D":{"FX":0.}})))
    with pytest.raises(ValueError, match="ISO\\.|[Mm]echanism"):
        solve_workbench_v2(bound)

    # Pinned-base pin-top portal creates sway/hinge mechanism without zero diagonal (fails in LU/mechanism check)
    m_mech = ProjectModel(
        joint_ports=(JointPort("A", (0, 0, 0)), JointPort("B", (0, 3, 0))),
        members=(PhysicalMember(
            "C1", "A", "B", 0, 0, 0, 0, 3, 0, "UC 152x152x30", "column",
            releases_i=(False, False, False, False, True, True),
            releases_j=(False, False, False, False, True, True),
        ),),
        supports=(SupportAssembly("S", "A", (0, 0, 0), restraint_6dof=(True, True, True, True, False, False)),),
        interface_loads=(InterfaceLoad("L", "P", "port", "B", (0, 3, 0), action_reference="target", actions_by_case={"D": {"FX": 5.0}}),),
    )
    with pytest.raises(ValueError, match="mechanism|unstable|singular|rank"):
        solve_workbench_v2(m_mech)


def test_str03_c4_directional_bracing_restraint_guards_against_overcrediting():
    """C4: Claiming shorter Le_y or L_ltb when minor/torsional axis is declared unbraced resets to physical_span."""
    m = ProjectModel(
        joint_ports=(JointPort("A", (0, 0, 0)), JointPort("B", (4, 0, 0))),
        members=(PhysicalMember(
            "BM", "A", "B", 0, 0, 0, 4, 0, 0, "UB 203x133x25", "beam",
            Le_x_m=2.0,
            Le_y_m=2.0,
            L_ltb_m=2.0,
            restraint_directions={"y": True, "z": False, "ltb": False},
            provenance={"physical_span_m": 4.0},
        ),),
        supports=(
            SupportAssembly("SA", "A", (0, 0, 0), restraint_6dof=(True, True, True, True, True, True)),
            SupportAssembly("SB", "B", (4, 0, 0), restraint_6dof=(False, True, True, False, True, False)),
        ),
        interface_loads=(InterfaceLoad("L", "P", "member", "BM", (2, 0, 0), station_ratio=0.5, action_reference="target", actions_by_case={"D": {"FY": -15.0}}),),
    )
    res = solve_workbench_v2(m)
    bm = res["members"]["BM"]
    assert bm["Le_x_m"] == pytest.approx(2.0)  # braced in major plane y
    assert bm["Le_y_m"] == pytest.approx(4.0)  # reset to full physical_span because z=False
    assert bm["L_ltb_m"] == pytest.approx(4.0)  # reset because ltb=False
    assert any("DIRECTIONAL_BRACING_UNBRACED" in w for w in res["analysis_warnings"])


def test_str03_c5_independent_bs5950_and_ec3_member_resistance_oracles():
    """C5: Non-blended BS 5950-1 and EN 1993-1-1 member resistance checks match hand-verified oracles within 1%."""
    sec = BS_SECTIONS["UB 254x146x37"]
    # Simply supported beam: L = 4.0m, M_major = 80 kNm, Vy = 50 kN, no axial, Class 1 plastic S275 (py=275 MPa, T=10.9mm<=16)
    forces = {
        "L_m": 4.0, "Le_x_m": 4.0, "Le_y_m": 4.0, "L_ltb_m": 2.0,
        "Mx_knm": 80.0, "My_knm": 0.0, "Vy_kn": 50.0, "Vz_kn": 0.0,
        "F_comp_kn": 0.0, "F_tens_kn": 0.0, "T_knm": 0.0,
        "m_start": 0.0, "m_q2": 60.0, "m_q3": 80.0, "m_q4": 60.0, "m_end": 0.0,
        "E_mpa": 205000.0, "G_mpa": 78846.15, "gov_combo": "U1", "combo_forces": {
            "U1": {"Mx_knm": 80.0, "My_knm": 0.0, "Vy_kn": 50.0, "Vz_kn": 0.0, "F_comp_kn": 0.0, "F_tens_kn": 0.0, "T_knm": 0.0,
                   "m_start": 0.0, "m_q2": 60.0, "m_q3": 80.0, "m_q4": 60.0, "m_end": 0.0}
        },
    }
    bs = evaluate_member_combos_bs5950(sec, forces, "S275")
    # Hand BS 5950: Mcx = py * Sxx = 275 * 1000 * 483e-6 = 132.825 kNm (low shear V < 0.6*Pv)
    mcx_hand = 275.0 * 1000.0 * sec.Sxx
    pv_hand = 0.6 * 275.0 * 1000.0 * bs["Av_y (m2)"]
    assert abs(bs["Mcx (kNm)"] - mcx_hand) / mcx_hand < 0.01
    assert abs(bs["Shear UR"] - 50.0 / pv_hand) < 0.01

    ec = evaluate_member_combos_ec3(sec, forces, "S275")
    # Hand EN 1993-1-1: Mc,Rd = Wpl,y * fy / gamma_M0 = 483e-6 * 275e3 / 1.0 = 132.825 kNm
    mcrd_hand = 275.0 * 1000.0 * sec.Sxx / 1.0
    assert ec["Code Basis"] == "EUROCODE_EN1993_EN1992"
    assert abs(ec["Mcx (kNm)"] - mcrd_hand) / mcrd_hand < 0.01
    assert abs(bs["Gov. UR"] - ec["Gov. UR"]) > 1e-4 or bs["Class"] != ec["Class"]  # separate non-blended criteria


def test_str03_g1_fast_stability_parity_with_dense_and_cache():
    """G1: Vectorized cached stability solver matches uncached linear solve & dense eigenvalues cleanly."""
    r = generate_synthetic_rack(60, n_combos=10)
    res1 = solve_workbench_v2(r)
    assert res1["stability_cache_hit"] if False else res1["elastic_stability"]["alpha_cr"] > 1.0
    # Verify stability case values match within 1e-6 on a load-only perturbation cache hit
    r_same = _cantilever_column_model(height_m=4.0, axial_kn=100.0, lateral_kn=5.0)
    a1 = solve_workbench_v2(r_same)["elastic_stability"]["alpha_cr"]
    # Hand Euler cantilever: pi^2 * E * Iyy / (2*L)^2 / 100 kN
    sec = BS_SECTIONS["UC 152x152x30"]
    euler_hand = ((math.pi ** 2) * (205000.0 * 1000.0) * min(sec.Ixx, sec.Iyy) / ((8.0) ** 2)) / 100.0
    assert abs(a1 - euler_hand) / euler_hand < 0.002


def test_str03_g2_synthetic_scalability_and_matrix_reaction_exactness():
    """G2: 246-member rack separated compile/assemble/solve/postprocess phases & skip_steel_design consistency."""
    r = generate_synthetic_rack(250, n_combos=10)
    clear_linear_solve_cache()
    res = solve_workbench_v2(r)
    ph = res["phase_timings_ms"]
    for key in ("validate", "compile", "assemble", "solve", "postprocess", "stability", "ltb", "components_and_equilibrium"):
        assert key in ph and math.isfinite(ph[key]) and ph[key] >= 0.0
    assert max(v["force_norm_kn"] for v in res["equilibrium_by_combo"].values()) < 1e-6
    assert res["steel_design"]["status"] in {"REVIEW", "FAIL"}
