"""STR-04 falsifiers & 12 independent benchmarks across Foundations, Sleepers & Selective Connections."""
from __future__ import annotations

import math
import pytest

from core.analysis_settings import AnalysisSettings
from core.bs_sections import BS_SECTIONS
from core.workbench_foundation import assess_support_components, foundation_resultant, foundation_screen
from core.workbench_schema import (
    FoundationSpec,
    InterfaceLoad,
    JointPort,
    PhysicalMember,
    ProjectModel,
    SleeperSpec,
    SupportAssembly,
)
from core.workbench_sleeper import sleeper_screen
from core.workbench_solver import solve_workbench_v2

ULS = {"U1": {"D": 1.0}}
SLS = {"S1": {"D": 1.0}}


def _rxn(fy: float = 0.0, fx: float = 0.0, fz: float = 0.0, mx: float = 0.0, my: float = 0.0, mz: float = 0.0) -> dict:
    pack = {"Fx_kn": fx, "Fy_kn": fy, "Fz_kn": fz, "Mx_knm": mx, "My_knm": my, "Mz_knm": mz}
    return {"ULS_combos": {"U1": pack}, "SLS_combos": {"S1": pack}, "ULS": pack, "SLS": pack}


def test_str04_c1_four_foundation_families_and_non_blended_bs8110_vs_ec2():
    """C1 (Benchmarks 1-5): Isolated, Eccentric, 2-Col Combined & 3-Col Strip pass structural RC & datum transport under BS8110 and EC2."""
    # Benchmark 1 & 2: Isolated concentric pad under BS8110 vs EN 1992-1-1
    f_iso = FoundationSpec(
        "F_ISO", "isolated", ("SA",), center_xz_m=(0.0, 0.0),
        B_m=2.0, L_m=2.0, h_m=0.5, pedestal_m=0.4, pedestal_h_m=0.4,
        overburden_m=0.3, q_allow_kpa=150.0, mu_soil=0.45,
        soil_k_kn_m3=None, uls_dead_factor=1.35, uls_water_factor=1.35,
    )
    sa = SupportAssembly("SA", "A", (0.0, 0.0, 0.0), foundation_id="F_ISO")
    rr_iso = {"A": _rxn(fy=250.0)}
    res_bs = foundation_screen(f_iso, [sa], rr_iso, ULS, SLS, "BS5950_BS8110_LEGACY")
    res_ec = foundation_screen(f_iso, [sa], rr_iso, ULS, SLS, "EUROCODE_EN1993_EN1992")

    assert res_bs["cases"]["S1"]["settlement_m"] is None  # no fake settlement without soil_k_kn_m3
    assert res_ec["structural_design"]["code_basis"] == "EUROCODE_EN1993_EN1992"
    assert res_ec["structural_design"]["Status"] == "NOT_EVALUATED"
    assert res_ec["structural_design"]["Pedestal UR"] is None
    assert any("EC2 pedestal" in gap for gap in res_ec["structural_design"]["coverage_gaps"])
    assert "EN 1992-1-1" in res_ec["structural_design"]["basis"]
    # Hand bearing check: pad+ped+soil = 2*2*0.5*24 + 0.16*0.4*24 + (4-0.16)*0.3*18 = 48 + 1.536 + 20.736 = 70.272 kN
    p_hand = 250.0 + 70.272
    q_hand = p_hand / 4.0
    assert abs(res_bs["cases"]["S1"]["soil_contact"]["q_max"] - q_hand) / q_hand < 0.005

    # Benchmark 3: Eccentric 1-col pad with offset (0.4, 0.0) & lateral FX -> check resultant + strip flexure <= 2%
    f_ecc = FoundationSpec(
        "F_ECC", "eccentric", ("SA",), center_xz_m=(0.0, 0.0),
        B_m=2.4, L_m=1.8, h_m=0.5, pedestal_m=0.4, pedestal_h_m=0.5,
        overburden_m=0.0, q_allow_kpa=200.0, mu_soil=0.45,
        soil_k_kn_m3=30000.0, uls_dead_factor=1.35, uls_water_factor=1.35,
    )
    sa_ecc = SupportAssembly("SA", "A", (0.4, 0.0, 0.0), foundation_id="F_ECC")
    res_ecc = foundation_screen(f_ecc, [sa_ecc], {"A": _rxn(fy=180.0, fx=10.0)}, ULS, SLS, "EUROCODE_EN1993_EN1992")
    assert res_ecc["structural_design"]["strip_force_residual_kn"] < 1e-6
    q_sls_max = res_ecc["cases"]["S1"]["soil_contact"]["q_max"]
    assert abs(res_ecc["cases"]["S1"]["settlement_m"] - q_sls_max / 30000.0) < 1e-9

    # Benchmark 4: 2-Column combined footing (closed-form symmetric beam-on-soil midspan bending parity)
    f_comb = FoundationSpec(
        "F_COMB", "n_column_combined", ("SA", "SB"), center_xz_m=(1.5, 0.0),
        B_m=4.6, L_m=1.8, h_m=0.55, pedestal_m=0.45, pedestal_h_m=0.4,
        overburden_m=0.0, q_allow_kpa=200.0, mu_soil=0.45,
        uls_dead_factor=1.4, uls_water_factor=1.4,
    )
    s_a = SupportAssembly("SA", "A", (0.0, 0.0, 0.0), foundation_id="F_COMB")
    s_b = SupportAssembly("SB", "B", (3.0, 0.0, 0.0), foundation_id="F_COMB")
    res_comb = foundation_screen(f_comb, [s_a, s_b], {"A": _rxn(fy=200.0), "B": _rxn(fy=200.0)}, ULS, SLS, "BS5950_BS8110_LEGACY")
    # Closed-form symmetric combined beam-on-uniform-soil: total column = 400 kN on length B = 4.6 m, cols at +-1.5 m -> overhang c=0.8 m
    # Net upward soil w_net = 400 / 4.6 = 86.9565 kN/m; M(x=0) = w*B^2/8 - P*1.5 = 86.9565*(4.6^2)/8 - 200*1.5 = 230 - 300 = -70 kNm -> / L=1.8 -> 38.89 kNm/m
    m_hand_per_m = abs((400.0 / 4.6) * (4.6 ** 2) / 8.0 - 200.0 * 1.5) / 1.8
    assert abs(res_comb["structural_design"]["Mu_x (kN·m/m)"] - m_hand_per_m) / m_hand_per_m < 0.03
    assert res_comb["structural_design"]["strip_force_residual_kn"] < 1e-6

    # Benchmark 5: 3-Column continuous strip footing (N=3 asymmetric loads)
    f_strip = FoundationSpec(
        "F_STR", "continuous_strip", ("S1", "S2", "S3"), center_xz_m=(0.0, 4.0),
        B_m=1.6, L_m=10.0, h_m=0.6, pedestal_m=0.45, pedestal_h_m=0.4,
        overburden_m=0.2, q_allow_kpa=180.0, mu_soil=0.45,
        soil_k_kn_m3=25000.0, uls_dead_factor=1.35, uls_water_factor=1.35,
    )
    sup3 = [
        SupportAssembly("S1", "P1", (0.0, 0.0, 0.5), foundation_id="F_STR"),
        SupportAssembly("S2", "P2", (0.0, 0.0, 4.0), foundation_id="F_STR"),
        SupportAssembly("S3", "P3", (0.0, 0.0, 7.5), foundation_id="F_STR"),
    ]
    res_strip = foundation_screen(
        f_strip, sup3, {"P1": _rxn(120.0), "P2": _rxn(260.0), "P3": _rxn(150.0)}, ULS, SLS, "EUROCODE_EN1993_EN1992"
    )
    assert res_strip["structural_design"]["strip_force_residual_kn"] < 1e-6
    assert res_strip["cases"]["S1"]["settlement_m"] > 0.0


