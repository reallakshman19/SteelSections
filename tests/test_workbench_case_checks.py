"""Source-exact additive compact case projection; no new resistance calculation."""
import unittest
from core.bs_sections import BS_SECTIONS
from core.bs5950_check import check_member_bs5950,evaluate_member_combos_bs5950
from core.eurocode_check import check_member_ec3,evaluate_member_combos_ec3
from core.workbench_check_receipt import compact_case_check
BASE={"Vy_kn":0.,"Vz_kn":0.,"Mx_knm":0.,"My_knm":0.,"F_comp_kn":0.,"F_tens_kn":0.,"T_knm":0.,"L_m":2.,"Le_x_m":2.,"Le_y_m":2.,"L_ltb_m":2.}
CASES={"G1":{**BASE,"Mx_knm":8.,"Vy_kn":2.},"G2":{**BASE,"F_comp_kn":20.,"My_knm":8.},"G3":{**BASE,"Vy_kn":10000.,"Mx_knm":4.}}
class TestExactCaseReceipt(unittest.TestCase):
 def test_all_current_code_checks_unchanged(self):
  for fn,one in ((evaluate_member_combos_bs5950,check_member_bs5950),(evaluate_member_combos_ec3,check_member_ec3)):
   for section in ("UB 203x133x25","UC 152x152x23","RHS 100x50x5","EA 100x100x10"):
    with self.subTest(code=fn.__name__,section=section):
     sec=BS_SECTIONS[section];m={**BASE,"combo_forces":CASES}
     prior=fn(sec,m,"S275");new=fn(sec,m,"S275",capture_case_checks=True);cases=new.pop("case_checks")
     self.assertEqual(new,prior)
     self.assertEqual(set(cases),set(CASES))
     for name,force in CASES.items():
      check=one(sec,{**m,**force,"combo":name},grade="S275")
      self.assertEqual(cases[name],compact_case_check(check))
      self.assertEqual(cases[name]["Gov. Combo"],name)
      self.assertEqual(cases[name]["Shear UR"],check["Shear UR"])
      if "resistance_limit" in cases[name]:
       self.assertIsNone(cases[name]["Gov. UR"]);self.assertEqual(cases[name]["Status"],"FAIL")
      else:self.assertEqual(cases[name]["Gov. UR"],check["Gov. UR"])
 def test_real_high_shear_guard(self):
  sec=BS_SECTIONS["UB 203x133x25"]
  for fn in (check_member_bs5950,check_member_ec3):
   check=fn(sec,CASES["G3"])
   self.assertEqual(check["Status"],"FAIL")
   c=compact_case_check(check);self.assertIsNone(c["Gov. UR"])
   self.assertIn("resistance_limit",c);self.assertGreater(c["Shear UR"],1)
if __name__=="__main__":unittest.main()
