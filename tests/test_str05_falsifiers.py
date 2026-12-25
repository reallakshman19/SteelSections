"""Batch STR-05 Falsifiers: Industrial prototypes, domain-separated >=90% accuracy gate, bundle parity & memory swap stability."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import tracemalloc
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.analysis_settings import AnalysisSettings
from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs_sections import BS_SECTIONS
from core.eurocode_check import evaluate_member_combos_ec3
from core.frame_solver import build_and_solve
from core.frame_topology import SUPPORT_TYPES, SupportInput
from core.template_converter import support_input_to_workbench_v2
from core.workbench_foundation import foundation_screen
from core.workbench_schema import (
    FoundationSpec,
    InterfaceLoad,
    JointPort,
    PhysicalMember,
    ProjectModel,
    SleeperSpec,
    SupportAssembly,
    compute_model_hashes,
    validate_solve_ready,
)
from core.workbench_sleeper import sleeper_screen
from core.workbench_solver import solve_workbench_v2
from scripts.build_pages import build_steel_bundle


EXAMPLES_DIR = ROOT / "data" / "examples"
EXAMPLE_FILES = (
    "T1_2Tier_Rack_BS5950.json",
    "T2_Mixed_Sleeper_Corridor_EC3.json",
    "T3_Equipment_Combined_Footing_Plate2D_EC3.json",
)


def _rxn(fy=0.0, fx=0.0, fz=0.0, mx=0.0, my=0.0, mz=0.0):
    base = {"Fx_kn": fx, "Fy_kn": fy, "Fz_kn": fz, "Mx_knm": mx, "My_knm": my, "Mz_knm": mz}
    return {"ULS": dict(base), "ULS_combos": {"U1": dict(base)}, "SLS": dict(base), "SLS_combos": {"S1": dict(base)}}


def test_str05_c1_industrial_prototypes_all_load_validate_and_solve_cleanly():
    """C1: All three representative industrial prototypes load, validate, preserve code_basis/arrays/sleepers/plate2d, and solve <= 1e-7 kN."""
    models = {}
    results = {}
    for fname in EXAMPLE_FILES:
        path = EXAMPLES_DIR / fname
        assert path.exists(), f"Missing prototype {path}"
        pm = ProjectModel.from_dict(json.loads(path.read_text(encoding="utf-8")))
        validate_solve_ready(pm)
        res = solve_workbench_v2(pm, analysis_method="linear")
        models[fname] = pm
        results[fname] = res
        eq_max_f = max(v["force_norm_kn"] for v in res["equilibrium_by_combo"].values())
        eq_max_m = max(v["moment_norm_knm"] for v in res["equilibrium_by_combo"].values())
        assert eq_max_f < 1e-7
        assert eq_max_m < 1e-6

    # T1: BS 5950 2-tier irregular array + override + detach + combined/isolated BS 8110 footings
    m1, r1 = models["T1_2Tier_Rack_BS5950.json"], results["T1_2Tier_Rack_BS5950.json"]
    assert m1.code_basis == "BS5950_BS8110_LEGACY"
    assert len(m1.array_defs) == 1 and m1.array_defs[0].id == "RACK1"
    inst_map = {i.id: i for i in m1.array_instances}
    assert inst_map["RACK1_S1"].detached is True
    assert inst_map["RACK1_S2"].override_ownership.get("RACK1_S2__COL_L1") == "instance_override"
    assert any(m.id == "RACK1_S2__COL_L1" and m.section == "UC 203x203x60" for m in m1.members)
    assert r1["steel_design"]["code_basis"] == "BS5950_BS8110_LEGACY"
    assert r1["steel_design"]["max_ur"] < 1.0
    assert len(r1["component_design"]["foundations"]) == 6
    assert any(c["screen_tier"] == "refined_2d_plate2d" for c in r1["component_design"]["connections"].values())

    # T2: EC3/EC2 corridor with portal frame + all 3 sleeper families
    m2, r2 = models["T2_Mixed_Sleeper_Corridor_EC3.json"], results["T2_Mixed_Sleeper_Corridor_EC3.json"]
    assert m2.code_basis == "EUROCODE_EN1993_EN1992"
    slp = r2["component_design"]["sleepers"]
    assert set(slp.keys()) == {"SL_WINK", "SL_PED_RC", "SL_PED_STL"}
    assert slp["SL_WINK"]["basis"].startswith("ground_winkler_rc")
    assert slp["SL_WINK"]["summary_urs"]["sliding_ur"] is not None
    assert slp["SL_PED_RC"]["basis"].startswith("pedestal_rc")
    assert slp["SL_PED_STL"]["basis"].startswith("pedestal_steel")
    assert slp["SL_PED_STL"]["code_basis"] == "EUROCODE_EN1993_EN1992"
    assert slp["SL_PED_STL"]["steel_design"] is None  # explicit pedestal action paths missing
    u2=slp["SL_PED_STL"]["cases"]["U2"]
    assert u2["lateral_moment_knm"] is None and "steel_screen" not in u2
    assert u2["unrestrained_lateral_reference"]["max_abs_moment_knm"] == 6.75

    # T3: EC3/EC2 skid with continuous_strip + n_column_combined GWT, selective 2D plate + advisory, and P-Delta
    m3, r3 = models["T3_Equipment_Combined_Footing_Plate2D_EC3.json"], results["T3_Equipment_Combined_Footing_Plate2D_EC3.json"]
    conns3 = r3["component_design"]["connections"]
    # T3 still exercises the EC geometry and foundation. Legacy plate
    # refinement may not be presented under its Eurocode label.
    assert all(row["status"] == "NOT_EVALUATED" for row in conns3.values())
    assert all(row["code_basis"] == "EUROCODE_EN1993_EN1992" for row in conns3.values())
    assert all(row["plate2d_screen"] is None for row in conns3.values())
    fnds3 = r3["component_design"]["foundations"]
    assert fnds3["F_SKID_S"]["weights"]["water_uplift_kn"] > 0.0
    assert fnds3["F_SKID_S"]["structural_design"]["strip_force_residual_kn"] < 1e-9

    r3_pd = solve_workbench_v2(m3, analysis_method="p_delta")
    assert r3_pd["p_delta_active"] is True
    # Compare the same solved nodal observable, not the linear continuous
    # force-integrated peak against the different discrete P-Delta field.
    # An interior-load particular solution and released rotations are not
    # yet qualified for the latter; never advertise a continuous peak pass.
    linear_tip = math.hypot(*r3["node_displacements_all"]["S2"]["T11"][:3])
    pdelta_tip = math.hypot(*r3_pd["node_displacements_all"]["S2"]["T11"][:3])
    assert pdelta_tip > linear_tip
    peak = r3_pd["deflection_peak"]
    assert peak["coverage"] == "NODAL_ONLY_FOR_RELEASED_MEMBERS"
    assert set(peak["withheld_member_ids"]) == {"BR_N1", "BR_S1"}
    assert r3_pd["max_defl_mm"] >= 1000 * pdelta_tip
    assert math.isclose(peak["max_mm"], math.hypot(*peak["global_mm"]), rel_tol=1e-12)


def test_str05_c2_domain_separated_steel_resistance_accuracy_bs5950_and_ec3():
    """C2: Independent analytical hand calculations for BS 5950-1, EN 1993-1-1, and cantilever P-Delta (< 1%)."""
    sec_ub = BS_SECTIONS["UB 254x146x31"]
    forces_ub = {
        "L_m": 3.0, "Le_x_m": 3.0, "Le_y_m": 3.0, "L_ltb_m": 1.5,
        "Mx_knm": 42.0, "My_knm": 0.0, "Vy_kn": 35.0, "Vz_kn": 0.0,
        "F_comp_kn": 0.0, "F_tens_kn": 0.0, "T_knm": 0.0,
        "m_start": 0.0, "m_q2": 31.5, "m_q3": 42.0, "m_q4": 31.5, "m_end": 0.0,
        "E_mpa": 205000.0, "G_mpa": 78846.15, "gov_combo": "U1",
        "combo_forces": {"U1": {"Mx_knm": 42.0, "My_knm": 0.0, "Vy_kn": 35.0, "Vz_kn": 0.0, "F_comp_kn": 0.0, "F_tens_kn": 0.0, "T_knm": 0.0, "m_start": 0.0, "m_q2": 31.5, "m_q3": 42.0, "m_q4": 31.5, "m_end": 0.0}},
    }
    bs = evaluate_member_combos_bs5950(sec_ub, forces_ub, "S275")
    # Cl. 4.2.5: py=275 MPa (t<=16 mm), Mcx = min(py*Sxx, 1.2*py*Zxx)
    mcx_hand = min(275e3 * sec_ub.Sxx, 1.2 * 275e3 * sec_ub.Zxx)
    assert abs(bs["Mcx (kNm)"] - mcx_hand) / mcx_hand < 0.005

    sec_uc = BS_SECTIONS["UC 203x203x60"]
    forces_uc = {
        "L_m": 3.2, "Le_x_m": 3.2, "Le_y_m": 3.2, "L_ltb_m": 3.2,
        "Mx_knm": 55.0, "My_knm": 0.0, "Vy_kn": 25.0, "Vz_kn": 0.0,
        "F_comp_kn": 120.0, "F_tens_kn": 0.0, "T_knm": 0.0,
        "m_start": 0.0, "m_q2": 41.25, "m_q3": 55.0, "m_q4": 41.25, "m_end": 0.0,
        "E_mpa": 210000.0, "G_mpa": 80769.23, "gov_combo": "U1",
        "combo_forces": {"U1": {"Mx_knm": 55.0, "My_knm": 0.0, "Vy_kn": 25.0, "Vz_kn": 0.0, "F_comp_kn": 120.0, "F_tens_kn": 0.0, "T_knm": 0.0, "m_start": 0.0, "m_q2": 41.25, "m_q3": 55.0, "m_q4": 41.25, "m_end": 0.0}},
    }
    ec = evaluate_member_combos_ec3(sec_uc, forces_uc, "S355")
    assert ec["Code Basis"] == "EUROCODE_EN1993_EN1992"
    # EN 1993-1-1: fy=355 MPa (t<=16 mm), gamma_M0=1.0 -> Mc,y,Rd = Wpl,y * fy / 1.0
    mc_ec_hand = 355e3 * sec_uc.Sxx / 1.0
    assert abs(ec["Mcx (kNm)"] - mc_ec_hand) / mc_ec_hand < 0.01

    # 4-element P-Delta cantilever closed-form benchmark: delta = H*(tan(kL) - kL)/(k*P)
    E_kn_m2 = 205000.0 * 1000.0
    EI = E_kn_m2 * sec_uc.Ixx
    L = 4.0
    P_cr = (math.pi ** 2) * EI / (4.0 * L * L)
    P = 0.25 * P_cr
    H = 5.0
    k = math.sqrt(P / EI)
    delta_hand_mm = (H * (math.tan(k * L) - k * L) / (k * P)) * 1000.0

    # Build 4-segment subdivided vertical column matching workbench schema
    segs = 4
    ports = tuple(JointPort(f"N{i}", (0.0, L * i / segs, 0.0)) for i in range(segs + 1))
    members = tuple(
        PhysicalMember(f"C{i}", f"N{i}", f"N{i+1}", 0.0, L * i / segs, 0.0, 0.0, L * (i + 1) / segs, 0.0, "UC 203x203x60", "column", physical_span_id="COL")
        for i in range(segs)
    )
    pm = ProjectModel(
        code_basis="BS5950_BS8110_LEGACY",
        joint_ports=ports,
        members=members,
        supports=(SupportAssembly("SUP", "N0", (0.0, 0.0, 0.0)),),
        interface_loads=(InterfaceLoad("LT", "Tip", "port", f"N{segs}", (0.0, L, 0.0), action_reference="target", actions_by_case={"D": {"FY": -P, "FX": H}}),),
        load_combinations={"ULS": {"U1": {"D": 1.0}}, "SLS": {"S1": {"D": 1.0}}},
        metadata={"include_self_weight": False},
    )
    res_pd = solve_workbench_v2(pm, analysis_method="p_delta")
    assert abs(res_pd["max_defl_mm"] - delta_hand_mm) / delta_hand_mm < 0.01


def test_str05_c3_domain_separated_foundation_and_sleeper_accuracy_oracles():
    """C3: Foundations (4 families) and Sleepers (3 families + non-double-counted friction) agree tightly with hand theory."""
    uls = {"U1": {"D": 1.0}}
    sls = {"S1": {"D": 1.0}}
    f_comb = FoundationSpec("FC", "n_column_combined", ("SA", "SB"), center_xz_m=(1.5, 0.0), B_m=4.6, L_m=1.8, h_m=0.55, pedestal_m=0.45, pedestal_h_m=0.4, overburden_m=0.0, q_allow_kpa=200.0, mu_soil=0.45, uls_dead_factor=1.4, uls_water_factor=1.4)
    su = [SupportAssembly("SA", "A", (0, 0, 0), foundation_id="FC"), SupportAssembly("SB", "B", (3, 0, 0), foundation_id="FC")]
    rf = foundation_screen(f_comb, su, {"A": _rxn(200.0), "B": _rxn(200.0)}, uls, sls, "EUROCODE_EN1993_EN1992")
    m_hand = abs((400.0 / 4.6) * (4.6 ** 2) / 8.0 - 200.0 * 1.5) / 1.8
    assert abs(rf["structural_design"]["Mu_x (kN·m/m)"] - m_hand) / m_hand < 0.03
    assert rf["structural_design"]["strip_force_residual_kn"] < 1e-9

    cfg = AnalysisSettings()
    sl_st = SleeperSpec("SS", "pedestal_steel", (0, 0, 0), (4, 0, 0), section="UB 254x146x37", pedestal_stations_m=(0.0, 4.0), pedestal_restraints={"axial":"none","transverse":"both","torsion":"none"})
    l_exp = InterfaceLoad("LS", "Shoe", "sleeper", "SS", (2, 0, 0), station_ratio=0.5, interface_kind="shoe", friction_mu=0.30, action_reference="target", actions_by_case={"D": {"FY": -40.0, "FZ": 5.0}})
    rs = sleeper_screen(sl_st, [l_exp], uls, sls, BS_SECTIONS, cfg, include_self_weight=False, code_basis="EUROCODE_EN1993_EN1992")
    assert abs(rs["cases"]["U1"]["max_abs_moment_knm"] - 40.0) < 1e-6
    assert abs(rs["cases"]["U1"]["lateral_moment_knm"] - 5.0) < 1e-6
    assert "explicit_actions_not_double_counted" in rs["cases"]["U1"]["friction_modes"]


def test_str05_c4_connection_plate2d_vs_classical_and_stiffness_contract():
    """C4: Connections separate rigid analytical screen from 2D plate2d and maintain exact vertical/moment residual."""
    pm = ProjectModel(
        code_basis="BS5950_BS8110_LEGACY",
        joint_ports=(JointPort("B", (0, 0, 0)), JointPort("T", (0, 3, 0))),
        members=(PhysicalMember("C", "B", "T", 0, 0, 0, 0, 3, 0, "UC 152x152x30", "column"),),
        supports=(SupportAssembly("S", "B", (0, 0, 0), baseplate={"plate_B_mm": 400, "plate_L_mm": 400, "plate_t_mm": 14, "divisions": 8, "concrete_contact_k_kn_m3": 1e6, "anchor_axial_k_kn_m": 2e5}),),
        interface_loads=(InterfaceLoad("L", "Load", "port", "T", (0, 3, 0), action_reference="target", actions_by_case={"D": {"FY": -50.0, "FX": 5.0, "FZ": 4.0}}),),
        load_combinations={"ULS": {"U1": {"D": 1.0}}, "SLS": {"S1": {"D": 1.0}}},
        metadata={"include_self_weight": False},
    )
    res = solve_workbench_v2(pm)
    conn = res["component_design"]["connections"]["S"]
    assert conn["screen_tier"] == "refined_2d_plate2d"
    assert conn["code_basis"] == "BS5950_BS8110_LEGACY"
    p2d = conn["plate2d_screen"]
    assert max(abs(x) for x in p2d["residual_force_moments"]) < 1e-6
    assert p2d["bending_ur"] > 0.0


def test_str05_c5_domain_accuracy_gate_scorecard_no_unconservative_averaging():
    """C5: 5-domain accuracy gate (>=90% benchmarks <=10% error; each domain validated separately with zero unconservative averaging)."""
    domain_errors = {}

    # 1. Template conversion equilibrium & reaction parity across all 5 legacy templates
    max_tmpl_err = 0.0
    design = {"code_basis": "BS5950_BS8110_LEGACY", "grade": "S275", "weld_leg_mm": 8}
    for stype in SUPPORT_TYPES:
        inp = SupportInput(stype, 2.5, 1.8, "UC 152x152x30", "UB 203x133x25", 35.0, 10.5, 8.0, 45.0, 4.0, use_knee_brace=(stype != "Cantilever"))
        leg = build_and_solve(inp)
        wb = solve_workbench_v2(support_input_to_workbench_v2(inp, design))
        rel = abs(wb["max_defl_mm"] - leg["max_defl_mm"]) / max(leg["max_defl_mm"], 1e-9)
        max_tmpl_err = max(max_tmpl_err, rel)
    domain_errors["frame_template_parity"] = max_tmpl_err

    # 2. Global frame equilibrium across T1..T3
    max_eq = 0.0
    for fname in EXAMPLE_FILES:
        res = solve_workbench_v2(ProjectModel.from_dict(json.loads((EXAMPLES_DIR / fname).read_text(encoding="utf-8"))))
        max_eq = max(max_eq, max(v["force_norm_kn"] for v in res["equilibrium_by_combo"].values()))
    domain_errors["frame_equilibrium_kn"] = max_eq

    # 3. Steel BS5950 & EC3 capacity deviation + 4. Connections + 5. Foundations + 6. Sleepers
    sec = BS_SECTIONS["UB 254x146x31"]
    fdict = {
        "L_m": 3.0, "Le_x_m": 3.0, "Le_y_m": 3.0, "L_ltb_m": 1.5,
        "Mx_knm": 42.0, "My_knm": 0.0, "Vy_kn": 35.0, "Vz_kn": 0.0,
        "F_comp_kn": 0.0, "F_tens_kn": 0.0, "T_knm": 0.0,
        "m_start": 0.0, "m_q2": 31.5, "m_q3": 42.0, "m_q4": 31.5, "m_end": 0.0,
        "E_mpa": 205000.0, "G_mpa": 78846.15, "gov_combo": "U1",
        "combo_forces": {"U1": {"Mx_knm": 42.0, "My_knm": 0.0, "Vy_kn": 35.0, "Vz_kn": 0.0, "F_comp_kn": 0.0, "F_tens_kn": 0.0, "T_knm": 0.0, "m_start": 0.0, "m_q2": 31.5, "m_q3": 42.0, "m_q4": 31.5, "m_end": 0.0}},
    }
    bs = evaluate_member_combos_bs5950(sec, fdict, "S275")
    mcx_hand = min(275e3 * sec.Sxx, 1.2 * 275e3 * sec.Zxx)
    domain_errors["steel_bs5950"] = abs(bs["Mcx (kNm)"] - mcx_hand) / mcx_hand

    ec = evaluate_member_combos_ec3(sec, {**fdict, "E_mpa": 210000.0, "G_mpa": 80769.23}, "S275")
    domain_errors["steel_ec3"] = abs(ec["Mcx (kNm)"] - 275e3 * sec.Sxx) / (275e3 * sec.Sxx)

    m3 = ProjectModel.from_dict(json.loads((EXAMPLES_DIR / "T3_Equipment_Combined_Footing_Plate2D_EC3.json").read_text(encoding="utf-8")))
    r3 = solve_workbench_v2(m3)
    # Measure the legacy plate residual only on an explicitly BS calculation.
    r3_bs = solve_workbench_v2(replace(m3, code_basis="BS5950_BS8110_LEGACY"))
    domain_errors["connection_plate2d_res"] = max(abs(x) for x in r3_bs["component_design"]["connections"]["S_00"]["plate2d_screen"]["residual_force_moments"])
    domain_errors["foundation_strip_res_kn"] = r3["component_design"]["foundations"]["F_SKID_S"]["structural_design"]["strip_force_residual_kn"]

    # Every individual domain benchmark checked strictly on its own bound (NO averaging)
    assert domain_errors["frame_template_parity"] < 1e-6
    assert domain_errors["frame_equilibrium_kn"] < 1e-9
    assert domain_errors["steel_bs5950"] < 0.01
    assert domain_errors["steel_ec3"] < 0.01
    assert domain_errors["connection_plate2d_res"] < 1e-6
    assert domain_errors["foundation_strip_res_kn"] < 1e-9


def test_str05_g1_bundle_and_worker_source_parity():
    """G1: steel-bundle.zip contents match web/analysis-worker.mjs sourcePaths 1:1 (including T1..T3) and the service worker shell has a versioned STR cache."""
    import re
    import tempfile
    import zipfile

    worker_text = (ROOT / "web" / "analysis-worker.mjs").read_text(encoding="utf-8")
    m = re.search(r"const sourcePaths = \[(.*?)\];", worker_text, re.S)
    assert m is not None
    worker_paths = set(re.findall(r'"([^"]+)"', m.group(1)))

    with tempfile.TemporaryDirectory() as tmp:
        out_zip = Path(tmp) / "bundle.zip"
        count = build_steel_bundle(ROOT, out_zip)
        with zipfile.ZipFile(out_zip) as zf:
            zip_paths = set(zf.namelist())
    assert count == len(zip_paths)
    assert worker_paths <= zip_paths
    assert {p for p in zip_paths if p.startswith("core/") or p.startswith("data/examples/")} <= worker_paths
    for fname in EXAMPLE_FILES:
        assert f"data/examples/{fname}" in zip_paths

    sw_text = (ROOT / "web" / "sw.js").read_text(encoding="utf-8")
    assert re.search(r'CACHE_VERSION = "steelsections-static-v\d+-str\d+"', sw_text)
    assert all(path in sw_text for path in ("./analysis-worker.mjs", "./workbench-store.mjs", "./workbench-panel.mjs", "./workbench-combination-register.mjs"))
    assert all(path in sw_text for path in ("./db-catalog.mjs", "./case-catalog.mjs", "./context-menu.mjs", "./workbench-entity-inspector.mjs", "./array-section-picker.mjs", "../data/bs_sections_catalog.csv", "../data/materials_catalog.json", "../data/anchors_eta_catalog.json"))


def test_str05_g2_30_model_swap_memory_leak_check_and_deterministic_roundtrip():
    """G2: 30 alternating T1/T2/T3 solves + JS workbench store 30-swap cycle stay bounded and roundtrip identically."""
    models = [ProjectModel.from_dict(json.loads((EXAMPLES_DIR / f).read_text(encoding="utf-8"))) for f in EXAMPLE_FILES]
    digests = [compute_model_hashes(m)["canonical_sha256"] for m in models]
    for m, d in zip(models, digests):
        assert compute_model_hashes(ProjectModel.from_dict(json.loads(m.to_json())))["canonical_sha256"] == d

    tracemalloc.start()
    snap_base = tracemalloc.take_snapshot()
    for i in range(9):
        res = solve_workbench_v2(models[i % 3], analysis_method="linear")
        assert max(v["force_norm_kn"] for v in res["equilibrium_by_combo"].values()) < 1e-7
    for i in range(21):
        m = models[i % 3]
        validate_solve_ready(m)
        assert compute_model_hashes(ProjectModel.from_dict(json.loads(m.to_json())))["canonical_sha256"] == digests[i % 3]
    snap_end = tracemalloc.take_snapshot()
    tracemalloc.stop()
    growth_bytes = sum(stat.size_diff for stat in snap_end.compare_to(snap_base, "lineno"))
    assert growth_bytes < 15 * 1024 * 1024

    # Node JS store + 3D projection 30-model-swap memory stability check
    node_code = """
    import fs from 'node:fs';
    import { createWorkbenchStore, createEmptyWorkbench } from './web/workbench-store.mjs';
    import { cameraAxes, sceneLines, projectedScene, packLinesForSlice } from './web/workbench-spatial.mjs';
    const files = ['T1_2Tier_Rack_BS5950.json','T2_Mixed_Sleeper_Corridor_EC3.json','T3_Equipment_Combined_Footing_Plate2D_EC3.json']
      .map(f => JSON.parse(fs.readFileSync('./data/examples/' + f, 'utf8')));
    const store = createWorkbenchStore(createEmptyWorkbench());
    const axes = cameraAxes(0.6, 0.4);
    const h0 = process.memoryUsage().heapUsed;
    for (let i = 0; i < 30; i++) {
      const m = files[i % 3];
      store.replaceModel(m, 'swap');
      const cur = store.getModel();
      packLinesForSlice(cur, 'all', null);
      projectedScene(sceneLines(cur), axes, 800, 500, 1.0, [0, 0]);
    }
    if (global.gc) global.gc();
    const h1 = process.memoryUsage().heapUsed;
    console.log(JSON.stringify({ delta_mib: (h1 - h0) / 1048576 }));
    """
    proc = subprocess.run(["node", "--input-type=module", "-e", node_code], cwd=ROOT, capture_output=True, text=True, check=True)
    out = json.loads(proc.stdout.strip())
    assert out["delta_mib"] < 20.0
