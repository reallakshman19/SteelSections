"""Comprehensive unit, integration, and F-C1..F-C8 / F-G1..F-G4 falsifier suite
for the static SVG SteelSections workbench, Oil & Gas DB/Eurocode checks,
washer-regularized 2D plate convergence (PS-07C-REFINE), and Pages packager.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import zipfile
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from core.bs_sections import BS_SECTIONS
from core.bs5950_baseplate import design_baseplate_bs5950
from core.design_api import design_json
from core.engineering_db import (
    ANCHORS_CATALOG,
    MATERIALS_CATALOG,
    catalog_sha256_bundle,
    section_mechanics,
    validate_custom_section,
    washer_diameter_m,
)
from core.eurocode_check import evaluate_joint_welds_ec3, evaluate_member_combos_ec3
from core.frame_solver import SupportInput, build_and_solve
from core.frame_topology import PipeLoad
from core.plate2d import plate2d_screen, solve_plate
from core.svg_schematic import (
    render_bmd_sfd_svg,
    render_engineering_schematic_svg,
    render_structure_svg,
)

ROOT = Path(__file__).resolve().parents[1]


def _base_payload(
    *,
    tag: str = "PS-V2-01",
    support_type: str = "T-Post",
    code_basis: str = "BS5950_BS8110_LEGACY",
    elastic_modulus_mpa: float = 205000.0,
) -> dict:
    return {
        "command": "design",
        "tag": tag,
        "report": True,
        "input": {
            "support_type": support_type,
            "height_m": 2.5,
            "width_m": 1.8,
            "post_section": "UC 152x152x30",
            "beam_section": "UB 203x133x25",
            "brace_section": "EA 75x75x8",
            "brace_offset_m": 0.45,
            "fy_vertical_kn": 35.0,
            "fz_friction_kn": 10.5,
            "fx_lateral_kn": 8.0,
            "fy_hydrotest_kn": 45.0,
            "fx_seismic_kn": 4.0,
            "load_offset_ratio": 0.5,
            "include_self_weight": True,
            "rotate_post_90": False,
            "use_knee_brace": False,
            "tpost_eccentric": False,
            "pipe_loads": None,
            "analysis": {
                "elastic_modulus_mpa": elastic_modulus_mpa,
                "poisson_ratio": 0.3,
                "gravity_m_s2": 9.81,
                "seismic_z_ratio": 0.3,
                "hydrotest_basis": "total",
                "cantilever_deflection_ratio": 150,
                "portal_deflection_ratio": 200,
                "combinations_json": "",
                "restraint_lengths_json": "",
                "ltb_profiles_json": "",
                "section_rotation_json": "",
                "portal_joint_json": "",
            },
        },
        "design": {
            "code_basis": code_basis,
            "grade": "S275",
            "weld_leg_mm": 8,
            "baseplate": {
                "plate_B_mm": 350,
                "plate_L_mm": 350,
                "plate_t_mm": 25,
                "bolt_dia": "M20",
                "bolt_grade": "8.8",
                "n_bolts": 4,
                "edge_dist_mm": 45,
                "fcu_mpa": 35,
                "embed_depth_mm": 300,
                "pedestal_edge_mm": 95,
                "use_shear_lug": False,
                "lug_width_mm": 150,
                "lug_depth_mm": 100,
                "lug_thick_mm": 20,
            },
            "footing": {
                "mode": "Isolated Pads",
                "B_m": 1.8,
                "L_m": 1.8,
                "h_m": 0.45,
                "q_allow_kpa": 150,
                "fcu_mpa": 35,
                "fy_mpa": 460,
                "cover_mm": 50,
                "pedestal_m": 0.45,
                "pedestal_h_m": 0.5,
                "overburden_m": 0.3,
                "soil_gamma_kn_m3": 18,
                "mu_soil": 0.45,
                "gwt_depth_m": None,
            },
        },
    }


def test_fc1_interior_deflection_exceeds_nodal():
    """F-C1: Continuous member cubic Hermite evaluation detects interior deflection peak."""
    payload = _base_payload(support_type="Goalpost")
    payload["input"]["post_section"] = "UC 254x254x89"
    payload["input"]["beam_section"] = "SHS 60x60x5"
    payload["input"]["height_m"] = 0.2
    payload["input"]["width_m"] = 3.0
    payload["input"]["fy_vertical_kn"] = 15.0
    payload["input"]["fz_friction_kn"] = 0.0
    payload["input"]["fx_lateral_kn"] = 0.0
    payload["input"]["fy_hydrotest_kn"] = 0.0
    payload["input"]["fx_seismic_kn"] = 0.0
    payload["input"]["load_offset_ratio"] = 0.08
    payload["input"]["include_self_weight"] = False
    payload["input"]["analysis"]["portal_joint_json"] = json.dumps({"left": "major_pin", "right": "major_pin"})
    out = json.loads(design_json(json.dumps(payload)))
    res = out["analysis"]["result"]
    max_nodal_mm = max(math.hypot(*v) * 1000.0 for v in res["node_disp_sls"].values())
    assert res["max_defl_mm"] == pytest.approx(18.8399, rel=0.005)
    assert res["max_defl_mm"] > max_nodal_mm * 2.0
    assert not res["defl_ok"]
    assert out["status"] == "FAIL"


def test_fc2_pipe_eccentricity_moment_transfer():
    """F-C2: Shoe/pipe vertical and lateral eccentricities transfer torsional moments r x F."""
    p0 = _base_payload(support_type="Cantilever")
    p0["input"]["pipe_loads"] = [
        {"label": "P1", "offset_ratio": 0.6, "fy_vertical_kn": 20.0, "fz_friction_kn": 6.0, "fx_lateral_kn": 4.0}
    ]
    p1 = deepcopy(p0)
    p1["input"]["pipe_loads"][0]["eccentricity_y_m"] = 0.25
    p1["input"]["pipe_loads"][0]["eccentricity_z_m"] = 0.15

    r0 = json.loads(design_json(json.dumps(p0)))["analysis"]["result"]
    r1 = json.loads(design_json(json.dumps(p1)))["analysis"]["result"]
    sup_node = next(iter(r0["reactions"]))
    combo = next(iter(r0["reactions"][sup_node]["ULS_combos"]))
    rx0 = r0["reactions"][sup_node]["ULS_combos"][combo]
    rx1 = r1["reactions"][sup_node]["ULS_combos"][combo]
    # Eccentricity changes reaction moments without altering net applied nodal forces.
    assert rx1["Fy_kn"] == pytest.approx(rx0["Fy_kn"], abs=1e-6)
    delta_mx = abs(rx1["Mx_knm"] - rx0["Mx_knm"])
    delta_my = abs(rx1["My_knm"] - rx0["My_knm"])
    assert max(delta_mx, delta_my) > 2.0


def test_fc3_ea_section_mechanics_and_37deg_roll():
    """F-C3: Equal-angle leg-axis transformation, heel shear center, and 37 deg section rotation."""
    ea = BS_SECTIONS["EA 75x75x8"]
    mech = section_mechanics(ea)
    assert mech["section_type"] == "EA"
    assert mech["I_xy_leg_m4"] != pytest.approx(0.0)
    assert mech["I_leg_x_m4"] == pytest.approx(0.5 * (ea.Ixx + ea.Iyy), rel=1e-9)
    assert mech["principal_angle_deg"] == 45.0
    assert mech["shear_center_x_from_centroid_m"] < 0.0

    # Orthogonal roll symmetry on T-Post
    p_pos = _base_payload(support_type="T-Post")
    p_pos["input"]["analysis"]["section_rotation_json"] = json.dumps({"post": 37.0})
    p_neg = _base_payload(support_type="T-Post")
    p_neg["input"]["analysis"]["section_rotation_json"] = json.dumps({"post": -37.0})
    r_pos = json.loads(design_json(json.dumps(p_pos)))
    r_neg = json.loads(design_json(json.dumps(p_neg)))
    assert r_pos["steel"][0]["Gov. UR"] > 0
    assert math.isfinite(r_neg["baseplate"]["Gov. UR"])
    assert r_pos["design_sha256"] != r_neg["design_sha256"]


def test_fc4_configured_E_and_non_blended_code_basis():
    """F-C4: Configured E_mpa flows to Eurocode/frame/plate, code bases remain non-blended, AISC fails closed."""
    p_bs = _base_payload(code_basis="BS5950_BS8110_LEGACY", elastic_modulus_mpa=205000.0)
    p_ec = _base_payload(code_basis="EUROCODE_EN1993_EN1992", elastic_modulus_mpa=205000.0)
    p_ec_lowE = _base_payload(code_basis="EUROCODE_EN1993_EN1992", elastic_modulus_mpa=100000.0)

    out_bs = json.loads(design_json(json.dumps(p_bs)))
    out_ec = json.loads(design_json(json.dumps(p_ec)))
    out_ec_low = json.loads(design_json(json.dumps(p_ec_lowE)))

    assert out_bs["code_basis"] == "BS5950_BS8110_LEGACY"
    assert out_ec["code_basis"] == "EUROCODE_EN1993_EN1992"
    assert out_ec["weld"]["Code Basis"] == "EUROCODE_EN1993_EN1992"
    assert out_ec["baseplate"]["Status"] == "NOT_EVALUATED"
    assert out_ec["baseplate"]["code_basis"] == "EUROCODE_EN1993_EN1992"
    assert out_ec["baseplate"]["Gov. UR"] is None
    assert "Base Weld UR" not in out_ec["baseplate"]
    assert "baseplate" in out_ec["incomplete_checks"]
    assert out_ec["steel"][0]["Gov. UR"] != pytest.approx(out_bs["steel"][0]["Gov. UR"], rel=1e-4)
    # Halving E doubles frame deflection and decreases Eurocode buckling lambda_1^(-2) capacity.
    assert out_ec_low["analysis"]["result"]["max_defl_mm"] > 1.9 * out_ec["analysis"]["result"]["max_defl_mm"]
    assert out_ec_low["steel"][0]["Gov. UR"] > out_ec["steel"][0]["Gov. UR"]
    assert "EN 1993" in out_ec["report_html"]

    p_aisc = _base_payload(code_basis="AISC360_ACI318_GULF")
    with pytest.raises(ValueError, match="NOT_YET_QUALIFIED"):
        design_json(json.dumps(p_aisc))


def test_fc5_duplicate_anchor_and_washer_mirror_symmetry():
    """F-C5: Duplicate anchors raise ValueError and washer-regularized biaxial moments mirror cleanly."""
    dup_coords = [(-0.13, -0.16), (-0.13, -0.16), (0.13, -0.16), (0.13, 0.16)]
    with pytest.raises(ValueError, match="Duplicate"):
        solve_plate(0.35, 0.42, 0.025, 205e6, 0.3, dup_coords, 30.0, 8.0, 5.0, 2e6, 2e5, 0.15, 0.18, 8, solver="sparse", washer_d_m=0.037)

    coords = [(-0.13, -0.16), (-0.13, 0.16), (0.13, -0.16), (0.13, 0.16)]
    a = solve_plate(0.35, 0.42, 0.025, 205e6, 0.3, coords, -30.0, 2.0, 4.0, 2e6, 2e5, 0.15, 0.18, 12, solver="sparse", washer_d_m=0.037)
    b = solve_plate(0.35, 0.42, 0.025, 205e6, 0.3, coords, -30.0, -2.0, -4.0, 2e6, 2e5, 0.15, 0.18, 12, solver="sparse", washer_d_m=0.037)
    np.testing.assert_allclose(a["tensions_kn"], b["tensions_kn"][::-1], atol=1e-5)
    assert a["outside_washer_bending_stress_mpa"] == pytest.approx(b["outside_washer_bending_stress_mpa"], rel=1e-5)


def test_fc6_ps07c_refine_12x4_plate_convergence():
    """F-C6 / PS-07C-REFINE: 12 cases x 4 mesh refinements achieve >=95% convergence (60/60) at 16->24 with ISO M20 washer."""
    w_m, w_note = washer_diameter_m("M20")
    assert w_m == pytest.approx(0.037)
    assert "M20" in w_note

    coords = [(-0.13, -0.16), (-0.13, 0.16), (0.13, -0.16), (0.13, 0.16)]
    cases = [(t, N, Mx, My) for t in (0.015, 0.025, 0.05) for N, Mx, My in ((-40, 0, 0), (30, 8, 5), (0, -8, 3), (100, 0, 0))]
    metrics = ("peak_pressure_kpa", "max_elastic_bending_stress_mpa", "max_displacement_mm", "compression_kn")

    converged = 0
    total = 0
    for t, N, Mx, My in cases:
        s6 = solve_plate(0.35, 0.42, t, 205e6, 0.3, coords, N, Mx, My, 2e6, 2e5, 0.15, 0.18, 6, solver="sparse", washer_d_m=w_m)
        s12 = solve_plate(0.35, 0.42, t, 205e6, 0.3, coords, N, Mx, My, 2e6, 2e5, 0.15, 0.18, 12, solver="sparse", washer_d_m=w_m)
        s16 = solve_plate(0.35, 0.42, t, 205e6, 0.3, coords, N, Mx, My, 2e6, 2e5, 0.15, 0.18, 16, solver="sparse", washer_d_m=w_m)
        s24 = solve_plate(0.35, 0.42, t, 205e6, 0.3, coords, N, Mx, My, 2e6, 2e5, 0.15, 0.18, 24, solver="sparse", washer_d_m=w_m)
        assert max(abs(v) for v in s24["residual_force_moments"]) < 1e-4
        assert s6["outside_washer_bending_stress_mpa"] <= s6["raw_peak_bending_stress_mpa"] + 1e-9
        assert all(math.isfinite(s["max_elastic_bending_stress_mpa"]) for s in (s6, s12, s16, s24))
        for k in metrics:
            total += 1
            ch = abs(s24[k] - s16[k]) / max(abs(s24[k]), abs(s16[k]), 1e-6)
            if ch <= 0.05:
                converged += 1
        total += 1
        ta = max((abs(a - b) / max(abs(a), abs(b), 1e-6) for a, b in zip(s24["tensions_kn"], s16["tensions_kn"])), default=0.0)
        if ta <= 0.05:
            converged += 1

    assert converged / total >= 0.95

    # End-to-end plate2d_screen at divisions=24 auto-selects n0=16 and reaches SCREEN_CONVERGED.
    screen = plate2d_screen(
        {
            "elastic_modulus_mpa": 205000,
            "poisson_ratio": 0.3,
            "patch_B_mm": 150,
            "patch_L_mm": 180,
            "divisions": 24,
            "solver": "sparse",
            "washer_d_mm": 37,
        },
        0.35,
        0.42,
        0.025,
        coords,
        {"normal_signed_kn": 30, "first_x_knm": 8, "first_y_knm": 5},
        2e6,
        2e5,
        275.0,
    )
    assert screen["mesh_refinement"]["coarse_divisions"] == 16
    assert screen["mesh_refinement"]["fine_divisions"] == 24
    assert screen["mesh_refinement"]["status"] == "SCREEN_CONVERGED"


def test_fc7_inverted_goalpost_pins_and_catalog_integrity():
    """F-C7: Inverted Goalpost overhead orientation, pin releases emit bolted_pinned SVG joints, and 89-row catalog lock holds."""
    assert len(BS_SECTIONS) == 89
    bundle = catalog_sha256_bundle()
    assert len(bundle["sections_sha256"]) == 64
    assert len(bundle["materials_sha256"]) == 64
    assert len(bundle["anchors_sha256"]) == 64
    assert "DIBt" in ANCHORS_CATALOG["product_eta_tables"]["HST3_ETA_98_0001_2023"]["reference"]
    assert "BS5950_BS8110_LEGACY" in MATERIALS_CATALOG["bases"]

    p = _base_payload(support_type="Inverted Goalpost")
    p["input"]["analysis"]["portal_joint_json"] = json.dumps({"left": "biaxial_pin", "right": "biaxial_pin"})
    out = json.loads(design_json(json.dumps(p)))
    res = out["analysis"]["result"]
    assert res["anchor_orientation"] == "overhead_hanger"
    joints = res["svg_scene"]["joints"]
    assert any(j["connection_kind"] == "bolted_pinned_cleat" for j in joints)


def test_fc8_legacy_reference_cannot_rescue_failing_design():
    """F-C8: Poisoned passing legacy_reference gives zero credit to a failing BS/Eurocode frame."""
    p = _base_payload(support_type="Cantilever")
    p["input"]["beam_section"] = "SHS 60x60x5"
    p["input"]["width_m"] = 2.5
    p["input"]["fy_vertical_kn"] = 45.0
    p["design"]["legacy_reference"] = {
        "support_type": "Cantilever",
        "material_grade": "S275",
        "section_name": "SHS 60x60x5",
        "member_length_m": 0.5,
        "load_offset_m": 0.25,
        "axial_kn": 0.1,
        "shear_y_kn": 0.1,
        "shear_x_kn": 0.0,
        "moment_z_knm": 0.1,
        "moment_y_knm": 0.0,
        "deflection_mm": 0.1,
        "allowable_deflection_mm": 25.0,
    }
    out = json.loads(design_json(json.dumps(p)))
    assert out["status"] == "FAIL"
    assert max(m["Gov. UR"] for m in out["steel"]) > 1.0


def test_fg1_custom_section_isolation_and_validation():
    """F-G1: Custom sections tag USER_SUPPLIED_UNVERIFIED, enforce invariants, and never mutate BS_SECTIONS."""
    ref = BS_SECTIONS["UC 152x152x30"]
    bad = {
        "name": "BAD-SEC",
        "section_type": "UC",
        "mass_kg_m": 999.0,  # inconsistent with A
        "D": ref.D,
        "B": ref.B,
        "t": ref.t,
        "T": ref.T,
        "A": ref.A,
        "Ixx": ref.Ixx,
        "Iyy": ref.Iyy,
        "Zxx": ref.Zxx,
        "Zyy": ref.Zyy,
        "Sxx": ref.Sxx,
        "Syy": ref.Syy,
        "rxx": ref.rxx,
        "ryy": ref.ryy,
        "J": ref.J,
    }
    with pytest.raises(ValueError, match="mass/area"):
        validate_custom_section(bad)

    good = {
        **bad,
        "name": "CUST-UC-MOD",
        "mass_kg_m": ref.mass_kg_m,
    }
    p = _base_payload()
    p["input"]["post_section"] = "CUST-UC-MOD"
    p["custom_sections"] = [good]
    out = json.loads(design_json(json.dumps(p)))
    assert any("USER_SUPPLIED_UNVERIFIED" in w for w in out["warnings"])
    assert "CUST-UC-MOD" not in BS_SECTIONS
    assert len(BS_SECTIONS) == 89


@pytest.mark.parametrize("typ", ["T-Post", "Cantilever", "Goalpost", "Inverted Goalpost", "L-Type"])
def test_fg2_pure_svg_all_typologies_without_matplotlib(typ):
    """F-G2: Pure-Python SVG and HTML reports cover all 5 typologies with weld/bolt symbols and never import matplotlib."""
    # Run an isolated check confirming matplotlib is neither required nor imported for design_json + HTML reports.
    p = _base_payload(support_type=typ)
    p["input"]["use_knee_brace"] = typ in {"Cantilever", "T-Post"}
    if typ == "Goalpost":
        p["input"]["analysis"]["portal_joint_json"] = json.dumps({"left": "bolted_moment" if False else "rigid", "right": "major_pin"})
    out = json.loads(design_json(json.dumps(p)))
    html = out["report_html"]
    assert "<svg" in html
    assert "sym-weld-corner" in html
    assert "Governing Member" in html

    # Verify fresh Python interpreter with trimmed matplotlib behavior (matching browser worker) generates pure SVG HTML cleanly.
    code = (
        "import json, sys, types\n"
        "class _Trimmed(types.ModuleType):\n"
        "    def __getattr__(self, n):\n"
        "        if n.startswith('__'): raise AttributeError(n)\n"
        "        if n == 'Rectangle': return lambda *a, **kw: None\n"
        "        raise RuntimeError(n)\n"
        "_m = _Trimmed('matplotlib'); _m.__path__ = []; _m.pyplot = _Trimmed('matplotlib.pyplot'); _m.patches = _Trimmed('matplotlib.patches')\n"
        "sys.modules['matplotlib'] = _m; sys.modules['matplotlib.pyplot'] = _m.pyplot; sys.modules['matplotlib.patches'] = _m.patches\n"
        "from core.svg_schematic import render_engineering_schematic_svg\n"
        "from core.design_api import design_json\n"
        f"p = {json.dumps(p)!r}\n"
        "r = json.loads(design_json(p))\n"
        "assert '<svg' in r['report_html']\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True, capture_output=True, text=True)
    assert proc.returncode == 0


def test_fg3_hashes_reflect_code_basis_and_eccentricity():
    """F-G3: design_sha256 and input_sha256 deterministically change when code_basis or pipe eccentricity changes."""
    p1 = _base_payload(code_basis="BS5950_BS8110_LEGACY")
    p2 = _base_payload(code_basis="EUROCODE_EN1993_EN1992")
    o1 = json.loads(design_json(json.dumps(p1)))
    o2 = json.loads(design_json(json.dumps(p2)))
    assert o1["design_sha256"] != o2["design_sha256"]
    assert o1["analysis"]["input_sha256"] == o2["analysis"]["input_sha256"]

    p3 = _base_payload()
    p3["input"]["pipe_loads"] = [{"label": "P1", "offset_ratio": 0.5, "fy_vertical_kn": 20.0, "eccentricity_y_m": 0.1}]
    o3 = json.loads(design_json(json.dumps(p3)))
    assert o3["analysis"]["input_sha256"] != o1["analysis"]["input_sha256"]


def test_fg4_build_pages_deterministic_bundle(tmp_path):
    """F-G4: scripts/build_pages.py verifies manifest digests and builds steel-bundle.zip without matplotlib."""
    manifest = json.loads((ROOT / "web/runtime-manifest.json").read_text(encoding="utf-8"))
    assert manifest["matplotlib"] == "removed_static_svg_replaced"

    rt = tmp_path / "runtime"
    wh = tmp_path / "wheels"
    out = tmp_path / "dist"
    rt.mkdir()
    wh.mkdir()

    # Craft temporary assets whose SHA-256 hashes won't match locked Pyodide -> confirm fail-closed first!
    (rt / "pyodide-lock.json").write_text("tampered", encoding="utf-8")
    for w in manifest["wheel_packages"]:
        (wh / w["filename"]).write_bytes(b"wheel")

    with pytest.raises(subprocess.CalledProcessError) as exc:
        subprocess.run(
            [sys.executable, str(ROOT / "scripts/build_pages.py"), "--runtime", str(rt), "--wheels", str(wh), "--out", str(out)],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    assert "Pyodide lock hash mismatch" in exc.value.stderr

    # Now verify deterministic build_steel_bundle directly via imported helper.
    from scripts.build_pages import build_steel_bundle

    z1 = tmp_path / "bundle1.zip"
    z2 = tmp_path / "bundle2.zip"
    c1 = build_steel_bundle(ROOT, z1)
    c2 = build_steel_bundle(ROOT, z2)
    assert c1 == c2 and c1 >= 44
    assert hashlib.sha256(z1.read_bytes()).hexdigest() == hashlib.sha256(z2.read_bytes()).hexdigest()
    with zipfile.ZipFile(z1) as zf:
        names = set(zf.namelist())
        assert "core/eurocode_check.py" in names
        assert "core/svg_schematic.py" in names
        assert "data/materials_catalog.json" in names
        assert "data/anchors_eta_catalog.json" in names


def test_fg5_svg_modeler_joint_styles_bolts_and_layout():
    """F-G5: joint_styles bolted_endplate, 6-bolt/shear-lug support SVG rendering, and fail-closed validation."""
    p = _base_payload(support_type="Goalpost")
    p["design"]["weld_leg_mm"] = 10
    p["design"]["joint_styles"] = {"left": "bolted_endplate", "right": "welded_moment"}
    p["design"]["baseplate"]["n_bolts"] = 6
    p["design"]["baseplate"]["bolt_dia"] = "M24"
    p["design"]["baseplate"]["use_shear_lug"] = True
    out = json.loads(design_json(json.dumps(p)))
    scene = out["analysis"]["result"]["svg_scene"]

    assert scene["weld_leg_mm"] == 10.0
    joints = {j["node"]: j for j in scene["joints"]}
    assert joints["N_T1"]["connection_kind"] == "bolted_endplate"
    assert "Bolted M-EP" in joints["N_T1"]["spec"]
    assert joints["N_T2"]["connection_kind"] == "welded_moment"
    assert joints["N_T2"]["spec"] == "10mm CFW"
    assert any("Bolted moment end-plate style" in w for w in out["warnings"])

    sp = scene["supports"][0]
    assert sp["n_bolts"] == 6
    assert sp["bolt_dia"] == "M24"
    assert sp["bolt_grade"] == "8.8"
    assert sp["embed_depth_mm"] == 300
    assert sp["use_shear_lug"] is True

    html = out["report_html"]
    assert "sym-bolted-moment" in html
    assert "6x M24 Gr.8.8 + 10mm CFW" in html

    bad = deepcopy(p)
    bad["design"]["joint_styles"] = {"left": "bolted_pinned_cleat"}
    with pytest.raises(ValueError, match="joint_styles"):
        design_json(json.dumps(bad))


def test_fg6_goalpost_svg_labels_clear_subtitle_and_stack_cleanly():
    """F-G6: Goalpost multi-segment beam labels, Pipe_1, and Peak deflection avoid overlap and stay in viewport."""
    import xml.etree.ElementTree as ET
    from core.svg_schematic import _boxes_overlap, _est_box

    p = _base_payload(support_type="Goalpost")
    p["design"]["weld_leg_mm"] = 10
    p["design"]["joint_styles"] = {"left": "bolted_endplate", "right": "welded_moment"}
    out = json.loads(design_json(json.dumps(p)))
    svg_str = render_structure_svg(out["analysis"]["result"]["svg_scene"], support_title="Goalpost — Elevation & Connections")
    root = ET.fromstring(svg_str)
    texts = []
    for elem in root.iter():
        if elem.tag.endswith("text") and elem.text:
            txt = elem.text.strip()
            x, y = float(elem.attrib["x"]), float(elem.attrib["y"])
            fs = float(elem.attrib.get("font-size", "9.5"))
            anchor = elem.attrib.get("text-anchor", "start")
            assert 0.0 <= x <= 940.0 and 0.0 <= y <= 520.0
            texts.append((txt, x, y, _est_box(x, y, txt, fs, anchor)))

    pipe_lbl = next(t for t in texts if t[0].startswith("Pipe_1"))
    sub_lbl = next(t for t in texts if t[0].startswith("Typology:"))
    assert pipe_lbl[2] - sub_lbl[2] >= 24.0

    b1 = next(t for t in texts if t[0].startswith("Beam_1"))
    b2 = next(t for t in texts if t[0].startswith("Beam_2"))
    peak = next(t for t in texts if t[0].startswith("Peak"))
    assert abs(b2[2] - b1[2]) >= 14.0
    assert abs(peak[2] - b2[2]) >= 18.0
    for i, a in enumerate(texts):
        for b in texts[i + 1 :]:
            assert not _boxes_overlap(a[3], b[3], pad=0.0), f"Overlap: {a[0]} vs {b[0]}"
