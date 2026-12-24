"""Test custody and concurrency independently from engineering source capacities."""
import json,unittest
from pathlib import Path
from dataclasses import replace
from core.workbench_schema import ProjectModel
from core.us_h_binding import prepare_h_binding,bound_h_member_review,model_basis_sha
BASE=Path(__file__).parent/"fixtures/us01-workbench-control.json"
def model():
 m=ProjectModel.from_dict(json.loads(BASE.read_text()))
 return replace(m,code_basis="AISC360_ASCE7_ACI318",grade="ASTM A992",metadata={**m.metadata,"analysis_method":"p_delta"},
 design_opts={**m.design_opts,"us_code_basis":{"aisc":"360-22","asce":"7-22","aci":"318-19","method":"LRFD","jurisdiction":"TEST","combination_reference":"TEST"}})
def binding(m):
 return prepare_h_binding(m,"M","US-ULS",axial_compression_kn=100,axial_tension_kn=200,major_available_knm=100,minor_available_knm=100,section_reference="TEST ONLY",capacity_reference="TEST CAPACITY NOT SOURCE QUALIFIED",chapter_c_reference="TEST transport only",confirmed=True)
def station(x,n,mx,my):
 return {"x_m":x,"section":{"N_compression_kn":n,"M_major_knm":mx,"M_minor_knm":my,"Vy_kn":0,"Vz_kn":0,"T_knm":0}}
class TestBinding(unittest.TestCase):
 def test_signed_concurrent_case(self):
  m=model();b=binding(m);m=replace(m,design_opts={**m.design_opts,"us_h_bindings":{"M":{"US-ULS":b}}})
  self.assertEqual(model_basis_sha(m),b["model_basis_sha256"])
  actual={"section":m.members[0].section,"combo_forces":{"US-ULS":{"signed_station_actions":[station(0,10,80,0),station(2,-20,0,-80)]}}}
  active={"US-ULS":{"status":"CONVERGED"}}
  r=bound_h_member_review(m,"M",actual,active);self.assertAlmostEqual(r["Gov. UR"],.85);self.assertTrue(r["Gov. UR is lower bound"]);self.assertEqual(r["Status"],"REVIEW")
  self.assertEqual(len(r["case_checks"]["US-ULS"]["station_checks"]),2)
  self.assertEqual(bound_h_member_review(m,"M",actual,{})["Status"],"NOT_EVALUATED")
  changed=replace(m,metadata={**m.metadata,"include_self_weight":not m.metadata.get("include_self_weight",True)})
  self.assertEqual(bound_h_member_review(changed,"M",actual,active)["Status"],"NOT_EVALUATED")
  actual["combo_forces"]["US-ULS"]["signed_station_actions"].append(station(1,50,100,100))
  self.assertEqual(bound_h_member_review(m,"M",actual,active)["Status"],"FAIL")
 def test_inputs_and_method(self):
  m=model()
  for bad in [replace(m,metadata={**m.metadata,"analysis_method":"linear"}),replace(m,grade="PROJECT_UNVERIFIED")]:
   with self.assertRaises(ValueError):binding(bad)
if __name__=="__main__":unittest.main()
