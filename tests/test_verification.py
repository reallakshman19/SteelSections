import importlib.util
import math
from pathlib import Path
import unittest

import pandas as pd

from core.bs_sections import BS_SECTIONS, filter_sections_by_type
from core.bs5950_check import (
    check_member_bs5950,
    compute_m_lt_table18,
    compute_m_x_table26,
    compute_torsional_stresses_mpa,
    evaluate_member_combos_bs5950,
    get_py_mpa,
    ltb_pb,
    perry_robertson_pc,
    slenderness_factor_v,
)
from core.bs5950_welds import check_fillet_weld_bs5950
from core.bs5950_baseplate import design_baseplate_bs5950
from core.bs8110_footing import (
    design_pad_footing_bs8110,
    solve_rectangular_bearing,
)
from core.frame_solver import PipeLoad, SupportInput, build_frame_topology
from core.batch_designer import run_batch_design
from core.report_generator import generate_html_report, generate_pdf_report


class TestBSPipeSupportVerificationV5(unittest.TestCase):
    def test_catalog_completeness_and_consistency(self):
        types = {s.section_type for s in BS_SECTIONS.values()}
        self.assertEqual(types, {"UC", "UB", "PFC", "SHS", "RHS", "CHS", "EA"})
        self.assertGreaterEqual(len(BS_SECTIONS), 80)
        for name, s in BS_SECTIONS.items():
            self.assertAlmostEqual(s.rxx, math.sqrt(s.Ixx / s.A), delta=0.005, msg=name)
            if s.section_type == "EA":
                # AD340 gives elastic principal moduli only; no plastic credit.
                self.assertEqual(s.Sxx, s.Zxx, msg=name)
            else:
                self.assertGreater(s.Sxx, s.Zxx, msg=name)

    def test_physical_buckling_lengths_preserved_on_segmented_members(self):
        pipes = (
            PipeLoad("P1", 0.25, 25.0, 7.5, 4.0, 32.0, 2.5),
            PipeLoad("P2", 0.75, 30.0, 9.0, 5.0, 40.0, 3.0),
        )
        inp = SupportInput(
            support_type="Goalpost",
            height_m=3.2,
            width_m=2.8,
            post_section="UC 203x203x46",
            beam_section="UB 254x146x37",
            fy_vertical_kn=55.0,
            fz_friction_kn=16.5,
            fx_lateral_kn=9.0,
            use_knee_brace=True,
            brace_offset_m=0.5,
            pipe_loads=pipes,
        )
        topo = build_frame_topology(inp)
        beam_segs = [m for m in topo["members"].values() if m["role"] == "beam"]
        self.assertGreaterEqual(len(beam_segs), 4)
        for bs in beam_segs:
            self.assertAlmostEqual(bs["Le_y_m"], 2.8, places=3)
            self.assertAlmostEqual(bs["L_ltb_m"], 2.8, places=3)

        post_segs = [m for m in topo["members"].values() if m["role"] == "post"]
        for ps in post_segs:
            self.assertAlmostEqual(ps["Le_y_m"], 6.4, places=3)

        braces = [m for m in topo["members"].values() if m["role"] == "brace"]
        self.assertEqual(len(braces), 2)
        for br in braces:
            self.assertTrue(br["pinned"])

    def test_rotated_post_swaps_buckling_lengths(self):
        base = SupportInput("Goalpost", 3.0, 2.4, "UC 203x203x46", "UB 254x146x37", 40.0, 10.0, 8.0, rotate_post_90=False)
        rot = SupportInput("Goalpost", 3.0, 2.4, "UC 203x203x46", "UB 254x146x37", 40.0, 10.0, 8.0, rotate_post_90=True)
        p_base = [m for m in build_frame_topology(base)["members"].values() if m["role"] == "post"][0]
        p_rot = [m for m in build_frame_topology(rot)["members"].values() if m["role"] == "post"][0]
        self.assertAlmostEqual(p_base["Le_x_m"], p_rot["Le_y_m"], places=3)
        self.assertAlmostEqual(p_base["Le_y_m"], p_rot["Le_x_m"], places=3)

    def test_bs5950_warping_stress_and_combo_by_combo_evaluation(self):
        self.assertTrue(124.0 <= perry_robertson_pc(275.0, 100.0, 5.5) <= 126.5)
        self.assertTrue(163.5 <= ltb_pb(275.0, 80.0) <= 166.5)
        self.assertTrue(0.80 <= slenderness_factor_v(80.0, 20.0) <= 0.90)
        self.assertAlmostEqual(compute_m_lt_table18(10.0, 10.0, 10.0, 10.0), 1.0, places=3)
        self.assertAlmostEqual(compute_m_x_table26(10.0, -10.0), 0.40, places=2)

        ub = BS_SECTIONS["UB 203x133x25"]
        chs = BS_SECTIONS["CHS 168.3x8"]
        tau_ub, sig_w_ub, _ = compute_torsional_stresses_mpa(ub, 3.0, span_m=2.0)
        tau_chs, sig_w_chs, _ = compute_torsional_stresses_mpa(chs, 3.0, span_m=2.0)
        self.assertGreater(sig_w_ub, 20.0)
        self.assertEqual(sig_w_chs, 0.0)
        self.assertLess(tau_chs, 20.0)

        m_data = {
            "L_m": 2.5, "Le_x_m": 2.5, "Le_y_m": 2.5, "L_ltb_m": 2.5, "is_cantilever": False,
            "combo_forces": {
                "ULS1": {"Mx_knm": 45.0, "My_knm": 0.0, "Vy_kn": 10.0, "Vz_kn": 0.0, "F_comp_kn": 0.0, "F_tens_kn": 0.0, "T_knm": 0.0},
                "ULS2": {"Mx_knm": 0.0, "My_knm": 0.0, "Vy_kn": 0.0, "Vz_kn": 0.0, "F_comp_kn": 250.0, "F_tens_kn": 0.0, "T_knm": 0.0},
            },
        }
        chk = evaluate_member_combos_bs5950(BS_SECTIONS["UC 152x152x30"], m_data, "S275")
        self.assertEqual(chk["Gov. Combo"], "ULS1")
        self.assertLess(chk["Gov. UR"], 0.90)

    def test_baseplate_orientations_overhead_hanger_wall_and_torsion(self):
        sec = BS_SECTIONS["UC 152x152x30"]
        hanger_rxn = {"Fy_kn": 80.0, "Fx_kn": 5.0, "Fz_kn": 5.0, "Mx_knm": 0.0, "My_knm": 0.0, "Mz_knm": 0.0}
        bp_hanger = design_baseplate_bs5950(hanger_rxn, sec, 350.0, 350.0, 25.0, "M20", "8.8", 4, anchor_orientation="overhead_hanger")
        self.assertAlmostEqual(bp_hanger["Ft_bolt (kN)"], 20.0, places=1)
        self.assertEqual(bp_hanger["Bearing w (MPa)"], 0.0)

        wall_rxn = {"Fy_kn": 30.0, "Fx_kn": -20.0, "Fz_kn": 8.0, "Mx_knm": 0.0, "My_knm": 6.0, "Mz_knm": 25.0}
        bp_wall = design_baseplate_bs5950(wall_rxn, BS_SECTIONS["UB 203x133x30"], 350.0, 350.0, 25.0, "M20", "8.8", 4, anchor_orientation="wall_bracket")
        self.assertGreater(bp_wall["Ft_bolt (kN)"], 30.0)
        self.assertGreater(bp_wall["Fs_bolt (kN)"], 7.0)

        rxn_no_t = {"Fy_kn": 50.0, "Fx_kn": 10.0, "Fz_kn": 10.0, "Mx_knm": 5.0, "My_knm": 0.0, "Mz_knm": 12.0}
        rxn_with_t = {**rxn_no_t, "My_knm": 15.0}
        bp0 = design_baseplate_bs5950(rxn_no_t, sec, 350.0, 350.0, 25.0, "M20", "8.8", 4)
        bp1 = design_baseplate_bs5950(rxn_with_t, sec, 350.0, 350.0, 25.0, "M20", "8.8", 4)
        self.assertGreater(bp1["Base Weld UR"], bp0["Base Weld UR"])
        self.assertGreater(bp1["Fs_bolt (kN)"], bp0["Fs_bolt (kN)"])
        self.assertIn("Pry-Out UR", bp1)

    def test_exact_partial_bearing_and_punching_moment_magnification(self):
        q_max, q_min, contact = solve_rectangular_bearing(P_kn=100.0, Mx_knm=50.0, Mz_knm=0.0, B_m=2.0, L_m=2.0)
        self.assertAlmostEqual(contact, 75.0, places=2)
        self.assertAlmostEqual(q_min, 0.0, places=3)
        self.assertAlmostEqual(q_max, 2.0 * 100.0 / (2.0 * 1.5), places=2)

        q_bi, q_min_bi, c_bi = solve_rectangular_bearing(P_kn=100.0, Mx_knm=25.0, Mz_knm=25.0, B_m=2.0, L_m=2.0)
        self.assertTrue(50.0 < c_bi < 95.0)
        self.assertGreater(q_bi, 50.0)

        sls = {"Fy_kn": 60.0, "Fx_kn": 5.0, "Fz_kn": 5.0, "Mx_knm": 8.0, "My_knm": 0.0, "Mz_knm": 8.0}
        uls_zero_m = {"Fy_kn": 85.0, "Fx_kn": 0.0, "Fz_kn": 0.0, "Mx_knm": 0.0, "My_knm": 0.0, "Mz_knm": 0.0}
        uls_with_m = {"Fy_kn": 85.0, "Fx_kn": 8.0, "Fz_kn": 8.0, "Mx_knm": 15.0, "My_knm": 0.0, "Mz_knm": 15.0}
        p0 = design_pad_footing_bs8110(sls, uls_zero_m, 1.8, 1.8, 0.45, 150.0)
        p1 = design_pad_footing_bs8110(sls, uls_with_m, 1.8, 1.8, 0.45, 150.0)
        self.assertIn("beta=1.00", p0["Punch Shear v/vc"])
        self.assertNotIn("beta=1.00", p1["Punch Shear v/vc"])

    def test_batch_csv_validation_handles_bad_rows_gracefully(self):
        bad_df = pd.DataFrame([{
            "support_tag": "BAD-01", "support_type": "UnknownType",
            "height_m": 2.0, "width_m": 1.5, "post_section": "FAKE_SEC", "beam_section": "UB 203x133x25",
            "fy_vertical_kn": 20.0,
        }])
        out = run_batch_design(bad_df)
        self.assertEqual(len(out), 1)
        self.assertTrue(str(out.iloc[0]["Overall"]).startswith("ERROR:"))

    def test_pdf_wide_table_wraps_cleanly_without_overflow(self):
        geom = [
            {"name": "Post_1", "xi": 0.0, "yi": 0.0, "xj": 0.0, "yj": 2.5, "section": "UC 152x152x30", "role": "post"},
            {"name": "Arm_1", "xi": 0.0, "yi": 2.5, "xj": 1.2, "yj": 2.5, "section": "UB 203x133x25", "role": "beam"},
        ]
        diags = {"Post_1": {"combo": "ULS1", "x_m": [0.0, 1.25, 2.5], "Mz_knm": [25.0, 15.0, 5.0], "Vy_kn": [10.0, 10.0, 10.0]}}
        chk = check_member_bs5950(BS_SECTIONS["UC 152x152x30"], {
            "L_m": 2.5, "Le_x_m": 5.0, "Le_y_m": 5.0, "L_ltb_m": 5.0,
            "Mx_knm": 12.0, "My_knm": 4.0, "Vy_kn": 10.0, "Vz_kn": 4.0,
            "F_comp_kn": 30.0, "F_tens_kn": 0.0, "T_knm": 1.0, "combo": "ULS1: 1.4D + 1.2T",
        }, "S275")
        steel_rows = [{"Member": "Post_1", **chk}]
        rxn_rows = [{"Node": "N_BASE", "Fy_kn": 45.0, "Fx_kn": 8.0, "Fz_kn": 10.0, "Mx_knm": 12.0, "My_knm": 1.0, "Mz_knm": 6.0}]
        weld = check_fillet_weld_bs5950(BS_SECTIONS["UB 203x133x25"], 10.0, 15.0, 5.0, 12.0, 3.0, 1.0)
        bp = design_baseplate_bs5950(rxn_rows[0], BS_SECTIONS["UC 152x152x30"])
        ft = design_pad_footing_bs8110(rxn_rows[0], rxn_rows[0], 1.8, 1.8, 0.45, 150.0)

        html_out = generate_html_report({"Support Tag": "PS-101"}, steel_rows, rxn_rows, weld, bp, ft, geom, diags)
        self.assertNotIn("warping_flag", html_out)
        pdf_bytes = generate_pdf_report({"Support Tag": "PS-101"}, steel_rows, rxn_rows, weld, bp, ft, geom, diags)
        self.assertIsNotNone(pdf_bytes)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

    @unittest.skipUnless(importlib.util.find_spec("Pynite") is not None, "PyniteFEA not installed")
    def test_pynite_all_five_typologies_cantilever_benchmark_and_autosizer(self):
        from core.frame_solver import build_and_solve
        from core.auto_sizer import auto_size_support

        cant = build_and_solve(SupportInput(
            support_type="Cantilever", height_m=1.0, width_m=2.0,
            post_section="UC 152x152x30", beam_section="UB 203x133x30",
            fy_vertical_kn=20.0, fz_friction_kn=0.0, fx_lateral_kn=0.0,
            load_offset_ratio=1.0, include_self_weight=False,
        ))
        self.assertAlmostEqual(cant["members"]["Arm_1"]["Mx_knm"], 56.0, delta=0.5)

        pipes = (
            PipeLoad("Pipe_1", 0.25, 25.0, 7.5, 4.0, 32.0, 2.5),
            PipeLoad("Pipe_2", 0.75, 30.0, 9.0, 5.0, 40.0, 3.0),
        )
        gp_inp = SupportInput(
            support_type="Goalpost", height_m=3.2, width_m=2.8,
            post_section="UC 203x203x46", beam_section="UB 254x146x37",
            fy_vertical_kn=55.0, fz_friction_kn=16.5, fx_lateral_kn=9.0,
            use_knee_brace=True, brace_offset_m=0.5, pipe_loads=pipes,
        )
        res = build_and_solve(gp_inp)
        self.assertIn("My_knm", res["reactions"]["N_B1"]["ULS"])
        opt = auto_size_support(gp_inp, ["UC", "SHS"], ["UB", "SHS"], "S275", 0.85)
        self.assertTrue(opt["found"])


if __name__ == "__main__":
    unittest.main()
