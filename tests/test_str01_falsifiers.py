"""STR-01 Falsifier Suite (5 Critical + 2 General) for workbench-v2 schema,
deterministic template migration, port intent, hash separation, and baseline benchmarks.
"""
from __future__ import annotations

from dataclasses import replace
import json
import math

import pytest

from core.design_api import design_json
from core.frame_solver import build_and_solve
from core.frame_topology import SUPPORT_TYPES, PipeLoad, SupportInput
from core.solve_api import solve_json
from core.template_converter import solve_workbench_v2, support_input_to_workbench_v2
from core.workbench_schema import (
    FoundationSpec,
    InterfaceLoad,
    JointPort,
    PhysicalMember,
    ProjectModel,
    SleeperSpec,
    SupportAssembly,
    compute_model_hashes,
    validate_draft,
    validate_solve_ready,
)
from scripts.baseline_bench import benchmark_native_fea, generate_synthetic_rack


def test_str01_c1_crossing_geometry_requires_explicit_joint_port_intent():
    """C1: Crossing XYZ members without a shared JointPort stay strictly uncoupled; coordinate mismatch fails closed."""
    p1 = JointPort("P_A1", (0.0, 0.0, 0.0))
    p2 = JointPort("P_A2", (2.0, 0.0, 0.0))
    p3 = JointPort("P_B1", (1.0, 0.0, -1.0))
    p4 = JointPort("P_B2", (1.0, 0.0, 1.0))
    # Coincident crossing at (1.0, 0.0, 0.0) modeled as two independent ports (no forced global merge).
    pm_uncoupled = ProjectModel(
        joint_ports=(p1, p2, p3, p4),
        members=(
            PhysicalMember("M_X", "P_A1", "P_A2", 0.0, 0.0, 0.0, 2.0, 0.0, 0.0, "UB 203x133x25", "beam"),
            PhysicalMember("M_Z", "P_B1", "P_B2", 1.0, 0.0, -1.0, 1.0, 0.0, 1.0, "UB 203x133x25", "girder"),
        ),
        supports=(
            SupportAssembly("S1", "P_A1", (0.0, 0.0, 0.0)),
            SupportAssembly("S2", "P_A2", (2.0, 0.0, 0.0)),
            SupportAssembly("S3", "P_B1", (1.0, 0.0, -1.0)),
            SupportAssembly("S4", "P_B2", (1.0, 0.0, 1.0)),
        ),
        interface_loads=(
            InterfaceLoad("L1", "MidX", "member", "M_X", (1.0, 0.0, 0.0), station_ratio=0.5, actions_by_case={"D": {"FY": -20.0}}),
        ),
        load_combinations={"ULS": {"ULS1": {"D": 1.0}}, "SLS": {"SLS1": {"D": 1.0}}},
        metadata={"include_self_weight": False},
    )
    res = solve_workbench_v2(pm_uncoupled)
    # Z-girder carries zero force from M_X because they do not share a JointPort.
    assert abs(res["reactions"]["P_B1"]["ULS_combos"]["ULS1"]["Fy_kn"]) < 1e-9
    assert abs(res["reactions"]["P_B2"]["ULS_combos"]["ULS1"]["Fy_kn"]) < 1e-9
    assert res["reactions"]["P_A1"]["ULS_combos"]["ULS1"]["Fy_kn"] == pytest.approx(10.0, abs=1e-7)
    assert res["reactions"]["P_A2"]["ULS_combos"]["ULS1"]["Fy_kn"] == pytest.approx(10.0, abs=1e-7)

    # Coordinate mismatch on declared JointPort must fail closed.
    bad_member = PhysicalMember("M_BAD", "P_A1", "P_A2", 0.0, 0.0, 0.0, 2.5, 0.0, 0.0, "UB 203x133x25", "beam")
    pm_bad = replace(pm_uncoupled, members=(bad_member,))
    with pytest.raises(ValueError, match="do not match declared JointPort"):
        validate_draft(pm_bad)


def test_str01_c2_physical_span_and_buckling_lengths_preserved_across_pipe_splits():
    """C2: Splitting a Goalpost beam with multiple pipe loads keeps unbroken physical_span_id and full Le_x/Le_y/L_ltb."""
    inp = SupportInput(
        "Goalpost",
        2.5,
        3.0,
        "UC 152x152x30",
        "UB 203x133x25",
        35.0,
        10.5,
        8.0,
        pipe_loads=(
            PipeLoad("P1", 0.25, 18.0, 5.0, 2.0),
            PipeLoad("P2", 0.70, 17.0, 5.5, 3.0),
        ),
    )
    pm = support_input_to_workbench_v2(inp)
    beam_segs = [m for m in pm.members if m.role == "beam"]
    assert len(beam_segs) == 3
    for seg in beam_segs:
        assert seg.physical_span_id == "Beam"
        assert seg.Le_x_m == pytest.approx(3.0, rel=1e-12)
        assert seg.Le_y_m == pytest.approx(3.0, rel=1e-12)
        assert seg.L_ltb_m == pytest.approx(3.0, rel=1e-12)
        assert seg.length_m < 3.0