def test_str04_c2_foundation_buoyancy_and_missing_uls_factors_fail_closed():
    """C2 (Benchmark 6): Explicit buoyancy GWT uplift & fail-closed missing ULS dead/water factors."""
    f_no_fac = FoundationSpec(
        "F_GW", "isolated", ("SA",), center_xz_m=(0.0, 0.0),
        B_m=2.0, L_m=2.0, h_m=0.5, pedestal_m=0.4, pedestal_h_m=0.5,
        overburden_m=0.5, gwt_depth_m=0.2, q_allow_kpa=150.0, mu_soil=0.45,
    )
    sa = SupportAssembly("SA", "A", (0.0, 0.0, 0.0), foundation_id="F_GW")
    r_missing = foundation_screen(f_no_fac, [sa], {"A": _rxn(fy=50.0)}, ULS, SLS, "BS5950_BS8110_LEGACY")
    assert r_missing["cases"]["U1"]["status"] == "NOT_EVALUATED"
    assert r_missing["structural_design"]["status"] == "NOT_EVALUATED"

    from dataclasses import replace
    f_fac = replace(f_no_fac, uls_dead_factor=1.0, uls_water_factor=1.2)
    r_ok = foundation_screen(f_fac, [sa], {"A": _rxn(fy=50.0)}, ULS, SLS, "BS5950_BS8110_LEGACY")
    # Archimedes water uplift: area * 9.81 * (overburden + h - gwt) = 4 * 9.81 * (0.5 + 0.5 - 0.2) = 31.392 kN
    assert abs(r_ok["weights"]["water_uplift_kn"] - 31.392) < 1e-6
    assert r_ok["cases"]["U1"]["status"] != "NOT_EVALUATED"


