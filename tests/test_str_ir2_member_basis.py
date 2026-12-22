"""CL-07 analytic member witnesses (screening, not complete BS/EC design)."""
from dataclasses import replace
import math
import unittest
from unittest.mock import patch

from core.bs5950_check import check_member_bs5950, evaluate_member_combos_bs5950
from core.bs_sections import BS_SECTIONS
from core.eurocode_check import check_member_ec3
from core.published_supplement import registry


FORCES = dict(Vy_kn=0.0, Vz_kn=0.0, Mx_knm=0.0, My_knm=0.0,
              L_m=5.0, Le_x_m=5.0, Le_y_m=5.0, L_ltb_m=5.0)


class MemberBasisTests(unittest.TestCase):
    def test_actual_elastic_moduli_in_rhs_and_ea(self):
        for name in ("RHS 100x50x5", "EA 100x100x10"):
            with self.subTest(section=name):
                sec = BS_SECTIONS[name]
                rows = []
                for e, g in ((105000.0, 40000.0), (105000.0, 80000.0), (210000.0, 80000.0)):
                    chk = check_member_bs5950(sec, {**FORCES, "E_mpa": e, "G_mpa": g})
                    expected = math.pi / 5 * math.sqrt(e * g * sec.Iyy * sec.J) * 1000
                    self.assertAlmostEqual(chk["Elastic LTB reference (kNm)"], expected, places=11)
                    rows.append(chk)
                self.assertAlmostEqual(rows[1]["Elastic LTB reference (kNm)"] /
                                       rows[0]["Elastic LTB reference (kNm)"], math.sqrt(2))
                self.assertLess(rows[0]["Mb (kNm)"], rows[-1]["Mb (kNm)"])
                default = check_member_bs5950(sec, FORCES)
                explicit = check_member_bs5950(sec, {**FORCES, "E_mpa": 205000, "G_mpa": 205000/2.6})
                self.assertEqual(default, explicit)

    def test_invalid_shear_modulus_is_rejected_not_silently_overridden(self):
        sec = BS_SECTIONS["RHS 100x50x5"]
        for fn in (check_member_bs5950, check_member_ec3):
            for value in (0.0, -1.0, math.inf, math.nan):
                with self.assertRaisesRegex(ValueError, "Invalid shear modulus"):
                    fn(sec, {**FORCES, "G_mpa": value})

    def test_axis_limit_is_nonpassing_without_fabricated_amplification(self):
        for name in ("UC 152x152x23", "UB 203x133x25"):
            sec = BS_SECTIONS[name]
            for lx, ly, axis in ((10.0, 2.0, "x"), (2.0, 10.0, "y")):
                with self.subTest(section=name, axis=axis):
                    f = {**FORCES, "Le_x_m": lx, "Le_y_m": ly, "Mx_knm": 0.01, "My_knm": 0.01}
                    pure = check_member_bs5950(sec, {**f, "F_comp_kn": 0.001})
                    px, py = pure["Pc_x (kN)"], pure["Pc_y (kN)"]
                    cap = min(px, py)
                    self.assertEqual(cap, pure[f"Pc_{axis} (kN)"])
                    result = [check_member_bs5950(sec, {**f,"F_comp_kn":k*cap})
                              for k in (.9,.99,.999999,1.,1.000001,1.1)]
                    failed = [r["Status"] == "FAIL" for r in result]
                    self.assertEqual(failed, sorted(failed))
                    self.assertTrue(all(failed[-3:]))
                    below = result[2]
                    fx, fy = .999999*cap/px, .999999*cap/py
                    expected = (f["Mx_knm"]/below["Mcx (kNm)"] * (1+0.5*fx)/(1-fx)
                                + f["My_knm"]/below["Mcy (kNm)"] * (1+fy)/(1-fy))
                    self.assertAlmostEqual(below["Amplified interaction UR"], expected)
                    for at_or_after in result[3:]:
                        self.assertIsNone(at_or_after["Amplified interaction UR"])
                        self.assertEqual(at_or_after["Amplified interaction status"], "NOT_EVALUATED_AXIAL_LIMIT")
                        self.assertTrue(at_or_after["Gov. UR is lower bound"])
                        self.assertGreaterEqual(at_or_after["Gov. UR"], 1)
                    ranked = evaluate_member_combos_bs5950(sec, {**f, "combo_forces":{
                        "low": {"F_comp_kn": .5*cap}, "limit": {"F_comp_kn": cap}}})
                    self.assertEqual(ranked["Gov. Combo"], "limit")
                    self.assertEqual(ranked["Status"], "FAIL")

    def test_sci_p364_example_4_web_shear(self):
        # SCI P364 PDF pp.40–43, Example 4 §§4.5–4.7.2: independent target
        # of 4763.2 mm², lower limit 4237.2 mm², and published 756 kN.
        # https://steelconstruction.info/upload/Wiki-Files/5/50/Sci_p364.pdf#page=42
        witness = replace(BS_SECTIONS["UB 203x133x25"], name="SCI P364 UKB 457x191x82",
                          D=.46, B=.1913, t=.0099, T=.016, A=.0104,
                          Ixx=37100e-8, Iyy=1870e-8, Sxx=1830e-6, Syy=304e-6,
                          Zxx=1610e-6, Zyy=196e-6, rxx=.188, ryy=.0423,
                          root_radius_m=.0102, root_radius_source="SCI P364 Example 4 §4.5")
        check = check_member_ec3(witness, {**FORCES, "Vy_kn":133.0})
        self.assertAlmostEqual(check["Av_y (m2)"] * 1e6, 4763.2, places=7)
        self.assertAlmostEqual(check["Vpl_y,Rd (kN)"], 756, delta=.5)
        bare = check_member_ec3(replace(witness, root_radius_m=None, root_radius_source=""), FORCES)
        self.assertAlmostEqual(bare["Av_y (m2)"] * 1e6, 4436.8, places=7)
        self.assertIn("no-radius-credit", bare["Review warnings"])

    def test_channel_no_fillet_credit(self):
        sec = BS_SECTIONS["PFC 200x75x23"]
        check = check_member_ec3(sec, FORCES)
        self.assertAlmostEqual(check["Av_y (m2)"] * 1e6, 1190.0)
        self.assertIn("no root-radius credit", check["Review warnings"])

    def test_rhs_ltb_policy_preserves_locked_and_checks_tall_limit(self):
        # SCI P362 Table 6.6: protect h/b=3.1 inclusive; no b benefit
        # even at/below h/b=2, because this app is not the UK NA method.
        locked = BS_SECTIONS["RHS 100x50x5"]
        self.assertEqual(check_member_ec3(locked, FORCES)["LTB alpha"], .49)
        self.assertEqual(check_member_ec3(replace(locked, u=None, x=None), FORCES),
                         check_member_ec3(locked, FORCES))
        for supplement in [s for s in registry().values() if s.section_type == "RHS"]:
            self.assertEqual(check_member_ec3(supplement, FORCES)["LTB alpha"], .49)
        for height, expected in ((.155, .49), (.155001, .76)):
            fixture = replace(locked, name="tall RHS boundary control", D=height)
            with patch.dict(BS_SECTIONS, {fixture.name: fixture}):
                self.assertEqual(check_member_ec3(fixture, FORCES)["LTB alpha"], expected)
        unverified = replace(locked, source="unknown process")
        row = check_member_ec3(unverified, FORCES)
        self.assertEqual(row["LTB alpha"], .76)
        self.assertIn("provenance not established", row["RHS LTB screening basis"])
        self.assertEqual(row["Status"], "REVIEW")


if __name__ == "__main__":
    unittest.main()