@pytest.mark.parametrize("typ", SUPPORT_TYPES)
def test_str01_c3_five_template_conversion_deterministic_parity(typ):
    """C3: All 5 parametric templates convert into workbench-v2 and solve within <=1e-7 relative tolerance."""
    inp = SupportInput(
        typ,
        2.5,
        1.8,
        "UC 152x152x30",
        "UB 203x133x25",
        35.0,
        10.5,
        8.0,
        fy_hydrotest_kn=45.0,
        fx_seismic_kn=4.0,
        use_knee_brace=(typ != "Cantilever"),
        pipe_loads=(
            PipeLoad("P1", 0.3, 18.0, 5.4, 3.0, 24.0, 2.0, eccentricity_y_m=0.15, eccentricity_z_m=0.08),
            PipeLoad("P2", 0.8, 17.0, 5.1, 5.0, 21.0, 2.0, eccentricity_y_m=0.10, eccentricity_z_m=-0.05),
        ),
    )
    design_opts = {
        "code_basis": "BS5950_BS8110_LEGACY",
        "grade": "S275",
        "weld_leg_mm": 8,
        "baseplate": {"plate_B_mm": 350, "plate_L_mm": 350, "plate_t_mm": 25},
        "footing": {"mode": "Combined Strip" if typ == "Goalpost" else "Isolated Pads", "B_m": 1.8, "L_m": 0.9 if typ == "Goalpost" else 1.8, "q_allow_kpa": 150, "mu_soil": 0.45},
    }
    legacy = build_and_solve(inp)
    pm = support_input_to_workbench_v2(inp, design_opts, tag=f"MIG-{typ}")
    wb_payload = json.dumps({"schema": "steel-sections/workbench-v2", "model": pm.to_dict()})
    wb = json.loads(solve_json(wb_payload))["result"]

    assert wb["max_defl_mm"] == pytest.approx(legacy["max_defl_mm"], rel=1e-7, abs=1e-9)
    if legacy["elastic_stability"]["alpha_cr"] is None:
        assert wb["elastic_stability"]["alpha_cr"] is None
    else:
        assert wb["elastic_stability"]["alpha_cr"] == pytest.approx(legacy["elastic_stability"]["alpha_cr"], rel=1e-7)
    for sn, pack in legacy["reactions"].items():
        for cname, r_leg in pack["ULS_combos"].items():
            r_wb = wb["reactions"][sn]["ULS_combos"][cname]
            for comp in ("Fx_kn", "Fy_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm"):
                assert r_wb[comp] == pytest.approx(r_leg[comp], rel=1e-7, abs=1e-9)
    for m_name, m_leg in legacy["members"].items():
        m_wb = wb["members"][m_name]
        for k in ("Mx_knm", "My_knm", "Vy_kn", "Vz_kn", "F_comp_kn", "F_tens_kn", "T_knm"):
            assert m_wb[k] == pytest.approx(m_leg[k], rel=1e-7, abs=1e-9)


def test_str01_c4_incomplete_project_saves_while_solve_fails_closed():
    """C4: Incomplete workbench models serialize cleanly with explicit unresolved gaps, while solve/AISC fail closed."""
    empty = ProjectModel(project_id="DRAFT-EMPTY", code_basis="BS5950_BS8110_LEGACY")
    assert any("UNRESOLVED_MODEL_GEOMETRY" in g for g in validate_draft(empty))
    incomplete = ProjectModel(
        project_id="DRAFT-INCOMPLETE",
        code_basis="BS5950_BS8110_LEGACY",
        foundations=(FoundationSpec("F1", "isolated", (), q_allow_kpa=None, mu_soil=None),),
        sleepers=(SleeperSpec("SL1", "ground_winkler_rc", (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), soil_k_kn_m3=None),),
    )
    gaps = validate_draft(incomplete)
    assert any("UNRESOLVED_GEOTECH_BEARING" in g for g in gaps)
    assert any("UNRESOLVED_SOIL_STIFFNESS" in g for g in gaps)
    roundtrip = ProjectModel.from_dict(json.loads(incomplete.to_json()))
    assert roundtrip.project_id == "DRAFT-INCOMPLETE"

    with pytest.raises(ValueError, match="empty structural member graph"):
        validate_solve_ready(incomplete)

    aisc = replace(incomplete, code_basis="AISC360_ACI318_GULF")
    with pytest.raises(ValueError, match="NOT_YET_QUALIFIED"):
        validate_solve_ready(aisc)