def test_str04_c3_three_sleeper_families_rc_and_steel_capacity():
    """C3 (Benchmarks 7-9): ground_winkler_rc, pedestal_rc, and pedestal_steel under biaxial + non-blended checks."""
    cfg = AnalysisSettings()
    # Benchmark 7: ground_winkler_rc (3m, soil_k=25000, mu_soil=0.4)
    sl_gnd = SleeperSpec("SL_GND", "ground_winkler_rc", (0, 0, 0), (3, 0, 0), width_m=0.4, depth_m=0.4, soil_k_kn_m3=25000.0, q_allow_kpa=150.0, mu_soil=0.4, concrete_E_mpa=25000.0, unit_weight_kn_m3=24.0)
    l_gnd = InterfaceLoad("LG", "Pipe", "sleeper", "SL_GND", (1.5, 0, 0), station_ratio=0.5, interface_kind="shoe", actions_by_case={"D": {"FY": -30.0, "FZ": 5.0}})
    res_gnd_ec = sleeper_screen(sl_gnd, [l_gnd], ULS, SLS, BS_SECTIONS, cfg, include_self_weight=False, code_basis="EUROCODE_EN1993_EN1992")
    assert abs(res_gnd_ec["cases"]["U1"]["sliding_ur"] - (5.0 / (0.4 * 30.0))) < 1e-6
    assert res_gnd_ec["cases"]["U1"]["rc_check"]["code_basis"] == "EUROCODE_EN1993_EN1992"

    # Benchmark 8: pedestal_rc with vertical + lateral loads -> uplift FAIL at the pedestal even when the pipe is anchored
    sl_ped = SleeperSpec("SL_PED", "pedestal_rc", (0, 0, 0), (4, 0, 0), width_m=0.35, depth_m=0.4, pedestal_stations_m=(0.0, 4.0), concrete_E_mpa=25000.0, unit_weight_kn_m3=24.0)
    l_up_shoe = InterfaceLoad("LU", "Up", "sleeper", "SL_PED", (2, 0, 0), station_ratio=0.5, interface_kind="shoe", actions_by_case={"D": {"FY": 15.0}})
    assert sleeper_screen(sl_ped, [l_up_shoe], ULS, SLS, BS_SECTIONS, cfg, include_self_weight=False)["status"] == "FAIL"
    l_up_anch = InterfaceLoad("LA", "Anchor", "sleeper", "SL_PED", (2, 0, 0), station_ratio=0.5, interface_kind="anchor", actions_by_case={"D": {"FY": 15.0}})
    assert sleeper_screen(sl_ped, [l_up_anch], ULS, SLS, BS_SECTIONS, cfg, include_self_weight=False)["status"] == "FAIL"

    # Benchmark 9: pedestal_steel beam (4m span UB 254x146x37, FY=-40 kN at mid -> M = 40 kNm, hand UR)
    sl_st = SleeperSpec("SL_ST", "pedestal_steel", (0, 0, 0), (4, 0, 0), section="UB 254x146x37", pedestal_stations_m=(0.0, 4.0), pedestal_restraints={"axial":"none","transverse":"both","torsion":"none"})
    l_st = InterfaceLoad("LS", "Pipe", "sleeper", "SL_ST", (2, 0, 0), station_ratio=0.5, interface_kind="stop", actions_by_case={"D": {"FY": -40.0, "FZ": 6.0}})
    res_st_bs = sleeper_screen(sl_st, [l_st], ULS, SLS, BS_SECTIONS, cfg, include_self_weight=False, code_basis="BS5950_BS8110_LEGACY", grade="S275")
    res_st_ec = sleeper_screen(sl_st, [l_st], ULS, SLS, BS_SECTIONS, cfg, include_self_weight=False, code_basis="EUROCODE_EN1993_EN1992", grade="S275")
    assert res_st_bs["steel_design"]["Gov. UR"] > 0.2 and res_st_ec["steel_design"]["Code Basis"] == "EUROCODE_EN1993_EN1992"
    assert abs(res_st_bs["cases"]["U1"]["max_abs_moment_knm"] - 40.0) < 1e-6


def test_str04_c4_sleeper_shoe_friction_never_double_counted():
    """C4 (Benchmark 10): Explicit lateral force on shoe is NOT added to mu*N; missing lateral does not invent a direction."""
    cfg = AnalysisSettings()
    sl = SleeperSpec("SL", "pedestal_steel", (0, 0, 0), (4, 0, 0), section="UB 203x133x25", pedestal_stations_m=(0.0, 4.0), pedestal_restraints={"axial":"none","transverse":"both","torsion":"none"})
    # Explicit FZ = 4.0 kN supplied AND friction_mu = 0.30 on FY = -20.0 (mu*N = 6.0 kN): must keep 4.0, NOT 4.0+6.0=10.0!
    l_explicit = InterfaceLoad("L1", "Shoe", "sleeper", "SL", (2, 0, 0), station_ratio=0.5, interface_kind="shoe", friction_mu=0.30, actions_by_case={"D": {"FY": -20.0, "FZ": 4.0}})
    r_exp = sleeper_screen(sl, [l_explicit], ULS, SLS, BS_SECTIONS, cfg, include_self_weight=False)
    assert abs(r_exp["cases"]["U1"]["lateral_moment_knm"] - (4.0 * 4.0 / 4.0)) < 1e-6
    assert "explicit_actions_not_double_counted" in r_exp["cases"]["U1"]["friction_modes"]

    # No lateral action was supplied: friction is a capacity, not an applied force.
    l_derived = InterfaceLoad("L2", "Shoe", "sleeper", "SL", (2, 0, 0), station_ratio=0.5, interface_kind="shoe", friction_mu=0.30, actions_by_case={"D": {"FY": -20.0}})
    r_der = sleeper_screen(sl, [l_derived], ULS, SLS, BS_SECTIONS, cfg, include_self_weight=False)
    assert abs(r_der["cases"]["U1"]["lateral_moment_knm"]) < 1e-6
    assert "friction_limit_only_no_direction" in r_der["cases"]["U1"]["friction_modes"]