def test_str01_c5_foundation_and_sleeper_ports_preserve_distinct_boundaries():
    """C5: Foundation and sleeper ports preserve explicit ground-vs-pedestal types and never invent soil k_s."""
    pm = ProjectModel(
        joint_ports=(JointPort("P1", (0.0, 0.0, 0.0)), JointPort("P2", (2.0, 0.0, 0.0)), JointPort("P1T", (0.0, 2.0, 0.0)), JointPort("P2T", (2.0, 2.0, 0.0))),
        members=(
            PhysicalMember("C1", "P1", "P1T", 0.0, 0.0, 0.0, 0.0, 2.0, 0.0, "UC 152x152x30", "column"),
            PhysicalMember("C2", "P2", "P2T", 2.0, 0.0, 0.0, 2.0, 2.0, 0.0, "UC 152x152x30", "column"),
        ),
        supports=(SupportAssembly("S1", "P1", (0.0, 0.0, 0.0), foundation_id="F_COMB"), SupportAssembly("S2", "P2", (2.0, 0.0, 0.0), foundation_id="F_COMB")),
        foundations=(FoundationSpec("F_COMB", "n_column_combined", ("S1", "S2"), center_xz_m=(1.0, 0.0), B_m=1.6, L_m=3.6, column_offsets_xz_m=((-1.0, 0.0), (1.0, 0.0)), q_allow_kpa=150.0, soil_k_kn_m3=None),),
        sleepers=(
            SleeperSpec("SL_GND", "ground_winkler_rc", (0.0, 0.0, 4.0), (3.0, 0.0, 4.0), soil_k_kn_m3=25000.0),
            SleeperSpec("SL_PED", "pedestal_steel", (0.0, 0.5, 8.0), (3.0, 0.5, 8.0), section="UB 203x133x25", pedestal_stations_m=(0.0, 3.0)),
        ),
    )
    gaps = validate_draft(pm)
    assert any("UNRESOLVED_GEOTECH_SLIDING" in g for g in gaps)
    assert not any("UNRESOLVED_SOIL_STIFFNESS" in g for g in gaps)
    assert pm.foundations[0].soil_k_kn_m3 is None
    assert pm.sleepers[0].sleeper_type != pm.sleepers[1].sleeper_type


def test_str01_g1_hash_separation_and_transport_roundtrip():
    """G1: Load-only edits change load_sha256 & canonical_sha256 while preserving geometry_sha256 and stiffness_sha256."""
    inp = SupportInput("Goalpost", 2.5, 1.8, "UC 152x152x30", "UB 203x133x25", 35.0, 10.5, 8.0)
    d_opts = {"code_basis": "BS5950_BS8110_LEGACY", "grade": "S275", "weld_leg_mm": 8}
    pm1 = support_input_to_workbench_v2(inp, d_opts, tag="TR-GP")
    inp2 = replace(inp, fy_vertical_kn=50.0)
    pm2 = support_input_to_workbench_v2(inp2, d_opts, tag="TR-GP")

    h1 = compute_model_hashes(pm1)
    h2 = compute_model_hashes(pm2)
    assert h1["geometry_sha256"] == h2["geometry_sha256"]
    assert h1["stiffness_sha256"] == h2["stiffness_sha256"]
    assert h1["load_sha256"] != h2["load_sha256"]
    assert h1["canonical_sha256"] != h2["canonical_sha256"]

    # design_api convert_to_workbench_v2 & workbench_solve transport integration
    conv_json = design_json(json.dumps({
        "command": "convert_to_workbench_v2",
        "tag": "TR-GP",
        "input": pm1.metadata["source_template_input"],
        "design": d_opts,
    }))
    solved = json.loads(design_json(json.dumps({"command": "workbench_solve", "workbench": json.loads(conv_json)})))
    assert solved["schema"] == "steel-sections/workbench-v2"
    assert solved["hashes"]["canonical_sha256"] == h1["canonical_sha256"]


def test_str01_g2_synthetic_scalability_model_and_equilibrium():
    """G2: Synthetic ~250-member 2-tier rack solves natively with exact equilibrium residual and telemetry."""
    rack = generate_synthetic_rack(250, n_combos=10)
    assert rack.metadata["synthetic_benchmark"] is True
    assert 230 <= len(rack.members) <= 270
    bench = benchmark_native_fea(rack)
    assert bench["unconstrained_dofs"] > 500
    assert bench["equilibrium_residual_kn"] < 1e-6
    assert math.isfinite(bench["solve_ms"])