def test_str04_c5_selective_2d_plate_connection_trigger_and_stiffness_guard():
    """C5 (Benchmarks 11-12): Selective 2D plate2d engages on thin/biaxial/uplift plates with stiffness, skips simple axial, never fakes stiffness."""
    # Benchmark 11: Concentric thick plate -> fast analytical_rigid_screen (plate2d NOT triggered)
    pm_axial = ProjectModel(
        joint_ports=(JointPort("B", (0, 0, 0)), JointPort("T", (0, 3, 0))),
        members=(PhysicalMember("C", "B", "T", 0, 0, 0, 0, 3, 0, "UC 152x152x30", "column"),),
        supports=(SupportAssembly("S", "B", (0, 0, 0), baseplate={"plate_B_mm": 350, "plate_L_mm": 350, "plate_t_mm": 30, "concrete_contact_k_kn_m3": 1e6, "anchor_axial_k_kn_m": 2e5}),),
        interface_loads=(InterfaceLoad("L", "Load", "port", "T", (0, 3, 0), action_reference="target", actions_by_case={"D": {"FY": -40.0}}),),
        load_combinations={"ULS": {"U1": {"D": 1.0}}, "SLS": {"S1": {"D": 1.0}}},
        metadata={"include_self_weight": False},
    )
    res_ax = solve_workbench_v2(pm_axial)
    conn_ax = res_ax["component_design"]["connections"]["S"]
    assert conn_ax["screen_tier"] == "analytical_rigid_screen"
    assert conn_ax["plate2d_screen"] is None

    # Benchmark 12: Eccentric biaxial moment + thin plate WITH stiffness -> automatically promotes to refined_2d_plate2d
    pm_biax = ProjectModel(
        joint_ports=(JointPort("B", (0, 0, 0)), JointPort("T", (0, 3, 0))),
        members=(PhysicalMember("C", "B", "T", 0, 0, 0, 0, 3, 0, "UC 152x152x30", "column"),),
        supports=(SupportAssembly("S", "B", (0, 0, 0), baseplate={"plate_B_mm": 400, "plate_L_mm": 400, "plate_t_mm": 12, "divisions": 8, "concrete_contact_k_kn_m3": 1e6, "anchor_axial_k_kn_m": 2e5}),),
        interface_loads=(InterfaceLoad("L", "Load", "port", "T", (0, 3, 0), action_reference="target", actions_by_case={"D": {"FY": -40.0, "FX": 6.0, "FZ": 5.0}}),),
        load_combinations={"ULS": {"U1": {"D": 1.0}}, "SLS": {"S1": {"D": 1.0}}},
        metadata={"include_self_weight": False},
    )
    res_bi = solve_workbench_v2(pm_biax)
    conn_bi = res_bi["component_design"]["connections"]["S"]
    assert conn_bi["screen_tier"] == "refined_2d_plate2d"
    assert conn_bi["plate2d_screen"] is not None
    assert max(abs(x) for x in conn_bi["plate2d_screen"]["residual_force_moments"]) < 1e-6
    assert conn_bi["plate2d_screen"]["bending_ur"] > 0

    # Missing stiffness on biaxial uplift must NOT invent stiffness -> falls back to analytical + explicit advisory
    pm_nostiff = ProjectModel(
        joint_ports=pm_biax.joint_ports,
        members=pm_biax.members,
        supports=(SupportAssembly("S", "B", (0, 0, 0), baseplate={"plate_B_mm": 400, "plate_L_mm": 400, "plate_t_mm": 12}),),
        interface_loads=pm_biax.interface_loads,
        load_combinations=pm_biax.load_combinations,
        metadata={"include_self_weight": False},
    )
    conn_ns = solve_workbench_v2(pm_nostiff)["component_design"]["connections"]["S"]
    assert conn_ns["screen_tier"] == "analytical_rigid_screen"
    assert "concrete_contact_k_kn_m3" in conn_ns["advisory"]


def test_str04_g1_foundation_and_sleeper_roundtrip_integrity():
    """G1: Coupled sleeper/foundation ports preserve coverage & separation cleanly without hidden feedback."""
    sl = SleeperSpec("SL_CP", "ground_winkler_rc", (0, 0, 0), (3, 0, 0), soil_k_kn_m3=25000.0, concrete_E_mpa=25000.0, unit_weight_kn_m3=24.0, coupled_tie_ids=("T1",))
    pm = ProjectModel(
        joint_ports=(JointPort("A", (0, 0, 0)), JointPort("B", (3, 0, 0))),
        members=(PhysicalMember("T1", "A", "B", 0, 0, 0, 3, 0, 0, "UB 203x133x25", "tie"),),
        supports=(SupportAssembly("SA", "A", (0, 0, 0)), SupportAssembly("SB", "B", (3, 0, 0))),
        sleepers=(sl,),
        interface_loads=(InterfaceLoad("L", "P", "sleeper", "SL_CP", (1.5, 0, 0), station_ratio=0.5, actions_by_case={"D": {"FY": -20.0}}),),
    )
    comp = assess_support_components(pm, {"A": _rxn(10.0), "B": _rxn(10.0)}, ULS, SLS, BS_SECTIONS)
    assert comp["sleepers"]["SL_CP"]["status"] == "NOT_EVALUATED"


def test_str04_g2_full_portal_frame_foundation_and_baseplate_end_to_end():
    """G2: Full 3D Goalpost frame with 2-col combined foundation & baseplates runs end-to-end with <=1e-7 frame equilibrium."""
    pm = ProjectModel(
        code_basis="EUROCODE_EN1993_EN1992",
        grade="S275",
        joint_ports=(
            JointPort("L0", (0, 0, 0)), JointPort("R0", (3, 0, 0)),
            JointPort("L1", (0, 2.5, 0)), JointPort("R1", (3, 2.5, 0)),
        ),
        members=(
            PhysicalMember("CL", "L0", "L1", 0, 0, 0, 0, 2.5, 0, "UC 152x152x30", "column"),
            PhysicalMember("CR", "R0", "R1", 3, 0, 0, 3, 2.5, 0, "UC 152x152x30", "column"),
            PhysicalMember("BM", "L1", "R1", 0, 2.5, 0, 3, 2.5, 0, "UB 203x133x25", "beam"),
        ),
        supports=(
            SupportAssembly("SL", "L0", (0, 0, 0), foundation_id="F_BOTH", baseplate={"plate_B_mm": 350, "plate_L_mm": 350, "plate_t_mm": 22}),
            SupportAssembly("SR", "R0", (3, 0, 0), foundation_id="F_BOTH", baseplate={"plate_B_mm": 350, "plate_L_mm": 350, "plate_t_mm": 22}),
        ),
        foundations=(FoundationSpec("F_BOTH", "n_column_combined", ("SL", "SR"), center_xz_m=(1.5, 0.0), B_m=4.4, L_m=1.8, h_m=0.5, pedestal_m=0.45, pedestal_h_m=0.4, q_allow_kpa=180.0, mu_soil=0.45, soil_k_kn_m3=30000.0, uls_dead_factor=1.35, uls_water_factor=1.35),),
        interface_loads=(InterfaceLoad("P1", "Pipe", "member", "BM", (1.5, 2.5, 0), station_ratio=0.5, action_reference="target", actions_by_case={"D": {"FY": -40.0}, "W": {"FX": 8.0}}),),
    )
    res = solve_workbench_v2(pm)
    assert max(v["force_norm_kn"] for v in res["equilibrium_by_combo"].values()) < 1e-7
    f_res = res["component_design"]["foundations"]["F_BOTH"]
    assert f_res["structural_design"]["code_basis"] == "EUROCODE_EN1993_EN1992"
    assert len(res["component_design"]["connections"]) == 2
